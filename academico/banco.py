"""Banco de preguntas para ensayos SIMCE, DIA y PAES.

Cada establecimiento tiene su banco privado y además existe un banco común de Pupitre (preguntas sin
establecimiento) que solo carga el superadministrador, pensado para pruebas liberadas oficiales (DEMRE, Agencia).

El banco se llena desde archivos (PDF, Word, Excel o texto), el material de apoyo ya subido, una planilla Excel,
a mano, desde el cuadernillo de un ensayo o pidiéndole preguntas nuevas a la IA. Todo lo que entra queda «por
revisar» hasta que UTP lo aprueba. Con las preguntas aprobadas se arman ensayos (a mano o automáticamente, en una o
dos formas) que luego se imprimen, se aplican y se analizan igual que cualquier ensayo.

A la IA solo se envía el contenido de las pruebas: nunca datos de estudiantes.
"""
import random
import re
from io import BytesIO

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from . import ensayos as E
from .forms import BootstrapMixin
from .models import (GRADOS_CURRICULUM, Ensayo, MaterialApoyo, PreguntaBanco, RespuestaEnsayo, TextoBanco,
                     anio_actual)
from .permisos import cursos_visibles, es_solo_lectura, es_superadmin, exigir
from .tenencia import establecimiento_actual, establecimiento_por_defecto

MAX_PREGUNTAS = 80

# Ejes sugeridos por prueba (síntesis de los marcos de evaluación; el campo es libre).
EJES = {
    "LEC": ["Texto literario", "Texto no literario", "Texto multimodal"],
    "MAT": ["Números", "Álgebra y funciones", "Geometría", "Probabilidad y estadística"],
    "M2": ["Números", "Álgebra y funciones", "Geometría", "Probabilidad y estadística"],
    "CN": ["Biología", "Química", "Física"],
    "HIS": ["Historia", "Geografía", "Formación ciudadana", "Economía y sociedad"],
    "ESC": ["Escritura"],
}
DIFICULTAD_TEXTO = {"facil": "F", "fácil": "F", "media": "M", "medio": "M", "dificil": "D", "difícil": "D",
                    "f": "F", "m": "M", "d": "D"}
AVISO_DERECHOS = ("Las pruebas liberadas oficiales (DEMRE, Agencia de Calidad) y el material propio se pueden usar. "
                  "Los ensayos de preuniversitarios, editoriales u otros autores tienen derechos: súbalos solo si el "
                  "establecimiento tiene permiso para usarlos.")


# --------------------------------------------------------------------------------------------- permisos

def puede_editar(user, pregunta=None):
    from .tareas import puede

    if es_solo_lectura(user) or not puede(user, "ensayos"):
        return False
    if pregunta is not None and pregunta.establecimiento_id is None:
        return es_superadmin(user)
    return True


def _establecimiento(comun):
    return None if comun else (establecimiento_actual() or establecimiento_por_defecto())


# ------------------------------------------------------------------------------------- guardar preguntas

_MARCA_TEXTO = re.compile(r"^\s*(TEXTO|LECTURA|FRAGMENTO)\b", re.I)


def _texto_de_bloque(lineas):
    """Separa instrucciones generales del texto de lectura. Devuelve (título, texto) o None si son solo instrucciones."""
    lineas = list(lineas)
    for i, l in enumerate(lineas):
        if _MARCA_TEXTO.match(l):
            lineas = lineas[i:]
            break
    else:
        if re.match(r"^\s*instrucci", lineas[0] if lineas else "", re.I):
            return None
    while lineas and not lineas[-1].strip():
        lineas.pop()
    if not "".join(lineas).strip():
        return None
    titulo = ""
    if _MARCA_TEXTO.match(lineas[0]) and len(lineas) > 1:
        titulo, lineas = lineas[0].strip()[:200], lineas[1:]
    return titulo, "\n".join(lineas).strip()


def guardar_bloques(bloques, pauta, comunes, user, comun=False):
    """Crea textos y preguntas del banco a partir de un cuadernillo leído con `leer_cuadernillo`.

    `comunes`: tipo, prueba, grado, fuente, referencia, dificultad (por defecto para cada pregunta).
    Devuelve la lista de preguntas creadas, en orden.
    """
    est = _establecimiento(comun)
    creadas, texto_actual, primera = [], None, True
    for b in bloques:
        if b["tipo"] == "texto":
            datos = _texto_de_bloque(b["lineas"])
            # Un bloque corto antes de la primera pregunta y sin «TEXTO» suele ser la instrucción general.
            if datos and primera and not datos[0] and len(datos[1]) < 400 and not any(_MARCA_TEXTO.match(l) for l in b["lineas"]):
                datos = None
            texto_actual = TextoBanco.objects.create(establecimiento=est, titulo=datos[0], texto=datos[1]) if datos else None
            continue
        primera = False
        alternativas = [t[:1000] for _, t in b["alternativas"]][:5]
        if len(alternativas) < 2 or not b["enunciado"].strip():
            continue
        datos = pauta.get(b["n"], {})
        clave = datos.get("clave", "")
        creadas.append(PreguntaBanco.objects.create(
            establecimiento=est, tipo=comunes.get("tipo", ""), prueba=comunes["prueba"], grado=comunes.get("grado"),
            eje=(datos.get("eje") or comunes.get("eje") or "")[:80], oa=datos.get("oa", "")[:20],
            habilidad=datos.get("habilidad", "")[:80],
            dificultad=DIFICULTAD_TEXTO.get((datos.get("dificultad") or "").strip().lower(),
                                            comunes.get("dificultad") or PreguntaBanco.Dificultad.MEDIA),
            texto=texto_actual, enunciado=b["enunciado"].strip()[:5000], alternativas=alternativas,
            clave=clave if clave and E.LETRAS.index(clave) < len(alternativas) else "",
            fuente=comunes.get("fuente") or PreguntaBanco.Fuente.PROPIA, referencia=comunes.get("referencia", "")[:200],
            creada_por=user))
    return creadas


def desde_ensayo(ensayo, user):
    """Envía al banco del establecimiento las preguntas del cuadernillo de un ensayo que aún no están en él."""
    bloques, _ = E.leer_cuadernillo(ensayo.cuadernillo)
    ya = {i + 1 for i, p in enumerate(ensayo.preguntas) if p.get("banco")}
    pauta = {i + 1: p for i, p in enumerate(ensayo.preguntas)}
    existentes = set(PreguntaBanco.objects.filter(prueba=ensayo.prueba).values_list("enunciado", flat=True))
    nuevos, quedan = [], False
    for b in bloques:
        if b["tipo"] == "pregunta" and (b["n"] in ya or b["enunciado"].strip() in existentes):
            continue
        nuevos.append(b)
        quedan = quedan or b["tipo"] == "pregunta"
    if not quedan:
        return 0
    from .curriculo import grado_de_curso
    creadas = guardar_bloques(nuevos, pauta, {"tipo": ensayo.tipo, "prueba": ensayo.prueba,
                                              "grado": grado_de_curso(ensayo.curso),
                                              "referencia": f"Ensayo «{ensayo.nombre}»"}, user)
    por_n = {b["n"]: p for b, p in zip([b for b in nuevos if b["tipo"] == "pregunta" and len(b["alternativas"]) >= 2
                                        and b["enunciado"].strip()], creadas)}
    preguntas = list(ensayo.preguntas)
    for n, p in por_n.items():
        if n <= len(preguntas):
            preguntas[n - 1] = {**preguntas[n - 1], "banco": p.pk}
    ensayo.preguntas = preguntas
    ensayo.save(update_fields=["preguntas"])
    registrar_resultados(ensayo)
    return len(creadas)


def olvidar_ensayo(ensayo):
    """Quita de las preguntas del banco los resultados de un ensayo que se elimina."""
    ids = {p["banco"] for p in ensayo.preguntas or [] if p.get("banco")}
    for p in PreguntaBanco.todos.filter(pk__in=ids):
        if str(ensayo.pk) in (p.resultados or {}):
            p.resultados.pop(str(ensayo.pk))
            p.save(update_fields=["resultados"])


def registrar_resultados(ensayo):
    """Guarda en cada pregunta del banco cuántos estudiantes la respondieron bien en este ensayo."""
    ids = {i: p["banco"] for i, p in enumerate(ensayo.preguntas or []) if p.get("banco")}
    if not ids:
        return
    respuestas = list(RespuestaEnsayo.objects.filter(ensayo=ensayo).values_list("respuestas", flat=True))
    for p in PreguntaBanco.todos.filter(pk__in=set(ids.values())):
        resultados = dict(p.resultados or {})
        aciertos = total = 0
        for i, pk in ids.items():
            clave = ensayo.preguntas[i].get("clave")
            if pk != p.pk or not clave:
                continue
            for r in respuestas:
                total += 1
                aciertos += int(i < len(r) and r[i] == clave)
        if total:
            resultados[str(ensayo.pk)] = [aciertos, total]
        else:
            resultados.pop(str(ensayo.pk), None)
        if resultados != p.resultados:
            p.resultados = resultados
            p.save(update_fields=["resultados"])


# ------------------------------------------------------------------------------------------ armar ensayos

def _unidades(preguntas):
    """Agrupa preguntas que comparten texto de lectura (se mantienen juntas y en orden)."""
    unidades, por_texto = [], {}
    for p in preguntas:
        if p.texto_id:
            if p.texto_id not in por_texto:
                por_texto[p.texto_id] = []
                unidades.append(por_texto[p.texto_id])
            por_texto[p.texto_id].append(p)
        else:
            unidades.append([p])
    return unidades


def seleccion_automatica(candidatas, n, semilla=None):
    """Elige hasta `n` preguntas equilibradas por eje (o habilidad), mezclando dificultades y prefiriendo las menos
    usadas. Las preguntas de un mismo texto entran juntas."""
    rnd = random.Random(semilla)
    unidades = _unidades(sorted(candidatas, key=lambda p: p.pk))
    rnd.shuffle(unidades)
    unidades.sort(key=lambda u: min(p.veces_aplicada for p in u))
    grupos = {}
    for u in unidades:
        grupos.setdefault(u[0].eje or u[0].habilidad or "", []).append(u)
    elegidas = []
    while len(elegidas) < n and any(grupos.values()):
        for clave in sorted(grupos, key=lambda k: len(grupos[k]), reverse=True):
            if not grupos[clave] or len(elegidas) >= n:
                continue
            u = grupos[clave].pop(0)
            if len(elegidas) + len(u) > n:
                u = u[:n - len(elegidas)]
            elegidas.extend(u)
    orden = {"F": 0, "M": 1, "D": 2}
    unidades = _unidades(elegidas)
    unidades.sort(key=lambda u: sum(orden[p.dificultad] for p in u) / len(u))  # de fácil a difícil
    return [p for u in unidades for p in u]


def cuadernillo_de(preguntas, barajar_alternativas=False, rnd=None):
    """Texto del cuadernillo (formato de `leer_cuadernillo`) y pauta para una lista ordenada de preguntas."""
    rnd = rnd or random.Random()
    lineas, pauta, texto_anterior, n_texto = [], [], None, 0
    for i, p in enumerate(preguntas, start=1):
        if p.texto_id and p.texto_id != texto_anterior:
            n_texto += 1
            lineas.append(f"TEXTO {n_texto}" + (f": {p.texto.titulo}" if p.texto.titulo and not
                                                  _MARCA_TEXTO.match(p.texto.titulo) else ""))
            lineas += p.texto.texto.splitlines() + [""]
        texto_anterior = p.texto_id
        alternativas = list(enumerate(p.alternativas))
        if barajar_alternativas:
            rnd.shuffle(alternativas)
        clave = ""
        enunciado = p.enunciado.strip().splitlines() or [""]
        lineas.append(f"{i}. {enunciado[0]}")
        lineas += enunciado[1:]
        if p.imagen:
            lineas.append(f"[[imagen:{p.pk}]]")
        for j, (original, txt) in enumerate(alternativas):
            letra = E.LETRAS[j]
            if p.clave and E.LETRAS.index(p.clave) == original:
                clave = letra
            lineas.append(f"{letra}) {' '.join(str(txt).split())}")
        datos = [f"Clave: {clave or '-'}"] + [f"{k}: {v}" for k, v in (("Habilidad", p.habilidad), ("OA", p.oa)) if v]
        lineas.append(" | ".join(datos))
        lineas.append("")
        pauta.append({"clave": clave, "habilidad": p.habilidad, "oa": p.oa, "banco": p.pk})
    return "\n".join(lineas).strip() + "\n", pauta


def armar(preguntas, curso, nombre, tipo, prueba, fecha, user, formas=1, barajar_alternativas=False, semilla=None):
    """Crea uno o dos ensayos (forma A y forma B) con las preguntas dadas, en ese orden."""
    rnd = random.Random(semilla)
    creados = []
    for k in range(formas):
        lista = list(preguntas)
        if k:  # forma B: otro orden de los textos y preguntas sueltas (cada texto conserva sus preguntas juntas)
            unidades = _unidades(lista)
            rnd.shuffle(unidades)
            lista = [p for u in unidades for p in u]
        cuadernillo, pauta = cuadernillo_de(lista, barajar_alternativas and k > 0, rnd)
        sufijo = f" · Forma {'AB'[k]}" if formas > 1 else ""
        creados.append(Ensayo.objects.create(
            tipo=tipo, prueba=prueba, curso=curso, nombre=f"{nombre}{sufijo}"[:150], fecha=fecha,
            preguntas=pauta, cuadernillo=cuadernillo, creado_por=user))
    return creados


# ------------------------------------------------------------------------------------------------- IA

SISTEMA_EXTRAER = """Eres un(a) especialista en evaluación del sistema escolar chileno. Recibes el texto extraído
de una prueba (por ejemplo, una prueba liberada del DEMRE o de la Agencia de Calidad) y lo transcribes como
banco de preguntas. Copia fielmente los textos de lectura, enunciados y alternativas: no inventes ni resumas
preguntas. Si la pauta o clave aparece en el material (por ejemplo, una tabla de respuestas al final), úsala; si no
aparece, escribe «Clave: -». Si una pregunta depende de una imagen o gráfico que no está en el texto, escribe al
final del enunciado «[Requiere imagen]». Responde SOLO en texto plano, sin Markdown, con este formato exacto:

TEXTO 1
(Texto de lectura o estímulo compartido por las preguntas siguientes, si existe.)

1. Enunciado de la pregunta
A) alternativa
B) alternativa
C) alternativa
D) alternativa
Clave: B | Habilidad: <habilidad> | OA: <OA si se puede inferir> | Eje: <eje temático> | Dificultad: <fácil, media o difícil>

Numera las preguntas desde 1 sin saltos. Omite portadas, instrucciones generales, hojas de respuesta y textos
legales."""


def pedido_extraccion(texto, comunes):
    lineas = [f"Prueba: {dict(Ensayo.Prueba.choices).get(comunes['prueba'], '')}"]
    if comunes.get("grado") is not None:
        lineas.append(f"Nivel: {dict(GRADOS_CURRICULUM).get(comunes['grado'], '')}")
    lineas.append("Habilidades posibles: " + ", ".join(E.HABILIDADES.get(comunes["prueba"], [])))
    lineas.append("Ejes posibles: " + ", ".join(EJES.get(comunes["prueba"], [])))
    lineas.append("\nMaterial:\n" + texto)
    return "\n".join(lineas)


def pedido_generacion(comunes, n, indicaciones):
    from .models import ObjetivoAprendizaje

    grado = comunes.get("grado")
    oas = ObjetivoAprendizaje.objects.filter(establecimiento__isnull=True, asignatura=E.AREA_CURRICULUM[comunes["prueba"]],
                                             grado=grado).order_by("numero")[:40] if grado else []
    lineas = [f"Tipo: {dict(Ensayo.Tipo.choices).get(comunes.get('tipo'), 'Ensayo de preparación')}",
              f"Prueba: {dict(Ensayo.Prueba.choices)[comunes['prueba']]}",
              f"Curso: {dict(GRADOS_CURRICULUM).get(grado, 'según la prueba')}", f"N° de preguntas: {n}",
              "Habilidades a usar: " + ", ".join(E.HABILIDADES.get(comunes["prueba"], [])),
              "Ejes: " + ", ".join(EJES.get(comunes["prueba"], [])),
              "Además de Clave, Habilidad y OA, agrega en la misma línea «| Eje: …| Dificultad: fácil, media o difícil»."]
    if oas:
        lineas.append("OA del nivel (síntesis):")
        lineas += [f"- OA {o.numero}: {o.texto}" for o in oas]
    if indicaciones:
        lineas.append(f"Indicaciones del docente: {indicaciones}")
    return "\n".join(lineas)


TROZO = 24000


def partes_de(texto):
    """Divide un texto largo en partes que la IA pueda procesar en una consulta (cortando en saltos de línea)."""
    partes, inicio = [], 0
    while inicio < len(texto):
        fin = min(len(texto), inicio + TROZO)
        if fin < len(texto):
            corte = texto.rfind("\n", inicio + TROZO // 2, fin)
            fin = corte if corte > 0 else fin
        partes.append(texto[inicio:fin])
        inicio = fin
    return partes or [""]


# ------------------------------------------------------------------------------------------- Excel

COLUMNAS = ["Grupo de texto", "Texto de lectura", "Enunciado", "A", "B", "C", "D", "E", "Clave", "Eje", "OA",
            "Habilidad", "Dificultad", "Referencia"]


def plantilla_excel():
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    from .propiedad import marcar_xlsx

    wb = Workbook()
    ws = wb.active
    ws.title = "Preguntas"
    ws.append(COLUMNAS)
    ws.append([1, "TEXTO 1\nLa abeja visita cientos de flores cada día…", "¿Qué hace la abeja cada día?",
               "Duerme", "Visita flores", "Construye nidos", "Busca agua", "", "B", "Texto no literario", "OA 4",
               "Localizar", "Fácil", ""])
    ws.append([1, "", "¿Cuál es el propósito del texto?", "Narrar", "Informar", "Convencer", "Entretener", "", "B",
               "Texto no literario", "OA 6", "Interpretar y relacionar", "Media", ""])
    ws.append(["", "", "¿Cuánto es 3/4 + 1/8?", "4/12", "7/8", "1", "5/8", "", "B", "Números", "OA 7", "Aplicar",
               "Media", ""])
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F3B5C")
    for col, ancho in zip("ABCDEFGHIJKLMN", [9, 40, 50, 18, 18, 18, 18, 18, 7, 20, 9, 22, 11, 26]):
        ws.column_dimensions[col].width = ancho
    for fila in ws.iter_rows(min_row=2):
        for c in fila:
            c.alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = "A2"
    ayuda = wb.create_sheet("Instrucciones")
    for linea in ["Banco de preguntas · planilla de carga", "",
                  "1. Una fila por pregunta. Borre las filas de ejemplo.",
                  "2. Las preguntas que comparten un texto de lectura llevan el mismo número en «Grupo de texto»; "
                  "escriba el texto solo en la primera de ellas.",
                  "3. Alternativas en las columnas A a E (deje E vacía si son 4). Clave: la letra correcta.",
                  "4. Dificultad: Fácil, Media o Difícil. Eje, OA, Habilidad y Referencia son opcionales.",
                  "5. Tipo de ensayo, prueba, nivel y fuente se eligen en Pupitre al subir la planilla.",
                  "", AVISO_DERECHOS]:
        ayuda.append([linea])
    ayuda["A1"].font = Font(bold=True, size=13)
    ayuda.column_dimensions["A"].width = 110
    marcar_xlsx(wb)
    salida = BytesIO()
    wb.save(salida)
    return salida.getvalue()


def es_planilla_banco(contenido):
    try:
        from openpyxl import load_workbook
        ws = load_workbook(BytesIO(contenido), read_only=True, data_only=True).worksheets[0]
        primera = next(ws.iter_rows(values_only=True), ())
    except Exception:
        return False
    return [str(v or "").strip().lower() for v in primera[:3]] == [c.lower() for c in COLUMNAS[:3]]


def importar_planilla(contenido, comunes, user, comun=False):
    from openpyxl import load_workbook

    ws = load_workbook(BytesIO(contenido), read_only=True, data_only=True).worksheets[0]
    est = _establecimiento(comun)
    textos, creadas = {}, []
    for i, fila in enumerate(ws.iter_rows(values_only=True)):
        if i == 0:
            continue
        v = [("" if x is None else str(x).strip()) for x in (list(fila) + [None] * len(COLUMNAS))[:len(COLUMNAS)]]
        grupo, texto, enunciado = v[0], v[1], v[2]
        alternativas = [a[:1000] for a in v[3:8] if a]
        if not enunciado or len(alternativas) < 2:
            continue
        t = None
        if texto:
            datos = _texto_de_bloque(texto.splitlines()) or ("", texto)
            t = TextoBanco.objects.create(establecimiento=est, titulo=datos[0], texto=datos[1])
            if grupo:
                textos[grupo] = t
        elif grupo:
            t = textos.get(grupo)
        clave = v[8][:1].upper()
        creadas.append(PreguntaBanco.objects.create(
            establecimiento=est, tipo=comunes.get("tipo", ""), prueba=comunes["prueba"], grado=comunes.get("grado"),
            eje=v[9][:80], oa=v[10].upper()[:20], habilidad=v[11][:80],
            dificultad=DIFICULTAD_TEXTO.get(v[12].lower(), PreguntaBanco.Dificultad.MEDIA), texto=t,
            enunciado=enunciado[:5000], alternativas=alternativas,
            clave=clave if clave in E.LETRAS[:len(alternativas)] else "",
            fuente=comunes.get("fuente") or PreguntaBanco.Fuente.PROPIA,
            referencia=(v[13] or comunes.get("referencia", ""))[:200], creada_por=user))
    return creadas


# --------------------------------------------------------------------------------------------- formularios

class DatosComunesForm(BootstrapMixin, forms.Form):
    tipo = forms.ChoiceField(label="Tipo de ensayo", choices=[("", "Cualquiera")] + list(Ensayo.Tipo.choices),
                             required=False)
    prueba = forms.ChoiceField(label="Prueba o área", choices=Ensayo.Prueba.choices)
    grado = forms.TypedChoiceField(label="Nivel", choices=[("", "—")] + GRADOS_CURRICULUM[1:13], coerce=int,
                                   empty_value=None, required=False)
    fuente = forms.ChoiceField(choices=PreguntaBanco.Fuente.choices, initial=PreguntaBanco.Fuente.LIBERADA)
    referencia = forms.CharField(label="Referencia", required=False, max_length=200,
                                 help_text="Por ejemplo: «DEMRE, PAES Competencia Lectora 2024».")
    comun = forms.BooleanField(label="Banco común de Pupitre (todos los establecimientos)", required=False)
    derechos = forms.BooleanField(label="Confirmo que este material es de uso libre (prueba liberada oficial o "
                                        "material propio) o que el establecimiento tiene permiso para usarlo.")

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        if not (user and es_superadmin(user)):
            del self.fields["comun"]

    def datos(self):
        d = dict(self.cleaned_data)
        return d, bool(d.pop("comun", False))


class PreguntaForm(BootstrapMixin, forms.ModelForm):
    texto_lectura = forms.CharField(label="Texto de lectura (opcional)", required=False, widget=forms.Textarea(attrs={"rows": 5}),
                                    help_text="Si la pregunta usa un texto o estímulo. Para compartirlo con otras "
                                              "preguntas, edítelo desde cualquiera de ellas.")
    alt_a = forms.CharField(label="A)", max_length=1000)
    alt_b = forms.CharField(label="B)", max_length=1000)
    alt_c = forms.CharField(label="C)", max_length=1000, required=False)
    alt_d = forms.CharField(label="D)", max_length=1000, required=False)
    alt_e = forms.CharField(label="E)", max_length=1000, required=False)
    imagen_subida = forms.ImageField(label="Imagen (opcional)", required=False,
                                     help_text="Gráfico, tabla o figura de la pregunta (PNG o JPG, hasta 2 MB).")
    quitar_imagen = forms.BooleanField(label="Quitar la imagen actual", required=False)
    comun = forms.BooleanField(label="Banco común de Pupitre (todos los establecimientos)", required=False)

    class Meta:
        model = PreguntaBanco
        fields = ["tipo", "prueba", "grado", "eje", "oa", "habilidad", "dificultad", "enunciado", "clave", "fuente",
                  "referencia", "estado"]
        widgets = {"enunciado": forms.Textarea(attrs={"rows": 3}),
                   "clave": forms.Select(choices=[("", "—")] + [(l, l) for l in E.LETRAS])}

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["grado"].choices = [("", "—")] + GRADOS_CURRICULUM[1:13]
        p = self.instance
        if p.pk:
            for letra, txt in zip("abcde", p.alternativas):
                self.initial[f"alt_{letra}"] = txt
            self.initial["texto_lectura"] = p.texto.texto if p.texto_id else ""
            self.initial["comun"] = p.establecimiento_id is None
        if not (user and es_superadmin(user)) or p.pk:
            del self.fields["comun"]
        if not p.imagen:
            del self.fields["quitar_imagen"]

    def clean_imagen_subida(self):
        img = self.cleaned_data.get("imagen_subida")
        if img and img.size > PreguntaBanco.MAX_IMAGEN:
            raise forms.ValidationError("La imagen pesa más de 2 MB.")
        return img

    def clean(self):
        datos = super().clean()
        alternativas = [datos.get(f"alt_{l}") or "" for l in "abcde"]
        while alternativas and not alternativas[-1].strip():
            alternativas.pop()
        if any(not a.strip() for a in alternativas):
            raise forms.ValidationError("No deje alternativas vacías entre medio.")
        datos["alternativas"] = [a.strip() for a in alternativas]
        if datos.get("clave") and E.LETRAS.index(datos["clave"]) >= len(alternativas):
            self.add_error("clave", "La clave no corresponde a ninguna alternativa.")
        return datos


def _filtrar(qs, g):
    origen = g.get("origen", "")
    if origen == "propio":
        qs = qs.filter(establecimiento__isnull=False)
    elif origen == "comun":
        qs = qs.filter(establecimiento__isnull=True)
    for campo in ("tipo", "prueba", "dificultad", "estado", "fuente"):
        if g.get(campo):
            qs = qs.filter(**{campo: g[campo]}) if campo != "tipo" else qs.filter(Q(tipo=g[campo]) | Q(tipo=""))
    if (g.get("grado") or "").isdigit():
        qs = qs.filter(grado=int(g["grado"]))
    for campo in ("eje", "habilidad", "oa"):
        if g.get(campo):
            qs = qs.filter(**{f"{campo}__icontains": g[campo].strip()})
    if g.get("q"):
        qs = qs.filter(Q(enunciado__icontains=g["q"]) | Q(texto__texto__icontains=g["q"]) | Q(referencia__icontains=g["q"]))
    return qs


class ArmarForm(BootstrapMixin, forms.Form):
    modo = forms.ChoiceField(choices=[("seleccion", "Con las preguntas marcadas"),
                                      ("auto", "Automático: con los filtros actuales")], widget=forms.RadioSelect,
                             initial="seleccion")
    n = forms.IntegerField(label="N° de preguntas (automático)", min_value=1, max_value=MAX_PREGUNTAS, initial=30)
    curso = forms.ModelChoiceField(queryset=None)
    nombre = forms.CharField(max_length=140)
    tipo = forms.ChoiceField(label="Tipo", choices=Ensayo.Tipo.choices)
    prueba = forms.ChoiceField(label="Prueba", choices=Ensayo.Prueba.choices)
    fecha = forms.DateField(initial=timezone.localdate, widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))
    formas = forms.TypedChoiceField(label="Formas", coerce=int, initial=1,
                                    choices=[(1, "Una forma"), (2, "Dos formas (A y B, con otro orden)")])
    barajar = forms.BooleanField(label="En la forma B, cambiar también el orden de las alternativas", required=False)

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["curso"].queryset = cursos_visibles(user).filter(anio=anio_actual()).select_related("nivel")
        self.fields["modo"].widget.attrs["class"] = "form-check-input"


# -------------------------------------------------------------------------------------------------- vistas

@login_required
def lista(request):
    editar = puede_editar(request.user)
    g = request.GET
    qs = _filtrar(PreguntaBanco.objects.select_related("texto"), g).defer("imagen")
    total = qs.count()
    armar_form = ArmarForm(request.POST or None, user=request.user,
                           initial={"prueba": g.get("prueba") or "LEC", "tipo": g.get("tipo") or "SIMCE",
                                    "nombre": "Ensayo desde el banco"})
    if request.method == "POST":
        exigir(editar)
        accion = request.POST.get("accion")
        ids = [int(x) for x in request.POST.getlist("sel") if x.isdigit()]
        marcadas = PreguntaBanco.objects.filter(pk__in=ids)
        volver = redirect(f"{request.path}?{g.urlencode()}")
        if accion in ("aprobar", "borrador", "eliminar"):
            permitidas = [p.pk for p in marcadas if puede_editar(request.user, p)]
            omitidas = len(ids) - len(permitidas)
            qs_ok = PreguntaBanco.objects.filter(pk__in=permitidas)
            if accion == "eliminar":
                n = qs_ok.count()
                qs_ok.delete()
                TextoBanco.todos.filter(preguntas__isnull=True).delete()
                messages.success(request, f"Se eliminaron {n} pregunta(s).")
            else:
                estado = PreguntaBanco.Estado.APROBADA if accion == "aprobar" else PreguntaBanco.Estado.BORRADOR
                n = qs_ok.update(estado=estado)
                messages.success(request, f"{n} pregunta(s) {'aprobada(s)' if accion == 'aprobar' else 'vuelta(s) a revisión'}.")
            if omitidas:
                messages.warning(request, f"{omitidas} pregunta(s) del banco común no se modificaron: solo el "
                                          "superadministrador puede cambiarlas.")
            return volver
        if accion == "armar" and armar_form.is_valid():
            d = armar_form.cleaned_data
            if d["modo"] == "auto":
                candidatas = list(qs.filter(estado=PreguntaBanco.Estado.APROBADA, prueba=d["prueba"]))
                elegidas = seleccion_automatica(candidatas, d["n"])
            else:
                orden = {pk: i for i, pk in enumerate(ids)}
                elegidas = sorted(marcadas, key=lambda p: orden[p.pk])
                elegidas = [p for u in _unidades(elegidas) for p in u]
            elegidas = elegidas[:MAX_PREGUNTAS]
            if not elegidas:
                messages.error(request, "No hay preguntas para armar el ensayo. Marque preguntas o, en modo automático, "
                                        "revise los filtros (se usan solo las aprobadas de la prueba elegida).")
                return volver
            creados = armar(elegidas, d["curso"], d["nombre"], d["tipo"], d["prueba"], d["fecha"], request.user,
                            formas=d["formas"], barajar_alternativas=d["barajar"])
            messages.success(request, f"Ensayo armado con {len(elegidas)} preguntas del banco"
                             + (" en dos formas (A y B)." if len(creados) > 1 else ".")
                             + " Revise el cuadernillo y luego imprímalo.")
            return redirect("ensayo_detalle", pk=creados[0].pk)
    preguntas = list(qs[:300])
    resumen = {"total": total, "aprobadas": qs.filter(estado=PreguntaBanco.Estado.APROBADA).count(),
               "comun": qs.filter(establecimiento__isnull=True).count()}
    return render(request, "academico/banco.html", {
        "preguntas": preguntas, "total": total, "resumen": resumen, "editar": editar, "g": g, "armar": armar_form,
        "superadmin": es_superadmin(request.user), "pruebas": Ensayo.Prueba.choices, "tipos": Ensayo.Tipo.choices,
        "grados": GRADOS_CURRICULUM[1:13], "dificultades": PreguntaBanco.Dificultad.choices,
        "estados": PreguntaBanco.Estado.choices, "fuentes": PreguntaBanco.Fuente.choices,
        "ejes": sorted({e for v in EJES.values() for e in v}), "letras": E.LETRAS, "aviso": AVISO_DERECHOS,
        "filtros_query": g.urlencode(),
    })


@login_required
def pregunta(request, pk=None):
    p = get_object_or_404(PreguntaBanco, pk=pk) if pk else PreguntaBanco(prueba=request.GET.get("prueba") or "LEC")
    editar = puede_editar(request.user, p if pk else None)
    form = PreguntaForm(request.POST or None, request.FILES or None, instance=p, user=request.user)
    if request.method == "POST":
        exigir(editar)
        if request.POST.get("accion") == "eliminar" and pk:
            p.delete()
            TextoBanco.todos.filter(preguntas__isnull=True).delete()
            messages.success(request, "Pregunta eliminada del banco.")
            return redirect("banco")
        if form.is_valid():
            p = form.save(commit=False)
            p.alternativas = form.cleaned_data["alternativas"]
            if not pk:
                p.establecimiento = _establecimiento(form.cleaned_data.get("comun"))
                p.creada_por = request.user
            lectura = (form.cleaned_data.get("texto_lectura") or "").strip()
            if lectura:
                if p.texto_id:
                    if p.texto.texto != lectura:
                        p.texto.texto = lectura
                        p.texto.save(update_fields=["texto"])
                else:
                    p.texto = TextoBanco.objects.create(establecimiento=p.establecimiento, texto=lectura)
            elif p.texto_id and p.texto.preguntas.exclude(pk=p.pk).count() == 0:
                viejo, p.texto = p.texto, None
                p.save()
                viejo.delete()
            else:
                p.texto = None
            img = form.cleaned_data.get("imagen_subida")
            if img:
                p.imagen = img.read()
                p.imagen_tipo = img.content_type or "image/png"
            elif form.cleaned_data.get("quitar_imagen"):
                p.imagen, p.imagen_tipo = None, ""
            p.save()
            messages.success(request, "Pregunta guardada en el banco.")
            if request.POST.get("otra"):
                return redirect(reverse("banco_nueva") + f"?prueba={p.prueba}")
            return redirect("banco")
    hermanas = list(p.texto.preguntas.exclude(pk=p.pk).values_list("pk", "enunciado")) if p.pk and p.texto_id else []
    return render(request, "academico/banco_pregunta.html", {
        "p": p, "form": form, "editar": editar, "hermanas": hermanas, "ejes": EJES,
        "habilidades": E.HABILIDADES, "aviso": AVISO_DERECHOS})


@login_required
def imagen(request, pk):
    p = get_object_or_404(PreguntaBanco, pk=pk)
    if not p.imagen:
        raise Http404
    return HttpResponse(bytes(p.imagen), content_type=p.imagen_tipo or "image/png")


@login_required
def plantilla(request):
    r = HttpResponse(plantilla_excel(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    r["Content-Disposition"] = 'attachment; filename="banco_preguntas_plantilla.xlsx"'
    return r


def _aviso_resultado(request, creadas, origen):
    if creadas:
        sin_clave = sum(1 for p in creadas if not p.clave)
        extra = f" {sin_clave} sin clave: complétela al revisarlas." if sin_clave else ""
        messages.success(request, f"Se agregaron {len(creadas)} pregunta(s) {origen}. Quedan «por revisar» hasta que "
                                  f"las apruebe.{extra}")
    else:
        messages.warning(request, "No se encontraron preguntas. Revise que tengan el formato «1. Enunciado» y "
                                  "alternativas «A) …», o use la IA para extraerlas.")


@login_required
def importar(request):
    from .asistente import consultar_ia, ia_disponible
    from .revision_pme import extraer_texto

    exigir(puede_editar(request.user))
    est = establecimiento_actual()
    hay_ia = ia_disponible(est)
    accion = request.POST.get("accion", "")
    comunes_form = DatosComunesForm(request.POST or None, user=request.user,
                                    initial={"prueba": request.GET.get("prueba") or "LEC"})
    if request.method == "POST":
        if accion == "generar":  # preguntas nuevas: el material es original, no requiere declarar derechos
            comunes_form.fields["derechos"].required = False
        if comunes_form.is_valid():
            comunes, comun = comunes_form.datos()
            if accion == "generar":
                exigir(hay_ia)
                comunes["fuente"] = PreguntaBanco.Fuente.IA
                n = min(max(int(request.POST.get("n") or 10), 1), 30)
                texto, error = consultar_ia(E.SISTEMA_ENSAYO, pedido_generacion(comunes, n, request.POST.get("indicaciones", "")[:500]),
                                            "La IA no pudo generar las preguntas.")
                if error:
                    messages.error(request, error)
                else:
                    bloques, pauta = E.leer_cuadernillo(texto)
                    _aviso_resultado(request, guardar_bloques(bloques, pauta, comunes, request.user, comun), "redactadas con IA")
                return redirect("banco")
            texto = None
            if accion == "pegar":
                texto = request.POST.get("texto", "")[:200000]
            elif accion == "archivo" and request.FILES.get("archivo"):
                archivo = request.FILES["archivo"]
                contenido = archivo.read()
                if archivo.name.lower().endswith((".xlsx", ".xlsm")) and es_planilla_banco(contenido):
                    _aviso_resultado(request, importar_planilla(contenido, comunes, request.user, comun),
                                     "desde la planilla")
                    return redirect("banco")
                try:
                    texto = extraer_texto(archivo.name, contenido)
                except ValueError as e:
                    messages.error(request, str(e))
                    return redirect("banco_importar")
                if not texto.strip():
                    messages.error(request, "No se pudo leer texto del archivo (¿PDF escaneado?). Pruebe con una versión "
                                            "con texto seleccionable o copie y pegue las preguntas.")
                    return redirect("banco_importar")
            elif accion == "material":
                m = get_object_or_404(MaterialApoyo.objects.defer("archivo"), pk=request.POST.get("material"))
                partes = partes_de(m.texto)
                i = min(max(int(request.POST.get("parte") or 1), 1), len(partes))
                texto = partes[i - 1]
                comunes["referencia"] = comunes.get("referencia") or (m.nombre + (f" (parte {i})" if len(partes) > 1 else ""))
            if texto is not None:
                bloques, pauta = E.leer_cuadernillo(texto)
                usar_ia = bool(request.POST.get(f"usar_ia_{accion}")) and hay_ia
                if usar_ia:
                    trozo = texto if accion == "material" else partes_de(texto)[0]
                    respuesta, error = consultar_ia(SISTEMA_EXTRAER, pedido_extraccion(trozo, comunes),
                                                    "La IA no pudo extraer las preguntas.")
                    if error:
                        messages.error(request, error)
                        return redirect("banco_importar")
                    bloques, pauta = E.leer_cuadernillo(respuesta)
                    if accion != "material" and len(partes_de(texto)) > 1:
                        messages.info(request, "El archivo es largo: la IA procesó solo la primera parte. Súbalo como "
                                               "material de apoyo para extraer las demás partes una por una.")
                _aviso_resultado(request, guardar_bloques(bloques, pauta, comunes, request.user, comun),
                                 "con IA" if usar_ia else "")
                return redirect("banco")
    materiales = []
    for m in MaterialApoyo.objects.only("pk", "nombre", "tipo", "prueba", "grado", "texto"):
        materiales.append({"m": m, "partes": range(1, len(partes_de(m.texto)) + 1) if m.texto.strip() else []})
    return render(request, "academico/banco_importar.html", {
        "form": comunes_form, "hay_ia": hay_ia, "materiales": materiales, "aviso": AVISO_DERECHOS,
        "superadmin": es_superadmin(request.user)})
