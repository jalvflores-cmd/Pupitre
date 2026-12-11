"""Menú lateral del establecimiento y pestañas de cada sección, definidos en un solo lugar.

Las páginas que antes eran entradas sueltas del menú (Funcionarios, Gestión de personal, Asistencia del personal…)
ahora se agrupan en secciones con pestañas («Equipo», «Convivencia», «PME y SEP»…). Las rutas no cambian: cada
pestaña sigue perteneciendo a su herramienta (herramientas.RUTAS) y aparece solo si el usuario puede verla.

Cada entrada: (clave, título, nombre de la ruta, icono, visible(c), activa(p)). `c` es el contexto de la plantilla
(t, mod_*, h, docente, ve_*…) y `p` la ruta pedida.

Propiedad de Javier Álvarez Flores.
"""
from django.urls import reverse


def _t(c, tarea):
    return bool((c.get("t") or {}).get(tarea))


def _h(c, herramienta):
    return bool((c.get("h") or {}).get(herramienta))


def _en(*trozos):
    return lambda p: any(x in p for x in trozos)


def _ve_inventario(c):
    return _t(c, "inventario") or _t(c, "inventario_ver") or _t(c, "inventario_aprobar")


# Secciones con pestañas: clave -> (título, icono, [entradas])
SECCIONES = {
    "asistente": ("Asistente y alertas", "bi-stars", [
        ("asistente", "Pendientes del día", "asistente", "bi-stars",
         lambda c: c.get("mod_asistente"), lambda p: p == "/asistente/"),
        ("alertas", "Alertas de notas y asistencia", "alertas", "bi-bell",
         lambda c: c.get("ve_alertas") and (_h(c, "notas") or _h(c, "libro")), _en("/alertas/")),
    ]),
    "ensayos": ("Ensayos y resultados", "bi-bar-chart-line", [
        ("ensayos", "Ensayos", "ensayos", "bi-ui-checks", lambda c: _t(c, "ensayos"), _en("/ensayos/")),
        ("resultados", "Resultados", "resultados", "bi-bar-chart-line", lambda c: _t(c, "resultados_ver"),
         _en("/resultados/")),
    ]),
    "convivencia": ("Convivencia", "bi-journal-text", [
        ("convivencia", "Anotaciones y entrevistas", "convivencia", "bi-journal-text", lambda c: c.get("mod_convivencia"),
         lambda p: p == "/convivencia/" or "/convivencia/entrevista" in p),
        ("protocolos", "Protocolos y normativa", "convivencia_documentos", "bi-folder2-open",
         lambda c: _t(c, "protocolos_ver"), _en("/convivencia/documentos/")),
        ("seguimiento", "Seguimiento de estudiantes", "seguimiento", "bi-person-heart", lambda c: _t(c, "seguimiento"),
         _en("/seguimiento/")),
    ]),
    "inclusion": ("Inclusión (PIE y PACI)", "bi-puzzle", [
        ("pie", "Programa de Integración", "pie", "bi-puzzle", lambda c: _t(c, "pie"), _en("/pie/")),
        ("paci", "PACI", "paci_lista", "bi-file-earmark-text", lambda c: c.get("ve_paci") and c.get("mod_pie"),
         _en("/paci/")),
    ]),
    "acompanamiento": ("Acompañamiento al aula", "bi-clipboard2-pulse", [
        ("acompanamiento", "Observaciones y retroalimentación", "acompanamiento", "bi-clipboard2-pulse",
         lambda c: _t(c, "acompanamiento_aula"),
         lambda p: p.startswith("/acompanamiento/") and not p.startswith(("/acompanamiento/mias/",
                                                                           "/acompanamiento/pautas/"))),
        ("acompanamiento_pautas", "Pautas", "acompanamiento_pautas", "bi-list-check",
         lambda c: _t(c, "acompanamiento_aula"), _en("/acompanamiento/pautas/")),
        ("acompanamiento_mias", "Mis observaciones de clase", "acompanamiento_mias", "bi-person-video3",
         lambda c: c.get("docente") and _acompanamiento_activo(c), _en("/acompanamiento/mias/")),
    ]),
    "equipo": ("Equipo", "bi-person-vcard", [
        ("funcionarios", "Fichas y horas", "funcionarios", "bi-person-vcard", lambda c: _t(c, "funcionarios"),
         _en("/funcionarios/")),
        ("personal", "Carrera y asignaciones", "personal", "bi-award",
         lambda c: _t(c, "personal") and not c.get("de_sostenedor"), _en("/personal/")),
        ("asistencia_personal", "Asistencia del personal", "asistencia_personal", "bi-person-check",
         lambda c: _t(c, "asistencia_personal"), _en("/asistencia-personal/")),
        ("actividades", "Actividades lectivas", "actividades_lectivas", "bi-calendar2-range",
         lambda c: _t(c, "actividades_lectivas"), _en("/actividades-lectivas/")),
        ("cuentas", "Cuentas y uso", "cuentas", "bi-person-lines-fill",
         lambda c: _t(c, "uso_plataforma") or _t(c, "cuentas_usuarios"), _en("/cuentas/")),
    ]),
    "pme": ("PME y SEP", "bi-clipboard-data", [
        ("pme", "PME / SEP", "pme", "bi-clipboard-data", lambda c: _t(c, "pme_sep"),
         lambda p: "/pme/" in p and "/pme/revision/" not in p),
        ("revision", "Revisión del PME", "pme_revision", "bi-clipboard-check", lambda c: _t(c, "pme_revision"),
         _en("/pme/revision/")),
        ("prioritarios", "Prioritarios y preferentes", "estudiantes_sep", "bi-star", lambda c: _t(c, "prioritarios"),
         _en("/prioritarios/")),
    ]),
    "inventario": ("Inventario", "bi-box-seam", [
        ("inventario", "Materiales y stock", "inventario", "bi-box-seam", _ve_inventario,
         lambda p: p == "/inventario/" or "/inventario/material" in p or "/inventario/importar" in p),
        ("inventario_prestamos", "Entregas y préstamos", "inventario_prestamos", "bi-arrow-left-right",
         _ve_inventario, _en("/inventario/prestamos/")),
        ("inventario_solicitudes", "Solicitudes y compras", "inventario_solicitudes", "bi-cart-check",
         _ve_inventario, _en("/inventario/solicitudes/")),
        ("inventario_pme", "Compras del PME", "inventario_pme", "bi-clipboard-data",
         lambda c: _ve_inventario(c) and c.get("mod_sep"), _en("/inventario/pme/")),
    ]),
}


def _acompanamiento_activo(c):
    return any(c.get(f"mod_{m}") for m in ("utp", "funcionarios", "asistencia_personal", "sep", "revision_pme",
                                            "asistente"))


def _activa_cursos(p):
    return ("/cursos/" in p or "/libro/" in p or "/clases/" in p or "/evaluacion-unidad/" in p
            or ("/notas/" in p and "/asistente/" not in p) or "/evaluaciones/" in p)


def _titulo_cursos(c):
    if c.get("docente") and not c.get("ve_todo"):
        return "Mis cursos"
    if c.get("mod_libro") and not c.get("mod_notas"):
        return "Libro de clases"
    return "Cursos"


def _proteccion(c):
    return _t(c, "proteccion_datos") or _t(c, "auditoria")


# Menú: [(título del grupo o None, [entrada | ("seccion", clave)])]
MENU = [
    (None, [("inicio", "Inicio", "inicio", "bi-house", lambda c: True, lambda p: p == "/")]),
    ("Mi día", [
        ("seccion", "asistente"),
        ("calendario", "Calendario", "calendario", "bi-calendar3", lambda c: c.get("mod_asistente"), _en("/calendario/")),
    ]),
    ("Aula", [
        ("cursos", _titulo_cursos, "cursos", "bi-grid-1x2", lambda c: _t(c, "notas_ver_todas") or c.get("docente"),
         _activa_cursos),
        ("atrasadas", "Evaluaciones atrasadas", "evaluaciones_pendientes", "bi-hourglass-split",
         lambda c: c.get("mod_notas") and (_t(c, "evaluaciones_pendientes") or c.get("docente")),
         _en("/evaluaciones-atrasadas/")),
        ("informes", "Informes", "informes", "bi-file-earmark-text",
         lambda c: _t(c, "informes_todos") or (c.get("mod_notas") and c.get("docente")), _en("/informes/")),
        ("seccion", "acompanamiento"),
        ("epja", "EPJA (jóvenes y adultos)", "epja", "bi-mortarboard", lambda c: c.get("ve_epja"), _en("/epja/")),
    ]),
    ("Currículum", [
        ("curriculum", "Currículum (OA)", "curriculum", "bi-diagram-3",
         lambda c: (c.get("mod_utp") and (_t(c, "notas_ver_todas") or c.get("docente"))) or _t(c, "curriculum_editar"),
         _en("/curriculum/")),
        ("horarios", "Horarios", "horarios", "bi-calendar-week",
         lambda c: c.get("mod_utp") and (_t(c, "notas_ver_todas") or c.get("docente")), _en("/horarios/")),
        ("seccion", "ensayos"),
    ]),
    ("Estudiantes", [
        ("estudiantes", "Estudiantes", "estudiantes", "bi-people", lambda c: True, _en("/estudiantes/")),
        ("seccion", "convivencia"),
        ("seccion", "inclusion"),
    ]),
    ("Gestión", [
        ("seccion", "equipo"),
        ("seccion", "pme"),
        ("seccion", "inventario"),
        ("avisos", "Avisos a apoderados", "avisos_apoderados", "bi-send", lambda c: c.get("ve_avisos_apoderados"),
         _en("/apoderados/")),
        ("documentos", "Documentos oficiales", "documentos", "bi-archive", lambda c: _t(c, "documentos_oficiales"),
         lambda p: p.startswith("/documentos/")),
        ("solicitudes", "Solicitudes", "solicitudes", "bi-inbox",
         lambda c: (_t(c, "solicitudes_resolver") or c.get("es_profesor_jefe") or c.get("puede_editar_contacto")
                    or c.get("gestiona_convivencia")), _en("/solicitudes/")),
    ]),
    ("Administración", [
        ("configuracion", "Configuración y permisos", "configuracion", "bi-gear", lambda c: _t(c, "configuracion"),
         _en("/configuracion/")),
        ("importar", "Importar Excel", "importar", "bi-cloud-arrow-up", lambda c: _t(c, "importar_excel"),
         _en("/importar/")),
        ("proteccion", "Protección de datos", "proteccion_datos", "bi-shield-lock", _proteccion,
         _en("/proteccion-datos/")),
        ("respaldos", "Respaldos", "respaldos", "bi-shield-check", lambda c: c.get("respaldos_disponibles"),
         _en("/respaldos/")),
        ("comentarios", "Comentarios", "comentarios", "bi-chat-square-heart", lambda c: _t(c, "comentarios"),
         _en("/comentarios/")),
    ]),
]

BADGES = {"asistente": "n_avisos", "solicitudes": "solicitudes_pendientes", "acompanamiento_mias": "obs_nuevas"}


def _vale(c, entrada):
    try:
        return bool(entrada[4](c))
    except Exception:  # una condición mal evaluada nunca debe romper el menú
        return False


def _url(c, clave, nombre):
    if clave == "proteccion" and not _t(c, "proteccion_datos"):
        return reverse("bitacora")
    return reverse(nombre)


def _enlace(c, p, entrada):
    clave, titulo, nombre, icono, _, activa = entrada
    titulo = titulo(c) if callable(titulo) else titulo
    if clave == "proteccion" and not _t(c, "proteccion_datos"):
        titulo, icono = "Bitácora de accesos", "bi-eye"
    return {"clave": clave, "titulo": titulo, "url": _url(c, clave, nombre), "icono": icono,
            "activa": bool(activa(p)), "badge": c.get(BADGES.get(clave, ""), "") or ""}


def pestanas_de(c, clave):
    """Pestañas visibles de una sección."""
    p = c.get("request").path if c.get("request") else ""
    return [_enlace(c, p, e) for e in SECCIONES[clave][2] if _vale(c, e)]


def menu(c):
    """Grupos del menú con sus enlaces visibles. Una sección con una sola pestaña visible se muestra con el nombre
    de esa página; con varias, con el nombre de la sección y entra por la primera."""
    p = c.get("request").path if c.get("request") else ""
    grupos = []
    for titulo, entradas in MENU:
        enlaces = []
        for e in entradas:
            if e[0] == "seccion":
                nombre, icono, _ = SECCIONES[e[1]]
                pestanas = pestanas_de(c, e[1])
                if not pestanas:
                    continue
                if len(pestanas) == 1:
                    enlaces.append(pestanas[0])
                    continue
                badge = next((x["badge"] for x in pestanas if x["badge"]), "")
                enlaces.append({"clave": e[1], "titulo": nombre, "url": pestanas[0]["url"], "icono": icono,
                                "activa": any(x["activa"] for x in pestanas), "badge": badge})
            elif _vale(c, e):
                enlaces.append(_enlace(c, p, e))
        if enlaces:
            grupos.append({"titulo": titulo, "clave": (titulo or "inicio").lower().replace(" ", "-"),
                           "enlaces": enlaces})
    return grupos


def seccion_actual(c):
    """(título, pestañas) de la sección de la página actual, si tiene dos o más pestañas visibles."""
    for clave, (titulo, icono, _) in SECCIONES.items():
        pestanas = pestanas_de(c, clave)
        if len(pestanas) > 1 and any(x["activa"] for x in pestanas):
            return {"titulo": titulo, "icono": icono, "pestanas": pestanas}
    return None
