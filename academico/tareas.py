"""Catálogo de tareas por cargo: quién puede hacer qué en cada establecimiento.

Cada tarea trae los cargos autorizados por defecto. El superadministrador (y la administración del establecimiento,
dentro de los módulos activos) puede cambiar qué cargos tienen cada tarea; se guarda en
Establecimiento.permisos_tareas = {tarea: [cargos]}.
"""
from collections import OrderedDict

D, U, I, C = "DIRECTOR", "UTP", "INSPECTOR", "CONVIVENCIA"
O, PS, PIE, SEP, CI, SE = "ORIENTADOR", "DUPLA", "PIE", "SEP", "CICLO", "SECRETARIA"
A, P, E = "ADMIN", "PROFESOR", "EDUCADORA"
INV = "INVENTARIO"
S, AS = "SOSTENEDOR", "ADMIN_SOSTENEDOR"  # cargos del sostenedor (el sostenedor solo consulta)

# Columnas de la matriz de permisos (cargos de un establecimiento), con su nombre corto
CARGOS = [(D, "Director(a)"), (U, "UTP"), (I, "Inspector(a)"), (C, "Convivencia"), (O, "Orientación"),
          (PS, "Equipo psicosocial"), (PIE, "PIE"), (SEP, "Encargado SEP"), (CI, "Coord. de ciclo"),
          (SE, "Secretaría"), (INV, "Inventario"), (A, "Administrador"), (P, "Profesor(a)"), (E, "Educador(a) párvulos")]

DIRECTIVA = ("funcionarios", "asistencia_personal", "sep", "revision_pme", "asistente", "inventario")  # módulos de Gestión directiva

# área → [(código, descripción, cargos por defecto, módulo requerido: código, tupla (basta uno) o None = base común)]
AREAS = OrderedDict([
    ("Pedagógica", [
        ("notas_ver_todas", "Ver notas, libros de clases y horarios de todos los cursos", [D, U, I, O, PIE, CI, S, AS], ("libro", "notas", "utp")),
        ("notas_editar_todas", "Ingresar y corregir notas de cualquier asignatura", [D, U], "notas"),
        ("evaluaciones_pendientes", "Evaluaciones atrasadas de todos los cursos: motivo (ausencia, licencia) y recuperación", [D, U], "notas"),
        ("plan_estudios", "Plan de estudios: asignaturas, carga horaria y profesores de cada curso", [D, U], None),
        ("epja_activar", "Módulo EPJA (educación de personas jóvenes y adultas): verlo, activarlo o desactivarlo y crear sus cursos", [A], "libro"),
        ("curriculum_editar", "Currículum: agregar o importar OA propios", [U], "utp"),
        ("horarios_editar", "Armar y editar horarios", [D, U], "utp"),
        ("ensayos", "Ensayos SIMCE, DIA y PAES (crear, imprimir, analizar y material de apoyo)", [U], "utp"),
        ("resultados_ver", "Resultados SIMCE oficiales", [D, U, CI, S, AS], "utp"),
        ("cierre_anio", "Cerrar el año escolar: las notas del año ya no se modifican y actas y certificados quedan fijos", [D, U], "notas"),
        ("importar_excel", "Importar planillas Excel (estudiantes, notas, OA, horarios)", [U], None),
    ]),
    ("Estudiantes", [
        ("informes_todos", "Informes y certificados de todos los cursos", [D, U, I, O, PIE, CI, SE, S, AS], "notas"),
        ("estudiantes_editar", "Matrícula: crear y editar fichas de estudiantes", [D, U, SE], None),
        ("familia_editar", "Ficha familiar: ingresar y modificar padres, apoderados, tutores y contactos (el profesor(a) jefe la tiene en su curso)", [D, U, I, C, SE], None),
        ("familia_ver", "Ficha familiar: ver contactos y quién puede retirar al estudiante (los profesores la ven en sus cursos)", [D, U, I, C, O, PS, PIE, SE], None),
        ("contacto_editar", "Editar datos de contacto de estudiantes y apoderados", [I, C, O, PS, SE], None),
        ("datos_sensibles", "Ver datos sensibles y registrar entrevistas", [D, U, I, C, O, PS, PIE], None),
        ("solicitudes_resolver", "Resolver solicitudes de cambio de datos", [D, U, SE], None),
        ("pie", "Programa de Integración (PIE): estudiantes, diagnósticos y apoyos", [D, U, PIE], "pie"),
        ("informe_personalidad", "Informe de desarrollo personal y social (personalidad): completar en cualquier curso (el profesor(a) jefe lo completa en su curso)", [D, U], "notas"),
        ("informe_pie", "Informe de avance PIE: completar y descargar (el profesor(a) jefe lo tiene en su curso)", [D, U, PIE], "pie"),
        ("prioritarios", "Estudiantes prioritarios y preferentes (SEP)", [D, SEP], "sep"),
    ]),
    ("Convivencia y apoyo", [
        ("protocolos_ver", "Consultar protocolos, reglamentos y formatos de convivencia", [D, U, I, C, O, PS, PIE, CI, SE, INV, A, P, E, S, AS], "protocolos"),
        ("convivencia", "Convivencia: casos, protocolos, derivaciones y formatos", [D, I, C, O, PS], "convivencia"),
        ("anotaciones_eliminar", "Eliminar anotaciones registradas por otras personas", [D, I, C], "convivencia"),
        ("seguimiento", "Seguimiento de estudiantes en riesgo (orientación y equipo psicosocial)", [D, U, C, O, PS, PIE], ("convivencia", "pie")),
        ("alertas_todas", "Alertas académicas y de asistencia de todos los cursos", [D, U, I, C, O, PS, PIE, CI], ("notas", "libro")),
    ]),
    ("Gestión directiva", [
        ("actividades_lectivas", "Registro de actividades lectivas: duración del año (con o sin JEC), jornadas de evaluación y evidencias", [D, U, I, S, AS], "libro"),
        ("apoderados_configurar", "Avisos a apoderados: canales (correo y WhatsApp), alertas automáticas y sus textos", [D, U], ("asistente", "notas", "libro", "convivencia")),
        ("apoderados_enviar", "Avisos a apoderados: enviar avisos y recordatorios a cualquier curso y ver el registro de envíos (el profesor(a) jefe, a su curso)", [D, U, I, C], ("asistente", "notas", "libro", "convivencia")),
        ("calendario_institucional", "Publicar eventos del establecimiento y ver el calendario completo", [D, U, I], "asistente"),
        ("pme_sep", "PME / SEP: acciones, gastos y rendición", [D, U, SEP, S], "sep"),
        ("pme_revision", "Revisión del PME (PEI, Marco para la Buena Dirección)", [D, U, SEP, S, AS], "revision_pme"),
        ("asistencia_personal", "Asistencia del personal", [D, I, SE, S], "asistencia_personal"),
        ("acompanamiento_aula", "Acompañamiento al aula: observar clases con pautas (inicio, desarrollo y cierre), retroalimentar a los docentes y ver su historial (Director/a y UTP ven todas)", [D, U, CI], ("utp", "funcionarios", "asistencia_personal", "sep", "revision_pme", "asistente")),
        ("inventario", "Inventario: materiales y stock mínimo, entregas y préstamos, solicitudes y compras (también las del PME)", [D, INV], "inventario"),
        ("inventario_aprobar", "Inventario: aprobar o rechazar solicitudes de compra de materiales", [D], "inventario"),
        ("inventario_ver", "Inventario: consultar materiales, préstamos y compras (sin registrar)", [U, I, SEP, SE, S, AS], "inventario"),
        ("documentos_oficiales", "Documentos oficiales con número correlativo: oficios, memorándums, actas, actas de reunión y entrevistas", [D, U, I, SE], DIRECTIVA),
        ("funcionarios", "Fichas de funcionarios", [D, SE, S, AS], "funcionarios"),
        ("personal", "Gestión de personal (dotación y horas)", [D, S, AS], "funcionarios"),
        ("uso_plataforma", "Uso de la plataforma: quiénes ingresan y qué herramientas usan (cada cargo ve su nivel y los inferiores)", [D, U, A, AS], None),
    ]),
    ("Protección de datos", [
        ("proteccion_datos", "Protección de datos: solicitudes de derechos, incidentes, conservación, documentos y descarga de todos los datos de un estudiante", [D, A, S, AS], None),
        ("auditoria", "Bitácora de accesos (quién ingresó, consultó, cambió o descargó información) y alertas de accesos inusuales", [D, A, S, AS], None),
        ("consentimientos", "Registrar autorizaciones de los apoderados (uso de imagen, publicaciones, actividades externas)", [D, U, I, C, SE], None),
    ]),
    ("Técnica", [
        ("configuracion", "Configuración del establecimiento y permisos por cargo", [A, D, AS], None),
        ("cuentas_usuarios", "Cuentas de los funcionarios: editar fichas, activar o desactivar y restablecer contraseñas", [A, AS], None),
        ("comentarios", "Comentarios y sugerencias de los usuarios", [A, D, AS], None),
        ("respaldos", "Respaldos de la base de datos (instalación local)", [A, AS], None),
    ]),
])
TAREAS = {codigo: {"nombre": nombre, "roles": roles, "modulo": modulo, "area": area}
          for area, lista in AREAS.items() for codigo, nombre, roles, modulo in lista}

# Rutas que exigen una tarea (se revisa el prefijo más largo). Las de docentes las pasa quien hace clases.
RUTAS = {
    "/ensayos/": "ensayos", "/importar/": "importar_excel", "/resultados/": "resultados_ver",
    "/pie/": "pie", "/prioritarios/": "prioritarios", "/convivencia/documentos/": "protocolos_ver", "/seguimiento/": "seguimiento", "/pme/revision/": "pme_revision", "/pme/": "pme_sep",
    "/configuracion/": "configuracion", "/comentarios/": "comentarios", "/comentarios/enviar/": None,
    "/respaldos/": "respaldos", "/actividades-lectivas/": "actividades_lectivas",
    "/proteccion-datos/": "proteccion_datos", "/proteccion-datos/auditoria/": "auditoria",
    "/documentos/": "documentos_oficiales",
    "/acompanamiento/": "acompanamiento_aula", "/acompanamiento/mias/": None,
}
RUTAS_DOCENTE = {"/cursos/": "notas_ver_todas", "/notas/": "notas_ver_todas", "/libro/": "notas_ver_todas",
                 "/clases/": "notas_ver_todas", "/evaluaciones/": "notas_ver_todas", "/horarios/": "notas_ver_todas",
                 "/informes/": "informes_todos", "/informes/pie/": "informe_pie"}


# Tareas fijas: no aparecen en la matriz de tareas por cargo (no se pueden traspasar a otros cargos)
FIJAS = {"epja_activar"}  # el módulo EPJA lo ven y activan solo el administrador y el superadministrador


def roles_de(est, codigo):
    if codigo in FIJAS:
        return TAREAS[codigo]["roles"]
    guardado = (getattr(est, "permisos_tareas", None) or {}).get(codigo)
    return guardado if guardado is not None else TAREAS[codigo]["roles"]


def puede(user, codigo, est=None):
    """¿El usuario tiene la tarea en el establecimiento actual?"""
    if not user or not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    perfil = getattr(user, "perfil", None)
    if not perfil:
        return False
    if perfil.rol == "SUPERADMIN":
        return True
    if est is None:
        from .models import Establecimiento
        est = Establecimiento.actual()
    tarea = TAREAS[codigo]
    if tarea["modulo"] and est is not None and est.pk and not est.tiene_alguno(tarea["modulo"]):
        return False
    return perfil.rol in roles_de(est, codigo)


def es_docente(user):
    """Hace clases (es profesor de alguna asignatura o profesor jefe)."""
    from .models import AsignaturaCurso, Curso

    perfil = getattr(user, "perfil", None)
    if perfil and perfil.es_docente:
        return True
    return AsignaturaCurso.objects.filter(profesor=user).exists() or Curso.objects.filter(profesor_jefe=user).exists()


def tarea_de_ruta(ruta):
    """(tarea, solo_docente) que exige la ruta, o (None, False)."""
    mejor = None
    for tabla, docente in ((RUTAS, False), (RUTAS_DOCENTE, True)):
        for prefijo, tarea in tabla.items():
            if ruta.startswith(prefijo) and (mejor is None or len(prefijo) > len(mejor[0])):
                mejor = (prefijo, tarea, docente)
    return (mejor[1], mejor[2]) if mejor else (None, False)


def matriz(est):
    """Áreas con sus filas (tarea, nombre, módulo activo, {cargo: marcado}) para la vista de permisos."""
    salida = []
    for area, lista in AREAS.items():
        filas = []
        for codigo, nombre, _, modulo in lista:
            if codigo in FIJAS:
                continue
            roles = roles_de(est, codigo)
            activo = not modulo or not est or not est.pk or est.tiene_alguno(modulo)
            filas.append({"codigo": codigo, "nombre": nombre, "activo": activo,
                          "celdas": [(c, c in roles) for c, _ in CARGOS]})
        salida.append({"area": area, "filas": filas})
    return salida


def guardar_matriz(est, datos):
    """datos: QueryDict con casillas «t__<tarea>__<cargo>». Guarda solo lo que difiere de lo por defecto."""
    nuevos = {}
    cargos = [c for c, _ in CARGOS]
    for codigo, tarea in TAREAS.items():
        if codigo in FIJAS:
            continue
        marcados = [c for c in cargos if datos.get(f"t__{codigo}__{c}")]
        # los cargos del sostenedor no están en la matriz: se conservan como estaban
        fuera = [r for r in roles_de(est, codigo) if r not in cargos]
        elegido = marcados + fuera
        if sorted(elegido) != sorted(tarea["roles"]):
            nuevos[codigo] = elegido
    est.permisos_tareas = nuevos
    est.save(update_fields=["permisos_tareas"])
