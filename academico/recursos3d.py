"""Recursos 3D animados ligados a OA del currículum nacional.

Cada recurso es una escena interactiva (three.js, sin archivos pesados: la geometría se arma en el navegador) que se
muestra junto al OA correspondiente en «Currículum nacional» y se puede proyectar en sala a pantalla completa.
Para agregar uno nuevo: se crea la escena en static/pupitre/recursos3d.js y se registra aquí con los OA que apoya.
"""

RECURSOS = {
    "ciclo-del-agua": {
        "titulo": "El ciclo del agua",
        "descripcion": "El Sol calienta el mar, el vapor sube y forma nubes, llueve sobre la cordillera y el agua "
                       "vuelve al mar por los ríos y bajo la tierra.",
        "oas": [("ciencias", 2, 11), ("ciencias", 2, 9)],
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
        "oas": [("ciencias", 5, 1), ("ciencias", 8, 2)],
    },
}

_POR_OA = {oa: slug for slug, r in RECURSOS.items() for oa in r["oas"]}


def para(oa):
    """Recurso 3D del OA oficial (o None). Los OA propios del establecimiento no tienen recurso."""
    if oa.establecimiento_id or oa.asignatura_propia_id:
        return None
    slug = _POR_OA.get((oa.asignatura, oa.grado, oa.numero))
    return {"slug": slug, **RECURSOS[slug]} if slug else None
