"""Informe de Desarrollo Personal y Social («informe de personalidad»), por estudiante y semestre.

Registra con conceptos (Siempre, Generalmente, Ocasionalmente, Nunca, No observado) el logro de los Objetivos de
Aprendizaje Transversales de las Bases Curriculares, agrupados en sus dimensiones (física, afectiva,
cognitiva-intelectual, sociocultural y ciudadana, moral, espiritual, proactividad y trabajo, y tecnologías de la
información). No lleva nota ni incide en la promoción (Decreto 67/2018); se entrega a la familia junto al informe
de calificaciones.

Lo completa el profesor(a) jefe de su curso (y quien tenga la tarea «informe_personalidad»). Lo ven y descargan
quienes ven los informes del curso (Dirección, UTP y los cargos con «informes_todos»). Con el año cerrado queda fijo.

Propiedad de Javier Álvarez Flores.
"""
from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify

from . import exportacion
from .forms import BootstrapMixin
from .models import CierreAnio, Curso, Estudiante, InformePersonalidad, estudiantes_del_curso
from .permisos import es_solo_lectura, exigir, puede, puede_ver_informe_curso

# Dimensiones de los Objetivos de Aprendizaje Transversales (Bases Curriculares) con indicadores observables.
# Los códigos se guardan en InformePersonalidad.evaluaciones: no cambiarlos (sí se puede mejorar la redacción).
DIMENSIONES = [
    ("Dimensión física", [
        ("fis1", "Practica hábitos de higiene, cuidado personal y vida saludable."),
        ("fis2", "Cuida su integridad física y la de los demás."),
    ]),
    ("Dimensión afectiva", [
        ("afe1", "Demuestra confianza en sí mismo(a) y una valoración positiva de sus capacidades."),
        ("afe2", "Expresa sus emociones y sentimientos de manera adecuada."),
        ("afe3", "Establece relaciones de amistad y buen trato con sus compañeros(as)."),
    ]),
    ("Dimensión cognitiva-intelectual", [
        ("cog1", "Muestra interés y curiosidad por aprender."),
        ("cog2", "Expresa sus ideas y opiniones en forma clara y fundamentada."),
        ("cog3", "Busca soluciones creativas a los problemas que se le presentan."),
    ]),
    ("Dimensión sociocultural y ciudadana", [
        ("soc1", "Respeta las normas de convivencia del establecimiento."),
        ("soc2", "Participa responsablemente en las actividades del curso y de la comunidad escolar."),
        ("soc3", "Cuida el entorno, los bienes comunes y el medio ambiente."),
        ("soc4", "Respeta la diversidad de ideas, creencias, culturas y formas de ser."),
    ]),
    ("Dimensión moral", [
        ("mor1", "Actúa con honestidad y veracidad."),
        ("mor2", "Trata con respeto a profesores(as), asistentes de la educación y compañeros(as)."),
        ("mor3", "Asume la responsabilidad de sus actos y repara cuando se equivoca."),
        ("mor4", "Es solidario(a) y empático(a) con los demás."),
    ]),
    ("Dimensión espiritual", [
        ("esp1", "Reflexiona sobre el sentido de sus actos y sobre su proyecto de vida."),
    ]),
    ("Proactividad y trabajo", [
        ("pro1", "Cumple con sus tareas, materiales y compromisos escolares."),
        ("pro2", "Es puntual y asiste regularmente a clases."),
        ("pro3", "Trabaja en forma colaborativa en equipo."),
        ("pro4", "Persevera y se esfuerza ante las dificultades."),
        ("pro5", "Trabaja en forma autónoma y organizada."),
    ]),
    ("Tecnologías de la información y la comunicación", [
        ("tic1", "Usa las tecnologías de la información en forma responsable, ética y segura."),
    ]),
]
CODIGOS = [c for _, lista in DIMENSIONES for c, _ in lista]


def puede_completar(user, curso) -> bool:
    if es_solo_lectura(user):
        return False
    return puede(user, "informe_personalidad") or (curso.profesor_jefe_id is not None and curso.profesor_jefe_id == user.id)


def puede_ver(user, curso) -> bool:
    return puede_ver_informe_curso(user, curso) or puede_completar(user, curso)


def periodo_por_defecto():
    return "S1" if timezone.localdate().month < 7 else "S2"


def _periodo(valor):
    return valor if valor in InformePersonalidad.Periodo.values else periodo_por_defecto()


def _estudiantes(curso):
    """Quienes cursan el curso ese año según la matrícula (o los del curso, si aún no hay matrícula registrada)."""
    ests = list(estudiantes_del_curso(curso).order_by("apellido_paterno", "apellido_materno", "nombres"))
    return ests or list(curso.estudiantes.filter(activo=True))


class InformePersonalidadForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = InformePersonalidad
        fields = ["fecha", "observaciones"]
        widgets = {"fecha": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
                   "observaciones": forms.Textarea(attrs={"rows": 4})}
        help_texts = {"observaciones": "Fortalezas, aspectos a mejorar y sugerencias a la familia."}


@login_required
def curso(request, pk):
    c = get_object_or_404(Curso.objects.select_related("nivel", "profesor_jefe"), pk=pk)
    exigir(puede_ver(request.user, c))
    periodo = _periodo(request.GET.get("periodo"))
    ests = _estudiantes(c)
    hechos = {(i.estudiante_id, i.periodo): i
              for i in InformePersonalidad.objects.filter(estudiante__in=ests, anio=c.anio)}
    filas = []
    for e in ests:
        s1, s2 = hechos.get((e.pk, "S1")), hechos.get((e.pk, "S2"))
        filas.append({"est": e, "s1": s1, "s2": s2,
                      "avance": len((s1 if periodo == "S1" else s2).evaluaciones) if (s1 if periodo == "S1" else s2) else 0})
    return render(request, "academico/informe_personalidad_curso.html", {
        "curso": c, "periodo": periodo, "periodos": InformePersonalidad.Periodo.choices, "filas": filas,
        "total": len(CODIGOS), "completos": sum(1 for f in filas if f["avance"] == len(CODIGOS)),
        "editable": puede_completar(request.user, c) and not CierreAnio.esta_cerrado(c.anio),
        "cerrado": CierreAnio.esta_cerrado(c.anio),
    })


@login_required
def editar(request, est_pk, curso_pk, periodo):
    c = get_object_or_404(Curso.objects.select_related("nivel", "profesor_jefe"), pk=curso_pk)
    est = get_object_or_404(Estudiante, pk=est_pk)
    if periodo not in InformePersonalidad.Periodo.values or est not in _estudiantes(c):
        raise Http404
    exigir(puede_completar(request.user, c))
    url_curso = f"{reverse('informe_personalidad_curso', args=[c.pk])}?periodo={periodo}"
    if CierreAnio.esta_cerrado(c.anio):
        messages.error(request, f"El año {c.anio} está cerrado: el informe ya no se puede modificar.")
        return redirect(url_curso)
    inf = InformePersonalidad.objects.filter(estudiante=est, anio=c.anio, periodo=periodo).first()
    anterior = None
    if inf is None:
        inf = InformePersonalidad(estudiante=est, curso=c, anio=c.anio, periodo=periodo)
        if periodo == "S2":  # parte desde lo registrado en el primer semestre
            anterior = InformePersonalidad.objects.filter(estudiante=est, anio=c.anio, periodo="S1").first()
    form = InformePersonalidadForm(request.POST or None, instance=inf)
    if request.method == "POST" and form.is_valid():
        inf = form.save(commit=False)
        validos = InformePersonalidad.Concepto.values
        inf.evaluaciones = {cod: v for cod in CODIGOS if (v := request.POST.get(f"ind_{cod}", "")) in validos}
        inf.curso, inf.autor = c, request.user
        inf.save()
        messages.success(request, f"Informe de desarrollo personal y social de {est} guardado.")
        if "pdf" in request.POST:
            return redirect(f"{reverse('informe_personalidad_pdf', args=[c.pk])}?periodo={periodo}&estudiante={est.pk}")
        if "siguiente" in request.POST:
            ests = _estudiantes(c)
            i = ests.index(est)
            if i + 1 < len(ests):
                return redirect("informe_personalidad_editar", ests[i + 1].pk, c.pk, periodo)
        return redirect(url_curso)
    valores = inf.evaluaciones or (anterior.evaluaciones if anterior else {})
    dimensiones = [(nombre, [{"codigo": cod, "texto": txt, "valor": valores.get(cod, "")} for cod, txt in lista])
                   for nombre, lista in DIMENSIONES]
    ests = _estudiantes(c)
    return render(request, "academico/informe_personalidad_form.html", {
        "est": est, "curso": c, "form": form, "periodo": periodo, "dimensiones": dimensiones,
        "nombre_periodo": dict(InformePersonalidad.Periodo.choices)[periodo],
        "conceptos": InformePersonalidad.Concepto.choices, "nuevo": inf.pk is None, "copiado": anterior is not None,
        "posicion": ests.index(est) + 1, "n_estudiantes": len(ests), "hay_siguiente": ests.index(est) + 1 < len(ests),
    })


@login_required
def pdf(request, pk):
    c = get_object_or_404(Curso.objects.select_related("nivel", "profesor_jefe"), pk=pk)
    exigir(puede_ver(request.user, c))
    periodo = _periodo(request.GET.get("periodo"))
    ests = _estudiantes(c)
    uno = request.GET.get("estudiante", "")
    if uno.isdigit():
        ests = [e for e in ests if e.pk == int(uno)]
        if not ests:
            raise Http404
    informes = {(i.estudiante_id, i.periodo): i
                for i in InformePersonalidad.objects.filter(estudiante__in=ests, anio=c.anio)}
    contenido = exportacion.pdf_informe_personalidad(c, ests, periodo, informes, DIMENSIONES)
    base = ests[0].rut if uno.isdigit() else c.nombre_corto
    nombre = "_".join(slugify(str(p)) for p in ("informe_personalidad", base, periodo, c.anio)) + ".pdf"
    respuesta = HttpResponse(contenido, content_type="application/pdf")
    respuesta["Content-Disposition"] = f'attachment; filename="{nombre}"'
    return respuesta
