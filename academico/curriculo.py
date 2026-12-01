"""Currículum nacional precargado y asistente de planificación (funciona sin internet, sin IA).

Vienen precargados los Aprendizajes Basales de la Priorización Curricular (Mineduc) de Lenguaje, Matemática,
Ciencias Naturales e Historia (1° básico a II medio) y una síntesis de los OA de las Bases Curriculares del resto
de las asignaturas de formación general (Inglés, Artes Visuales, Música, Educación Física y Salud, Tecnología,
Orientación; Lengua y Literatura, Matemática, Educación Ciudadana, Filosofía, Ciencias para la Ciudadanía e Inglés
de III y IV medio) y de los electivos del plan diferenciado Científico-Humanista. El texto de cada OA es una
síntesis; el texto oficial completo está en curriculumnacional.cl. Religión (programas de cada credo) y los
módulos TP se agregan o importan desde Excel como OA propios.

El asistente propone una clase (inicio, desarrollo, cierre) y evaluaciones formativas y sumativas a partir del
verbo del OA (taxonomía de Bloom) y de la asignatura, y una evaluación de unidad según lo planificado en el
leccionario.
"""
import re
import unicodedata
from collections import Counter, OrderedDict
from pathlib import Path

CARPETA = Path(__file__).resolve().parent / "curriculum"
# Aprendizajes basales (Priorización Curricular) de 1° básico a II medio
BASALES = {"lenguaje": ["lenguaje.txt"], "matematica": ["matematica.txt"], "ciencias": ["ciencias.txt"],
           "historia": ["historia.txt"]}
# Resto del currículum: síntesis de las Bases Curriculares (1° básico a IV medio, formación general)
COMPLEMENTARIOS = {"lenguaje": ["lenguaje_3_4.txt"], "matematica": ["matematica_3_4.txt"], "ingles": ["ingles.txt"],
                   "artes": ["artes.txt"], "musica": ["musica.txt"], "educacion_fisica": ["educacion_fisica.txt"],
                   "tecnologia": ["tecnologia.txt"], "orientacion": ["orientacion.txt"], "ciudadania": ["ciudadania.txt"],
                   "filosofia": ["filosofia.txt"], "ciencias_ciudadania": ["ciencias_ciudadania.txt"]}
# Educación Parvularia: Bases Curriculares 2018, núcleos de aprendizaje del 3er tramo (NT1 Prekínder y NT2 Kínder).
# Cada núcleo funciona como una «asignatura» para planificar. Síntesis de los OA; texto oficial en parvularia.mineduc.cl.
GRADO_PARVULARIA = 13
NUCLEOS = OrderedDict([
    ("p_identidad", ("Identidad y Autonomía", "identidad y autonomia", "parvularia_identidad.txt")),
    ("p_convivencia", ("Convivencia y Ciudadanía", "convivencia y ciudadania", "parvularia_convivencia.txt")),
    ("p_corporalidad", ("Corporalidad y Movimiento", "corporalidad", "parvularia_corporalidad.txt")),
    ("p_lenguaje_verbal", ("Lenguaje Verbal", "lenguaje verbal", "parvularia_lenguaje_verbal.txt")),
    ("p_lenguajes_artisticos", ("Lenguajes Artísticos", "lenguajes artisticos", "parvularia_lenguajes_artisticos.txt")),
    ("p_entorno_natural", ("Exploración del Entorno Natural", "entorno natural", "parvularia_entorno_natural.txt")),
    ("p_sociocultural", ("Comprensión del Entorno Sociocultural", "entorno sociocultural", "parvularia_sociocultural.txt")),
    ("p_pensamiento_matematico", ("Pensamiento Matemático", "pensamiento matematico", "parvularia_pensamiento_matematico.txt")),
])
AMBITOS = OrderedDict([
    ("Desarrollo Personal y Social", ["p_identidad", "p_convivencia", "p_corporalidad"]),
    ("Comunicación Integral", ["p_lenguaje_verbal", "p_lenguajes_artisticos"]),
    ("Interacción y Comprensión del Entorno", ["p_entorno_natural", "p_sociocultural", "p_pensamiento_matematico"]),
])
COMPLEMENTARIOS.update({clave: [archivo] for clave, (_, _, archivo) in NUCLEOS.items()})
# Educación de Personas Jóvenes y Adultas (EPJA). Módulo opcional: lo activa la Dirección de cada establecimiento.
# Bases Curriculares EPJA (Decreto Supremo N° 10 de 2022), con implementación gradual (DS N° 136 de 2025, Ord. DEG
# N° 4369 de 2026); el Decreto Supremo N° 257 de 2009 sigue vigente en los niveles que aún no las implementan.
# Los niveles EPJA usan grados propios (21 a 26) para no mezclarse con los de la educación regular. La formación
# general usa las mismas claves de asignatura (Lenguaje, Matemática, Ciencias, Historia, Educación Ciudadana,
# Inglés); la formación instrumental tiene claves propias.
GRADOS_EPJA = OrderedDict([
    (21, ("1er Nivel Básico EPJA", "1er nivel básico EPJA (1° a 4° básico)", "basico", 1)),
    (22, ("2° Nivel Básico EPJA", "2° nivel básico EPJA (5° y 6° básico)", "basico", 2)),
    (23, ("3er Nivel Básico EPJA", "3er nivel básico EPJA (7° y 8° básico)", "basico", 3)),
    (24, ("1er Nivel Medio EPJA", "1er nivel medio EPJA (I y II medio)", "medio", 1)),
    (25, ("2° Nivel Medio EPJA", "2° nivel medio EPJA (III y IV medio)", "medio", 2)),
    (26, ("3er Nivel Medio EPJA", "3er nivel medio EPJA, solo TP con especialidades (IV medio)", "medio", 3)),
])
IMPLEMENTACION_BBCC_EPJA = {21: 2025, 22: 2026, 24: 2026, 23: 2027, 25: 2027, 26: 2028}  # DS N° 136 de 2025
MODULOS_EPJA = OrderedDict([
    ("epja_insercion", ("Inserción Laboral", "insercion laboral", "epja_insercion_laboral.txt")),
    ("epja_convivencia", ("Convivencia Social", "convivencia social", "epja_convivencia_social.txt")),
    ("epja_consumo", ("Consumo y Calidad de Vida", "consumo y calidad", "epja_consumo.txt")),
    ("epja_tic", ("Tecnologías de la Información y Comunicación", "tecnologias de la informacion y comunicacion", "epja_tic.txt")),
    # Formación instrumental de las Bases Curriculares EPJA (DS N° 10 de 2022)
    ("epja_pensamiento", ("Pensamiento Computacional", "pensamiento computacional", "epja_pensamiento_computacional.txt")),
    ("epja_responsabilidad", ("Responsabilidad Personal y Social", "responsabilidad personal y social", "epja_responsabilidad.txt")),
    ("epja_financiera", ("Educación Financiera", "educacion financiera", "epja_educacion_financiera.txt")),
    ("epja_emprendimiento", ("Emprendimiento y Empleabilidad", "emprendimiento y empleabilidad", "epja_emprendimiento.txt")),
])
for _clave, _archivo in (("lenguaje", "epja_lenguaje.txt"), ("matematica", "epja_matematica.txt"),
                         ("ciencias", "epja_ciencias.txt"), ("historia", "epja_estudios_sociales.txt"),
                         ("ingles", "epja_ingles.txt"), ("ciudadania", "epja_ciudadania.txt")):
    COMPLEMENTARIOS.setdefault(_clave, []).append(_archivo)
COMPLEMENTARIOS.update({clave: [archivo] for clave, (_, _, archivo) in MODULOS_EPJA.items()})
ARCHIVO_ELECTIVOS = "electivos.txt"  # plan diferenciado Científico-Humanista (III y IV medio)
ARCHIVOS = BASALES  # compatibilidad
ROMANOS = {"I": 9, "II": 10, "III": 11, "IV": 12}


def _sin_tildes(texto):
    return "".join(c for c in unicodedata.normalize("NFD", texto or "") if unicodedata.category(c) != "Mn").lower()


def es_grado_epja(grado):
    return grado in GRADOS_EPJA


def _grado_epja(t):
    """'1er Nivel Básico EPJA' → 21 · '2° nivel medio' → 25 · 'Educación Media Adultos Segundo Nivel' → 25."""
    m = re.search(r"nivel\s+(basico|medio)", t)
    if not m and not re.search(r"epja|adulto", t):
        return None
    tipo = m.group(1) if m else ("medio" if "medi" in t else "basico" if "basic" in t else None)
    if tipo is None:
        return None
    num = None
    palabras = {"primer": 1, "segundo": 2, "tercer": 3}
    m2 = (re.search(r"\b([123])\s*(?:er|ero|do|ro|°|º|o)?\s*nivel", t)
          or re.search(r"nivel\s+(?:basico|medio)\s*([123])\b", t)
          or re.search(r"\b(primer|segundo|tercer)o?\s+nivel", t)
          or re.search(r"nivel\s+(?:basico|medio)?\s*(primer|segundo|tercer)o?\b", t))
    if m2:
        num = palabras.get(m2.group(1)) or int(m2.group(1))
    if num is None:
        return None
    if tipo == "basico":
        return 20 + min(num, 3)
    return 23 + min(num, 3)  # el 3er nivel medio existe solo en TP con formación en especialidades


def grado_desde_texto(texto):
    """'5° básico' → 5 · 'I medio' / '1° medio' → 9 · '8' → 8 · '1er Nivel Básico EPJA' → 21."""
    t = _sin_tildes(texto).strip()
    epja = _grado_epja(t)
    if epja is not None:
        return epja
    if re.search(r"\bnt\s*[12]\b|kinder|transicion|parvul", t):
        return GRADO_PARVULARIA
    m = re.match(r"^(iv|iii|ii|i)\s*(°|º)?\s*(ano\s+)?medio", t)
    if m:
        return ROMANOS[m.group(1).upper()]
    m = re.match(r"^([1-8])\s*(°|º|o)?\s*(ano\s+)?(basico|medio)?", t)
    if not m:
        return None
    n = int(m.group(1))
    if m.group(4) == "medio":
        return n + 8 if n <= 4 else None
    return n


def grado_de_curso(curso):
    return grado_desde_texto(curso.nivel.nombre) if curso and curso.nivel_id else None


def grado_minimo_oficial(est):
    """Nivel más bajo de OA oficiales que le sirve al establecimiento: uno antes de su primer nivel (nivelación).

    Un liceo con solo enseñanza media (I a IV) ve desde 8° básico; si además tiene 7° y 8°, desde 6° básico.
    Se calcula con los cursos del establecimiento; sin cursos, según su oferta (liceos: desde 8° básico).
    Devuelve 1 cuando no hay que ocultar nada.
    """
    from .models import Curso, Establecimiento

    if not est or not est.pk:
        return 1
    grados = {grado_desde_texto(n) for n in
              Curso.todos.filter(establecimiento=est).values_list("nivel__nombre", flat=True).distinct()}
    grados.discard(None)
    grados -= set(GRADOS_EPJA)  # EPJA se habilita aparte (módulo opcional)
    if GRADO_PARVULARIA in grados:
        return 1
    if grados:
        return max(1, min(grados) - 1)
    if est.oferta in (Establecimiento.Oferta.HC, Establecimiento.Oferta.TP, Establecimiento.Oferta.POLIVALENTE):
        return 8
    return 1


def _slug(texto):
    return re.sub(r"[^a-z0-9]+", "_", _sin_tildes(texto)).strip("_")


def electivos():
    """{clave: nombre oficial} de los electivos del plan diferenciado HC precargados."""
    return {f"e_{_slug(n)}"[:60]: n for n in re.findall(r"^#\s*(.+)$",
            (CARPETA / ARCHIVO_ELECTIVOS).read_text(encoding="utf-8"), re.M)}


def clave_asignatura(nombre, tipo=None):
    """Asignatura del establecimiento → clave del currículum."""
    n = _sin_tildes(nombre)
    for clave, (_, patron, _) in NUCLEOS.items():
        if patron in n:
            return clave
    for clave, (_, patron, _) in MODULOS_EPJA.items():  # nombre exacto (p. ej. no confundir con el electivo
        if n.strip() == patron:                         # «Pensamiento Computacional y Programación»)
            return clave
    if n.startswith("estudios sociales"):
        return "historia"
    if tipo == "DIFERENCIADA" or tipo is None:
        clave = f"e_{_slug(nombre)}"[:60]
        if clave in electivos():
            if tipo == "DIFERENCIADA" or n not in ("fisica", "quimica"):
                return clave
    if "ciencias para la ciudadania" in n:
        return "ciencias_ciudadania"
    if "educacion ciudadana" in n or n.startswith("formacion ciudadana"):
        return "ciudadania"
    if n.startswith("filosofia"):
        return "filosofia"
    reglas = [("lengua", "lenguaje"), ("matemat", "matematica"), ("ciencias nat", "ciencias"), ("biolog", "ciencias"),
              ("fisica", "ciencias"), ("quimic", "ciencias"), ("historia", "historia"),
              ("ingles", "ingles"), ("artes", "artes"), ("musica", "musica"), ("educacion fis", "educacion_fisica"),
              ("tecnolog", "tecnologia"), ("orientacion", "orientacion"), ("religion", "religion")]
    if "educacion fis" in n:
        return "educacion_fisica"
    for patron, clave in reglas:
        if patron in n:
            return clave
    return "otra"


def _fila(partes):
    if len(partes) not in (3, 4):
        return None
    grado = 0 if _sin_tildes(partes[0]).startswith("todos") else grado_desde_texto(partes[0])
    numero = re.sub(r"\D", "", partes[1])
    if grado is None or not numero:
        return None
    return grado, int(numero), partes[2], partes[3] if len(partes) == 4 else ""


def leer_archivo(clave, archivos=None):
    """Filas (grado, numero, texto, unidad) de los archivos precargados de una asignatura."""
    filas = []
    for nombre in (archivos or BASALES.get(clave, []) + COMPLEMENTARIOS.get(clave, [])):
        for linea in (CARPETA / nombre).read_text(encoding="utf-8").splitlines():
            fila = _fila([p.strip() for p in linea.split("|")])
            if fila:
                filas.append(fila)
    return filas


def leer_electivos():
    """{clave: filas} del archivo de electivos."""
    por_clave, actual = {}, None
    for linea in (CARPETA / ARCHIVO_ELECTIVOS).read_text(encoding="utf-8").splitlines():
        if linea.startswith("#"):
            actual = f"e_{_slug(linea.lstrip('#').strip())}"[:60]
            por_clave[actual] = []
        elif actual:
            fila = _fila([p.strip() for p in linea.split("|")])
            if fila:
                por_clave[actual].append(fila)
    return por_clave


def cargar_oficiales(modelo, solo_basales=False):
    """Crea o actualiza los OA oficiales precargados. Idempotente; nunca toca los OA propios de un establecimiento."""
    lotes = [(clave, leer_archivo(clave, archivos), True) for clave, archivos in BASALES.items()]
    if not solo_basales:
        lotes += [(clave, leer_archivo(clave, archivos), False) for clave, archivos in COMPLEMENTARIOS.items()]
        lotes += [(clave, filas, False) for clave, filas in leer_electivos().items()]
    creados = 0
    for clave, filas, basal in lotes:
        for grado, numero, texto, unidad in filas:
            defaults = {"texto": texto, "basal": basal}
            if unidad:
                defaults["unidad"] = unidad
            _, creado = modelo.objects.update_or_create(
                establecimiento=None, asignatura=clave, grado=grado, numero=numero, defaults=defaults)
            creados += creado
    return creados


def oas_para(ac, anteriores=False):
    """OA disponibles para una asignatura de un curso (oficiales + propios del establecimiento).

    Incluye los OA propios ligados a esa asignatura del establecimiento (talleres, módulos TP, electivos,
    modalidades flexibles), del nivel del curso o «todos los niveles». anteriores=True incluye los de niveles
    anteriores de la misma asignatura (nivelación).
    """
    from django.db.models import Q

    from .models import ObjetivoAprendizaje

    grado = grado_de_curso(ac.curso)
    clave = clave_asignatura(ac.asignatura.nombre, ac.asignatura.tipo)
    disponibles = ObjetivoAprendizaje.disponibles()
    filtro_grado = Q(grado=0)
    if grado == 26:
        grado = 25  # el 3er nivel medio TP usa los OA de formación general e instrumental del 2° nivel
    if grado is not None and es_grado_epja(grado):
        filtro_grado |= Q(grado__gte=min(GRADOS_EPJA), grado__lte=grado) if anteriores else Q(grado=grado)
    elif grado is not None:
        filtro_grado |= Q(grado__lte=grado) & ~Q(grado=GRADO_PARVULARIA) if anteriores and grado != GRADO_PARVULARIA \
            else Q(grado=grado)
    propios = Q(asignatura_propia=ac.asignatura)
    if clave != "otra" and grado is not None:
        propios |= Q(asignatura=clave, asignatura_propia__isnull=True)
    return disponibles.filter(propios & filtro_grado)


# --------------------------------------------------------------------------- asistente (reglas, sin IA)

NIVELES_BLOOM = OrderedDict([
    ("crear", ["crear", "disenar", "escribir", "planificar", "proponer", "producir", "componer", "inventar",
               "elaborar", "construir textos", "aplicar escritura", "expresarse", "exponer", "desempenar",
               "caracterizar distintos", "participar", "dialogar", "experimentar con la escritura"]),
    ("evaluar", ["evaluar", "argumentar", "fundamentar", "juzgar", "valorar", "debatir", "interpretar"]),
    ("analizar", ["analizar", "comparar", "relacionar", "investigar", "contrastar", "distinguir", "conjeturar",
                  "evidenciar", "demostrar", "modelar", "crear modelos"]),
    ("aplicar", ["aplicar", "resolver", "calcular", "usar", "medir", "construir", "representar", "multiplicar",
                 "dividir", "sumar", "restar", "realizar", "descomponer", "ordenar", "trasladar", "estimar",
                 "registrar", "recopilar", "practicar", "asumir", "leer"]),
    ("comprender", ["comprender", "explicar", "describir", "clasificar", "caracterizar", "ejemplificar",
                    "reconocer", "demostrar comprension", "profundizar", "obtener", "conocer", "sintetizar"]),
    ("recordar", ["identificar", "ubicar", "nombrar", "localizar", "observar", "explorar", "desarrollar el gusto"]),
])

NOMBRE_NIVEL = {"recordar": "Recordar / identificar", "comprender": "Comprender", "aplicar": "Aplicar",
                "analizar": "Analizar", "evaluar": "Evaluar", "crear": "Crear / producir"}


def nivel_bloom(texto):
    t = _sin_tildes(texto)
    inicio = re.sub(r"^oa\s*\d+\s*[:.-]?\s*", "", t)
    for nivel, verbos in NIVELES_BLOOM.items():
        if any(inicio.startswith(v) for v in verbos):
            return nivel
    for nivel, verbos in NIVELES_BLOOM.items():  # el verbo no está al inicio: busca en el texto
        if any(re.search(rf"\b{v}", inicio) for v in verbos):
            return nivel
    return "comprender"


def _verbo(texto):
    m = re.match(r"^(?:OA\s*\d+\s*[:.-]?\s*)?(\w+)", texto.strip(), re.IGNORECASE)
    return (m.group(1) if m else "lograr").lower()


def _contenido(texto):
    """El OA sin su verbo inicial ni el N°: 'las cuatro operaciones ...'."""
    t = re.sub(r"^(?:OA\s*\d+\s*[:.-]?\s*)?\w+\s+", "", texto.strip(), flags=re.IGNORECASE)
    return t.rstrip(".")


DESARROLLO = {
    "matematica": {
        "recordar": ["Exploración con material concreto (bloques, fichas, tarjetas) para identificar el concepto.",
                     "Juego de reconocimiento en parejas con tarjetas de ejemplos y no ejemplos."],
        "comprender": ["Modelamiento docente con el enfoque concreto-pictórico-simbólico (COPISI).",
                       "Los estudiantes explican con sus palabras y con un dibujo el procedimiento a un compañero."],
        "aplicar": ["Práctica guiada: resolución de 3 problemas en pizarra con participación de los estudiantes.",
                    "Práctica independiente graduada (fácil, intermedio, desafío) en la guía de trabajo.",
                    "Resolución de un problema contextualizado de la vida cotidiana, comunicando la estrategia."],
        "analizar": ["Comparación de dos estrategias de resolución: ¿cuál es más eficiente y por qué?",
                     "Análisis de errores frecuentes en ejercicios resueltos (detective del error)."],
        "evaluar": ["Validación de respuestas: los grupos justifican si un resultado es razonable.",
                    "Debate breve sobre qué representación conviene usar en distintos problemas."],
        "crear": ["Los estudiantes inventan un problema para el compañero y lo resuelven en pareja.",
                  "Diseño de un juego o situación que requiera aplicar el contenido."],
    },
    "lenguaje": {
        "recordar": ["Lectura compartida con identificación de información explícita.",
                     "Juego de vocabulario: palabras clave del texto en tarjetas."],
        "comprender": ["Lectura guiada con estrategias de comprensión (predecir, preguntar, resumir).",
                       "Organizador gráfico de la secuencia o de las ideas principales del texto."],
        "aplicar": ["Lectura en voz alta en parejas con retroalimentación de fluidez.",
                    "Aplicación de la estrategia trabajada en un texto nuevo, de forma individual."],
        "analizar": ["Análisis en grupos de personajes, conflicto o recursos del texto con evidencia textual.",
                     "Comparación de dos textos (tema, propósito, recursos) en una tabla de doble entrada."],
        "evaluar": ["Discusión socrática: los estudiantes fundamentan su opinión con citas del texto.",
                    "Evaluación de la confiabilidad de fuentes o del punto de vista de un texto."],
        "crear": ["Planificación del texto (propósito, destinatario, ideas) con un organizador.",
                  "Escritura del borrador y revisión entre pares con pauta breve.",
                  "Presentación oral o lectura de las producciones al curso."],
    },
    "ciencias": {
        "recordar": ["Observación directa de muestras, láminas o videos breves con registro en el cuaderno.",
                     "Clasificación de tarjetas o imágenes según características observables."],
        "comprender": ["Explicación con modelos (maqueta, diagrama o simulación) del fenómeno estudiado.",
                       "Lectura de un texto científico breve y elaboración de un esquema."],
        "aplicar": ["Actividad práctica guiada: medir, registrar datos en tabla y graficar.",
                    "Aplicación del concepto a una situación cotidiana o del entorno local."],
        "analizar": ["Experimento en grupos siguiendo las etapas de la investigación científica (pregunta, hipótesis, "
                     "procedimiento, resultados).",
                     "Análisis de datos y elaboración de conclusiones a partir de evidencia."],
        "evaluar": ["Debate sobre un problema socio-científico usando evidencia.",
                    "Evaluación de medidas de cuidado o de los efectos de la acción humana."],
        "crear": ["Diseño de un modelo o prototipo que explique el fenómeno.",
                  "Elaboración de una campaña o propuesta para la comunidad escolar."],
    },
    "historia": {
        "recordar": ["Ubicación en mapas y líneas de tiempo de los hechos, lugares y actores principales.",
                     "Lectura de una fuente breve y subrayado de información clave."],
        "comprender": ["Análisis guiado de una fuente primaria o iconográfica con preguntas.",
                       "Elaboración de un organizador gráfico de causas, características y consecuencias."],
        "aplicar": ["Trabajo con mapas temáticos o líneas de tiempo para situar el proceso estudiado.",
                    "Aplicación de conceptos a la realidad local o regional."],
        "analizar": ["Comparación de dos fuentes o visiones sobre un mismo hecho.",
                     "Análisis de continuidades y cambios entre el pasado y el presente."],
        "evaluar": ["Debate o juicio histórico fundamentado en fuentes.",
                    "Escritura de una opinión fundamentada sobre el proceso estudiado."],
        "crear": ["Diseño de un proyecto o propuesta para la comunidad escolar.",
                  "Elaboración de un afiche, cápsula o exposición sobre el tema investigado."],
    },
}
DESARROLLO_GENERAL = {
    "recordar": ["Actividad de exploración e identificación con apoyo visual o material concreto."],
    "comprender": ["Explicación del docente con ejemplos y modelamiento.",
                   "Trabajo en parejas: explicar el concepto con sus palabras y un ejemplo propio."],
    "aplicar": ["Práctica guiada y luego independiente de la habilidad.",
                "Aplicación en una situación nueva o del contexto de los estudiantes."],
    "analizar": ["Trabajo en grupos para comparar, clasificar y relacionar la información.",
                 "Análisis de casos o ejemplos con preguntas orientadoras."],
    "evaluar": ["Discusión guiada donde los estudiantes fundamentan sus juicios con criterios.",
                "Coevaluación de trabajos con una pauta simple."],
    "crear": ["Diseño y elaboración de un producto o presentación.",
              "Retroalimentación entre pares y mejora del producto."],
}

FORMATIVAS = {
    "recordar": [("Pizarras individuales", "Todos responden a la vez en una pizarra o papel; el docente revisa de un vistazo y reenseña si hace falta."),
                 ("Ticket de salida", "Dos preguntas breves al cierre para identificar el concepto trabajado.")],
    "comprender": [("Pregunta bisagra", "Una pregunta de alternativas cuyas opciones incorrectas revelan errores típicos; se hace a mitad de clase."),
                   ("Explícale a un compañero", "En parejas, cada uno explica el concepto; el docente escucha y registra."),
                   ("Ticket de salida", "Explicar con sus palabras la idea central y dar un ejemplo.")],
    "aplicar": [("Semáforo de autoevaluación", "Cada estudiante marca verde, amarillo o rojo según cómo resolvió; se agrupan para apoyo."),
                ("Ejercicio de verificación", "Un ejercicio al final de la práctica guiada; quien lo resuelve avanza al desafío."),
                ("Ticket de salida", "Un problema breve similar a los trabajados, revisado al día siguiente.")],
    "analizar": [("Rutina de pensamiento «Veo, pienso, me pregunto»", "Registro escrito breve que muestra el razonamiento."),
                 ("Coevaluación con pauta", "Los grupos revisan el análisis de otro grupo con 3 criterios."),
                 ("Ticket de salida", "¿En qué se parecen y en qué se diferencian…? con evidencia.")],
    "evaluar": [("Escalera de retroalimentación", "Aclarar, valorar, expresar inquietudes y sugerir, entre pares."),
                ("Registro de argumentos", "El docente registra en una lista de cotejo la calidad de los argumentos durante la discusión.")],
    "crear": [("Revisión de borrador con pauta", "Retroalimentación del docente o de pares sobre el borrador antes de la versión final."),
              ("Autoevaluación con rúbrica", "Los estudiantes revisan su producto con la misma rúbrica con que serán calificados.")],
}

SUMATIVAS = {
    "recordar": ("Prueba escrita breve", "Ítems de selección múltiple, términos pareados y completación (60 %) más preguntas de respuesta corta (40 %)."),
    "comprender": ("Prueba escrita", "Selección múltiple (40 %) y preguntas de desarrollo breve en que expliquen con sus palabras y den ejemplos (60 %)."),
    "aplicar": ("Prueba de resolución de problemas", "Ejercicios y problemas graduados en dificultad; se evalúa procedimiento y resultado con pauta de corrección."),
    "analizar": ("Informe o análisis de caso", "Análisis escrito de un caso, fuente o experimento, evaluado con rúbrica analítica."),
    "evaluar": ("Debate o ensayo argumentativo", "Postura fundamentada con evidencia, evaluada con rúbrica (tesis, argumentos, evidencia, contraargumento)."),
    "crear": ("Proyecto o producto final", "Producción (texto, maqueta, presentación, campaña) evaluada con rúbrica conocida desde el inicio."),
}

CRITERIOS_RUBRICA = {
    "recordar": ["Identifica correctamente los conceptos", "Usa vocabulario de la asignatura"],
    "comprender": ["Explica con sus palabras", "Da ejemplos pertinentes", "Usa vocabulario de la asignatura"],
    "aplicar": ["Selecciona el procedimiento adecuado", "Ejecuta el procedimiento sin errores", "Comunica y verifica el resultado"],
    "analizar": ["Identifica elementos o variables relevantes", "Establece relaciones con evidencia", "Formula conclusiones coherentes"],
    "evaluar": ["Presenta una postura clara", "Fundamenta con evidencia", "Considera otras posturas", "Comunica con claridad"],
    "crear": ["Cumple el propósito y el destinatario", "Organización y estructura", "Originalidad y creatividad", "Corrección y presentación"],
}
NIVELES_LOGRO = ["Logrado (3 pts.)", "Medianamente logrado (2 pts.)", "Por lograr (1 pt.)"]


# Educación Parvularia: experiencias de aprendizaje basadas en el juego y evaluación auténtica (observación)
EXPERIENCIAS_PARVULARIA = {
    "p_identidad": "Juego de roles o rincón temático en que niñas y niños eligen, expresan preferencias y comentan sus logros.",
    "p_convivencia": "Juego cooperativo en grupos pequeños con acuerdos de convivencia construidos con el grupo.",
    "p_corporalidad": "Circuito motriz o juego de movimiento al aire libre con desafíos graduados.",
    "p_lenguaje_verbal": "Lectura compartida de un cuento o rima, con conversación guiada y juego con sonidos y palabras.",
    "p_lenguajes_artisticos": "Exploración libre con materiales (témpera, greda, instrumentos, disfraces) y creación de una obra propia.",
    "p_entorno_natural": "Exploración del patio o de elementos naturales con lupa, registro con dibujos y preguntas «¿qué pasaría si…?».",
    "p_sociocultural": "Conversación sobre fotografías u objetos de la familia y la comunidad, y juego de roles de oficios o lugares.",
    "p_pensamiento_matematico": "Juego con material concreto (bloques, semillas, tarjetas) para contar, comparar, ordenar y formar patrones.",
}
FORMATIVAS_PARVULARIA = [
    ("Observación con registro", "La educadora registra lo que dicen y hacen niñas y niños durante la experiencia (registro anecdótico o fotográfico)."),
    ("Escala de apreciación", "Indicadores observables del OA con los niveles Logrado, En desarrollo y Por iniciar."),
    ("Conversación de cierre", "Preguntas abiertas: ¿qué hicimos?, ¿qué aprendimos?, ¿qué fue lo más difícil?"),
]


def es_nucleo(clave):
    return (clave or "").startswith("p_")


def _sumativa_parvularia(oas_peso):
    total = sum(p for _, p in oas_peso) or 1
    return {"tipo": "Evaluación auténtica del período",
            "descripcion": "Escala de apreciación por núcleo completada a partir de los registros de observación de las "
                           "experiencias; se comparte con las familias en el informe al hogar. No se usan pruebas ni notas.",
            "nivel": "Observación", "rubrica": ["Logrado", "En desarrollo", "Por iniciar"],
            "niveles_logro": ["Logrado", "En desarrollo", "Por iniciar"],
            "tabla": [{"oa": t, "porcentaje": round(p * 100 / total), "nivel": "Observación", "items": 2}
                      for t, p in oas_peso]}


def _proponer_experiencia(oa_texto, clave_asig, bloques):
    contenido = _contenido(oa_texto)
    objetivo = re.sub(r"^OA\s*\d+\s*[:.-]?\s*", "", oa_texto.strip()).rstrip(".")
    corto = objetivo if len(objetivo) < 110 else objetivo[:110].rsplit(" ", 1)[0] + "…"
    minutos = 30 * bloques
    inicio = ("Inicio (5-10 min): en semicírculo, se presenta la experiencia con una pregunta, canción o "
              "elemento sorpresa que despierte la curiosidad del grupo.")
    desarrollo = (f"Desarrollo ({minutos - 15} min): {EXPERIENCIAS_PARVULARIA.get(clave_asig, EXPERIENCIAS_PARVULARIA['p_identidad'])} "
                  "La educadora y la técnico median con preguntas abiertas y registran lo observado.")
    cierre = "Cierre (5-10 min): conversación sobre lo vivido y lo aprendido, valorando lo que cada niño y niña logró."
    return {
        "nivel": "parvularia", "nivel_nombre": "Experiencia de aprendizaje",
        "objetivo_clase": f"{_verbo(oa_texto).capitalize()} {contenido}.",
        "actividades": "\n".join([inicio, desarrollo, cierre]),
        "recursos": "Material concreto y lúdico, espacios del aula y del patio, registro de observación",
        "formativas": [{"nombre": n, "descripcion": d} for n, d in FORMATIVAS_PARVULARIA],
        "sumativa": _sumativa_parvularia([(oa_texto, 1)]),
        "indicadores": [f"Muestra avances, en el juego o la conversación, en: {corto[0].lower() + corto[1:]}.",
                        "Participa con interés y comunica lo que hizo."],
    }


def proponer_clase(oa_texto, clave_asig, bloques=2):
    """Propuesta de clase a partir del OA: inicio, desarrollo, cierre y evaluación formativa."""
    if es_nucleo(clave_asig):
        return _proponer_experiencia(oa_texto, clave_asig, bloques)
    nivel = nivel_bloom(oa_texto)
    contenido = _contenido(oa_texto)
    banco = DESARROLLO.get(clave_asig, {}).get(nivel) or DESARROLLO_GENERAL[nivel]
    minutos = 45 * bloques
    inicio_min, cierre_min = round(minutos * 0.15), round(minutos * 0.15)
    formativa = FORMATIVAS[nivel][0]
    inicio = (f"Inicio ({inicio_min} min): se comparte el objetivo de la clase y se activan conocimientos previos "
              f"con una pregunta o situación desafiante sobre {contenido[:90].rstrip(',;')}.")
    desarrollo = f"Desarrollo ({minutos - inicio_min - cierre_min} min): " + " ".join(banco)
    if len(FORMATIVAS[nivel]) > 1:
        desarrollo += f" Monitoreo formativo: {FORMATIVAS[nivel][1][0].lower()}."
    cierre = (f"Cierre ({cierre_min} min): síntesis de lo aprendido con los estudiantes y {formativa[0].lower()}: "
              f"{formativa[1][0].lower() + formativa[1][1:]}")
    return {
        "nivel": nivel, "nivel_nombre": NOMBRE_NIVEL[nivel],
        "objetivo_clase": f"{_verbo(oa_texto).capitalize()} {contenido}.",
        "actividades": "\n".join([inicio, desarrollo, cierre]),
        "recursos": _recursos(clave_asig, nivel),
        "formativas": [{"nombre": n, "descripcion": d} for n, d in FORMATIVAS[nivel]],
        "sumativa": _sumativa([(oa_texto, 1)]),
        "indicadores": indicadores(oa_texto),
    }


def _recursos(clave, nivel):
    base = {"matematica": "Material concreto, guía de ejercicios, pizarra", "lenguaje": "Texto escolar, textos de lectura, cuaderno",
            "ciencias": "Materiales de laboratorio o del entorno, guía de trabajo", "historia": "Fuentes, mapas, línea de tiempo"}
    extra = {"crear": ", pauta o rúbrica", "analizar": ", organizador gráfico", "evaluar": ", pauta de debate"}
    return base.get(clave, "Texto escolar, guía de trabajo, pizarra") + extra.get(nivel, "")


def indicadores(oa_texto):
    """Indicadores de evaluación sugeridos (lo observable que muestra el logro del OA)."""
    nivel = nivel_bloom(oa_texto)
    contenido = _contenido(oa_texto)
    corto = contenido if len(contenido) < 110 else contenido[:110].rsplit(" ", 1)[0] + "…"
    plantillas = {
        "recordar": ["Identifica {c}.", "Nombra ejemplos relacionados con lo trabajado."],
        "comprender": ["Explica con sus palabras {c}.", "Da ejemplos propios relacionados con el objetivo."],
        "aplicar": ["Aplica procedimientos para {c}.", "Resuelve problemas en contextos nuevos y verifica sus resultados."],
        "analizar": ["Analiza {c}, usando evidencia.", "Establece semejanzas, diferencias o relaciones de causa y efecto."],
        "evaluar": ["Evalúa {c}, con criterios explícitos.", "Fundamenta su postura con evidencia y considera otras visiones."],
        "crear": ["Produce un trabajo que muestra {c}.", "Revisa y mejora su producto a partir de la retroalimentación."],
    }
    return [p.format(c=corto) for p in plantillas[nivel]]


def _sumativa(oas_peso):
    """oas_peso: [(texto_oa, n° de clases)] → propuesta de evaluación sumativa con tabla de especificaciones."""
    niveles = Counter()
    for texto, peso in oas_peso:
        niveles[nivel_bloom(texto)] += peso
    principal = max(niveles, key=lambda n: (niveles[n], list(NIVELES_BLOOM).index(n) * -1))
    nombre, descripcion = SUMATIVAS[principal]
    total = sum(p for _, p in oas_peso) or 1
    tabla = []
    for texto, peso in oas_peso:
        pct = round(peso * 100 / total)
        tabla.append({"oa": texto, "porcentaje": pct, "nivel": NOMBRE_NIVEL[nivel_bloom(texto)],
                      "items": max(1, round(pct / 10))})
    return {"tipo": nombre, "descripcion": descripcion, "nivel": NOMBRE_NIVEL[principal],
            "tabla": tabla, "rubrica": CRITERIOS_RUBRICA[principal], "niveles_logro": NIVELES_LOGRO}


def evaluacion_de_unidad(ac, unidad=None):
    """Sugiere la evaluación sumativa de una unidad según lo planificado: OA trabajados y n° de clases de cada uno."""
    clases = ac.clases.prefetch_related("oas")
    if unidad:
        clases = clases.filter(unidad=unidad)
    conteo = OrderedDict()
    sin_oa = 0
    for c in clases.order_by("fecha", "id"):
        oas = list(c.oas.all())
        if not oas:
            sin_oa += 1
            if c.objetivo.strip():
                conteo[c.objetivo.strip()] = conteo.get(c.objetivo.strip(), 0) + 1
            continue
        for oa in oas:
            clave = str(oa)
            conteo[clave] = conteo.get(clave, 0) + 1
    if not conteo:
        return None
    if es_nucleo(clave_asignatura(ac.asignatura.nombre, ac.asignatura.tipo)):
        propuesta = _sumativa_parvularia(list(conteo.items()))
        propuesta.update(n_clases=clases.count(), sin_oa=sin_oa, unidad=unidad or "todas las unidades",
                         formativas=[{"nombre": n, "descripcion": d} for n, d in FORMATIVAS_PARVULARIA])
        return propuesta
    propuesta = _sumativa(list(conteo.items()))
    propuesta["n_clases"] = clases.count()
    propuesta["sin_oa"] = sin_oa
    propuesta["unidad"] = unidad or "todas las unidades"
    niveles = {nivel_bloom(t) for t in conteo}
    propuesta["formativas"] = []
    vistos = set()
    for n in NIVELES_BLOOM:
        if n in niveles:
            for nombre, desc in FORMATIVAS[n][:2]:
                if nombre not in vistos:
                    vistos.add(nombre)
                    propuesta["formativas"].append({"nombre": nombre, "descripcion": desc})
    return propuesta
