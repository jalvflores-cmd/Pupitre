"""Recursos 3D animados ligados a OA del currículum nacional.

Cada recurso es una escena interactiva (three.js, sin archivos pesados: la geometría se arma en el navegador) que se
muestra junto al OA correspondiente en «Currículum nacional», se sugiere al planificar una clase con ese OA y se
puede proyectar en sala a pantalla completa.

Para agregar uno nuevo: se crea la escena en static/pupitre/escenas/<slug>.js (función por defecto que recibe el
contexto común de recursos3d.js) y se registra aquí con los OA que apoya: (asignatura, grado, número de OA); los
electivos del plan diferenciado usan grado 0.
"""

RECURSOS = {
    # --- Ciencias Naturales (escenas en recursos3d.js) ---
    "ciclo-del-agua": {
        "titulo": "El ciclo del agua",
        "descripcion": "El Sol calienta el mar, el vapor sube y forma nubes, llueve sobre la cordillera y el agua "
                       "vuelve al mar por los ríos y bajo la tierra.",
        "oas": [("ciencias", 2, 11), ("ciencias", 2, 9), ("ciencias", 6, 13)],
    },
    "sistema-solar": {
        "titulo": "El Sistema Solar",
        "descripcion": "El Sol y los ocho planetas en sus órbitas; la Tierra gira sobre su eje (día y noche) y "
                       "alrededor del Sol (año), acompañada por la Luna. Tamaños y distancias no están a escala.",
        "oas": [("ciencias", 3, 11), ("ciencias", 3, 12), ("ciencias", 1, 11)],
    },
    "celula": {
        "titulo": "La célula animal y vegetal",
        "descripcion": "Organelos de la célula animal y de la vegetal (pared celular, cloroplastos y vacuola "
                       "central). Haga clic en un nombre para ver su función.",
        "oas": [("ciencias", 5, 1), ("ciencias", 8, 2), ("e_biologia_celular_y_molecular", 0, 1)],
    },
    # --- Física y química (escenas en escenas/) ---
    "mru-mrua": {
        "titulo": "Movimiento rectilíneo: MRU y MRUA",
        "descripcion": "Dos autos parten juntos: uno con velocidad constante (MRU) y otro que acelera (MRUA). Las "
                       "marcas que dejan cada segundo y los gráficos muestran la diferencia.",
        "oas": [("ciencias", 10, 9), ("e_fisica", 0, 1)],
        "modulo": True,
    },
    "catalisis": {
        "titulo": "Velocidad de reacción y catalizadores",
        "descripcion": "Las mismas moléculas reaccionan en dos recipientes; el que tiene catalizador forma productos "
                       "mucho más rápido porque necesita menos energía de activación.",
        "oas": [("ciencias", 9, 17), ("e_quimica", 0, 2)],
        "modulo": True,
    },
    # --- La Tierra ---
    "capas-tierra": {
        "titulo": "Las capas de la Tierra",
        "descripcion": "Corte de la Tierra: corteza, manto, núcleo externo y núcleo interno. Haga clic en cada capa "
                       "para ver su grosor, su estado y su temperatura.",
        "oas": [("ciencias", 4, 15), ("ciencias", 4, 16)],
        "modulo": True,
    },
    "placas-tectonicas": {
        "titulo": "Placas tectónicas, volcanes y sismos",
        "descripcion": "Cómo se mueven las placas en sus bordes: convergente (como Nazca bajo la Sudamericana, que "
                       "forma la cordillera, volcanes y sismos), divergente y transformante.",
        "oas": [("ciencias", 4, 16), ("ciencias", 7, 9), ("historia", 5, 12), ("ciencias_ciudadania", 0, 5)],
        "modulo": True,
    },
}

_POR_OA = {}
for _slug, _r in RECURSOS.items():
    for _oa in _r["oas"]:
        _POR_OA.setdefault(_oa, []).append(_slug)


def info(slug):
    r = RECURSOS[slug]
    return {"slug": slug, **r, "modulo": f"pupitre/escenas/{slug}.js" if r.get("modulo") else ""}


def para(oa):
    """Recursos 3D (lista) de un OA oficial. Los OA propios del establecimiento no tienen recursos."""
    if oa.establecimiento_id or oa.asignatura_propia_id:
        return []
    return [info(s) for s in _POR_OA.get((oa.asignatura, oa.grado, oa.numero), [])]


def oas_texto(slug):
    """«Ciencias Naturales · 2° básico · OA 11» para cada OA del recurso."""
    from .models import GRADOS_CURRICULUM, ObjetivoAprendizaje

    asignaturas = dict(ObjetivoAprendizaje._meta.get_field("asignatura").choices)
    grados = dict(GRADOS_CURRICULUM)
    return [" · ".join(x for x in (asignaturas.get(a, a), grados[g] if g else "", f"OA {n}") if x)
            for a, g, n in RECURSOS[slug]["oas"]]
