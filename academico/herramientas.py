"""Las seis herramientas de Pupitre, que se pueden contratar y presentar por separado.

Todas comparten la base común (establecimiento, cursos, estudiantes, funcionarios, cuentas, cargos, importación
de estudiantes, solicitudes, protección de datos). Cada herramienta agrupa uno o más módulos; el
superadministrador activa en cada establecimiento los módulos de las herramientas contratadas.

Una instalación también puede limitarse a algunas herramientas (variable PUPITRE_HERRAMIENTAS, por ejemplo
«notas» para el instalable de notas e informes), y una demostración puede abrirse mostrando una sola herramienta.

Propiedad de Javier Álvarez Flores.
"""
import re
from collections import OrderedDict
from contextvars import ContextVar

from django.conf import settings

HERRAMIENTAS = OrderedDict([
    ("libro", {
        "nombre": "Libro de clases digital", "icono": "bi-journal-bookmark",
        "descripcion": "Asistencia, leccionario, firma, planificación de clases y registro de actividades lectivas.",
        "incluye": ["Asistencia diaria y mensual", "Leccionario y firma de clases", "Planificación de clases con OA",
                    "Registro de actividades lectivas (JEC / sin JEC)",
                    "Complementos: EPJA y escuelas rurales multigrado"],
        "modulos": ["libro"]}),
    ("notas", {
        "nombre": "Notas e informes", "icono": "bi-file-earmark-text",
        "descripcion": "Libro de notas, informes parciales, finales y de personalidad, actas, certificados y evaluaciones atrasadas.",
        "incluye": ["Libro de notas con promedios automáticos", "Informes de calificaciones y certificados en PDF",
                    "Informe de desarrollo personal y social (personalidad) con conceptos",
                    "Actas finales y promoción (Decreto 67/2018)", "Evaluaciones atrasadas y recuperación",
                    "Alertas de bajo rendimiento"],
        "modulos": ["notas"]}),
    ("convivencia", {
        "nombre": "Convivencia escolar", "icono": "bi-journal-text",
        "descripcion": "Anotaciones, derivaciones, entrevistas, redes de apoyo, protocolos y reglamento.",
        "incluye": ["Anotaciones y derivaciones", "Entrevistas con PDF para firmar", "Redes externas de apoyo",
                    "Protocolos, reglamento interno y PGCE", "Seguimiento de estudiantes en riesgo"],
        "modulos": ["convivencia", "protocolos"]}),
    ("pie", {
        "nombre": "PIE e inclusión", "icono": "bi-puzzle",
        "descripcion": "Programa de Integración: estudiantes, informe de avance, PACI y horas de profesionales.",
        "incluye": ["Estudiantes PIE y diagnósticos", "Informe de avance PIE", "PACI (Decreto 83)",
                    "Horas de profesionales PIE (DS 170)"],
        "modulos": ["pie"]}),
    ("utp", {
        "nombre": "Gestión UTP y curricular", "icono": "bi-diagram-3",
        "descripcion": "Currículum y OA, objetivo de clase con rúbrica, ensayos, animaciones 3D, horarios y resultados.",
        "incluye": ["Currículum nacional y cobertura de OA", "Objetivo de clase con rúbrica de la Evaluación Docente",
                    "Ensayos SIMCE, DIA y PAES", "Animaciones 3D ligadas a OA", "Horarios y resultados",
                    "Acompañamiento al aula: pautas de observación y retroalimentación"],
        "modulos": ["utp"]}),
    ("directiva", {
        "nombre": "Gestión directiva", "icono": "bi-briefcase",
        "descripcion": "PME y SEP, dotación y personal, asistencia del personal, calendario, avisos e inventario.",
        "incluye": ["PME / SEP y revisión del PME", "Fichas de funcionarios y dotación",
                    "Asistencia del personal", "Calendario institucional, asistente y avisos",
                    "Acompañamiento al aula: observación de clases y retroalimentación a docentes",
                    "Secretaría: oficios, memorándums, actas, reuniones y entrevistas con número correlativo",
                    "Avisos a apoderados por correo y WhatsApp (alertas automáticas y recordatorios)",
                    "Estudiantes prioritarios y preferentes",
                    "Inventario de materiales: stock mínimo con alertas, préstamos, solicitudes y compras del PME"],
        "modulos": ["funcionarios", "asistencia_personal", "sep", "revision_pme", "asistente", "inventario"]}),
])

# Módulo → herramienta a la que pertenece
HERRAMIENTA_DE_MODULO = {m: h for h, d in HERRAMIENTAS.items() for m in d["modulos"]}

# Rutas de cada módulo. Se revisan en orden: gana la primera que calce. Una ruta con varios módulos se abre si
# el establecimiento tiene cualquiera de ellos. Lo que no aparece aquí es parte de la base común.
RUTAS = [(re.compile(patron), modulos) for patron, modulos in [
    (r"^/informes/pie/", ("pie",)),
    (r"^/notas/\d+/(clases|asistente)/", ("libro",)),
    (r"^/notas/\d+/(objetivo|evaluacion-unidad)/", ("utp",)),
    (r"^/(notas|evaluaciones|evaluaciones-atrasadas|informes)/", ("notas",)),
    (r"^/(importar|plantillas)/notas/", ("notas",)),
    (r"^/(libro|clases|actividades-lectivas|epja)/", ("libro",)),
    (r"^/(pie|paci)/", ("pie",)),
    (r"^/(curriculum|ensayos|horarios|resultados)/", ("utp",)),
    (r"^/convivencia/documentos/", ("protocolos",)),
    (r"^/(convivencia|anotaciones|entrevistas|redes)/", ("convivencia",)),
    (r"^/estudiantes/\d+/(anotacion|redes|entrevistas)/", ("convivencia",)),
    (r"^/(importar|plantillas)/anotaciones/", ("convivencia",)),
    (r"^/seguimiento/", ("convivencia", "pie")),
    (r"^/alertas/", ("notas", "libro")),
    (r"^/prioritarios/", ("sep",)),
    (r"^/(funcionarios|personal)/", ("funcionarios",)),
    (r"^/asistencia-personal/", ("asistencia_personal",)),
    (r"^/pme/revision/", ("revision_pme",)),
    (r"^/pme/", ("sep",)),
    (r"^/(asistente|calendario)/", ("asistente",)),
    (r"^/acompanamiento/", ("utp", "funcionarios", "asistencia_personal", "sep", "revision_pme", "asistente")),
    (r"^/inventario/", ("inventario",)),
    (r"^/documentos/", ("funcionarios", "asistencia_personal", "sep", "revision_pme", "asistente", "inventario")),
    (r"^/apoderados/", ("asistente", "notas", "libro", "convivencia")),
]]


def modulos_de_ruta(ruta):
    """Módulos que habilitan la ruta (basta uno), o None si la ruta es de la base común."""
    for patron, modulos in RUTAS:
        if patron.match(ruta):
            return modulos
    return None


# Herramienta elegida al abrir una demostración «de una sola herramienta» (se fija por petición).
_demo: ContextVar = ContextVar("herramienta_demo", default=None)


def fijar_demo(codigo):
    return _demo.set(codigo if codigo in HERRAMIENTAS else None)


def restaurar_demo(token):
    _demo.reset(token)


def de_la_instalacion():
    """Herramientas que ofrece esta instalación (PUPITRE_HERRAMIENTAS; vacía = todas)."""
    elegidas = [h for h in getattr(settings, "PUPITRE_HERRAMIENTAS", []) if h in HERRAMIENTAS]
    return elegidas or list(HERRAMIENTAS)


def visibles():
    """Herramientas que se pueden usar en esta petición: las de la instalación, o la de la demostración."""
    demo = _demo.get()
    return [demo] if demo else de_la_instalacion()


def modulo_permitido(codigo):
    """¿La instalación (o la demostración en curso) ofrece el módulo? Los módulos sin herramienta no se limitan."""
    herramienta = HERRAMIENTA_DE_MODULO.get(codigo)
    return herramienta is None or herramienta in visibles()


def activas(est):
    """Herramientas con al menos un módulo activo en el establecimiento."""
    if est is None or not est.pk:
        return visibles()
    return [h for h in visibles() if any(est.tiene_modulo(m) for m in HERRAMIENTAS[h]["modulos"])]


def nombre_edicion():
    """Nombre del producto: «Pupitre» completo, o «Pupitre · <herramienta>» si la instalación es de una sola."""
    propias = visibles()
    if len(propias) == 1:
        return HERRAMIENTAS[propias[0]]["nombre"]
    return ""


def catalogo(disponibles):
    """[(herramienta, datos, [(módulo, nombre)])] para el formulario del superadministrador."""
    nombres = {m[0]: m[1] for m in disponibles}
    salida = []
    for codigo in de_la_instalacion():
        datos = HERRAMIENTAS[codigo]
        mods = [(m, nombres[m]) for m in datos["modulos"] if m in nombres]
        if mods:
            salida.append((codigo, datos, mods))
    return salida
