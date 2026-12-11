"""Reglas de acceso.

Las tareas de cada cargo están en tareas.py (catálogo editable por establecimiento). Aquí quedan las reglas que
dependen además del curso o del estudiante.

- Director(a) y Jefe(a) de UTP ("gestión"): equipo directivo pedagógico. La parte técnica (configuración,
  cuentas, respaldos) es del administrador de plataforma.
- Sostenedor(a): ve todo (cursos, notas, estudiantes, convivencia, informes) en modo solo lectura.
- Inspector(a) general y Encargado(a) de convivencia: ven todos los cursos y notas (sin editar),
  registran y eliminan anotaciones en cualquier curso, importan anotaciones, actualizan los datos
  de contacto de los estudiantes y solicitan cambios de nombre/RUT (que aprueba UTP o Dirección).
- Un profesor(a) ve solo las asignaturas que dicta (y edita sus notas).
- Un profesor(a) jefe además consulta (sin editar) todas las notas de su curso, emite sus informes
  y solicita cambios en los datos de sus estudiantes.
"""
from functools import wraps

from django.core.exceptions import PermissionDenied
from django.db.models import Q

from .models import AsignaturaCurso, Curso, Estudiante, Perfil
from .tareas import es_docente, puede  # noqa: F401  (se reexportan)


def es_gestion(user) -> bool:
    if not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    perfil = getattr(user, "perfil", None)
    return bool(perfil and perfil.es_gestion)


def administra_establecimiento(user) -> bool:
    """Panel «Usuarios, cursos y opciones avanzadas»: Dirección, UTP, el superadministrador y el administrador(a)
    de plataforma del establecimiento (o del sostenedor, cuando entró a uno de sus establecimientos). El administrador
    trabaja como un superadministrador de su propio establecimiento: crea usuarios y les asigna cargos, sin ver otros."""
    if es_gestion(user):
        return True
    perfil = getattr(user, "perfil", None) if user.is_authenticated else None
    if not perfil or perfil.rol not in (Perfil.Rol.ADMIN, Perfil.Rol.ADMIN_SOSTENEDOR):
        return False
    from .tenencia import establecimiento_actual
    return establecimiento_actual() is not None


def _perfil(user):
    return getattr(user, "perfil", None) if user.is_authenticated else None


def ve_todo(user) -> bool:
    if es_gestion(user):
        return True
    perfil = _perfil(user)
    return bool(perfil and perfil.ve_todo)


def gestiona_convivencia(user) -> bool:
    return puede(user, "convivencia")


def es_solo_lectura(user) -> bool:
    perfil = _perfil(user)
    return bool(perfil and perfil.rol == Perfil.Rol.SOSTENEDOR and not user.is_superuser)


def rol_de(user) -> str:
    perfil = getattr(user, "perfil", None)
    if perfil:
        return perfil.rol
    return Perfil.Rol.DIRECTOR if user.is_superuser else Perfil.Rol.PROFESOR


def es_superadmin(user) -> bool:
    perfil = _perfil(user)
    return bool(perfil and perfil.rol == Perfil.Rol.SUPERADMIN)


def usuarios_establecimiento(activos=True):
    """Usuarios del establecimiento actual (para elegir profesores, jefaturas, etc.)."""
    from django.contrib.auth.models import User

    from .tenencia import establecimiento_actual

    qs = User.objects.all()
    if activos:
        qs = qs.filter(is_active=True)
    est = establecimiento_actual()
    if est is not None:
        qs = qs.filter(perfil__establecimiento=est)
    return qs.order_by("first_name", "last_name")


def cursos_visibles(user):
    if ve_todo(user):
        return Curso.objects.all()
    return Curso.objects.filter(Q(asignaturas_curso__profesor=user) | Q(profesor_jefe=user)).distinct()


def asignaturas_curso_visibles(user):
    qs = AsignaturaCurso.objects.select_related("curso__nivel", "asignatura", "profesor")
    if ve_todo(user):
        return qs
    return qs.filter(Q(profesor=user) | Q(curso__profesor_jefe=user))


def estudiantes_visibles(user):
    if ve_todo(user):
        return Estudiante.objects.all()
    return Estudiante.objects.filter(curso__in=cursos_visibles(user))


def puede_ver_curso(user, curso) -> bool:
    return cursos_visibles(user).filter(pk=curso.pk).exists()


def puede_ver_asignatura_curso(user, ac) -> bool:
    return puede(user, "notas_ver_todas") or ac.profesor_id == user.id or ac.curso.profesor_jefe_id == user.id


def puede_editar_notas(user, ac) -> bool:
    from .models import CierreAnio

    if CierreAnio.esta_cerrado(ac.curso.anio):
        return False  # año escolar cerrado: actas y certificados quedan fijos
    return puede(user, "notas_editar_todas") or ac.profesor_id == user.id


def puede_ver_informe_curso(user, curso) -> bool:
    """Informes completos del curso (todas las asignaturas): gestión o profesor jefe."""
    return puede(user, "informes_todos") or curso.profesor_jefe_id == user.id


def puede_ver_libro_curso(user, curso) -> bool:
    """Libro del curso (asistencia diaria y clases del mes): quien ve los libros de todos los cursos, quien ve sus
    informes completos o su profesor(a) jefe. No depende de tener contratada la herramienta de notas."""
    return puede(user, "notas_ver_todas") or puede_ver_informe_curso(user, curso)


def puede_solicitar_cambio(user, estudiante) -> bool:
    """Profesor(a) jefe del curso, Inspectoría y Convivencia (Dirección y UTP editan directamente)."""
    if puede(user, "estudiantes_editar"):
        return False
    if gestiona_convivencia(user) or puede(user, "contacto_editar"):
        return True
    return estudiante.curso_id is not None and estudiante.curso.profesor_jefe_id == user.id


def puede_editar_contacto(user) -> bool:
    """Inspectoría y Convivencia actualizan teléfonos, dirección y apoderado directamente."""
    return puede(user, "contacto_editar") and not es_solo_lectura(user)


def puede_anotar(user, estudiante) -> bool:
    return not es_solo_lectura(user) and puede_ver_estudiante(user, estudiante)


def puede_eliminar_anotacion(user, anotacion) -> bool:
    """Quien la escribió puede borrarla mientras no haya sido derivada a Convivencia ni activado un protocolo: desde
    ese momento es parte de un procedimiento y solo la elimina quien tiene la tarea «anotaciones_eliminar»."""
    if es_solo_lectura(user):
        return False
    if puede(user, "anotaciones_eliminar"):
        return True
    return anotacion.autor_id == user.id and not anotacion.derivada and not anotacion.protocolo


def ve_datos_sensibles(user, estudiante) -> bool:
    """Derivaciones, protocolos, redes externas y entrevistas: solo Dirección, UTP, Inspectoría,
    Convivencia y el profesor(a) jefe del curso del estudiante."""
    if not user.is_authenticated:
        return False
    if puede(user, "datos_sensibles"):
        return True
    return bool(estudiante.curso_id and estudiante.curso.profesor_jefe_id == user.id)


def puede_registrar_entrevista(user, estudiante) -> bool:
    return ve_datos_sensibles(user, estudiante) and not es_solo_lectura(user)


def puede_editar_entrevista(user, entrevista) -> bool:
    return puede(user, "datos_sensibles") or (entrevista.entrevistador_id == user.id
                                         and ve_datos_sensibles(user, entrevista.estudiante))


def puede_ver_estudiante(user, estudiante) -> bool:
    return estudiantes_visibles(user).filter(pk=estudiante.pk).exists()


def solo_gestion(vista):
    @wraps(vista)
    def envoltura(request, *args, **kwargs):
        if not es_gestion(request.user):
            raise PermissionDenied("Solo Dirección y UTP pueden realizar esta acción.")
        return vista(request, *args, **kwargs)

    return envoltura


def requiere(tarea):
    """Decorador: la vista exige una tarea del catálogo (y no ser de solo lectura en peticiones POST)."""
    def decorador(vista):
        @wraps(vista)
        def envoltura(request, *args, **kwargs):
            if not puede(request.user, tarea) or (request.method == "POST" and es_solo_lectura(request.user)):
                raise PermissionDenied("Su cargo no tiene habilitada esta tarea.")
            return vista(request, *args, **kwargs)

        return envoltura

    return decorador


def exigir(condicion: bool):
    if not condicion:
        raise PermissionDenied("No tiene acceso a esta información.")


def puede_ver_funcionarios(user) -> bool:
    return puede(user, "funcionarios")


# ------------------------------------------------------------------ Ficha familiar

def _hace_clases_en(user, curso_id) -> bool:
    return AsignaturaCurso.objects.filter(curso_id=curso_id, profesor=user).exists()


def puede_ver_familia(user, estudiante) -> bool:
    """Contactos de la familia y quién puede retirar: equipo con la tarea «familia_ver», el profesor(a) jefe y los
    profesores que hacen clases en el curso. El sostenedor no la ve (solo lo necesario, Ley 21.719)."""
    if not user.is_authenticated or es_solo_lectura(user):
        return False
    if puede(user, "familia_ver") or puede(user, "familia_editar"):
        return True
    if not estudiante.curso_id:
        return False
    return estudiante.curso.profesor_jefe_id == user.id or _hace_clases_en(user, estudiante.curso_id)


def puede_editar_familia(user, estudiante) -> bool:
    """Ingresan y modifican: el profesor(a) jefe del curso y quienes tienen la tarea «familia_editar»
    (por defecto Dirección, UTP, Inspectoría, Convivencia y Secretaría)."""
    if not user.is_authenticated or es_solo_lectura(user):
        return False
    if puede(user, "familia_editar"):
        return True
    return bool(estudiante.curso_id and estudiante.curso.profesor_jefe_id == user.id)
