"""Plan de estudios oficial de Enseñanza Básica (Decretos 2960/2012 y 628/2016), horas semanales con JEC."""
import re

from .models import Asignatura, AsignaturaCurso, Religion

PLAN = {
    "1-4": [("Lenguaje y Comunicación", 8), ("Inglés", 2), ("Matemática", 6),
            ("Historia, Geografía y Cs. Sociales", 3), ("Ciencias Naturales", 3), ("Artes Visuales", 2),
            ("Música", 2), ("Educación Física y Salud", 4), ("Tecnología", 1), ("Orientación", 0.5),
            ("Religión Católica", 2), ("Religión Evangélica", 2)],
    "5-6": [("Lenguaje y Comunicación", 6), ("Inglés", 3), ("Matemática", 6),
            ("Historia, Geografía y Cs. Sociales", 4), ("Ciencias Naturales", 4), ("Artes Visuales", 1.5),
            ("Música", 1.5), ("Educación Física y Salud", 2), ("Tecnología", 1), ("Orientación", 1),
            ("Religión Católica", 2), ("Religión Evangélica", 2)],
    "7-8": [("Lengua y Literatura", 6), ("Inglés", 3), ("Matemática", 6),
            ("Historia, Geografía y Cs. Sociales", 4), ("Ciencias Naturales", 4), ("Artes Visuales", 1.5),
            ("Música", 1.5), ("Educación Física y Salud", 2), ("Tecnología", 1), ("Orientación", 1),
            ("Religión Católica", 2), ("Religión Evangélica", 2)],
}
ORDEN = ["Lenguaje y Comunicación", "Lengua y Literatura", "Inglés", "Matemática",
         "Historia, Geografía y Cs. Sociales", "Ciencias Naturales", "Artes Visuales", "Música",
         "Educación Física y Salud", "Tecnología", "Orientación", "Religión Católica", "Religión Evangélica"]
ORDEN_MEDIA = ORDEN + ["Educación Ciudadana", "Filosofía", "Ciencias para la Ciudadanía"]
CREDOS = {"Religión Católica": Religion.CATOLICA, "Religión Evangélica": Religion.EVANGELICA}


def asegurar_catalogo():
    """Crea las asignaturas oficiales que falten (no modifica las existentes). Devuelve {nombre: Asignatura}."""
    asignaturas = {}
    for i, nombre in enumerate(ORDEN):
        asignaturas[nombre], _ = Asignatura.objects.get_or_create(nombre=nombre, defaults={
            "orden": i, "incide_en_promedio": nombre != "Orientación" and nombre not in CREDOS,
            "con_concepto": nombre == "Orientación", "religion": CREDOS.get(nombre, "")})
    return asignaturas


def grado_basica(curso):
    m = re.match(r"^\s*([1-8])\s*°?\s*(año\s+)?b[aá]sico", curso.nivel.nombre, re.IGNORECASE)
    return int(m.group(1)) if m else None


DECRETO_PARVULARIA = "Decreto Supremo N° 481 de 2018 (Bases Curriculares de la Educación Parvularia)"


def es_parvularia(curso):
    from .curriculo import GRADO_PARVULARIA, grado_de_curso

    return grado_de_curso(curso) == GRADO_PARVULARIA


def nucleos_parvularia():
    """Los 8 núcleos de aprendizaje de las Bases Curriculares como «asignaturas» del establecimiento (evaluación
    con conceptos, sin promedio). Crea las que falten y no modifica las existentes. Devuelve la lista en orden."""
    from .curriculo import NUCLEOS

    lista = []
    for i, (nombre, _, _) in enumerate(NUCLEOS.values()):
        a, _ = Asignatura.objects.get_or_create(nombre=nombre, defaults={
            "orden": i, "incide_en_promedio": False, "con_concepto": True})
        lista.append(a)
    return lista


def aplicar_plan_parvularia(curso):
    agregadas = 0
    for asignatura in nucleos_parvularia():
        _, creada = AsignaturaCurso.objects.get_or_create(curso=curso, asignatura=asignatura)
        agregadas += creada
    return agregadas


def aplicar_plan(curso, asignaturas=None):
    """Agrega al curso las asignaturas del plan oficial que le falten. Devuelve cuántas agregó (None si no aplica)."""
    if es_parvularia(curso):
        return aplicar_plan_parvularia(curso)
    if curso.es_epja:
        return aplicar_plan_epja(curso)
    grado = grado_basica(curso)
    if grado is None:
        return aplicar_plan_media(curso)
    asignaturas = asignaturas or asegurar_catalogo()
    plan = PLAN["1-4" if grado <= 4 else "5-6" if grado <= 6 else "7-8"]
    agregadas = 0
    for nombre, horas in plan:
        _, creada = AsignaturaCurso.objects.get_or_create(
            curso=curso, asignatura=asignaturas[nombre], defaults={"horas_semanales": horas})
        agregadas += creada
    return agregadas


# --------------------------------------------------------------------------- Enseñanza Media
# 1° y 2° medio: Decreto Exento N° 1264 de 2016. 3° y 4° medio: formación general común (Decreto N° 193 de 2019)
# + plan diferenciado HC (electivos) o módulos de la especialidad TP. Horas semanales referenciales con JEC.

DECRETO_MEDIA_1_2 = "Decreto Exento N° 1264 de 2016"
DECRETO_MEDIA_3_4_HC = "Decreto Exento N° 876 de 2019"
DECRETO_MEDIA_3_4_TP = "Decreto Exento N° 954 de 2015"

PLAN_MEDIA = {
    "1-2": [("Lengua y Literatura", 6), ("Matemática", 7), ("Historia, Geografía y Cs. Sociales", 4),
            ("Ciencias Naturales", 6), ("Inglés", 4), ("Educación Física y Salud", 2), ("Tecnología", 2),
            ("Artes Visuales", 2), ("Orientación", 1), ("Religión Católica", 2), ("Religión Evangélica", 2)],
    "3-4": [("Lengua y Literatura", 3), ("Matemática", 3), ("Educación Ciudadana", 2), ("Filosofía", 2),
            ("Inglés", 2), ("Ciencias para la Ciudadanía", 2), ("Educación Física y Salud", 2), ("Orientación", 1),
            ("Religión Católica", 2), ("Religión Evangélica", 2)],
}

# Plan diferenciado Científico-Humanista: tres electivos de 6 horas (ejemplos de los programas del Mineduc)
ELECTIVOS_HC = {
    "Científico": ["Biología de los Ecosistemas", "Física", "Límites, Derivadas e Integrales"],
    "Humanista": ["Comprensión Histórica del Presente", "Taller de Literatura", "Lectura y Escritura Especializadas"],
    "Artístico": ["Interpretación Musical", "Diseño y Arquitectura", "Artes Visuales, Audiovisuales y Multimediales"],
}

# Módulos de especialidad Técnico-Profesional (Bases Curriculares TP). Horas semanales referenciales.
ESPECIALIDADES_TP = {
    "Administración": {
        3: [("Utilización de información contable", 6), ("Gestión comercial y tributaria", 6),
            ("Atención de clientes", 4), ("Organización de oficinas", 4), ("Aplicaciones informáticas para la gestión", 4)],
        4: [("Procesos administrativos", 6), ("Cálculo de remuneraciones y finiquitos", 6),
            ("Dotación de personal", 4), ("Desarrollo y bienestar del personal", 4), ("Emprendimiento y empleabilidad", 4)],
    },
    "Mecánica Automotriz": {
        3: [("Ajuste de motores", 6), ("Lectura de planos y manuales técnicos", 4), ("Mantenimiento de motores", 6),
            ("Mantenimiento de sistemas de dirección y suspensión", 4), ("Manejo de residuos automotrices", 4)],
        4: [("Mantenimiento de sistemas de transmisión y frenado", 6),
            ("Mantenimiento de sistemas eléctricos y electrónicos", 6),
            ("Mantenimiento de sistemas de seguridad y confortabilidad", 4),
            ("Mantenimiento de sistemas hidráulicos y neumáticos", 4), ("Emprendimiento y empleabilidad", 4)],
    },
    "Gastronomía": {
        3: [("Higiene para la elaboración de alimentos", 4), ("Elaboración de alimentos de baja complejidad", 6),
            ("Recepción y almacenamiento de insumos", 4), ("Preparación de bebidas", 4), ("Cocina chilena", 6)],
        4: [("Elaboración de menús y cartas", 4), ("Cocina internacional", 6), ("Panadería y pastelería", 6),
            ("Servicio de comedor", 4), ("Emprendimiento y empleabilidad", 4)],
    },
    "Electricidad": {
        3: [("Instalaciones eléctricas domiciliarias", 6), ("Lectura de planos eléctricos", 4),
            ("Mantenimiento de equipos eléctricos", 6), ("Montaje de tableros", 4), ("Seguridad eléctrica", 4)],
        4: [("Instalaciones eléctricas industriales", 6), ("Automatización de sistemas eléctricos", 6),
            ("Energías renovables", 4), ("Proyectos eléctricos", 4), ("Emprendimiento y empleabilidad", 4)],
    },
}


def grado_media(curso):
    nombre = curso.nivel.nombre.strip()
    m = re.match(r"^\s*([1-4])\s*°?\s*(año\s+)?medio", nombre, re.IGNORECASE)
    if m:
        return int(m.group(1))
    romanos = {"I": 1, "II": 2, "III": 3, "IV": 4}
    m = re.match(r"^\s*(IV|III|II|I)\s+medio", nombre, re.IGNORECASE)
    return romanos[m.group(1).upper()] if m else None


def _asignatura(nombre, tipo="ASIGNATURA", orden=50):
    a, _ = Asignatura.objects.get_or_create(nombre=nombre, defaults={
        "orden": ORDEN_MEDIA.index(nombre) if nombre in ORDEN_MEDIA else orden, "tipo": tipo,
        "incide_en_promedio": nombre != "Orientación" and nombre not in CREDOS,
        "con_concepto": nombre == "Orientación", "religion": CREDOS.get(nombre, "")})
    return a


def plan_media(curso, electivos=None):
    """Lista de (nombre, horas, tipo) del plan de Media para el curso; None si no es de Media."""
    grado = grado_media(curso)
    if grado is None:
        return None
    if grado <= 2:
        return [(n, h, "ASIGNATURA") for n, h in PLAN_MEDIA["1-2"]]
    plan = [(n, h, "ASIGNATURA") for n, h in PLAN_MEDIA["3-4"]]
    if curso.modalidad == "TP" and curso.especialidad in ESPECIALIDADES_TP:
        plan += [(n, h, "MODULO_TP") for n, h in ESPECIALIDADES_TP[curso.especialidad][grado]]
    elif curso.modalidad == "HC" and electivos:
        plan += [(n, 6, "DIFERENCIADA") for n in electivos]
    return plan


def decreto_media(curso):
    grado = grado_media(curso)
    if grado is None:
        return ""
    if grado <= 2:
        return DECRETO_MEDIA_1_2
    return DECRETO_MEDIA_3_4_TP if curso.modalidad == "TP" else DECRETO_MEDIA_3_4_HC


def aplicar_plan_media(curso, electivos=None):
    plan = plan_media(curso, electivos)
    if plan is None:
        return None
    agregadas = 0
    for nombre, horas, tipo in plan:
        _, creada = AsignaturaCurso.objects.get_or_create(
            curso=curso, asignatura=_asignatura(nombre, tipo, orden=60 if tipo != "ASIGNATURA" else 50),
            defaults={"horas_semanales": horas})
        agregadas += creada
    return agregadas


# --------------------------------------------------------------------------- EPJA (módulo opcional)
# Educación de Personas Jóvenes y Adultas. Bases Curriculares EPJA (Decreto Supremo N° 10 de 2022), implementación
# gradual según el DS N° 136 de 2025 e instrucciones del Ord. DEG N° 4369 de 2026 (tiempo escolar de 36 semanas).
# Los niveles que aún no implementan las Bases Curriculares siguen con el Decreto Supremo N° 257 de 2009.

DECRETO_EPJA = "Decreto Supremo N° 10 de 2022 (Bases Curriculares EPJA)"
DECRETO_EPJA_257 = "Decreto Supremo N° 257 de 2009 (marco curricular EPJA)"
DECRETO_EVALUACION_EPJA = "Decreto Exento N° 2169 de 2007"
DECRETO_EVALUACION = "Decreto N° 67 de 2018"

A, I, D = "ASIGNATURA", "MODULO_EPJA", "DIFERENCIADA"
HISTORIA = "Historia, Geografía y Cs. Sociales"
_MEDIA_20H = {1: [("Lengua y Literatura", 4, A), ("Matemática", 4, A), ("Ciencias Naturales", 4, A),
                  (HISTORIA, 4, A), ("Inglés", 4, A)],
              2: [("Lengua y Literatura", 4, A), ("Matemática", 4, A), ("Ciencias Naturales", 4, A),
                  ("Educación Ciudadana", 4, A), ("Inglés", 4, A)]}
_MEDIA_TP_10H = [("Lengua y Literatura", 2, A), ("Matemática", 2, A), ("Ciencias Naturales", 2, A),
                 ("Educación Ciudadana", 2, A), ("Inglés", 2, A)]
# Formación instrumental: la unidad educativa elige el orden; estas son las sugeridas por el Ord. 4369.
INSTRUMENTAL_EPJA = ["Pensamiento Computacional", "Responsabilidad Personal y Social", "Educación Financiera",
                     "Emprendimiento y Empleabilidad"]
DIFERENCIADA_HC_EPJA = ["Artes Visuales", "Educación Física y Salud", "Filosofía"]

# (grado, formación) → [(asignatura, horas semanales, tipo)]. Formación: "" (básica), HC, TP (especialidades), OFICIOS.
PLAN_EPJA = {
    (21, ""): [("Lenguaje y Comunicación", 5, A), ("Matemática", 5, A)],
    (22, ""): [("Lenguaje y Comunicación", 4, A), ("Matemática", 4, A), ("Ciencias Naturales", 4, A), (HISTORIA, 4, A)],
    (24, "HC"): _MEDIA_20H[1] + [("Pensamiento Computacional", 2, I), ("Responsabilidad Personal y Social", 2, I)],
    (25, "HC"): _MEDIA_20H[2] + [("Educación Financiera", 2, I), ("Emprendimiento y Empleabilidad", 2, I)],
    (24, "TP"): _MEDIA_20H[1],
    (25, "TP"): _MEDIA_TP_10H + [("Responsabilidad Personal y Social", 2, I)],
    (26, "TP"): _MEDIA_TP_10H + [("Emprendimiento y Empleabilidad", 2, I)],
    (24, "OFICIOS"): _MEDIA_20H[1] + [("Responsabilidad Personal y Social", 2, I)],
    (25, "OFICIOS"): _MEDIA_20H[2] + [("Emprendimiento y Empleabilidad", 2, I)],
}
PLAN_EPJA[(23, "")] = PLAN_EPJA[(22, "")]
# Qué se completa en cada curso además del plan (lo agrega el establecimiento: depende de su oferta)
COMPLEMENTO_EPJA = {
    "": "Optativo en los niveles 2 y 3: Inglés (4 h) y/o formación en oficios (mínimo 4 h).",
    "HC": "Formación diferenciada HC (2 h): ofrezca al menos dos asignaturas (p. ej. Artes Visuales, Educación Física "
          "y Salud, Filosofía); cada estudiante cursa una por nivel, distinta en el nivel 1 y en el 2.",
    "TP": "Formación diferenciada en la especialidad: 4 h en el nivel 1 y al menos 12 h en los niveles 2 y 3 "
          "(módulos del DS N° 452 de 2013).",
    "OFICIOS": "Formación en oficios: 4 h semanales en los niveles 1 y 2.",
}
NOMBRES_FORMACION = {"": "Educación Básica", "HC": "Media Humanístico-Científica",
                     "TP": "Media TP con formación en especialidades", "OFICIOS": "Media TP con formación en oficios", "MEDIA": "Educación Media"}

# Plan del Decreto 257 de 2009 (niveles que aún no implementan las Bases Curriculares). Horas referenciales.
_GENERAL_BASICA_257 = [("Lenguaje y Comunicación", 6, A), ("Educación Matemática", 6, A), ("Ciencias Naturales", 4, A),
                       ("Estudios Sociales", 4, A)]
_GENERAL_MEDIA_257 = [("Lengua Castellana y Comunicación", 5, A), ("Educación Matemática", 5, A),
                      ("Idioma Extranjero: Inglés", 3, A), ("Ciencias Naturales", 4, A), ("Estudios Sociales", 4, A)]
_INSTRUMENTAL_BASICA_257 = [("Inserción Laboral", 2, I), ("Convivencia Social", 2, I), ("Consumo y Calidad de Vida", 2, I)]
PLAN_EPJA_257 = {
    21: [("Lenguaje y Comunicación", 8, A), ("Educación Matemática", 8, A), ("Ciencias Naturales", 2, A),
         ("Estudios Sociales", 2, A)],
    22: _GENERAL_BASICA_257 + _INSTRUMENTAL_BASICA_257,
    23: _GENERAL_BASICA_257 + _INSTRUMENTAL_BASICA_257,
    24: _GENERAL_MEDIA_257 + [("Convivencia Social", 2, I), ("Inserción Laboral", 2, I),
                              ("Tecnologías de la Información y Comunicación", 2, I)],
    25: _GENERAL_MEDIA_257 + [("Consumo y Calidad de Vida", 2, I), ("Convivencia Social", 2, I),
                              ("Tecnologías de la Información y Comunicación", 2, I)],
}
PLAN_EPJA_257[26] = PLAN_EPJA_257[25]
ORDEN_EPJA = ["Lenguaje y Comunicación", "Lengua y Literatura", "Lengua Castellana y Comunicación", "Matemática",
              "Educación Matemática", "Ciencias Naturales", HISTORIA, "Estudios Sociales", "Educación Ciudadana",
              "Inglés", "Idioma Extranjero: Inglés"] + INSTRUMENTAL_EPJA + [
              "Inserción Laboral", "Convivencia Social", "Consumo y Calidad de Vida",
              "Tecnologías de la Información y Comunicación"]


def formacion_epja(curso):
    """'' (básica), HC, TP (especialidades) u OFICIOS."""
    from .curriculo import grado_de_curso

    grado = grado_de_curso(curso)
    if grado is None or grado <= 23:
        return ""
    if grado == 26:
        return "TP"
    if curso.modalidad == "TP":
        return "OFICIOS" if "oficio" in (curso.especialidad or "").lower() else "TP"
    return "HC"


def usa_bases_epja(grado, anio):
    """¿El nivel ya implementa las Bases Curriculares EPJA ese año? (gradualidad del DS N° 136 de 2025)"""
    from .curriculo import IMPLEMENTACION_BBCC_EPJA

    return grado in IMPLEMENTACION_BBCC_EPJA and anio >= IMPLEMENTACION_BBCC_EPJA[grado]


def plan_epja(curso):
    """Lista de (nombre, horas, tipo) del plan EPJA del curso según su nivel, formación y año; None si no es EPJA."""
    from .curriculo import grado_de_curso

    grado = grado_de_curso(curso)
    if grado not in PLAN_EPJA_257:
        return None
    if usa_bases_epja(grado, curso.anio):
        return PLAN_EPJA.get((grado, formacion_epja(curso))) or PLAN_EPJA.get((grado, "HC")) or PLAN_EPJA[(26, "TP")]
    return PLAN_EPJA_257[grado]


def decreto_epja(curso):
    from .curriculo import grado_de_curso

    return DECRETO_EPJA if usa_bases_epja(grado_de_curso(curso), curso.anio) else DECRETO_EPJA_257


def decreto_evaluacion(curso):
    """La EPJA mantiene su reglamento de evaluación (Decreto Exento 2169/2007) hasta que se dicte uno nuevo."""
    return DECRETO_EVALUACION_EPJA if curso is not None and curso.es_epja else DECRETO_EVALUACION


def aplicar_plan_epja(curso):
    plan = plan_epja(curso)
    if plan is None:
        return None
    agregadas = 0
    for nombre, horas, tipo in plan:
        asignatura, _ = Asignatura.objects.get_or_create(nombre=nombre, defaults={
            "orden": 70 + ORDEN_EPJA.index(nombre), "tipo": tipo})
        _, creada = AsignaturaCurso.objects.get_or_create(curso=curso, asignatura=asignatura,
                                                          defaults={"horas_semanales": horas})
        agregadas += creada
    if not curso.decreto_plan_estudios:
        curso.decreto_plan_estudios = decreto_epja(curso)
        curso.save(update_fields=["decreto_plan_estudios"])
    return agregadas
