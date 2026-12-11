"""«Mi día» en el inicio: lo que el usuario tiene que hacer hoy, en vez de repetir los accesos del menú.

Propiedad de Javier Álvarez Flores.
"""
from django.urls import reverse
from django.utils import timezone

from .models import AsignaturaCurso, Clase, Establecimiento, HorarioClase, anio_actual


def datos(request):
    user = request.user
    hoy = timezone.localdate()
    est = getattr(request, "establecimiento", None) or Establecimiento.actual()
    tiene = (lambda m: est.tiene_modulo(m)) if est and est.pk else (lambda m: True)
    acs = list(AsignaturaCurso.objects.filter(profesor=user, curso__anio=anio_actual())
               .select_related("curso__nivel", "asignatura"))
    resultado = {"mi_dia": bool(acs)}

    # Clases de hoy según el horario
    clases_hoy = []
    if acs and hoy.isoweekday() <= 5:
        registradas = {c.asignatura_curso_id: c for c in Clase.objects.filter(asignatura_curso__in=acs, fecha=hoy)}
        vistos = set()
        for h in (HorarioClase.objects.filter(asignatura_curso__in=acs, dia=hoy.isoweekday())
                  .select_related("bloque", "asignatura_curso__curso__nivel", "asignatura_curso__asignatura")
                  .order_by("bloque__numero")):
            ac = h.asignatura_curso
            if ac.pk in vistos:  # bloques seguidos de la misma asignatura: una sola clase
                continue
            vistos.add(ac.pk)
            clase = registradas.get(ac.pk)
            if tiene("libro"):
                url = (reverse("clase_detalle", args=[clase.pk]) if clase else reverse("clase_crear", args=[ac.pk]))
                accion = "Ver clase" if clase else "Registrar"
            elif tiene("notas"):
                url, accion = reverse("libro_notas", args=[ac.pk]), "Notas"
            else:
                url, accion = reverse("curso_detalle", args=[ac.curso_id]), "Ver curso"
            clases_hoy.append({"hora": h.bloque.inicio, "ac": ac, "url": url, "accion": accion,
                               "hecha": bool(clase)})
    resultado["clases_hoy"] = clases_hoy

    # Clases por firmar
    if acs and tiene("libro"):
        resultado["por_firmar"] = list(
            Clase.objects.filter(asignatura_curso__in=acs, fecha__lte=hoy, firmada_en__isnull=True)
            .select_related("asignatura_curso__curso__nivel", "asignatura_curso__asignatura").order_by("-fecha")[:4])
        resultado["n_por_firmar"] = Clase.objects.filter(asignatura_curso__in=acs, fecha__lte=hoy,
                                                         firmada_en__isnull=True).count()

    # Evaluaciones atrasadas de sus asignaturas (estudiantes sin nota en evaluaciones ya aplicadas)
    if acs and tiene("notas"):
        from .pendientes import calcular
        filas, _ = calcular(acs, hoy)
        resultado["n_atrasadas"] = len(filas)
    return resultado
