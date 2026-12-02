"""PACI: Plan de Adecuación Curricular Individual (Decreto Exento 83/2015, Anexo, sección III).

En Pupitre se elabora para los estudiantes que pertenecen al Programa de Integración (PIE).
- Lo completan los profesionales que trabajan con el estudiante: quienes tienen horas PIE en su curso (Horas de los
  profesionales PIE) y quienes la coordinación agregue como participantes (p. ej. trabajador(a) social, kinesiólogo/a).
  Cada uno puede sumar además un aporte desde su especialidad.
- La coordinación PIE (tarea «pie») lo revisa: lo marca como revisado o lo devuelve con observaciones.
- El profesor(a) jefe del curso lo puede consultar.
Contenido mínimo según el Decreto 83, III.3: identificación, necesidades, tipo de adecuación y criterios, asignaturas,
estrategias, tiempo de aplicación, responsables, recursos, seguimiento, evaluación de resultados y revisión del plan.
"""
from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.text import slugify

from .forms import BootstrapMixin
from .models import PACI, ApoyoPIE, AportePACI, Estudiante, anio_actual
from .permisos import es_solo_lectura, exigir, usuarios_establecimiento
from .tareas import puede

FUENTE = ("Decreto Exento N° 83/2015 del Ministerio de Educación, Anexo «Criterios y orientaciones de adecuación "
          "curricular», sección III", "https://www.curriculumnacional.cl/sites/default/files/adjuntos/recursos/"
          "2025-03/Decreto-83-EXENTO_05-FEB-2015.pdf")


def es_revisor(user):
    return puede(user, "pie") and not es_solo_lectura(user)


def _profesionales_del_curso(curso_id):
    return set(ApoyoPIE.objects.filter(curso_id=curso_id).exclude(funcionario__usuario=None)
               .values_list("funcionario__usuario_id", flat=True))


def puede_editar(user, est, paci=None):
    if es_solo_lectura(user):
        return False
    if puede(user, "pie"):
        return True
    if est.curso_id and user.id in _profesionales_del_curso(est.curso_id):
        return True
    return bool(paci and paci.pk and paci.participantes.filter(pk=user.id).exists())


def puede_ver(user, est, paci=None):
    return (puede(user, "pie") or puede_editar(user, est, paci)
            or (est.curso_id and est.curso.profesor_jefe_id == user.id))


def ve_paci(user):
    """¿Mostrar «PACI» en el menú? Coordinación PIE, profesionales con horas PIE o participantes de algún PACI."""
    if not user.is_authenticated:
        return False
    return (puede(user, "pie") or ApoyoPIE.objects.filter(funcionario__usuario=user).exists()
            or PACI.objects.filter(participantes=user).exists())


class PACIForm(BootstrapMixin, forms.ModelForm):
    criterios_oa = forms.MultipleChoiceField(
        label="Adecuaciones en los objetivos de aprendizaje (criterios)", choices=PACI.CRITERIOS_OA, required=False,
        widget=forms.CheckboxSelectMultiple)

    class Meta:
        model = PACI
        fields = ["fecha_inicio", "fecha_termino", "necesidades", "acceso_presentacion", "acceso_respuesta",
                  "acceso_entorno", "acceso_tiempo", "criterios_oa", "detalle_oa", "asignaturas", "estrategias",
                  "responsables", "recursos", "seguimiento", "evaluacion", "revision", "familia", "participantes"]
        widgets = {"fecha_inicio": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
                   "fecha_termino": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
                   "asignaturas": forms.CheckboxSelectMultiple,
                   **{c: forms.Textarea(attrs={"rows": 3}) for c in (
                       "necesidades", "acceso_presentacion", "acceso_respuesta", "acceso_entorno", "acceso_tiempo",
                       "detalle_oa", "estrategias", "responsables", "recursos", "seguimiento", "evaluacion",
                       "revision", "familia")}}

    def __init__(self, *args, est=None, revisor=False, **kwargs):
        super().__init__(*args, **kwargs)
        for nombre in ("criterios_oa", "asignaturas"):
            self.fields[nombre].widget.attrs["class"] = "form-check-input"
        acs = est.curso.asignaturas_curso.select_related("asignatura") if est and est.curso_id else []
        self.fields["asignaturas"].queryset = (
            est.curso.asignaturas_curso.filter(pk__in=[ac.pk for ac in acs if est.cursa(ac.asignatura)])
            .select_related("asignatura") if acs else self.fields["asignaturas"].queryset.none())
        self.fields["asignaturas"].label_from_instance = lambda ac: ac.asignatura.nombre
        if revisor:
            self.fields["participantes"].queryset = usuarios_establecimiento().order_by("last_name", "first_name")
            self.fields["participantes"].label_from_instance = lambda u: u.get_full_name() or u.username
            self.fields["participantes"].widget = forms.SelectMultiple(attrs={"class": "form-select", "size": 6})
        else:
            del self.fields["participantes"]

    def clean(self):
        datos = super().clean()
        ini, fin = datos.get("fecha_inicio"), datos.get("fecha_termino")
        if ini and fin and fin < ini:
            self.add_error("fecha_termino", "La fecha de término es anterior a la de inicio.")
        return datos


@login_required
def lista(request):
    anio = anio_actual()
    ests = list(Estudiante.objects.filter(activo=True, en_pie=True, curso__anio=anio)
                .select_related("curso__nivel", "curso__profesor_jefe")
                .order_by("curso__nivel__orden", "curso__letra", "apellido_paterno", "nombres"))
    pacis = {p.estudiante_id: p for p in PACI.objects.filter(estudiante__in=ests, anio=anio)
             .prefetch_related("participantes").select_related("actualizado_por")}
    visibles = [e for e in ests if puede_ver(request.user, e, pacis.get(e.pk))]
    exigir(bool(visibles) or ve_paci(request.user))
    filas = [{"est": e, "paci": pacis.get(e.pk), "editable": puede_editar(request.user, e, pacis.get(e.pk))}
             for e in visibles]
    return render(request, "academico/paci_lista.html", {
        "filas": filas, "anio": anio, "revisor": es_revisor(request.user), "fuente": FUENTE,
        "n_revisados": sum(1 for f in filas if f["paci"] and f["paci"].estado == PACI.Estado.REVISADO),
        "n_enviados": sum(1 for f in filas if f["paci"] and f["paci"].estado == PACI.Estado.ENVIADO),
        "n_sin": sum(1 for f in filas if not f["paci"]),
    })


@login_required
def editar(request, est_pk):
    est = get_object_or_404(Estudiante.objects.select_related("curso__nivel", "curso__profesor_jefe"), pk=est_pk)
    anio = est.curso.anio if est.curso_id else anio_actual()
    paci = PACI.objects.filter(estudiante=est, anio=anio).first() or PACI(estudiante=est, anio=anio)
    exigir(puede_ver(request.user, est, paci))
    if not est.en_pie:
        messages.error(request, "El PACI se elabora para estudiantes que pertenecen al Programa de Integración.")
        return redirect("paci_lista")
    editable = puede_editar(request.user, est, paci)
    revisor = es_revisor(request.user)
    form = PACIForm(request.POST or None, instance=paci, est=est, revisor=revisor)
    if request.method == "POST":
        exigir(editable)
        accion = request.POST.get("accion", "guardar")
        if accion == "aporte":
            texto = request.POST.get("aporte", "").strip()
            if texto and paci.pk:
                AportePACI.objects.create(paci=paci, autor=request.user, texto=texto[:4000],
                                          especialidad=request.POST.get("especialidad", "").strip()[:100] or "—")
                messages.success(request, "Aporte agregado al PACI.")
            return redirect("paci_editar", est.pk)
        if accion in ("revisado", "observado"):
            exigir(revisor and paci.pk is not None)
            paci.estado = PACI.Estado.REVISADO if accion == "revisado" else PACI.Estado.OBSERVADO
            paci.observaciones_revision = request.POST.get("observaciones_revision", "").strip()
            paci.revisado_por, paci.fecha_revision = request.user, timezone.now()
            paci.save(update_fields=["estado", "observaciones_revision", "revisado_por", "fecha_revision",
                                     "actualizado"])
            messages.success(request, f"PACI de {est}: {paci.get_estado_display().lower()}.")
            return redirect("paci_editar", est.pk)
        if form.is_valid():
            paci = form.save(commit=False)
            paci.actualizado_por = request.user
            if accion == "enviar":
                paci.estado = PACI.Estado.ENVIADO
            elif paci.estado == PACI.Estado.REVISADO:  # cambió después de revisado: vuelve a elaboración
                paci.estado = PACI.Estado.BORRADOR
            nuevo = paci.pk is None
            paci.save()
            form.save_m2m()
            if nuevo and "participantes" not in form.fields:
                paci.participantes.add(request.user)
            messages.success(request, "PACI enviado a la coordinación PIE." if accion == "enviar"
                             else f"PACI de {est} guardado.")
            if accion == "pdf":
                return redirect("paci_pdf", est.pk)
            return redirect("paci_editar", est.pk)
    profesionales = (ApoyoPIE.objects.filter(curso_id=est.curso_id).select_related("funcionario")
                     .exclude(funcion=ApoyoPIE.Funcion.REGULAR) if est.curso_id else [])
    return render(request, "academico/paci_form.html", {
        "est": est, "paci": paci, "form": form, "editable": editable, "revisor": revisor, "fuente": FUENTE,
        "profesionales": profesionales, "aportes": paci.aportes.select_related("autor") if paci.pk else [],
        "participantes": paci.participantes.all() if paci.pk else [],
    })


@login_required
def pdf(request, est_pk):
    from .exportacion import pdf_paci

    est = get_object_or_404(Estudiante.objects.select_related("curso__nivel", "curso__profesor_jefe"), pk=est_pk)
    anio = est.curso.anio if est.curso_id else anio_actual()
    paci = get_object_or_404(PACI, estudiante=est, anio=anio)
    exigir(puede_ver(request.user, est, paci))
    respuesta = HttpResponse(pdf_paci(paci), content_type="application/pdf")
    nombre = "_".join(slugify(str(p)) for p in ("paci", est.rut, anio)) + ".pdf"
    respuesta["Content-Disposition"] = f'attachment; filename="{nombre}"'
    return respuesta
