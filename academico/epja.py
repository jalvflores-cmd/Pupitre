"""Módulo opcional EPJA (Educación de Personas Jóvenes y Adultas).

Lo activa la Dirección de cada establecimiento. Una vez activo:
- se pueden crear cursos de los niveles EPJA (o importarlos desde la nómina SIGE) con su plan de estudios:
  formación general y módulos de formación instrumental;
- esos cursos aparecen en el libro de clases digital (leccionario, asistencia y firma), igual que los demás;
- el currículum y el asistente de planificación muestran los OA de los niveles EPJA.
Sin activarlo, nada de EPJA se muestra.
"""
from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.shortcuts import redirect, render

from . import curriculo
from .models import Curso, Establecimiento, Nivel, ObjetivoAprendizaje, anio_actual
from .permisos import es_solo_lectura, exigir
from .tareas import puede

ENSENANZAS_EPJA = [Nivel.Ensenanza.EPJA_BASICA, Nivel.Ensenanza.EPJA_MEDIA]


def activo(est=None):
    est = est or Establecimiento.actual()
    return bool(est and est.pk and est.epja)


def cursos_epja(anio=None):
    return (Curso.objects.filter(nivel__ensenanza__in=ENSENANZAS_EPJA, anio=anio or anio_actual())
            .select_related("nivel", "profesor_jefe")
            .annotate(n_est=Count("estudiantes", filter=Q(estudiantes__activo=True), distinct=True),
                      n_asig=Count("asignaturas_curso", distinct=True))
            .order_by("nivel__orden", "letra"))


def nivel_de(grado):
    from .importacion import nivel_epja
    from .plan_oficial import DECRETO_EPJA

    nombre, orden, ensenanza = nivel_epja(grado)
    nivel, creado = Nivel.objects.get_or_create(nombre=nombre, defaults={
        "orden": orden, "ensenanza": ensenanza, "decreto_plan_estudios": DECRETO_EPJA})
    if not creado and nivel.ensenanza != ensenanza:
        nivel.ensenanza, nivel.orden = ensenanza, orden
        nivel.save(update_fields=["ensenanza", "orden"])
    return nivel


def crear_curso(grado, letra, anio=None, formacion="HC", especialidad=""):
    """Crea (o recupera) un curso EPJA con su plan de estudios. Devuelve (curso, creado).

    formacion (solo media): HC, TP (con formación en especialidades) u OFICIOS (TP con formación en oficios)."""
    from .plan_oficial import aplicar_plan_epja

    if grado == 26:
        formacion = "TP"  # el 3er nivel medio existe solo en TP con especialidades
    curso, creado = Curso.objects.get_or_create(nivel=nivel_de(grado), letra=letra.strip().upper() or "A",
                                                anio=anio or anio_actual())
    if creado and grado >= 24:
        curso.modalidad = "HC" if formacion == "HC" else "TP"
        if formacion == "OFICIOS":
            curso.especialidad = f"Formación en oficios{': ' + especialidad if especialidad else ''}"[:120]
        elif formacion == "TP":
            curso.especialidad = especialidad[:120]
        curso.save(update_fields=["modalidad", "especialidad"])
    aplicar_plan_epja(curso)
    return curso, creado


class CursoEpjaForm(forms.Form):
    grado = forms.ChoiceField(label="Nivel EPJA",
                              choices=[(g, d) for g, (_, d, _, _) in curriculo.GRADOS_EPJA.items()],
                              widget=forms.Select(attrs={"class": "form-select"}))
    letra = forms.CharField(label="Letra", max_length=5, initial="A",
                            widget=forms.TextInput(attrs={"class": "form-control", "style": "max-width:6rem"}))
    formacion = forms.ChoiceField(label="Formación (solo media)", initial="HC", required=False, choices=[
        ("HC", "Humanístico-Científica"), ("TP", "TP con formación en especialidades"),
        ("OFICIOS", "TP con formación en oficios")], widget=forms.Select(attrs={"class": "form-select"}))
    especialidad = forms.CharField(label="Especialidad u oficio (opcional)", max_length=100, required=False,
                                   widget=forms.TextInput(attrs={"class": "form-control"}))


@login_required
def panel(request):
    est = Establecimiento.actual()
    puede_activar = puede(request.user, "epja_activar") and not es_solo_lectura(request.user)
    # La página del módulo es solo del administrador del establecimiento y del superadministrador. Con EPJA activo,
    # los cursos EPJA se trabajan como cualquier otro curso (libro de clases, notas, informes) según cada cargo.
    exigir(puede(request.user, "epja_activar"))
    puede_plan = puede_activar
    form = CursoEpjaForm(request.POST if request.POST.get("accion") == "curso" else None)
    if request.method == "POST":
        accion = request.POST.get("accion")
        if accion in ("activar", "desactivar"):
            exigir(puede_activar)
            est.epja = accion == "activar"
            est.save(update_fields=["epja"])
            if est.epja:
                messages.success(request, "Módulo EPJA activado: ya puede crear los cursos EPJA. Sus clases se "
                                          "registran en el libro de clases y sus OA aparecen en el currículum.")
            else:
                messages.info(request, "Módulo EPJA desactivado. Los cursos y registros EPJA se conservan, pero "
                                       "dejan de mostrarse en el libro de clases y el currículum.")
            return redirect("epja")
        if accion == "curso":
            exigir(puede_plan and est.epja)
            if form.is_valid():
                d = form.cleaned_data
                curso, creado = crear_curso(int(d["grado"]), d["letra"], formacion=d["formacion"] or "HC",
                                            especialidad=d["especialidad"].strip())
                if creado:
                    messages.success(request, f"Curso {curso.nombre_corto} creado con su plan EPJA. Asigne ahora "
                                              "los profesores de cada asignatura y módulo.")
                else:
                    messages.info(request, f"El curso {curso.nombre_corto} ya existía: se completó su plan EPJA.")
                from .permisos import puede_ver_curso
                return redirect("curso_detalle", pk=curso.pk) if puede_ver_curso(request.user, curso) else redirect("epja")
    oas = (ObjetivoAprendizaje.objects.filter(establecimiento__isnull=True, grado__in=list(curriculo.GRADOS_EPJA))
           .values("grado").annotate(n=Count("id")))
    n_oas = {r["grado"]: r["n"] for r in oas}
    from .plan_oficial import (COMPLEMENTO_EPJA, DECRETO_EPJA, DECRETO_EPJA_257, DECRETO_EVALUACION_EPJA,
                               NOMBRES_FORMACION, PLAN_EPJA, PLAN_EPJA_257, usa_bases_epja)
    anio = anio_actual()
    filas = []
    for (g, formacion), plan in sorted(PLAN_EPJA.items(), key=lambda x: (x[0][0], ["", "HC", "TP", "OFICIOS"].index(x[0][1]))):
        nombre, d, _, _ = curriculo.GRADOS_EPJA[g]
        vigente = usa_bases_epja(g, anio)
        if not vigente:
            if any(f["grado"] == g for f in filas):
                continue  # con el Decreto 257 el nivel tiene un solo plan
            plan, formacion = PLAN_EPJA_257[g], "" if g <= 23 else "TP" if g == 26 else "MEDIA"
        filas.append({
            "grado": g, "nombre": nombre, "descripcion": "Equivale a " + d.split("(")[-1].rstrip(")").split(", solo")[0],
            "formacion": NOMBRES_FORMACION[formacion], "bases": vigente,
            "desde": curriculo.IMPLEMENTACION_BBCC_EPJA[g], "n_oas": n_oas.get(min(g, 25), 0),
            "general": [p for p in plan if p[2] == "ASIGNATURA"],
            "instrumental": [p for p in plan if p[2] == "MODULO_EPJA"],
            "complemento": COMPLEMENTO_EPJA[formacion] if vigente and g != 21 else ""})
    gradualidad = {}
    for g, desde in curriculo.IMPLEMENTACION_BBCC_EPJA.items():
        gradualidad.setdefault(desde, []).append(curriculo.GRADOS_EPJA[g][0].replace(" EPJA", ""))
    return render(request, "academico/epja.html", {
        "est": est, "puede_activar": puede_activar, "puede_plan": puede_plan, "form": form,
        "cursos": cursos_epja() if est.epja else [], "filas": filas, "anio": anio,
        "gradualidad": sorted(gradualidad.items()), "decreto": DECRETO_EPJA, "decreto_257": DECRETO_EPJA_257,
        "decreto_evaluacion": DECRETO_EVALUACION_EPJA,
    })
