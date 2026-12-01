"""Constructor de objetivos de clase según la rúbrica de la Evaluación Docente (Portafolio Docentemás).

Parte del OA del currículum nacional (Mineduc) y arma el objetivo de la clase con las partes que la rúbrica
«Formulación de objetivos de aprendizaje» (Módulo 1, Tarea 1) pide que se vean: la habilidad y el conocimiento que
deben desarrollar los estudiantes y, para el nivel Destacado, la actitud. Luego revisa lo escrito con esos criterios.

Todo funciona con reglas, sin internet ni IA. Lo que viene textual o casi textual de los documentos oficiales está en
FUENTES y CRITERIOS con su origen; lo que es criterio propio de Pupitre (inferido) lleva `inferido=True` y así se
muestra al docente.
"""
import re
from collections import OrderedDict

from . import curriculo
from .curriculo import NIVELES_BLOOM, NOMBRE_NIVEL, _sin_tildes

# --------------------------------------------------------------------------- fuentes oficiales (2026)

FUENTES = [
    {"titulo": "Rúbricas Portafolio 2026 · Educación Básica Generalista 1° a 4°",
     "detalle": "Módulo 1, Tarea 1: indicadores «Formulación de objetivos de aprendizaje» (p. 6) y «Relación entre "
                "actividades y objetivos» (p. 7). Módulo 2: «Contribución de las actividades al logro de los "
                "objetivos» (p. 21).",
     "url": "https://evaluaciondocentechile.cl/wp-content/uploads/2026/06/Rubricas-Educacion-Basica-Generalista_2026.pdf"},
    {"titulo": "Manual Portafolio 2026 · 7° Básico a 4° Medio",
     "detalle": "Tarea 1 (pp. 14-17): objetivos que indican habilidades y conocimientos, derivados del OA vigente; "
                "los elementos actitudinales pueden enriquecerlos. Tarea 4 (clase grabada): el objetivo se define a "
                "partir de un OA y no es necesario abordar el OA completo.",
     "url": "https://evaluaciondocentechile.cl/wp-content/uploads/2026/06/Manual-7%C2%B0-y-8%C2%B0-y-Educacion-Media-2026.pdf"},
    {"titulo": "Docentemás · Indicadores del Portafolio, Módulo 1",
     "detalle": "Orientaciones por indicador (p. ej. «Relación entre actividades y objetivos»).",
     "url": "https://www.docentemas.cl/recursos-de-apoyo/indicadores-del-portafolio/modulo-1/"},
]

# Indicador «Formulación de objetivos de aprendizaje» (Rúbricas 2026, Básica Generalista, p. 6). Paráfrasis cercana.
NIVELES_RUBRICA = OrderedDict([
    ("insatisfactorio", "No cumple con la condición del nivel Básico."),
    ("basico", "La mayoría de los objetivos dan cuenta de las habilidades y conocimientos que se propone alcanzar "
               "con sus estudiantes."),
    ("competente", "Todos los objetivos propuestos dan cuenta de las habilidades y conocimientos."),
    ("destacado", "Cumple Competente y además integra conocimientos, habilidades y actitudes en los objetivos."),
])
NOMBRE_NIVEL_RUBRICA = {"insatisfactorio": "Insatisfactorio", "basico": "Básico", "competente": "Competente",
                        "destacado": "Destacado"}

AVISO_ALCANCE = ("La rúbrica evalúa el conjunto de objetivos de las experiencias del portafolio; aquí se revisa un "
                 "objetivo a la vez, como apoyo. El nivel que muestra Pupitre es una estimación, no un puntaje oficial.")

# --------------------------------------------------------------------------- bancos de apoyo

# Verbos en infinitivo que expresan una habilidad de los estudiantes, por nivel de Bloom (de más simple a más compleja).
VERBOS = OrderedDict([
    ("recordar", ["identificar", "reconocer", "nombrar", "localizar", "enumerar", "describir"]),
    ("comprender", ["explicar", "describir", "clasificar", "ejemplificar", "interpretar", "resumir", "inferir"]),
    ("aplicar", ["aplicar", "resolver", "calcular", "representar", "utilizar", "demostrar", "construir"]),
    ("analizar", ["analizar", "comparar", "relacionar", "contrastar", "distinguir", "organizar", "investigar"]),
    ("evaluar", ["evaluar", "argumentar", "fundamentar", "justificar", "valorar", "juzgar", "criticar"]),
    ("crear", ["crear", "diseñar", "producir", "elaborar", "componer", "proponer", "escribir"]),
])

# Verbos que describen la tarea del docente y no el aprendizaje (nota 1 del indicador).
VERBOS_DOCENTE = ["ensenar", "ensenarles", "presentar a los", "presentar a las", "presentarles", "mostrar a los",
                  "mostrarles", "exponer a los", "dar a conocer", "introducir el", "introducir la", "introducir los",
                  "introducir las", "entregar a los", "entregarles", "explicar a los", "explicarles", "reforzar",
                  "repasar con", "lograr que", "conseguir que", "motivar a", "guiar a", "facilitar", "orientar a"]
# Palabras que delatan que el «objetivo» solo describe la actividad (nota 1 del indicador).
PALABRAS_ACTIVIDAD = ["guia", "ficha", "video", "pelicula", "taller", "disertacion", "power point", "powerpoint", "ppt",
                      "cuaderno", "worksheet", "salida pedagogica", "trabajo en grupo", "trabajo grupal"]
VERBOS_ACTIVIDAD = ["realizar", "completar", "ver", "observar un video", "trabajar", "desarrollar la guia",
                    "responder la", "hacer", "participar en", "copiar", "pintar", "colorear", "jugar"]

# Actitudes para enriquecer el objetivo (síntesis de las «Actitudes» de las Bases Curriculares por asignatura).
ACTITUDES = {
    "matematica": ["manifestando curiosidad e interés por el aprendizaje de las matemáticas",
                   "mostrando esfuerzo y perseverancia ante los desafíos",
                   "abordando de manera flexible y creativa la búsqueda de soluciones"],
    "lenguaje": ["demostrando interés y una actitud activa frente a la lectura",
                 "respetando las opiniones de los demás en el diálogo",
                 "valorando la escritura como forma de expresar ideas"],
    "ciencias": ["mostrando curiosidad e interés por comprender los fenómenos del entorno",
                 "trabajando con rigor y siguiendo normas de seguridad",
                 "valorando el trabajo colaborativo en la investigación"],
    "ciencias_ciudadania": ["valorando el conocimiento científico para tomar decisiones informadas",
                            "mostrando responsabilidad con el cuidado del medioambiente"],
    "historia": ["respetando la diversidad de opiniones y puntos de vista",
                 "valorando el patrimonio y la identidad de su comunidad",
                 "mostrando una actitud crítica y fundamentada frente a la información"],
    "ciudadania": ["valorando la participación democrática", "respetando los derechos de todas las personas"],
    "filosofia": ["mostrando apertura frente a ideas distintas a las propias",
                  "argumentando con respeto y honestidad intelectual"],
    "ingles": ["manifestando interés por conocer otras culturas",
               "demostrando confianza al expresarse en inglés"],
    "artes": ["valorando la expresión artística propia y la de sus pares", "demostrando disposición a crear con libertad"],
    "musica": ["valorando la música como forma de expresión", "respetando el trabajo musical de sus pares"],
    "educacion_fisica": ["respetando las reglas y a sus compañeros", "valorando los beneficios de la actividad física"],
    "tecnologia": ["trabajando de forma colaborativa y responsable", "demostrando creatividad e iniciativa"],
    "orientacion": ["respetando la diversidad y los sentimientos de los demás", "manifestando empatía y confianza"],
    "religion": ["respetando las creencias de los demás", "valorando la convivencia fraterna"],
}
ACTITUDES_GENERALES = ["trabajando colaborativamente y respetando las ideas de los demás",
                       "mostrando perseverancia y rigor en su trabajo",
                       "manifestando interés y curiosidad por aprender"]
ACTITUDES_PARVULARIA = ["disfrutando de la experiencia junto a sus pares", "manifestando curiosidad e interés",
                        "respetando turnos y acuerdos del grupo"]

PALABRAS_VACIAS = set("""a al ante bajo con contra de del desde durante e el en entre hacia hasta la las lo los
mediante o otro otros otra otras para por segun sin sobre su sus tal u un una unas uno unos y que se como cual cuales
mas muy ya sea tanto ellos ellas este esta estos estas ese esa esos esas aquel etc entre otros otras diversas diversos
distintas distintos diferentes variados variadas propio propia propios propias""".split())

# --------------------------------------------------------------------------- utilidades


def _palabras(texto):
    return [p for p in re.findall(r"[a-zñ]+", _sin_tildes(texto)) if len(p) > 3 and p not in PALABRAS_VACIAS]


def _raiz(p):
    return p[:6]


def sin_codigo(oa_texto):
    return re.sub(r"^\s*OA\s*\d+\s*[:.-]?\s*", "", (oa_texto or "").strip(), flags=re.IGNORECASE)


def verbo_inicial(texto):
    m = re.match(r"^\s*(?:que\s+(?:los|las|el|la)\s+\w+\s+)?([a-záéíóúñ]+)", sin_codigo(texto), re.IGNORECASE)
    return (m.group(1) if m else "").lower()


def _todos_los_verbos():
    vistos = {}
    for nivel, verbos in VERBOS.items():
        for v in verbos:
            vistos.setdefault(_sin_tildes(v), nivel)
    for nivel, verbos in NIVELES_BLOOM.items():
        for v in verbos:
            if " " not in v:
                vistos.setdefault(v, nivel)
    return vistos


VERBOS_HABILIDAD = _todos_los_verbos()


def _es_infinitivo(v):
    return _sin_tildes(v).endswith(("ar", "er", "ir", "arse", "erse", "irse"))


def nivel_de_verbo(verbo):
    return VERBOS_HABILIDAD.get(_sin_tildes(verbo))


def habilidades_en(texto):
    """Verbos de habilidad presentes en el objetivo (infinitivos conocidos o coordinados con «y»/coma)."""
    t = _sin_tildes(sin_codigo(texto))
    t = re.split(r"\b(?:demostrando|mostrando|manifestando|valorando|respetando|trabajando|abordando|"
                 r"disfrutando|argumentando|reconociendo la importancia)\b", t)[0]
    encontrados = []
    m = _SUBJ.match(t)
    if m and infinitivo_de_subjuntivo(m.group(1)):
        encontrados.append(infinitivo_de_subjuntivo(m.group(1)))
    actividad = {_sin_tildes(v) for v in VERBOS_ACTIVIDAD if " " not in v}
    for p in re.findall(r"[a-zñ]+", t):
        if (p in VERBOS_HABILIDAD or p in VERBOS_EXTRA) and _es_infinitivo(p) and p not in encontrados \
                and p not in actividad:
            encontrados.append(p)
    return encontrados


def _es_verbo(palabra):
    p = _sin_tildes(palabra)
    return _es_infinitivo(p) and (p in VERBOS_HABILIDAD or p in VERBOS_EXTRA)


# Infinitivos frecuentes en los OA que no están en los bancos de Bloom.
VERBOS_EXTRA = {"leer", "escribir", "comunicar", "expresar", "formular", "opinar", "ejecutar", "cantar", "tocar",
                "dibujar", "pintar", "modelar", "cuantificar", "contar", "comprender", "conocer", "obtener",
                "desarrollar", "practicar", "seleccionar", "planificar", "revisar", "editar", "transformar",
                "determinar", "verificar", "graficar", "interpretar", "reflexionar", "dialogar", "asumir"}

_SUBJ = re.compile(r"^\s*que\s+(?:los|las|el|la|cada)\s+(?:\w+\s+){0,3}?(\w+(?:an|en))\b")


def infinitivo_de_subjuntivo(forma):
    """«identifiquen» → «identificar», «comprendan» → «comprender» (solo verbos conocidos)."""
    f = _sin_tildes(forma)
    raiz = f[:-2]
    candidatos = [raiz + "ar", raiz + "er", raiz + "ir"]
    if raiz.endswith("qu"):
        candidatos.insert(0, raiz[:-2] + "car")
    if raiz.endswith("gu"):
        candidatos.insert(0, raiz[:-2] + "gar")
    if raiz.endswith("c"):
        candidatos.append(raiz[:-1] + "zar")
    if raiz.endswith("uelv"):
        candidatos.insert(0, raiz[:-4] + "olver")
    return next((c for c in candidatos if c in VERBOS_HABILIDAD or c in VERBOS_EXTRA), None)


def analizar_oa(oa_texto):
    """Separa el OA en cláusulas [{verbos, contenido}] y en condiciones (para qué, cómo) aprovechables en una clase."""
    t = sin_codigo(oa_texto).rstrip(". ")
    t = re.sub(r"^demostrar\s+(?:que\s+comprenden|comprensi[oó]n\s+(?:de|del))\s+", "comprender ", t, flags=re.IGNORECASE)
    condiciones = []
    m = re.search(r"\s*(?:,\s*)?\b(para\s+[^;]+)$", t)
    if m and len(t[:m.start()].split()) >= 4:
        condiciones.append(m.group(1).strip(" ,."))
        t = t[:m.start()]
    t = re.sub(r"\s*\((?:p\.\s*ej\.|por ejemplo|como|ej\.)?[^)]*\)", "", t)  # ejemplos entre paréntesis
    clausulas = []
    # cortes: «; », «, y <verbo>», « y <verbo>», «, <verbo>»
    trozos = re.split(r"\s*;\s*|,?\s+(?:y|e)\s+(?=\w+r\b)|,\s+(?=\w+r\b)", t)
    pendientes = []
    for trozo in trozos:
        trozo = trozo.strip(" ,.")
        if not trozo:
            continue
        palabras = trozo.split()
        primera = palabras[0] if palabras else ""
        if re.match(r"^\w+(?:ando|endo|iendo)$", _sin_tildes(primera)):  # gerundio: es una condición
            condiciones.append(trozo)
            continue
        if len(palabras) == 1 and _es_infinitivo(primera):  # «Probar y explicar los resultados»
            pendientes.append(primera.lower())
            continue
        if _es_verbo(primera) or (_es_infinitivo(primera) and len(palabras) > 1):
            resto = palabras[1:]
            while resto and _sin_tildes(resto[0]).endswith("mente"):  # «leer independientemente y comprender…»
                resto = resto[1:]
            if len(resto) == 0:  # «Identificar y representar cantidades»: el verbo comparte el contenido siguiente
                pendientes.append(primera.lower())
                continue
            verbos = pendientes + [primera.lower()]
            pendientes = []
            clausulas.append({"verbos": verbos, "contenido": " ".join(resto)})
        elif clausulas:
            clausulas[-1]["contenido"] += ", " + trozo
        else:
            clausulas.append({"verbos": pendientes, "contenido": trozo})
            pendientes = []
    for c in clausulas:
        c["contenido"] = re.sub(r"^(?:y|e)\s+", "", c["contenido"]).strip(" ,.")
        g = re.search(r",\s+(\w+(?:ando|endo|iendo)\b.*)$", c["contenido"])  # «…, usando estrategias»: condición
        if g and len(c["contenido"][:g.start()].split()) >= 2:
            condiciones.append(g.group(1).strip(" ,."))
            c["contenido"] = c["contenido"][:g.start()].strip(" ,.")
    return [c for c in clausulas if c["contenido"]], condiciones[:4]


def _n_items(texto):
    """Cuántos contenidos enumera un texto (separados por coma, punto y coma, dos puntos, «y» o «e»)."""
    return len([x for x in re.split(r",|;|:|\by\b|\be\b", _sin_tildes(texto)) if x.strip()])


def fragmentos_oa(oa_texto):
    """Contenidos del OA que pueden abordarse en una clase (no es necesario el OA completo)."""
    clausulas, _ = analizar_oa(oa_texto)
    partes = []
    for c in clausulas:
        partes.append(c["contenido"])
        cabeza, dos_puntos, lista = c["contenido"].partition(":")
        if dos_puntos and len(cabeza.split()) <= 6:  # «narraciones: conflictos, personajes…» → «personajes en narraciones»
            items = [x.strip(" .") for x in re.split(r",\s*|\s+y\s+", lista) if x.strip(" .")]
            partes += [f"{x} en {cabeza.strip()}" for x in items[:6]]
            continue
        sub = [x.strip() for x in re.split(r",\s+|\s+y\s+(?=(?:el|la|los|las|un|una)\b)", c["contenido"])]
        if len(sub) > 1 and len(c["contenido"].split()) > 12:
            partes += [x for x in sub if len(x.split()) >= 3]
    vistos = []
    for p in partes:
        if p and p not in vistos:
            vistos.append(p)
    return vistos[:8], "; ".join(c["contenido"] for c in clausulas)


# --------------------------------------------------------------------------- construcción


def sugerencias(oa_texto, clave_asig, es_parvularia=False):
    """Opciones para armar el objetivo a partir del OA: habilidades, contenidos y actitudes."""
    nivel = curriculo.nivel_bloom(oa_texto)
    clausulas, condiciones = analizar_oa(oa_texto)
    verbos_oa = [v for c in clausulas for v in c["verbos"]]
    verbo_oa = verbos_oa[0] if verbos_oa else ""
    orden = list(VERBOS)
    i = orden.index(nivel) if nivel in orden else 1
    habilidades = OrderedDict()
    for v in verbos_oa:
        n = nivel_de_verbo(v) or nivel
        habilidades[v] = {"verbo": v, "nivel": n, "nivel_nombre": NOMBRE_NIVEL.get(n, ""), "del_oa": True}
    for n in orden[max(0, i - 1): i + 1]:  # el nivel del OA y el anterior (paso intermedio hacia el OA)
        for v in VERBOS[n]:
            habilidades.setdefault(v, {"verbo": v, "nivel": n, "nivel_nombre": NOMBRE_NIVEL[n], "del_oa": False})
    fragmentos, contenido = fragmentos_oa(oa_texto)
    if es_parvularia:
        actitudes = ACTITUDES_PARVULARIA
    else:
        actitudes = ACTITUDES.get(clave_asig, []) + [a for a in ACTITUDES_GENERALES if a not in ACTITUDES.get(clave_asig, [])]
    return {"nivel_oa": nivel, "nivel_oa_nombre": NOMBRE_NIVEL.get(nivel, ""), "verbo_oa": verbo_oa,
            "habilidades": list(habilidades.values()), "contenidos": fragmentos, "contenido_completo": contenido,
            "condiciones": condiciones, "actitudes": actitudes[:6],
            "contenido_sugerido": next((f for f in fragmentos if len(f.split()) <= 16 and _n_items(f) <= 4),
                                       fragmentos[0] if fragmentos else ""),
            "clausulas": [{"habilidad": c["verbos"][0] if c["verbos"] else "", "contenido": c["contenido"]}
                          for c in clausulas]}


def construir(habilidad, contenido, condicion="", actitud=""):
    """Objetivo de clase: [habilidad] + [conocimiento] + [condición o contexto] + [actitud]."""
    habilidad = (habilidad or "").strip().rstrip(".,").lower()
    contenido = (contenido or "").strip().rstrip(".,")
    if not habilidad or not contenido:
        return ""
    if contenido[:1].isupper() and not contenido[:2].isupper():
        contenido = contenido[0].lower() + contenido[1:]
    partes = [f"{habilidad[0].upper()}{habilidad[1:]} {contenido}"]
    if condicion.strip():
        partes.append(condicion.strip().rstrip(".,"))
    texto = " ".join(partes)
    if actitud.strip():
        texto += ", " + actitud.strip().rstrip(".,")
    return texto + "."


# --------------------------------------------------------------------------- revisión con la rúbrica


def _criterio(clave, ok, titulo, detalle, fuente, inferido=False, aviso=False):
    return {"clave": clave, "ok": bool(ok), "aviso": aviso and not ok, "titulo": titulo, "detalle": detalle,
            "fuente": fuente, "inferido": inferido}


F_OBJ = "Rúbrica «Formulación de objetivos de aprendizaje» (Portafolio 2026, Módulo 1)"
F_NOTA = "Nota 1 del indicador «Formulación de objetivos de aprendizaje»"
F_MANUAL = "Manual Portafolio 2026 (Tareas 1 y 4)"
F_M2 = "Rúbrica «Contribución de las actividades al logro de los objetivos» (Módulo 2)"


def revisar(objetivo, oa_texto="", bloques=2, actitudinal=False):
    """Revisa un objetivo de clase con los criterios de la rúbrica y estima el nivel de desempeño."""
    texto = (objetivo or "").strip()
    t = _sin_tildes(sin_codigo(texto))
    primera = verbo_inicial(texto)
    habilidades = habilidades_en(texto)
    criterios = []

    docente = next((v for v in VERBOS_DOCENTE if re.match(rf"^\s*{v}\b", t)), None)
    if docente:
        docente = " ".join(sin_codigo(texto).split()[:len(docente.split())]).lower()
    criterios.append(_criterio(
        "aprendizaje", texto and not docente,
        "Expresa lo que aprenden los estudiantes, no la tarea del docente",
        (f"Comienza con «{docente}», que describe lo que hace el docente. Redáctelo desde el estudiante, "
         f"por ejemplo «Explicar…», «Resolver…»." if docente else
         "Está redactado como aprendizaje de los estudiantes."), F_NOTA))

    actividad = {_sin_tildes(v) for v in VERBOS_ACTIVIDAD if " " not in v}
    tiene_habilidad = bool(habilidades) or bool(primera and _es_infinitivo(primera) and not docente
                                                 and _sin_tildes(primera) not in {"ver", "hacer", "jugar"})
    solo_actividad = not habilidades and any(re.search(rf"\b{p}\b", t) for p in PALABRAS_ACTIVIDAD)
    criterios.append(_criterio(
        "habilidad", tiene_habilidad and not solo_actividad,
        "Indica la habilidad que desarrollan (verbo observable)",
        ("Habilidad: " + ", ".join(habilidades) + "." if habilidades else
         "No se reconoce una habilidad. Use un verbo en infinitivo que se pueda observar (identificar, explicar, "
         "resolver, comparar, argumentar, crear…)." if not solo_actividad else
         "Parece describir la actividad (guía, video, taller…) y no el aprendizaje. Diga qué habilidad se desarrolla "
         "con esa actividad."), F_OBJ))

    palabras_contenido = [p for p in _palabras(t) if p not in VERBOS_HABILIDAD and p not in VERBOS_EXTRA]
    tras_verbo = len(re.sub(r"^\s*(?:que\s+\w+\s+\w+\s+)?\w+\s*", "", t).split())
    hay_contenido = bool(palabras_contenido) and tras_verbo >= 1
    criterios.append(_criterio(
        "conocimiento", hay_contenido,
        "Indica el conocimiento o contenido que se aprende",
        "Se reconoce el contenido de la clase." if hay_contenido else
        "Falta decir sobre qué se aplica la habilidad (concepto, procedimiento, tipo de texto, período…).", F_OBJ))

    cuerpo = re.split(r",\s*(?:demostrando|mostrando|manifestando|valorando|respetando|trabajando|abordando|"
                     r"disfrutando|argumentando|reconociendo)", t)[0]
    n_contenidos = _n_items(cuerpo)
    demasiado = len(habilidades) > 2 or n_contenidos > 5 or len(t.split()) > 45
    criterios.append(_criterio(
        "foco", texto and not demasiado,
        "Es acotado: no acumula demasiadas habilidades ni contenidos",
        ("Tiene " + (f"{len(habilidades)} habilidades" if len(habilidades) > 2 else "muchos contenidos") +
         ". La rúbrica advierte que un objetivo con demasiadas habilidades o conocimientos no da cuenta del "
         "aprendizaje: elija lo central de esta clase." if demasiado else
         "Tiene un foco claro."), F_NOTA))

    if oa_texto:
        comunes = {_raiz(p) for p in _palabras(sin_codigo(oa_texto))} & {_raiz(p) for p in palabras_contenido}
        nivel_oa = curriculo.nivel_bloom(oa_texto)
        orden = list(VERBOS)
        nivel_obj = nivel_de_verbo(habilidades[0]) if habilidades else None
        mas_alto = nivel_obj and orden.index(nivel_obj) > orden.index(nivel_oa) + 1
        criterios.append(_criterio(
            "coherencia_oa", bool(comunes) and not mas_alto,
            "Deriva del OA declarado por el Ministerio",
            ("Comparte el contenido del OA" + (f" y su habilidad es de nivel «{NOMBRE_NIVEL[nivel_obj]}»" if nivel_obj else "")
             + "." if comunes and not mas_alto else
             "No comparte contenido con el OA elegido: revise que el objetivo se desprenda de ese OA."
             if not comunes else
             f"La habilidad («{NOMBRE_NIVEL[nivel_obj]}») está muy por sobre la del OA («{NOMBRE_NIVEL[nivel_oa]}»).")
            + " El Manual pide que los objetivos se relacionen con el o los OA vigentes.",
            F_MANUAL + "; comparación de palabras y nivel de Bloom: criterio de Pupitre", inferido=True))

        largo_oa = len(sin_codigo(oa_texto).split())
        copia = largo_oa > 18 and len(set(_palabras(t)) ^ set(_palabras(sin_codigo(oa_texto)))) < 4
        criterios.append(_criterio(
            "lograble", not copia and (bloques or 2) * 45 >= 30 * max(1, len(habilidades)),
            f"Es lograble en la clase ({bloques} bloque{'s' if bloques != 1 else ''})",
            ("Copia el OA completo, que suele abarcar varias clases. No es necesario abordar el OA completo: "
             "acótelo a la parte que se trabaja hoy." if copia else
             "Parece abordable en el tiempo de la clase." if (bloques or 2) * 45 >= 30 * max(1, len(habilidades))
             else "Son varias habilidades para poco tiempo: considere dejar una para otra clase."),
            F_MANUAL + " y " + F_M2 + " (tiempo adecuado); la estimación es de Pupitre", inferido=True, aviso=True))

    actitud = re.search(r",\s*(demostrando|mostrando|manifestando|valorando|respetando|trabajando|abordando|"
                        r"disfrutando|argumentando|reconociendo)\b", t) or \
        any(re.search(rf"\b{w}\b", t) for w in ["actitud", "respeto", "perseverancia", "responsabilidad", "interes",
                                                "curiosidad", "empatia", "colaborativ"])
    criterios.append(_criterio(
        "actitud", actitud, "Integra una actitud (nivel Destacado)",
        "Integra habilidad, conocimiento y actitud." if actitud else
        "Opcional: agregar una actitud (p. ej. «…, respetando las opiniones de los demás») lleva el objetivo al "
        "nivel Destacado.", F_OBJ, aviso=True))

    por_clave = {c["clave"]: c for c in criterios}
    if actitudinal and actitud and por_clave["aprendizaje"]["ok"]:
        nivel = "competente"  # objetivo solo actitudinal: debe decir la actitud y respecto de qué
    elif not all(por_clave[k]["ok"] for k in ("aprendizaje", "habilidad", "conocimiento")):
        nivel = "insatisfactorio"
    elif not por_clave["foco"]["ok"]:
        nivel = "basico"
    elif actitud:
        nivel = "destacado"
    else:
        nivel = "competente"
    return {"criterios": criterios, "nivel": nivel, "nivel_nombre": NOMBRE_NIVEL_RUBRICA[nivel],
            "descriptor": NIVELES_RUBRICA[nivel], "aviso": AVISO_ALCANCE,
            "nota_error_conceptual": "Si los objetivos tienen un error conceptual, el indicador «Relación entre "
                                     "actividades y objetivos» se evalúa Insatisfactorio. Pupitre no puede "
                                     "detectarlo: revíselo usted."}


def contexto_rubrica():
    """Lo que muestra la plantilla del constructor en «¿En qué se basa?»."""
    return {"niveles": [(NOMBRE_NIVEL_RUBRICA[k], v) for k, v in NIVELES_RUBRICA.items()], "fuentes": FUENTES}
