"""Evaluaciones atrasadas: estudiantes sin nota en evaluaciones que el curso ya rindió.

El listado se calcula solo: una evaluación está «aplicada» cuando ya pasó su fecha (o no tiene fecha) y el docente
registró al menos una nota. A cada estudiante del curso que no tiene nota en ella se le cruza la asistencia de ese
día (la clase del libro asociada a la evaluación o, si no hay, la asistencia diaria) para sugerir el motivo.
UTP o el docente registran el motivo real (licencia médica, ausencia justificada, etc.) y la fecha de recuperación.

Lo ven completo los cargos con la tarea «evaluaciones_pendientes» (Dirección y UTP por defecto, editable en la
matriz de permisos); cada profesor(a) ve las de sus asignaturas y el profesor(a) jefe las de su curso.
Propiedad de Javier Álvarez Flores.
"""
from collections import Counter

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme

from .forms import BootstrapMixin
from .models import (AsignaturaCurso, AsistenciaClase, Calificacion, Curso, Estudiante, Evaluacion,
                     EvaluacionPendiente, anio_actual)
from .permisos import es_solo_lectura, exigir
from .tareas import puede

TAREA = "evaluaciones_pendientes"
ESTADOS_ASISTENCIA = {"A": "Ausente", "P": "Presente", "T": "Atrasado(a)", "R": "Retirado(a)"}
M = EvaluacionPendiente.Motivo


def ve_todas(user):
    return puede(user, TAREA)


def asignaturas_de(user):
    """AsignaturaCurso del año que el usuario puede revisar."""
    qs = (AsignaturaCurso.objects.filter(curso__anio=anio_actual())
          .select_related("curso__nivel", "curso__establecimiento", "asignatura", "profesor"))
    if not ve_todas(user):
        qs = qs.filter(Q(profesor=user) | Q(curso__profesor_jefe=user))
    return qs


def ve_pendientes(user):
    return user.is_authenticated and (ve_todas(user) or asignaturas_de(user).exists())


def puede_registrar(user, ac):
    if es_solo_lectura(user):
        return False
    return ve_todas(user) or ac.profesor_id == user.id


def _asistencia_del_dia(evaluaciones):
    """{(evaluacion_id, estudiante_id): estado} con la asistencia del día de cada evaluación."""
    from .libro import asistencia_diaria

    resultado = {}
    con_clase = {}
    for ev in evaluaciones:
        clase = getattr(ev, "clase", None)
        if clase is not None and clase.asistencia_registrada:
            con_clase[clase.pk] = ev.pk
    for clase_id, est_id, estado in AsistenciaClase.objects.filter(clase_id__in=con_clase).values_list(
            "clase_id", "estudiante_id", "estado"):
        resultado[(con_clase[clase_id], est_id)] = estado
    # sin clase asociada: asistencia diaria del curso ese día
    por_curso = {}
    for ev in evaluaciones:
        if ev.fecha and ev.pk not in con_clase.values():
            por_curso.setdefault(ev.asignatura_curso.curso, set()).add(ev.fecha)
    for curso, fechas in por_curso.items():
        diario = asistencia_diaria(curso, min(fechas), max(fechas))
        for ev in evaluaciones:
            if ev.asignatura_curso.curso_id != curso.pk or ev.pk in con_clase.values() or not ev.fecha:
                continue
            for (est_id, fecha), estado in diario.items():
                if fecha == ev.fecha:
                    resultado.setdefault((ev.pk, est_id), estado)
    return resultado


def _motivo_sugerido(est, ev, estado):
    if estado == "A":
        return M.AUSENCIA
    if estado == "R":
        return M.RETIRO
    return ""


def calcular(acs, hoy=None, semestre=None):
    """Filas de evaluaciones atrasadas (sin nota) y de las ya recuperadas que tenían registro."""
    hoy = hoy or timezone.localdate()
    acs = list(acs)
    evs = (Evaluacion.objects.filter(asignatura_curso__in=acs)
           .filter(Q(fecha__lte=hoy) | Q(fecha__isnull=True))
           .annotate(n_notas=Count("calificaciones")).filter(n_notas__gt=0)
           .select_related("asignatura_curso__curso__nivel", "asignatura_curso__asignatura",
                           "asignatura_curso__profesor", "clase"))
    if semestre:
        evs = evs.filter(semestre=semestre)
    evs = list(evs)
    if not evs:
        return [], []
    con_nota = set(Calificacion.objects.filter(evaluacion__in=evs).values_list("evaluacion_id", "estudiante_id"))
    registros = {(r.evaluacion_id, r.estudiante_id): r
                 for r in EvaluacionPendiente.objects.filter(evaluacion__in=evs).select_related("registrado_por")}
    cursos = {ev.asignatura_curso.curso_id for ev in evs}
    estudiantes = {}
    for est in Estudiante.objects.filter(curso_id__in=cursos).select_related("curso__nivel"):
        estudiantes.setdefault(est.curso_id, []).append(est)
    asistencia = _asistencia_del_dia(evs)
    filas, recuperadas = [], []
    for ev in evs:
        ac = ev.asignatura_curso
        for est in estudiantes.get(ac.curso_id, []):
            clave = (ev.pk, est.pk)
            reg = registros.get(clave)
            if clave in con_nota:
                if reg:
                    recuperadas.append({"ev": ev, "ac": ac, "est": est, "reg": reg})
                continue
            if not est.cursa(ac.asignatura):
                continue
            if est.fecha_retiro and (ev.fecha is None or est.fecha_retiro <= ev.fecha):
                continue
            if not est.activo and not est.fecha_retiro:
                continue
            if est.fecha_incorporacion and ev.fecha and est.fecha_incorporacion > ev.fecha:
                continue  # llegó al curso después de la evaluación
            if reg and reg.estado == EvaluacionPendiente.Estado.CERRADA:
                recuperadas.append({"ev": ev, "ac": ac, "est": est, "reg": reg, "cerrada": True})
                continue
            estado = asistencia.get(clave)
            dias = (hoy - ev.fecha).days if ev.fecha else None
            vencida = bool(reg and reg.fecha_recuperacion and reg.fecha_recuperacion < hoy)
            filas.append({
                "ev": ev, "ac": ac, "est": est, "curso": ac.curso, "reg": reg, "dias": dias,
                "asistencia": ESTADOS_ASISTENCIA.get(estado, "Sin registro"), "estado_asistencia": estado or "",
                "sugerido": _motivo_sugerido(est, ev, estado),
                "motivo": reg.get_motivo_display() if reg and reg.motivo else "",
                "estado": reg.estado if reg else EvaluacionPendiente.Estado.PENDIENTE,
                "vencida": vencida,
            })
    filas.sort(key=lambda f: (f["curso"].nivel.orden, f["curso"].letra, str(f["est"]),
                              f["ev"].fecha or hoy, f["ev"].pk))
    return filas, recuperadas


def _filtrar(request):
    """Aplica los filtros del GET y devuelve (contexto de filtros, acs, filas, recuperadas)."""
    acs = asignaturas_de(request.user)
    todas_acs = list(acs)
    f_curso, f_asig = request.GET.get("curso", ""), request.GET.get("asignatura", "")
    f_sem, f_ver, q = request.GET.get("semestre", ""), request.GET.get("ver", "abiertas"), request.GET.get("q", "").strip()
    if f_curso.isdigit():
        acs = acs.filter(curso_id=int(f_curso))
    if f_asig.isdigit():
        acs = acs.filter(asignatura_id=int(f_asig))
    filas, recuperadas = calcular(acs, semestre=int(f_sem) if f_sem in ("1", "2") else None)
    if q:
        ql = q.lower()
        filas = [f for f in filas if ql in str(f["est"]).lower() or ql in f["est"].rut.lower()]
        recuperadas = [f for f in recuperadas if ql in str(f["est"]).lower() or ql in f["est"].rut.lower()]
    E = EvaluacionPendiente.Estado
    resumen = {
        "total": len(filas),
        "estudiantes": len({f["est"].pk for f in filas}),
        "sin_motivo": sum(1 for f in filas if not f["motivo"]),
        "agendadas": sum(1 for f in filas if f["estado"] == E.AGENDADA),
        "vencidas": sum(1 for f in filas if f["vencida"]),
        "ausentes": sum(1 for f in filas if f["estado_asistencia"] == "A"),
        "recuperadas": sum(1 for f in recuperadas if not f.get("cerrada")),
        "por_motivo": Counter(f["motivo"] or "Sin motivo registrado" for f in filas).most_common(),
    }
    if f_ver == "sin_motivo":
        filas = [f for f in filas if not f["motivo"]]
    elif f_ver == "agendadas":
        filas = [f for f in filas if f["estado"] == E.AGENDADA]
    elif f_ver == "vencidas":
        filas = [f for f in filas if f["vencida"]]
    cursos = sorted({ac.curso for ac in todas_acs}, key=lambda c: (c.nivel.orden, c.letra))
    asignaturas = sorted({ac.asignatura for ac in todas_acs if not f_curso.isdigit() or ac.curso_id == int(f_curso)},
                         key=lambda a: a.nombre)
    filtros = {"curso": f_curso, "asignatura": f_asig, "semestre": f_sem, "ver": f_ver, "q": q,
               "cursos": cursos, "asignaturas": asignaturas}
    return filtros, filas, recuperadas, resumen


def _titulo_filtros(filtros):
    partes = []
    if filtros["curso"]:
        partes += [c.nombre_corto for c in filtros["cursos"] if str(c.pk) == filtros["curso"]]
    if filtros["asignatura"]:
        partes += [a.nombre for a in filtros["asignaturas"] if str(a.pk) == filtros["asignatura"]]
    if filtros["semestre"]:
        partes.append(f"{filtros['semestre']}° semestre")
    return " · ".join(partes) or "Todos los cursos y asignaturas"


@login_required
def lista(request):
    exigir(ve_pendientes(request.user))
    filtros, filas, recuperadas, resumen = _filtrar(request)
    for f in filas:
        f["editable"] = puede_registrar(request.user, f["ac"])
    consulta = request.GET.urlencode()
    return render(request, "academico/evaluaciones_pendientes.html", {
        "filas": filas, "recuperadas": recuperadas, "r": resumen, "f": filtros, "todas": ve_todas(request.user),
        "consulta": consulta, "volver": request.get_full_path(),
    })


class RegistroForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = EvaluacionPendiente
        fields = ["motivo", "detalle", "fecha_recuperacion", "estado"]
        widgets = {"fecha_recuperacion": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}

    def clean(self):
        datos = super().clean()
        if datos.get("fecha_recuperacion") and datos.get("estado") == EvaluacionPendiente.Estado.PENDIENTE:
            datos["estado"] = EvaluacionPendiente.Estado.AGENDADA
        return datos


@login_required
def registrar(request, ev_pk, est_pk):
    ev = get_object_or_404(Evaluacion.objects.select_related("asignatura_curso__curso__nivel",
                                                             "asignatura_curso__asignatura"), pk=ev_pk)
    est = get_object_or_404(Estudiante, pk=est_pk, curso_id=ev.asignatura_curso.curso_id)
    exigir(puede_registrar(request.user, ev.asignatura_curso))
    reg = EvaluacionPendiente.objects.filter(evaluacion=ev, estudiante=est).first()
    volver = request.GET.get("volver") or request.POST.get("volver") or ""
    if not url_has_allowed_host_and_scheme(volver, allowed_hosts={request.get_host()}):
        volver = ""
    volver = volver or reverse("evaluaciones_pendientes")
    sugerido = ""
    if reg is None:
        clave = (ev.pk, est.pk)
        estado = _asistencia_del_dia([ev]).get(clave)
        sugerido = _motivo_sugerido(est, ev, estado)
    form = RegistroForm(request.POST or None, instance=reg or EvaluacionPendiente(
        evaluacion=ev, estudiante=est, motivo=sugerido))
    if request.method == "POST" and form.is_valid():
        r = form.save(commit=False)
        r.evaluacion, r.estudiante, r.registrado_por = ev, est, request.user
        r.save()
        messages.success(request, f"Registro guardado: {est.nombres} {est.apellido_paterno} · {ev.nombre}.")
        return redirect(volver)
    return render(request, "academico/evaluacion_pendiente_form.html", {
        "form": form, "ev": ev, "est": est, "reg": reg, "volver": volver, "sugerido": sugerido,
    })


@login_required
def exportar(request, formato):
    exigir(ve_pendientes(request.user))
    filtros, filas, _, resumen = _filtrar(request)
    subtitulo = _titulo_filtros(filtros)
    if formato == "pdf":
        from .exportacion import pdf_evaluaciones_pendientes

        contenido = pdf_evaluaciones_pendientes(filas, resumen, subtitulo)
        resp = HttpResponse(contenido, content_type="application/pdf")
        resp["Content-Disposition"] = 'inline; filename="evaluaciones-atrasadas.pdf"'
        return resp
    from .exportacion import excel_evaluaciones_pendientes

    resp = HttpResponse(excel_evaluaciones_pendientes(filas, subtitulo),
                        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    resp["Content-Disposition"] = 'attachment; filename="evaluaciones-atrasadas.xlsx"'
    return resp


def de_estudiante(est, acs):
    """Evaluaciones atrasadas de un estudiante en las asignaturas indicadas (para su ficha)."""
    if not est.curso_id or not acs:
        return []
    filas, _ = calcular(acs)
    return [f for f in filas if f["est"].pk == est.pk]
