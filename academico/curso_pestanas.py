"""Página única de cada curso, organizada en pestañas.

Antes, un mismo curso tenía dos páginas (Cursos → /cursos/<pk>/ y Libro de clases → /libro/curso/<pk>/). Ahora
ambas, más los estudiantes, la convivencia y los informes del curso, se muestran como pestañas de una sola página
con la misma cabecera. Las rutas no cambian, así que cada pestaña sigue perteneciendo a su herramienta
(herramientas.RUTAS) y se oculta cuando el establecimiento no la tiene contratada.

Propiedad de Javier Álvarez Flores.
"""
from django.db.models import Avg
from django.urls import reverse

from .informe_personalidad import puede_ver as puede_ver_personalidad
from .informe_pie import puede_informe_pie
from .models import Anotacion, Clase, estudiantes_del_curso
from .permisos import estudiantes_visibles, puede_ver_informe_curso, puede_ver_libro_curso


def _tiene(curso, modulo):
    est = getattr(curso, "establecimiento", None)
    if est is None or not est.pk:
        from .herramientas import modulo_permitido
        return modulo_permitido(modulo)
    return est.tiene_modulo(modulo)


def anotaciones_del_curso(user, curso):
    """Anotaciones del curso que este usuario puede ver (mismo criterio que la página de Convivencia)."""
    return Anotacion.objects.filter(estudiante__in=estudiantes_visibles(user), estudiante__curso=curso)


def cabecera_curso(request, curso, pestana, resumenes=None):
    """Datos de la cabecera común del curso: cifras rápidas y pestañas visibles para este usuario."""
    from django.utils import timezone

    user = request.user
    informes = puede_ver_informe_curso(user, curso)
    mod = {m: _tiene(curso, m) for m in ("libro", "notas", "convivencia", "pie")}
    estudiantes = estudiantes_del_curso(curso)
    n_est = estudiantes.count()
    n_anot = anotaciones_del_curso(user, curso).count()
    base = reverse("curso_detalle", args=[curso.pk])

    cifras = [("bi-person-badge", "", "Prof. jefe: " + ((curso.profesor_jefe.get_full_name() or curso.profesor_jefe.username)
                                    if curso.profesor_jefe else "sin asignar"), "")]
    cifras.append(("bi-people", n_est, "estudiantes", ""))
    if mod["libro"]:
        asis = estudiantes.aggregate(p=Avg("porcentaje_asistencia"))["p"]
        if asis is not None:
            cifras.append(("bi-check2-circle", f"{asis:.0f} %".replace(".", ","), "asistencia anual",
                           "danger" if asis < 85 else "success"))
    if mod["notas"] and resumenes is not None:
        bajos = sum(1 for r in resumenes if r.promedio_general is not None and r.promedio_general < 4)
        if bajos:
            cifras.append(("bi-exclamation-triangle", bajos, "con promedio bajo 4,0", "danger"))
    if mod["convivencia"]:
        cifras.append(("bi-journal-text", n_anot, "anotaciones", ""))

    sin_firma = 0
    ver_libro = mod["libro"] and puede_ver_libro_curso(user, curso)
    if ver_libro:
        sin_firma = Clase.objects.filter(asignatura_curso__curso=curso, firmada_en__isnull=True,
                                         fecha__lte=timezone.localdate()).count()
    ver_informes = (informes and mod["notas"]) or puede_informe_pie(user, curso) or (
        mod["notas"] and puede_ver_personalidad(user, curso))
    pestanas = [("resumen", base, "bi-grid-1x2", "Resumen", "")]
    if ver_libro:
        pestanas.append(("asistencia", reverse("libro_curso", args=[curso.pk]), "bi-journal-bookmark",
                         "Asistencia y clases", f"{sin_firma} por firmar" if sin_firma else ""))
    if mod["notas"]:
        pestanas.append(("notas", f"{base}?ver=notas", "bi-journal-check", "Notas y promedios", ""))
    pestanas.append(("estudiantes", f"{base}?ver=estudiantes", "bi-people", "Estudiantes", n_est))
    if mod["convivencia"]:
        pestanas.append(("convivencia", f"{base}?ver=convivencia", "bi-journal-text", "Convivencia", n_anot or ""))
    if ver_informes:
        pestanas.append(("informes", f"{base}?ver=informes", "bi-file-earmark-text", "Informes y actas", ""))
    return {"cifras": cifras, "pestanas": pestanas, "pestana": pestana,
            "claves": [p[0] for p in pestanas], "mod": mod}
