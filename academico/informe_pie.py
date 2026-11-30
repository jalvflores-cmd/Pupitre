"""Informe de avance PIE: solo para estudiantes con diagnóstico que pertenecen al Programa de Integración.

Lo completan y descargan el equipo PIE, UTP y Dirección (tarea «informe_pie», editable en la matriz de permisos)
y el profesor(a) jefe del curso.
"""
from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.text import slugify

from . import exportacion
from .calculos import formato_nota, resumen_curso, usa_conceptos, concepto
from .forms import BootstrapMixin
from .models import Curso, Estudiante, InformeAvancePIE
from .permisos import es_solo_lectura, exigir, puede


def puede_informe_pie(user, curso) -> bool:
    return puede(user, "informe_pie") or (curso.profesor_jefe_id is not None and curso.profesor_jefe_id == user.id)


def estudiantes_con_informe(curso):
    """Activos del curso con diagnóstico de NEE y que pertenecen al PIE."""
    return [e for e in curso.estudiantes.filter(activo=True, en_pie=True) if e.con_informe_pie]


def periodo_por_defecto():
    return "S1" if timezone.localdate().month < 7 else "S2"


def _periodo(valor):
    return valor if valor in InformeAvancePIE.Periodo.values else periodo_por_defecto()


class InformeAvancePIEForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = InformeAvancePIE
        fields = ["fecha", "profesional", "equipo", "apoyos", "otras_areas", "sugerencias_familia",
                  "sugerencias_docentes", "observaciones", "proyeccion"]
        widgets = {"fecha": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
                   **{c: forms.Textarea(attrs={"rows": 3}) for c in
                      ("apoyos", "otras_areas", "sugerencias_familia", "sugerencias_docentes", "observaciones")}}


@login_required
def curso(request, pk):
    c = get_object_or_404(Curso.objects.select_related("nivel", "profesor_jefe"), pk=pk)
    exigir(puede_informe_pie(request.user, c))
    periodo = _periodo(request.GET.get("periodo"))
    ests = estudiantes_con_informe(c)
    hechos = {(i.estudiante_id, i.periodo): i for i in InformeAvancePIE.objects.filter(estudiante__in=ests, anio=c.anio)}
    diagnosticados_fuera = sum(1 for e in c.estudiantes.filter(activo=True, en_pie=False) if e.diagnosticado)
    return render(request, "academico/informe_pie_curso.html", {
        "curso": c, "periodo": periodo, "periodos": InformeAvancePIE.Periodo.choices,
        "filas": [{"est": e, "s1": hechos.get((e.pk, "S1")), "s2": hechos.get((e.pk, "S2"))} for e in ests],
        "diagnosticados_fuera": diagnosticados_fuera,
        "editable": not es_solo_lectura(request.user),
        "gestiona_pie": puede(request.user, "pie"),
    })


@login_required
def editar(request, est_pk, periodo):
    est = get_object_or_404(Estudiante.objects.select_related("curso__nivel", "curso__profesor_jefe"), pk=est_pk)
    if periodo not in InformeAvancePIE.Periodo.values or not est.curso_id:
        raise Http404
    c = est.curso
    exigir(puede_informe_pie(request.user, c) and not es_solo_lectura(request.user))
    if not est.con_informe_pie:
        messages.error(request, "El informe de avance PIE es solo para estudiantes con diagnóstico que pertenecen al programa.")
        return redirect("informe_pie_curso", c.pk)
    inf = InformeAvancePIE.objects.filter(estudiante=est, anio=c.anio, periodo=periodo).first()
    if inf is None:
        inf = InformeAvancePIE(estudiante=est, anio=c.anio, periodo=periodo, apoyos=est.pie_apoyos,
                               profesional=request.user.get_full_name() if puede(request.user, "pie") else "")
    acs = [ac for ac in c.asignaturas_curso.select_related("asignatura") if est.cursa(ac.asignatura)]
    _, _, resumenes = resumen_curso(c, acs, [est])
    proms = {}
    if resumenes:
        conceptos = usa_conceptos(c)
        for pa in resumenes[0].asignaturas:
            v = pa.s1 if periodo == "S1" else pa.final
            proms[pa.asignatura_curso.pk] = (concepto(v) if conceptos and v is not None else formato_nota(v)) or "—"
    form = InformeAvancePIEForm(request.POST or None, instance=inf)
    if request.method == "POST" and form.is_valid():
        inf = form.save(commit=False)
        logros = InformeAvancePIE.Logro.values
        inf.avances = {
            str(ac.pk): {"logro": l if (l := request.POST.get(f"logro_{ac.pk}", "")) in logros else "",
                         "fortalezas": request.POST.get(f"fort_{ac.pk}", "").strip()[:1500],
                         "dificultades": request.POST.get(f"dif_{ac.pk}", "").strip()[:1500]}
            for ac in acs}
        inf.autor = request.user
        inf.save()
        messages.success(request, f"Informe de avance PIE de {est} guardado.")
        if "pdf" in request.POST:
            return redirect(f"{_url_pdf(c.pk)}?periodo={periodo}&estudiante={est.pk}")
        return redirect(f"{_url_curso(c.pk)}?periodo={periodo}")
    avances = inf.avances or {}
    filas = [{"ac": ac, "prom": proms.get(ac.pk, "—"), **{k: avances.get(str(ac.pk), {}).get(k, "")
                                                         for k in ("logro", "fortalezas", "dificultades")}}
             for ac in acs]
    return render(request, "academico/informe_pie_form.html", {
        "est": est, "curso": c, "form": form, "filas": filas, "periodo": periodo,
        "nombre_periodo": dict(InformeAvancePIE.Periodo.choices)[periodo],
        "logros": InformeAvancePIE.Logro.choices, "nuevo": inf.pk is None,
    })


def _url_curso(pk):
    from django.urls import reverse
    return reverse("informe_pie_curso", args=[pk])


def _url_pdf(pk):
    from django.urls import reverse
    return reverse("informe_pie_pdf", args=[pk])


@login_required
def pdf(request, pk):
    c = get_object_or_404(Curso.objects.select_related("nivel", "profesor_jefe"), pk=pk)
    exigir(puede_informe_pie(request.user, c))
    periodo = _periodo(request.GET.get("periodo"))
    ests = estudiantes_con_informe(c)
    uno = request.GET.get("estudiante", "")
    if uno.isdigit():
        ests = [e for e in ests if e.pk == int(uno)]
        if not ests:
            raise Http404("El estudiante no tiene diagnóstico o no pertenece al PIE.")
    informes = {i.estudiante_id: i for i in InformeAvancePIE.objects.filter(estudiante__in=ests, anio=c.anio, periodo=periodo)}
    contenido = exportacion.pdf_informe_avance_pie(c, ests, periodo, informes)
    base = ests[0].rut if uno.isdigit() else c.nombre_corto
    nombre = "_".join(slugify(str(p)) for p in ("informe_avance_pie", base, periodo, c.anio)) + ".pdf"
    respuesta = HttpResponse(contenido, content_type="application/pdf")
    respuesta["Content-Disposition"] = f'attachment; filename="{nombre}"'
    return respuesta
