"""Herramientas de los equipos de apoyo: seguimiento de estudiantes en riesgo (Orientación, equipo psicosocial,
Convivencia) y Programa de Integración Escolar (coordinación PIE)."""
import datetime
from collections import OrderedDict

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Max, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from .alertas import baja_asistencia, bajo_rendimiento
from .forms import BootstrapMixin
from .models import Anotacion, Curso, Entrevista, EstadoDerivacion, Estudiante, anio_actual
from .permisos import es_solo_lectura, requiere
from .tareas import puede

ANOTACIONES_NEGATIVAS = 3  # en los últimos 60 días


@login_required
@requiere("seguimiento")
def seguimiento(request):
    """Una fila por estudiante con sus factores de riesgo: rendimiento, asistencia, conducta, derivaciones y PIE."""
    hoy = timezone.localdate()
    cursos = list(Curso.objects.filter(anio=anio_actual()).select_related("nivel"))
    filtro = request.GET.get("curso", "")
    if filtro.isdigit():
        cursos = [c for c in cursos if c.pk == int(filtro)]
    ve_notas = puede(request.user, "notas_ver_todas")
    filas = OrderedDict()

    def fila(est, curso):
        return filas.setdefault(est.pk, {"est": est, "curso": curso, "factores": [], "puntaje": 0})

    for f in bajo_rendimiento(cursos):
        x = fila(f["est"], f["curso"])
        txt = f"{len(f['rojas'])} asignatura(s) bajo 4,0" + (f" · promedio {f['promedio']}" if ve_notas and f["promedio"] else "")
        x["factores"].append(("Rendimiento", txt, "danger" if f["riesgo"] else "warning"))
        x["puntaje"] += 3 if f["riesgo"] else 2
    for f in baja_asistencia(cursos):
        x = fila(f["est"], f["curso"])
        partes = [f"{f['pct']} % anual"] if f["pct"] is not None else []
        if f["seguidas"]:
            partes.append(f"{f['seguidas']} ausencias seguidas")
        x["factores"].append(("Asistencia", " · ".join(partes), "danger" if f["riesgo"] else "warning"))
        x["puntaje"] += 3 if f["riesgo"] else 2
    por_curso = {c.pk: c for c in cursos}
    negativas = (Anotacion.objects.filter(estudiante__curso__in=cursos, tipo=Anotacion.Tipo.NEGATIVA,
                                          fecha__gte=hoy - datetime.timedelta(days=60))
                 .values("estudiante").annotate(n=Count("id")).filter(n__gte=ANOTACIONES_NEGATIVAS))
    abiertas = (Anotacion.objects.filter(estudiante__curso__in=cursos, derivada=True)
                .exclude(estado_derivacion=EstadoDerivacion.CERRADA).values("estudiante").annotate(n=Count("id")))
    extras = {e.pk: e for e in Estudiante.objects.filter(
        pk__in=[n["estudiante"] for n in negativas] + [a["estudiante"] for a in abiertas])}
    for n in negativas:
        est = extras[n["estudiante"]]
        x = fila(est, por_curso.get(est.curso_id))
        x["factores"].append(("Conducta", f"{n['n']} anotaciones negativas en 60 días", "warning"))
        x["puntaje"] += 2
    for a in abiertas:
        est = extras[a["estudiante"]]
        x = fila(est, por_curso.get(est.curso_id))
        x["factores"].append(("Derivación", f"{a['n']} derivación(es) abierta(s)", "info"))
        x["puntaje"] += 1
    ultimas = dict(Entrevista.objects.filter(estudiante_id__in=filas).values("estudiante")
                   .annotate(u=Max("fecha")).values_list("estudiante", "u"))
    for x in filas.values():
        if x["est"].en_pie:
            x["factores"].append(("PIE", x["est"].get_pie_display() or "En PIE", "secondary"))
        elif x["est"].diagnosticado:
            x["factores"].append(("NEE", f"{x['est'].get_pie_display() or 'Con diagnóstico'} (fuera del PIE)", "secondary"))
        x["ultima_entrevista"] = ultimas.get(x["est"].pk)
        x["n_factores"] = len({f[0] for f in x["factores"] if f[0] not in ("PIE", "NEE")})
    lista = sorted(filas.values(), key=lambda x: (-x["n_factores"], -x["puntaje"], str(x["est"])))
    return render(request, "academico/seguimiento.html", {
        "filas": lista, "cursos": Curso.objects.filter(anio=anio_actual()).select_related("nivel"), "curso": filtro,
        "n_multiples": sum(1 for x in lista if x["n_factores"] >= 2), "sin_entrevista": sum(1 for x in lista if not x["ultima_entrevista"]),
    })


class PIEForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Estudiante
        fields = ["pie", "pie_diagnostico", "en_pie", "pie_fecha_ingreso", "pie_apoyos"]
        widgets = {"pie_apoyos": forms.Textarea(attrs={"rows": 3}),
                   "pie_fecha_ingreso": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}

    def clean(self):
        datos = super().clean()
        if datos.get("en_pie") and not (datos.get("pie") or datos.get("pie_diagnostico")):
            raise forms.ValidationError("Para incorporar al PIE registre el tipo de NEE o el diagnóstico.")
        return datos


@login_required
@requiere("pie")
def pie(request):
    """Estudiantes con diagnóstico de NEE: los que pertenecen al Programa de Integración y los que no."""
    editable = not es_solo_lectura(request.user)
    if request.method == "POST" and editable:
        est = get_object_or_404(Estudiante, pk=request.POST.get("estudiante"))
        form = PIEForm(request.POST, instance=est)
        if form.is_valid():
            form.save()
            messages.success(request, f"Datos de NEE y PIE de {est} guardados.")
        else:
            for e in form.non_field_errors() + [m for c in form.errors.values() for m in c]:
                messages.error(request, e)
        return redirect("pie")
    cursos = list(Curso.objects.filter(anio=anio_actual()).select_related("nivel"))
    estudiantes = list(Estudiante.objects.filter(activo=True).filter(Q(en_pie=True) | ~Q(pie="") | ~Q(pie_diagnostico=""))
                       .select_related("curso__nivel")
                       .order_by("-en_pie", "curso__nivel__orden", "curso__letra", "apellido_paterno"))
    riesgo_notas = {f["est"].pk for f in bajo_rendimiento([c for c in cursos if any(e.curso_id == c.pk for e in estudiantes)])}
    ultimas = dict(Entrevista.objects.filter(estudiante__in=estudiantes).values("estudiante")
                   .annotate(u=Max("fecha")).values_list("estudiante", "u"))
    filas = [{"est": e, "riesgo_notas": e.pk in riesgo_notas, "ultima": ultimas.get(e.pk)} for e in estudiantes]
    en_programa = [e for e in estudiantes if e.en_pie]
    return render(request, "academico/pie.html", {
        "filas": filas, "editable": editable,
        "n_en_pie": len(en_programa),
        "n_fuera": sum(1 for e in estudiantes if not e.en_pie),
        "transitorias": sum(1 for e in en_programa if e.pie == "TRANSITORIA"),
        "permanentes": sum(1 for e in en_programa if e.pie == "PERMANENTE"),
        "todos": Estudiante.objects.filter(activo=True).select_related("curso__nivel").order_by("apellido_paterno", "nombres"),
        "opciones": Estudiante._meta.get_field("pie").choices,
    })


@login_required
@requiere("prioritarios")
def estudiantes_sep(request):
    """Estudiantes prioritarios y preferentes (Ley SEP): se marcan según la nómina anual del Mineduc."""
    editable = not es_solo_lectura(request.user)
    if request.method == "POST" and editable:
        valor = request.POST.get("sep", "")
        ids = [i for i in request.POST.getlist("estudiantes") if i.isdigit()]
        if valor in ("", "PRIORITARIO", "PREFERENTE") and ids:
            n = Estudiante.objects.filter(pk__in=ids).update(sep=valor)
            messages.success(request, f"{n} estudiante(s) actualizado(s).")
        return redirect("estudiantes_sep")
    filtro = request.GET.get("ver", "sep")
    qs = Estudiante.objects.filter(activo=True).select_related("curso__nivel").order_by(
        "curso__nivel__orden", "curso__letra", "apellido_paterno", "nombres")
    total = qs.count()
    prioritarios = qs.filter(sep="PRIORITARIO").count()
    preferentes = qs.filter(sep="PREFERENTE").count()
    lista = qs if filtro == "todos" else qs.exclude(sep="")
    return render(request, "academico/estudiantes_sep.html", {
        "estudiantes": lista, "editable": editable, "ver": filtro, "total": total,
        "prioritarios": prioritarios, "preferentes": preferentes,
        "pct": round(prioritarios * 100 / total, 1) if total else None,
    })
