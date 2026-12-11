"""Libro de clases digital: leccionario (planificación clase a clase), asistencia y firma docente.

Alimenta al resto de la plataforma:
- Una clase marcada «de evaluación» crea la evaluación en el libro de notas de la asignatura.
- La asistencia registrada recalcula el % de asistencia anual del estudiante, que usan los informes,
  el certificado y la situación final (Decreto 67: 85 % mínimo).
"""
import calendar
import datetime
from collections import OrderedDict, defaultdict
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Count, F, Q
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.clickjacking import xframe_options_sameorigin
from django.views.decorators.http import require_POST

from django.http import JsonResponse

from . import curriculo, objetivo_clase, recursos3d
from .forms import ClaseForm, ObjetivoForm, VisadoForm
from .models import (
    GRADOS_CURRICULUM, AsignaturaCurso, Establecimiento, AsistenciaClase, Clase, Curso, Estudiante, Evaluacion, ObjetivoAprendizaje,
    anio_actual, estudiantes_del_curso,
)
from .permisos import (
    asignaturas_curso_visibles, es_gestion, es_solo_lectura, exigir, puede_editar_notas, puede_ver_asignatura_curso,
    puede_ver_informe_curso, puede_ver_libro_curso,
)

ESTADOS = AsistenciaClase.Estado
EPJA = ["EPJA_BASICA", "EPJA_MEDIA"]


def exigir_epja(curso):
    """Los cursos EPJA solo se usan en el libro de clases si la Dirección activó el módulo EPJA."""
    if curso.es_epja and not getattr(curso.establecimiento, "epja", False):
        raise Http404("El módulo EPJA no está activo en este establecimiento.")
NOMBRES_MES = ["", "enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
               "octubre", "noviembre", "diciembre"]


# --------------------------------------------------------------------------- reglas

def semestre_de(fecha):
    """En Chile el 2° semestre comienza después de las vacaciones de invierno (julio)."""
    return 1 if fecha.month < 7 else 2


def estudiantes_de(ac):
    """Estudiantes activos del curso que cursan la asignatura (p. ej. Religión según su opción)."""
    return [e for e in ac.curso.estudiantes.filter(activo=True) if e.cursa(ac.asignatura)]


def asistencia_diaria(curso, desde=None, hasta=None):
    """{(estudiante_id, fecha): estado} de cada día, tomado de la clase en curso a la hora de asistencia del
    establecimiento (10:00 por defecto) o, si ninguna la cubre, de la clase que empieza más cerca de esa hora.

    Atrasos y retiros cuentan como asistencia; solo la ausencia la descuenta.
    """
    hora = getattr(curso.establecimiento, "hora_asistencia", None) or datetime.time(10, 0)
    objetivo = hora.hour * 60 + hora.minute
    qs = AsistenciaClase.objects.filter(clase__asignatura_curso__curso=curso, clase__asistencia_registrada=True)
    if desde:
        qs = qs.filter(clase__fecha__gte=desde)
    if hasta:
        qs = qs.filter(clase__fecha__lte=hasta)
    mejor = {}
    for est_id, fecha, ini, bloques, clase_id, estado in qs.values_list(
            "estudiante_id", "clase__fecha", "clase__hora_inicio", "clase__bloques", "clase_id", "estado"):
        if ini is None:
            distancia = 10_000  # sin hora: solo si no hay otra clase ese día
        else:
            inicio = ini.hour * 60 + ini.minute
            fin = inicio + 45 * (bloques or 1)
            distancia = 0 if inicio <= objetivo < fin else min(abs(inicio - objetivo), abs(fin - objetivo))
        clave = (est_id, fecha)
        candidato = (distancia, ini is None, ini or datetime.time(0), clase_id)
        if clave not in mejor or candidato < mejor[clave][0]:
            mejor[clave] = (candidato, estado)
    return {clave: estado for clave, (_, estado) in mejor.items()}


def recalcular_asistencia(curso):
    """Actualiza el % de asistencia anual de los estudiantes del curso a partir del libro de clases."""
    conteo = defaultdict(lambda: [0, 0])
    for (est_id, _), estado in asistencia_diaria(curso).items():
        conteo[est_id][1] += 1
        if estado != ESTADOS.AUSENTE:
            conteo[est_id][0] += 1
    for est_id, (presentes, dias) in conteo.items():
        pct = (Decimal(presentes * 100) / Decimal(dias)).quantize(Decimal("0.1"))
        Estudiante.objects.filter(pk=est_id).update(porcentaje_asistencia=pct)
    return len(conteo)


def curso_usa_libro(curso):
    return Clase.objects.filter(asignatura_curso__curso=curso, asistencia_registrada=True).exists()


def _sincronizar_evaluacion(request, clase, datos):
    """Crea, actualiza o desvincula la evaluación asociada a la clase."""
    ev = clase.evaluacion
    if datos.get("es_evaluacion"):
        if ev is None:
            ev = Evaluacion(asignatura_curso=clase.asignatura_curso)
        ev.nombre = datos["nombre_evaluacion"].strip()
        ev.fecha = clase.fecha
        ev.semestre = semestre_de(clase.fecha)
        ev.ponderacion = datos.get("ponderacion") or Decimal("1")
        ev.save()
        if clase.evaluacion_id != ev.pk:
            clase.evaluacion = ev
            clase.save(update_fields=["evaluacion"])
    elif ev is not None:
        if ev.calificaciones.exists():
            messages.warning(request, f"La evaluación «{ev.nombre}» ya tiene notas: se mantiene en el libro de notas.")
        else:
            clase.evaluacion = None
            clase.save(update_fields=["evaluacion"])
            ev.delete()


# --------------------------------------------------------------------------- vistas

def mis_clases(user, con_libro=True, con_notas=True):
    """Asignaturas propias del año con su avance, clases por firmar y salas multigrado (página «Cursos»)."""
    acs = AsignaturaCurso.objects.filter(profesor=user, curso__anio=anio_actual()).select_related(
        "curso__nivel", "asignatura", "profesor")
    if not Establecimiento.actual().epja:  # módulo opcional EPJA desactivado: sus cursos no se muestran
        acs = acs.exclude(curso__nivel__ensenanza__in=EPJA)
    if con_libro:
        acs = acs.annotate(n_clases=Count("clases", distinct=True),
                           n_firmadas=Count("clases", filter=Q(clases__firmada_en__isnull=False), distinct=True))
    if con_notas:
        acs = acs.annotate(n_eval=Count("evaluaciones", distinct=True))
    propias = list(acs.order_by("curso__nivel__orden", "curso__letra", "asignatura__orden", "asignatura__nombre"))
    pendientes, combinados, n_pendientes, antigua = [], [], 0, None
    if con_libro:
        por_firmar = Clase.objects.filter(asignatura_curso__in=propias, fecha__lte=timezone.localdate(),
                                          firmada_en__isnull=True)
        n_pendientes = por_firmar.count()
        antigua = por_firmar.order_by("fecha").values_list("fecha", flat=True).first()
        pendientes = list(por_firmar.select_related("asignatura_curso__curso__nivel", "asignatura_curso__asignatura")
                          .order_by("-fecha")[:30])
        from .multigrado import combinados_del_usuario
        combinados = combinados_del_usuario(user)
    # Agrupadas por asignatura (cada una con sus cursos como filas compactas), en el orden del plan de estudios
    grupos = {}
    for ac in sorted(propias, key=lambda a: (a.asignatura.orden, a.asignatura.nombre)):
        grupos.setdefault(ac.asignatura, []).append(ac)
    sin_firmar = ({f["asignatura_curso"]: f["n"] for f in por_firmar.order_by().values("asignatura_curso")
                   .annotate(n=Count("id"))} if con_libro else {})
    for ac in propias:
        ac.por_firmar = sin_firmar.get(ac.pk, 0)
    return {"propias": propias, "grupos_asignatura": list(grupos.items()), "pendientes": pendientes,
            "n_pendientes": n_pendientes, "pendiente_antigua": antigua,
            "combinados_libro": combinados}


@login_required
def libro(request):
    """Antigua entrada «Libro de clases»: ahora es la misma página «Cursos» (asignaturas propias + cursos)."""
    from .views import cursos
    return cursos(request)


@login_required
def leccionario(request, ac_pk):
    ac = get_object_or_404(AsignaturaCurso.objects.select_related("curso__nivel", "asignatura", "profesor"), pk=ac_pk)
    exigir(puede_ver_asignatura_curso(request.user, ac))
    exigir_epja(ac.curso)
    clases = list(ac.clases.select_related("evaluacion", "firmada_por")
                  .annotate(ausentes=Count("asistencias", filter=Q(asistencias__estado=ESTADOS.AUSENTE)))
                  .order_by("-fecha", "-hora_inicio", "-id"))
    hoy = timezone.localdate()
    horas = sum(c.bloques for c in clases if c.asistencia_registrada)
    return render(request, "academico/leccionario.html", {
        "ac": ac, "clases": clases, "editable": puede_editar_notas(request.user, ac), "hoy": hoy,
        "horas_realizadas": horas, "n_firmadas": sum(1 for c in clases if c.firmada),
        "n_planificadas": sum(1 for c in clases if c.fecha > hoy),
    })


@login_required
def clase_form(request, ac_pk=None, pk=None):
    if pk:
        clase = get_object_or_404(Clase.objects.select_related("asignatura_curso__curso", "evaluacion"), pk=pk)
        ac = clase.asignatura_curso
    else:
        ac = get_object_or_404(AsignaturaCurso.objects.select_related("curso", "asignatura"), pk=ac_pk)
        ultima = ac.clases.order_by("-fecha", "-id").first()
        clase = Clase(asignatura_curso=ac, bloques=ultima.bloques if ultima else 2,
                      hora_inicio=ultima.hora_inicio if ultima else None,
                      unidad=ultima.unidad if ultima else "")
        if request.GET.get("fecha"):
            try:
                clase.fecha = datetime.date.fromisoformat(request.GET["fecha"])
            except ValueError:
                pass
    exigir(puede_editar_notas(request.user, ac) and not es_solo_lectura(request.user))
    exigir_epja(ac.curso)
    if clase.firmada:
        messages.warning(request, "La clase ya está firmada y no se puede modificar.")
        return redirect("clase_detalle", pk=clase.pk)
    oas = curriculo.oas_para(ac, anteriores=True)
    inicial = {}
    if not pk and request.GET.get("evaluacion"):
        inicial = {"es_evaluacion": True, "nombre_evaluacion": request.GET["evaluacion"][:100]}
        if request.GET.get("objetivo"):
            inicial["objetivo"] = request.GET["objetivo"][:2000]
    form = ClaseForm(request.POST or None, instance=clase, oas=oas, initial=inicial)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            clase = form.save(commit=False)
            if not clase.pk:
                clase.creada_por = request.user
            clase.save()
            form.save_m2m()
            _sincronizar_evaluacion(request, clase, form.cleaned_data)
        messages.success(request, "Clase guardada en el leccionario.")
        return redirect("clase_detalle", pk=clase.pk)
    grado_actual = curriculo.grado_de_curso(ac.curso)
    marcados = {str(v) for v in (form["oas"].value() or [])}
    por_nivel = OrderedDict()
    for oa in oas.order_by("-grado", "numero"):
        por_nivel.setdefault(oa.grado, []).append(oa)
    niveles_oa = [{"grado": g, "nombre": dict(GRADOS_CURRICULUM)[g], "actual": g in (grado_actual, 0), "oas": lista,
                   "abierto": g in (grado_actual, 0) or any(str(o.pk) in marcados for o in lista)}
                  for g, lista in por_nivel.items()]
    for n in niveles_oa:
        if not n["actual"]:
            n["primero_anterior"] = True
            break
    return render(request, "academico/clase_form.html", {
        "form": form, "ac": ac, "clase": clase, "hay_oas": oas.exists(), "niveles_oa": niveles_oa,
        "marcados": marcados, "es_parvularia": grado_actual == curriculo.GRADO_PARVULARIA,
        "grado_txt": dict(GRADOS_CURRICULUM).get(curriculo.grado_de_curso(ac.curso), ""),
        "titulo": f"{'Editar' if pk else 'Planificar'} clase – {ac.asignatura} · {ac.curso.nombre_corto}",
        "rubrica": objetivo_clase.contexto_rubrica(),
        "ia_disponible": _ia_en(request, ac),
    })


def _ia_en(request, ac):
    from .asistente import ia_disponible
    return ia_disponible(getattr(request, "establecimiento", None) or ac.curso.establecimiento)


@login_required
def clase_detalle(request, pk):
    """Registro de la clase: lo planificado, la asistencia, la firma del docente y la observación de UTP."""
    clase = get_object_or_404(
        Clase.objects.select_related("asignatura_curso__curso__nivel", "asignatura_curso__asignatura",
                                     "asignatura_curso__profesor", "evaluacion", "firmada_por"), pk=pk)
    ac = clase.asignatura_curso
    exigir(puede_ver_asignatura_curso(request.user, ac))
    editable = puede_editar_notas(request.user, ac) and not es_solo_lectura(request.user)
    gestion = es_gestion(request.user)
    hoy = timezone.localdate()
    # Clase multigrado: la asistencia y la firma se registran de una vez para todos los niveles de la sala.
    grupo = [c for c in clase.clases_del_grupo
             if c.pk == clase.pk or puede_editar_notas(request.user, c.asignatura_curso)]
    secciones = [(c, estudiantes_de(c.asignatura_curso)) for c in grupo]
    estudiantes = [e for _, ests in secciones for e in ests]
    registro = {a.estudiante_id: a.estado for c in grupo for a in c.asistencias.all()}
    visado = VisadoForm(instance=clase, prefix="v")

    if request.method == "POST":
        accion = request.POST.get("accion")
        if accion == "visado":
            exigir(gestion and not es_solo_lectura(request.user))
            visado = VisadoForm(request.POST, instance=clase, prefix="v")
            if visado.is_valid():
                visado.save()
                messages.success(request, "Observación de UTP guardada.")
                return redirect("clase_detalle", pk=clase.pk)
        elif accion == "reabrir":
            exigir(gestion and not es_solo_lectura(request.user) and clase.firmada)
            nota = (f"Reabierta para corrección por {request.user.get_full_name() or request.user.username} "
                    f"el {timezone.localtime():%d-%m-%Y %H:%M}.")
            clase.visado_utp = f"{clase.visado_utp}\n{nota}".strip()
            clase.firmada_en = None
            clase.firmada_por = None
            clase.save(update_fields=["visado_utp", "firmada_en", "firmada_por"])
            messages.success(request, "La clase quedó abierta: el docente puede corregirla y volver a firmarla.")
            return redirect("clase_detalle", pk=clase.pk)
        else:
            exigir(editable)
            if clase.firmada:
                messages.error(request, "La clase ya está firmada y no se puede modificar.")
                return redirect("clase_detalle", pk=clase.pk)
            if clase.fecha > hoy:
                messages.error(request, "No se puede registrar asistencia de una clase futura.")
                return redirect("clase_detalle", pk=clase.pk)
            validos = {e.value for e in ESTADOS}
            if accion == "firmar" and not request.user.check_password(request.POST.get("clave", "")):
                messages.error(request, "Contraseña incorrecta: la clase no se firmó. La asistencia tampoco se guardó.")
                return redirect("clase_detalle", pk=clase.pk)
            ahora = timezone.now()
            with transaction.atomic():
                for c, ests in secciones:
                    if c.firmada:
                        continue
                    for est in ests:
                        estado = request.POST.get(f"a_{est.id}", ESTADOS.PRESENTE)
                        if estado not in validos:
                            estado = ESTADOS.PRESENTE
                        AsistenciaClase.objects.update_or_create(clase=c, estudiante=est, defaults={"estado": estado})
                    c.asistencia_registrada = True
                    campos = ["asistencia_registrada"]
                    if "observaciones" in request.POST:
                        c.observaciones = request.POST["observaciones"].strip()
                        campos.append("observaciones")
                    if accion == "firmar":
                        c.firmada_por = request.user
                        c.firmada_en = ahora
                        campos += ["firmada_por", "firmada_en"]
                    c.save(update_fields=campos)
                    recalcular_asistencia(c.asignatura_curso.curso)
            ausentes = sum(1 for est in estudiantes if request.POST.get(f"a_{est.id}") == ESTADOS.AUSENTE)
            if accion == "firmar":
                messages.success(request, f"Clase firmada. Asistencia registrada ({ausentes} ausente(s)).")
            else:
                messages.success(request, f"Asistencia guardada ({ausentes} ausente(s)). Recuerde firmar la clase.")
            return redirect("clase_detalle", pk=clase.pk)

    secciones_filas = [{"clase": c, "curso": c.asignatura_curso.curso,
                        "filas": [(e, registro.get(e.id, ESTADOS.PRESENTE if not c.asistencia_registrada else ""))
                                  for e in ests]} for c, ests in secciones]
    filas = [f for s in secciones_filas for f in s["filas"]]
    anterior = ac.clases.filter(Q(fecha__lt=clase.fecha) | Q(fecha=clase.fecha, id__lt=clase.id)).order_by("-fecha", "-id").first()
    siguiente = ac.clases.filter(Q(fecha__gt=clase.fecha) | Q(fecha=clase.fecha, id__gt=clase.id)).order_by("fecha", "id").first()
    return render(request, "academico/clase_detalle.html", {
        "clase": clase, "ac": ac, "filas": filas, "estados": ESTADOS.choices, "editable": editable,
        "gestion": gestion and not es_solo_lectura(request.user), "visado": visado, "futura": clase.fecha > hoy,
        "anterior": anterior, "siguiente": siguiente, "secciones": secciones_filas, "multigrado": len(grupo) > 1,
        "resumen": {k: sum(1 for _, v in filas if v == k) for k, _ in ESTADOS.choices},
    })


@login_required
@require_POST
def clase_eliminar(request, pk):
    clase = get_object_or_404(Clase, pk=pk)
    ac = clase.asignatura_curso
    exigir(puede_editar_notas(request.user, ac) and not es_solo_lectura(request.user))
    if clase.firmada:
        messages.error(request, "Una clase firmada no se puede eliminar.")
        return redirect("clase_detalle", pk=clase.pk)
    ev = clase.evaluacion
    with transaction.atomic():
        clase.delete()
        if ev is not None and not ev.calificaciones.exists():
            ev.delete()
        recalcular_asistencia(ac.curso)
    messages.success(request, "Clase eliminada del leccionario.")
    return redirect("leccionario", ac_pk=ac.pk)


# El año lectivo escolar va de marzo a diciembre: la asistencia de estudiantes solo se muestra en esos meses.
PRIMER_MES_LECTIVO, ULTIMO_MES_LECTIVO = 3, 12


def _mes(request, curso):
    """(año, mes) de la asistencia a mostrar: siempre un mes lectivo (marzo a diciembre) del año del curso."""
    hoy = timezone.localdate()
    try:
        _, mes = (int(x) for x in request.GET.get("mes", "").split("-"))
        datetime.date(curso.anio, mes, 1)
    except ValueError:
        mes = hoy.month if hoy.year == curso.anio else (ULTIMO_MES_LECTIVO if hoy.year > curso.anio else PRIMER_MES_LECTIVO)
    return curso.anio, min(max(mes, PRIMER_MES_LECTIVO), ULTIMO_MES_LECTIVO)


def datos_mes(curso, anio, mes):
    """Asistencia diaria del mes, clases del mes y totales por estudiante."""
    desde = datetime.date(anio, mes, 1)
    hasta = datetime.date(anio, mes, calendar.monthrange(anio, mes)[1])
    clases = list(Clase.objects.filter(asignatura_curso__curso=curso, fecha__range=(desde, hasta))
                  .select_related("asignatura_curso__asignatura", "asignatura_curso__profesor", "firmada_por",
                                  "evaluacion")
                  .order_by("fecha", F("hora_inicio").asc(nulls_last=True), "id"))
    diario = asistencia_diaria(curso, desde, hasta)
    dias = sorted({f for _, f in diario})
    estudiantes = list(estudiantes_del_curso(curso))
    filas = []
    for est in estudiantes:
        celdas = [diario.get((est.id, d), "") for d in dias]
        registrados = [c for c in celdas if c]
        presentes = sum(1 for c in registrados if c != ESTADOS.AUSENTE)
        pct = round(presentes * 100 / len(registrados), 1) if registrados else None
        filas.append({"est": est, "celdas": celdas, "ausencias": len(registrados) - presentes,
                      "atrasos": celdas.count(ESTADOS.ATRASO), "pct": pct})
    return {"dias": dias, "filas": filas, "clases": clases, "desde": desde, "hasta": hasta}


@login_required
def libro_curso(request, pk):
    curso = get_object_or_404(Curso.objects.select_related("nivel", "profesor_jefe"), pk=pk)
    exigir(puede_ver_libro_curso(request.user, curso))
    exigir_epja(curso)
    anio, mes = _mes(request, curso)
    datos = datos_mes(curso, anio, mes)
    from .calculos import resumen_curso
    from .curso_pestanas import cabecera_curso

    _, _, resumenes = resumen_curso(curso)
    return render(request, "academico/libro_curso.html", {
        "cab": cabecera_curso(request, curso, "asistencia", resumenes), "curso": curso, **datos, "mes_txt": f"{NOMBRES_MES[mes]} {anio}", "mes_param": f"{anio}-{mes:02d}",
        "previo": f"{anio}-{mes - 1:02d}" if mes > PRIMER_MES_LECTIVO else "",
        "proximo": f"{anio}-{mes + 1:02d}" if mes < ULTIMO_MES_LECTIVO else "",
        "sin_firma": sum(1 for c in datos["clases"] if not c.firmada and c.fecha <= timezone.localdate()),
    })


def _pdf(contenido, nombre):
    respuesta = HttpResponse(contenido, content_type="application/pdf")
    respuesta["Content-Disposition"] = f'attachment; filename="{nombre}"'
    return respuesta


@login_required
def leccionario_pdf(request, ac_pk):
    from django.utils.text import slugify

    from .exportacion import pdf_leccionario

    ac = get_object_or_404(AsignaturaCurso.objects.select_related("curso__nivel", "asignatura", "profesor"), pk=ac_pk)
    exigir(puede_ver_asignatura_curso(request.user, ac))
    clases = list(ac.clases.select_related("firmada_por", "evaluacion")
                  .annotate(ausentes=Count("asistencias", filter=Q(asistencias__estado=ESTADOS.AUSENTE)))
                  .order_by("fecha", "hora_inicio", "id"))
    nombre = f"leccionario_{slugify(ac.asignatura.nombre)}_{slugify(ac.curso.nombre_corto)}.pdf"
    return _pdf(pdf_leccionario(ac, clases), nombre)


@login_required
def asistencia_mes_pdf(request, pk):
    from django.utils.text import slugify

    from .exportacion import pdf_asistencia_mes

    curso = get_object_or_404(Curso.objects.select_related("nivel", "profesor_jefe"), pk=pk)
    exigir(puede_ver_libro_curso(request.user, curso))
    anio, mes = _mes(request, curso)
    datos = datos_mes(curso, anio, mes)
    nombre = f"asistencia_{slugify(curso.nombre_corto)}_{anio}-{mes:02d}.pdf"
    return _pdf(pdf_asistencia_mes(curso, datos, f"{NOMBRES_MES[mes]} {anio}"), nombre)


# --------------------------------------------------------------------------- asistente de planificación

@login_required
def asistente_clase(request, ac_pk):
    """Propuesta de clase y evaluaciones para un OA (JSON, sin internet ni IA)."""
    ac = get_object_or_404(AsignaturaCurso.objects.select_related("curso__nivel", "asignatura"), pk=ac_pk)
    exigir(puede_ver_asignatura_curso(request.user, ac))
    texto, recursos = "", []
    if request.GET.get("oa"):
        oa = get_object_or_404(curriculo.oas_para(ac, anteriores=True), pk=request.GET["oa"])
        texto = f"OA {oa.numero}: {oa.texto}"
        recursos = [{"titulo": r["titulo"], "url": reverse("recurso_3d", args=[r["slug"]])} for r in recursos3d.para(oa)]
    texto = texto or request.GET.get("texto", "").strip()
    if not texto:
        return JsonResponse({"error": "Elija un OA o escriba el objetivo de la clase."}, status=400)
    try:
        bloques = max(1, min(6, int(request.GET.get("bloques") or 2)))
    except ValueError:
        bloques = 2
    propuesta = curriculo.proponer_clase(texto, curriculo.clave_asignatura(ac.asignatura.nombre, ac.asignatura.tipo), bloques)
    propuesta["objetivo"] = texto
    propuesta["recursos3d"] = recursos
    if request.GET.get("ia") == "1":
        from .asistente import ia_disponible
        exigir(ia_disponible(getattr(request, "establecimiento", None) or ac.curso.establecimiento))
        error = _clase_con_ia(ac, texto, bloques, propuesta)
        if error:
            propuesta["aviso_ia"] = error
    if recursos:
        propuesta["recursos"] = "; ".join(filter(None, [propuesta.get("recursos", "")] + [
            f"Animación 3D «{r['titulo']}» (Pupitre)" for r in recursos]))[:250]
    return JsonResponse(propuesta)


SISTEMA_CLASE_IA = (
    "Eres un asesor pedagógico de Pupitre para docentes de establecimientos escolares chilenos. Redactas la secuencia "
    "de una clase (inicio, desarrollo y cierre) alineada al Objetivo de Aprendizaje (OA) del currículum nacional que "
    "te entregan, con actividades concretas y realizables en una sala chilena, tiempos en minutos que sumen la "
    "duración indicada, al menos un momento de monitoreo formativo y lenguaje claro en español de Chile. Considera "
    "el Decreto 67 (evaluación formativa) y la diversidad del curso (DUA) cuando sea pertinente. No inventes datos de "
    "estudiantes ni pidas datos personales. Responde SOLO con este formato, sin títulos adicionales:\n"
    "ACTIVIDADES:\nInicio (N min): ...\nDesarrollo (N min): ...\nCierre (N min): ...\n"
    "INDICADORES:\n- indicador observable 1\n- indicador observable 2\n- indicador observable 3")


def _clase_con_ia(ac, texto, bloques, propuesta):
    """Reemplaza la secuencia y los indicadores de la propuesta por los que redacta la IA. Devuelve un error o ""."""
    from .asistente import consultar_ia
    grado = dict(GRADOS_CURRICULUM).get(curriculo.grado_de_curso(ac.curso), "") or str(ac.curso.nivel)
    pedido = (f"Asignatura: {ac.asignatura.nombre}. Nivel: {grado}. Duración: {bloques} bloque(s) de 45 minutos "
              f"({45 * bloques} min).\nObjetivo: {texto[:1500]}\n"
              f"Habilidad principal (Bloom): {propuesta.get('nivel_nombre', '')}.")
    respuesta, error = consultar_ia(SISTEMA_CLASE_IA, pedido, "La IA no pudo proponer esta clase.", max_tokens=8000)
    if error:
        return error
    cuerpo, _, indicadores = respuesta.partition("INDICADORES:")
    cuerpo = cuerpo.replace("ACTIVIDADES:", "").strip()
    lista = [x.strip(" -•*\t") for x in indicadores.splitlines() if x.strip(" -•*\t")]
    if cuerpo:
        propuesta["actividades"] = cuerpo[:4000]
    if lista:
        propuesta["indicadores"] = lista[:6]
    from .ia import nombre_activo
    propuesta["con_ia"] = nombre_activo()
    return ""


@login_required
def constructor_objetivo(request, ac_pk):
    """Constructor del objetivo de la clase desde el OA, con la rúbrica de la Evaluación Docente (JSON, sin IA)."""
    ac = get_object_or_404(AsignaturaCurso.objects.select_related("curso__nivel", "asignatura"), pk=ac_pk)
    exigir(puede_ver_asignatura_curso(request.user, ac))
    g = request.GET
    oa_texto = ""
    if g.get("oa"):
        oa = get_object_or_404(curriculo.oas_para(ac, anteriores=True), pk=g["oa"])
        oa_texto = f"OA {oa.numero}: {oa.texto}"
    try:
        bloques = max(1, min(6, int(g.get("bloques") or 2)))
    except ValueError:
        bloques = 2
    es_parvularia = curriculo.grado_de_curso(ac.curso) == curriculo.GRADO_PARVULARIA
    clave = curriculo.clave_asignatura(ac.asignatura.nombre, ac.asignatura.tipo)
    respuesta = {"oa": oa_texto}
    if oa_texto:
        respuesta["sugerencias"] = objetivo_clase.sugerencias(oa_texto, clave, es_parvularia)
    construido = objetivo_clase.construir(g.get("habilidad", "")[:60], g.get("contenido", "")[:600],
                                          g.get("condicion", "")[:300], g.get("actitud", "")[:200])
    objetivo = (g.get("objetivo") or construido or "").strip()[:2000]
    respuesta["objetivo"] = construido or objetivo
    if objetivo:
        respuesta["revision"] = objetivo_clase.revisar(objetivo, oa_texto, bloques)
    return JsonResponse(respuesta)


@login_required
def evaluacion_unidad(request, ac_pk):
    """Sugerencia de evaluación sumativa y formativas según lo planificado en el leccionario."""
    ac = get_object_or_404(AsignaturaCurso.objects.select_related("curso__nivel", "asignatura", "profesor"), pk=ac_pk)
    exigir(puede_ver_asignatura_curso(request.user, ac))
    unidades = [u for u in ac.clases.order_by("fecha").values_list("unidad", flat=True).distinct() if u]
    unidades = list(dict.fromkeys(unidades))
    unidad = request.GET.get("unidad", unidades[-1] if unidades else "")
    propuesta = curriculo.evaluacion_de_unidad(ac, unidad or None)
    return render(request, "academico/evaluacion_unidad.html", {
        "ac": ac, "unidades": unidades, "unidad": unidad, "p": propuesta,
        "editable": puede_editar_notas(request.user, ac) and not es_solo_lectura(request.user),
        "nombre_sugerido": f"Evaluación {unidad}".strip() if unidad else "Evaluación sumativa",
        "objetivo_sugerido": (f"Evaluación sumativa ({propuesta['tipo'].lower()}) de: "
                              + "; ".join(f["oa"].split(":")[0] for f in propuesta["tabla"]))[:2000] if propuesta else "",
    })


@login_required
@xframe_options_sameorigin
def recurso_3d(request, slug):
    """Escena 3D animada de un OA (se abre en una ventana dentro del currículum o a pantalla completa)."""
    if slug not in recursos3d.RECURSOS:
        raise Http404
    from .propiedad import pie
    r = recursos3d.info(slug)
    return render(request, "academico/recurso_3d.html", {
        "slug": slug, "r": r, "modulo": r["modulo"], "oas": recursos3d.oas_texto(slug), "pie": pie(),
        "embebido": request.GET.get("embebido") == "1"})


@login_required
def curriculum(request):
    """Catálogo de OA: oficiales precargados y los propios del establecimiento."""
    qs = ObjetivoAprendizaje.disponibles()
    asig = request.GET.get("asignatura", "")
    grado = request.GET.get("grado", "")
    q = request.GET.get("q", "").strip()
    if asig.startswith("p") and asig[1:].isdigit():
        qs = qs.filter(asignatura_propia_id=int(asig[1:]))
    elif asig:
        qs = qs.filter(asignatura=asig, asignatura_propia__isnull=True)
    if grado.isdigit():
        qs = qs.filter(grado=int(grado))
    if q:
        qs = qs.filter(texto__icontains=q)
    from .tareas import puede as _puede
    puede = _puede(request.user, "curriculum_editar") and not es_solo_lectura(request.user)
    form = ObjetivoForm(request.POST or None, initial={
        "asignatura": asig if asig and not asig.startswith("p") else None, "grado": grado or None,
        "asignatura_propia": asig[1:] if asig.startswith("p") else None})
    if request.method == "POST":
        exigir(puede)
        if request.POST.get("eliminar"):
            oa = get_object_or_404(ObjetivoAprendizaje.objects.filter(establecimiento_id=Establecimiento.actual().pk),
                                   pk=request.POST["eliminar"])
            oa.delete()
            messages.success(request, "OA eliminado.")
            return redirect(request.get_full_path())
        if request.FILES.get("archivo"):
            from .importacion import importar_oas

            try:
                n = importar_oas(request.FILES["archivo"])
                messages.success(request, f"Se importaron {n} OA.")
            except ValueError as e:
                messages.error(request, str(e))
            return redirect(request.get_full_path())
        if form.is_valid():
            oa = form.save(commit=False)
            oa.establecimiento = Establecimiento.actual()
            if ObjetivoAprendizaje.objects.filter(establecimiento=oa.establecimiento, asignatura=oa.asignatura,
                                                  asignatura_propia=oa.asignatura_propia, grado=oa.grado,
                                                  numero=oa.numero).exists():
                form.add_error("numero", "Ya existe un OA propio con ese número para esa asignatura y nivel.")
            else:
                oa.save()
                messages.success(request, f"{oa.codigo} agregado.")
                clave = f"p{oa.asignatura_propia_id}" if oa.asignatura_propia_id else oa.asignatura
                return redirect(f"{request.path}?asignatura={clave}&grado={oa.grado}")
    # agrupa por asignatura y nivel; abre de partida lo que el usuario enseña
    propias = set()  # (clave de sección, grado) de lo que el usuario enseña
    for ac in asignaturas_curso_visibles(request.user).filter(curso__anio=anio_actual(), profesor=request.user):
        g = curriculo.grado_de_curso(ac.curso)
        propias.add((f"p{ac.asignatura_id}", g or 0))
        propias.add((f"p{ac.asignatura_id}", 0))
        if g:
            clave_c = curriculo.clave_asignatura(ac.asignatura.nombre, ac.asignatura.tipo)
            propias.update({(clave_c, g), (clave_c, 0)})
    nombres_asig = dict(ObjetivoAprendizaje._meta.get_field("asignatura").choices)
    nombres_grado = dict(GRADOS_CURRICULUM)
    orden_asig = list(nombres_asig)
    grupos, nombres = OrderedDict(), dict(nombres_asig)
    for oa in qs.select_related("asignatura_propia").order_by("grado", "numero"):
        clave = f"p{oa.asignatura_propia_id}" if oa.asignatura_propia_id else oa.asignatura
        if oa.asignatura_propia_id:
            nombres[clave] = f"{oa.asignatura_propia.nombre} · {oa.asignatura_propia.get_tipo_display()}"
        oa.recursos3d = recursos3d.para(oa)
        grupos.setdefault(clave, OrderedDict()).setdefault(oa.grado, []).append(oa)
    filtrado = bool(asig or grado or q)
    secciones = []
    orden = lambda k: (1, nombres[k].lower()) if k.startswith("p") else (0, orden_asig.index(k))
    for clave in sorted(grupos, key=orden):
        mios = sum(1 for g in grupos[clave] if (clave, g) in propias)
        niveles = [{"grado": g, "nombre": nombres_grado[g], "oas": oas, "mio": (clave, g) in propias,
                    "abierto": filtrado or ((clave, g) in propias and mios == 1)}
                   for g, oas in grupos[clave].items()]
        secciones.append({"clave": clave, "nombre": nombres[clave], "niveles": niveles,
                          "total": sum(len(n["oas"]) for n in niveles),
                          "abierta": filtrado or any(n["mio"] for n in niveles)})
    from .models import Asignatura
    otras = [(f"p{a.pk}", f"{a.nombre} ({a.get_tipo_display().split(' (')[0]})")
             for a in Asignatura.objects.exclude(tipo=Asignatura.Tipo.ASIGNATURA).order_by("nombre")]
    return render(request, "academico/curriculum.html", {
        "secciones": secciones, "total": qs.count(), "form": form, "puede": puede, "tiene_propias": bool(propias),
        "asignaturas": [(c, n) for c, n in ObjetivoAprendizaje._meta.get_field("asignatura").choices
                        if Establecimiento.actual().epja or not c.startswith("epja_")], "otras": otras,
        "grados": [(g, n) for g, n in GRADOS_CURRICULUM
                   if g == 0 or (Establecimiento.actual().epja if curriculo.es_grado_epja(g) else
                                 (g >= curriculo.grado_minimo_oficial(Establecimiento.actual())
                                  and not (g == 13 and curriculo.grado_minimo_oficial(Establecimiento.actual()) > 1)))],
        "epja": Establecimiento.actual().epja,
        "asig": asig, "grado": grado, "q": q,
    })
