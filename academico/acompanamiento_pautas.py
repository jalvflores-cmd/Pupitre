"""Pautas de acompañamiento al aula: observación de clase por momento (inicio, desarrollo y cierre) y modelo de
retroalimentación al docente.

Los indicadores están alineados con el Marco para la Buena Enseñanza (MBE, Mineduc/CPEIP 2021; dominios B y C,
estándares 5 a 9) y con los indicadores del Módulo 2 (clase grabada) de las rúbricas del Portafolio de la
Evaluación Docente 2026. Los niveles son los mismos de la rúbrica: Insatisfactorio, Básico, Competente y Destacado.
La redacción de cada indicador y el reparto por momento de la clase son criterio de Pupitre (no textuales).

Propiedad de Javier Álvarez Flores.
"""
from collections import OrderedDict

FUENTES = [
    {"titulo": "Marco para la Buena Enseñanza (CPEIP, 2021)",
     "detalle": "Dominio B «Creación de un ambiente propicio para el aprendizaje» (estándares 5 y 6) y Dominio C "
                "«Enseñanza para el aprendizaje de todos/as los/as estudiantes» (estándares 7, 8 y 9)."},
    {"titulo": "Rúbricas Portafolio 2026 · Módulo 2 (clase grabada)",
     "detalle": "Ambiente de aula; Promoción de la participación; Contribución de las actividades al logro de los "
                "objetivos; Promoción de habilidades para el aprendizaje profundo; Uso de conocimientos y "
                "experiencias de los estudiantes; Uso de los desempeños de los estudiantes; Equidad de género.",
     "url": "https://evaluaciondocentechile.cl/wp-content/uploads/2026/06/Rubricas-Educacion-Basica-Generalista_2026.pdf"},
]

ESTANDARES = {
    5: "E5 · Ambiente respetuoso y organizado",
    6: "E6 · Desarrollo personal y social",
    7: "E7 · Estrategias de enseñanza para aprendizajes profundos",
    8: "E8 · Desarrollo de habilidades de pensamiento",
    9: "E9 · Evaluación y retroalimentación para el aprendizaje",
}

# Indicadores del Módulo 2 del Portafolio (clase grabada) con los que se relaciona cada indicador de la pauta
M2 = {
    "ambiente": "Ambiente de aula",
    "participacion": "Promoción de la participación",
    "actividades": "Contribución de las actividades al logro de los objetivos",
    "habilidades": "Promoción de habilidades para el aprendizaje profundo",
    "experiencias": "Uso de conocimientos y experiencias de los estudiantes",
    "desempenos": "Uso de los desempeños de los estudiantes",
    "genero": "Promoción de la equidad de género",
}

NIVELES = OrderedDict([
    (4, ("Destacado", "Se observa de forma consistente y con calidad; los estudiantes se apropian de la práctica.")),
    (3, ("Competente", "Se observa de forma adecuada y consistente durante la clase.")),
    (2, ("Básico", "Se observa de forma parcial u ocasional, o con imprecisiones.")),
    (1, ("Insatisfactorio", "No se observa cuando correspondía, o se observa con errores que afectan el aprendizaje.")),
    (0, ("No observado", "No correspondía o no se alcanzó a observar: no cuenta en el promedio.")),
])
CORTOS = {4: "D", 3: "C", 2: "B", 1: "I", 0: "NO"}

# momento -> (título, descripción, [(código, indicador, estándar MBE, indicador M2 o None)])
MOMENTOS = OrderedDict([
    ("inicio", ("Inicio de la clase", "Primeros minutos: disposición, propósito y conexión con lo que saben.", [
        ("I1", "Inicia puntualmente y establece rutinas que organizan el trabajo desde el comienzo.", 5, "ambiente"),
        ("I2", "Comunica el objetivo de la clase en lenguaje comprensible: qué aprenderán (habilidad y "
               "conocimiento) y para qué.", 7, "actividades"),
        ("I3", "Activa conocimientos previos y experiencias de los estudiantes y los conecta con el nuevo "
               "aprendizaje.", 7, "experiencias"),
        ("I4", "Genera interés vinculando el contenido con el contexto, intereses o vida cotidiana de los "
               "estudiantes.", 7, "experiencias"),
        ("I5", "Explicita los criterios de logro: qué deberán demostrar los estudiantes al terminar.", 9, None),
    ])),
    ("desarrollo", ("Desarrollo de la clase", "Cuerpo de la clase: enseñanza, práctica y monitoreo.", [
        ("D1", "Explica con precisión disciplinar, usando ejemplos, modelos o representaciones adecuadas.", 7,
         "actividades"),
        ("D2", "Las actividades son coherentes con el objetivo y desafiantes (altas expectativas para todos).", 7,
         "actividades"),
        ("D3", "Formula preguntas y tareas que promueven pensamiento crítico y creativo (analizar, argumentar, "
               "crear), no solo recordar.", 8, "habilidades"),
        ("D4", "Promueve la participación activa de todos, incluidos quienes participan menos.", 7,
         "participacion"),
        ("D5", "Atiende la diversidad: ajusta explicaciones, apoyos o actividades según necesidades (PIE, NEE, "
               "ritmos).", 7, "participacion"),
        ("D6", "Monitorea el trabajo y verifica la comprensión durante la clase, ajustando sobre la marcha.", 9,
         "desempenos"),
        ("D7", "Retroalimenta de forma oportuna y específica, usando los desempeños de los estudiantes para que "
               "avancen.", 9, "desempenos"),
        ("D8", "Mantiene un clima de respeto: normas claras, trato cordial y manejo formativo de la conducta.", 5,
         "ambiente"),
        ("D9", "Promueve la equidad de género y el trato igualitario en la participación y las expectativas.", 5,
         "genero"),
        ("D10", "Fomenta habilidades socioemocionales y de convivencia (colaboración, escucha, autorregulación).",
         6, "ambiente"),
        ("D11", "Usa el tiempo con eficiencia: transiciones ágiles, materiales listos y foco en el aprendizaje.", 5,
         "ambiente"),
    ])),
    ("cierre", ("Cierre de la clase", "Últimos minutos: consolidar, verificar y proyectar.", [
        ("C1", "Sintetiza, o pide a los estudiantes sintetizar, lo aprendido en relación con el objetivo.", 7,
         "actividades"),
        ("C2", "Verifica el logro del objetivo con una evidencia (ticket de salida, preguntas, producto).", 9,
         "desempenos"),
        ("C3", "Promueve la metacognición: los estudiantes reflexionan sobre cómo aprendieron y sus "
               "dificultades.", 8, "habilidades"),
        ("C4", "Proyecta el aprendizaje: lo conecta con la clase siguiente o con su aplicación.", 7, None),
        ("C5", "Cierra en el tiempo previsto y con orden, sin cortar el trabajo de los estudiantes.", 5, "ambiente"),
    ])),
])

INDICADORES = OrderedDict((cod, {"codigo": cod, "texto": texto, "estandar": est, "m2": m2, "momento": momento})
                          for momento, (_, _, lista) in MOMENTOS.items() for cod, texto, est, m2 in lista)

# Modelo de retroalimentación (5 pasos): reconocer, reflexionar, focalizar, acordar y hacer seguimiento.
PASOS_RETRO = [
    ("reconocimiento", "1. Reconocer", "Fortalezas observadas, con evidencia concreta de la clase."),
    ("preguntas_reflexion", "2. Reflexionar", "Preguntas para que el docente analice su clase "
                                              "(¿qué funcionó?, ¿qué evidencia tienes de que aprendieron?)."),
    ("foco_mejora", "3. Focalizar", "Un aspecto de mejora priorizado (uno solo, el de mayor impacto)."),
    ("acciones", "4. Acordar", "Estrategia o acción concreta que el docente aplicará y cómo se verá en la clase."),
    ("apoyos", "5. Apoyar y hacer seguimiento", "Apoyos que comprometen el equipo directivo o UTP (modelamiento, "
                                                "material, observación entre pares) y fecha de la próxima visita."),
]

PREGUNTAS_SUGERIDAS = [
    "¿Qué esperabas que aprendieran tus estudiantes en esta clase? ¿Cómo sabes si lo lograron?",
    "¿Qué momento de la clase crees que funcionó mejor? ¿Por qué?",
    "Si volvieras a hacer esta clase, ¿qué cambiarías?",
    "¿Qué estudiantes participaron menos? ¿Qué podrías hacer para incluirlos?",
    "¿Cómo usaste las respuestas o errores de los estudiantes para ajustar la clase?",
]


def nivel_nombre(valor):
    return NIVELES.get(valor, ("—", ""))[0]


def promedio(valores):
    """Promedio de niveles (1 a 4) sin contar los «No observado»."""
    vals = [v for v in valores if v]
    return round(sum(vals) / len(vals), 2) if vals else None


def nivel_de_promedio(prom):
    """Nivel equivalente a un promedio (redondeo al más cercano)."""
    if prom is None:
        return ""
    return NIVELES[max(1, min(4, int(prom + 0.5)))][0]


def resumen(valoraciones):
    """{momento: promedio} + "total" para un diccionario {código: nivel}."""
    salida = OrderedDict()
    for momento, (_, _, lista) in MOMENTOS.items():
        salida[momento] = promedio([int(valoraciones.get(c, 0) or 0) for c, *_ in lista])
    salida["total"] = promedio([int(v or 0) for c, v in valoraciones.items() if c in INDICADORES])
    return salida
