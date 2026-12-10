"""Preparación SIMCE, DIA y PAES: ensayos por curso con pauta (alternativa correcta, habilidad y OA por pregunta),
ingreso de respuestas en pantalla o Excel y análisis por pregunta, habilidad, OA y estudiante.

Las habilidades propuestas y los niveles de logro son referenciales (síntesis de los marcos de evaluación de la
Agencia de Calidad y del DEMRE): no equivalen a los puntajes ni a los niveles oficiales.
"""
import re
from io import BytesIO

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import content_disposition_header
from django.db.models import Q as models_q
from django.views.decorators.http import require_POST

from . import banco, graficos
from .curriculo import grado_de_curso
from .forms import BootstrapMixin
from .models import AsignaturaCurso, Ensayo, Estudiante, RespuestaEnsayo, ResultadoSimce, anio_actual
from .permisos import cursos_visibles, es_gestion, es_solo_lectura, exigir

NOTA = ("Habilidades y niveles de logro referenciales: los cortes (menos de 50 %, 50 a 74 %, 75 % o más) son una "
        "guía interna y no equivalen a los puntajes ni a los niveles de logro oficiales de la Agencia de Calidad "
        "de la Educación o del DEMRE.")

# Habilidades sugeridas por prueba (síntesis de los marcos de evaluación; revisar con los documentos oficiales).
HABILIDADES = {
    "LEC": ["Localizar", "Interpretar y relacionar", "Reflexionar y evaluar"],
    "MAT": ["Conocer", "Aplicar", "Razonar", "Resolver problemas", "Modelar", "Representar", "Argumentar"],
    "M2": ["Resolver problemas", "Modelar", "Representar", "Argumentar"],
    "CN": ["Reconocer", "Comprender", "Aplicar", "Analizar", "Habilidades de investigación científica"],
    "HIS": ["Reconocer", "Comprender", "Analizar", "Pensamiento temporal y espacial", "Análisis de fuentes"],
    "ESC": ["Propósito y adecuación", "Coherencia y cohesión", "Ortografía y presentación"],
}
LETRAS = "ABCDE"
SIMCE_NIVEL = {2: "2B", 4: "4B", 6: "6B", 8: "8B", 10: "2M"}


def nivel_logro(pct, tipo):
    if pct is None:
        return ""
    if tipo == Ensayo.Tipo.PAES:
        return "Alto" if pct >= 75 else "Medio" if pct >= 50 else "Bajo"
    return "Adecuado" if pct >= 75 else "Elemental" if pct >= 50 else "Insuficiente"


def puede_crear(user, curso):
    if es_solo_lectura(user):
        return False
    from .tareas import puede
    return puede(user, "ensayos")


class EnsayoForm(BootstrapMixin, forms.ModelForm):
    n_preguntas = forms.IntegerField(label="N° de preguntas", min_value=1, max_value=80, initial=30)
    pauta = forms.CharField(label="Pauta (opcional)", required=False, max_length=80,
                            help_text="Alternativas correctas en orden, por ejemplo ABDCA… La puede completar después.")

    class Meta:
        model = Ensayo
        fields = ["tipo", "prueba", "curso", "nombre", "fecha"]
        widgets = {"fecha": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["curso"].queryset = cursos_visibles(user).filter(anio=anio_actual()).select_related("nivel")

    def clean_pauta(self):
        p = re.sub(r"[^A-Ea-e]", "", self.cleaned_data.get("pauta") or "").upper()
        return p


# --------------------------------------------------------------------------- cuadernillo (preguntas para imprimir)

_PREGUNTA = re.compile(r"^\s*(\d{1,2})\s*[.)-]\s+(.+)$")
_ALTERNATIVA = re.compile(r"^\s*([A-Ea-e])\s*[).]\s*(.+)$")
_DATOS = re.compile(r"^\s*clave\s*:\s*([A-Ea-e?\-])(?![\w])(.*)$", re.I)


def leer_cuadernillo(texto):
    """Texto del cuadernillo → bloques para imprimir y datos de pauta.

    Bloques: {"tipo": "texto", "lineas": [...]} o {"tipo": "pregunta", "n", "enunciado", "alternativas": [(letra, txt)]}.
    Una línea «Clave: B | Habilidad: Localizar | OA: OA 3» después de una pregunta llena la pauta y no se imprime.
    """
    bloques, pauta, actual = [], {}, None
    for linea in (texto or "").splitlines():
        if not linea.strip():
            if actual is None and bloques and bloques[-1]["tipo"] == "texto":
                bloques[-1]["lineas"].append("")
            continue
        if m := _DATOS.match(linea):
            if actual:
                letra = m.group(1).upper()
                datos = {"clave": letra if letra in LETRAS else ""}
                for parte in m.group(2).split("|"):
                    k, _, v = parte.partition(":")
                    k = k.strip().lower()
                    if k.startswith("habilidad"):
                        datos["habilidad"] = v.strip()[:80]
                    elif k.startswith("oa"):
                        datos["oa"] = v.strip().upper()[:20]
                    elif k.startswith("eje"):
                        datos["eje"] = v.strip()[:80]
                    elif k.startswith("dificultad"):
                        datos["dificultad"] = v.strip()[:10]
                pauta[actual["n"]] = datos
            continue
        if m := _PREGUNTA.match(linea):
            actual = {"tipo": "pregunta", "n": int(m.group(1)), "enunciado": m.group(2).strip(), "alternativas": []}
            bloques.append(actual)
        elif actual and (m := _ALTERNATIVA.match(linea)):
            actual["alternativas"].append((m.group(1).upper(), m.group(2).strip()))
        elif actual and not actual["alternativas"]:
            actual["enunciado"] += "\n" + linea.strip()
        else:  # texto de lectura, fuente o instrucción antes de las preguntas siguientes
            actual = None
            if not bloques or bloques[-1]["tipo"] != "texto":
                bloques.append({"tipo": "texto", "lineas": []})
            bloques[-1]["lineas"].append(linea.rstrip())
    return bloques, pauta


def _ajustar_pauta(ensayo, pauta):
    """Copia a la pauta las claves que vienen en el cuadernillo y ajusta el N° de preguntas si hace falta."""
    if not pauta:
        return
    n = max(len(ensayo.preguntas), max(pauta))
    preguntas = list(ensayo.preguntas) + [{"clave": "", "habilidad": "", "oa": ""}] * (n - len(ensayo.preguntas))
    for numero, datos in pauta.items():
        actual = dict(preguntas[numero - 1])
        actual.update({k: v for k, v in datos.items() if v and k in ("clave", "habilidad", "oa")})
        preguntas[numero - 1] = actual
    ensayo.preguntas = preguntas


AREA_CURRICULUM = {"LEC": "lenguaje", "MAT": "matematica", "M2": "matematica", "CN": "ciencias", "HIS": "historia",
                   "ESC": "lenguaje"}

SISTEMA_ENSAYO = """Eres un(a) especialista en evaluación del sistema escolar chileno. Redactas ensayos de preparación
originales (no copias ítems oficiales liberados ni textos con derechos de autor: los textos de lectura los escribes tú)
para aplicarlos en papel. Responde SOLO con el cuadernillo, en texto plano y en este formato exacto:

Instrucciones breves para el estudiante (2 o 3 líneas).

TEXTO 1
(Un texto de lectura o estímulo, si la prueba lo necesita, en varias líneas.)

1. Enunciado de la pregunta
A) alternativa
B) alternativa
C) alternativa
D) alternativa
Clave: B | Habilidad: <una de las habilidades indicadas> | OA: <código del OA, por ejemplo OA 4>

Reglas: numera las preguntas de 1 en adelante sin saltos; usa 4 alternativas (A a D) en básica y SIMCE/DIA, y 4 en
PAES; reparte las claves de forma equilibrada; cada pregunta mide un OA de la lista entregada; nivel de dificultad
adecuado al curso; sin tablas ni imágenes (si necesitas un dato gráfico, descríbelo en palabras); sin Markdown."""


def _extracto(texto, claves, limite):
    """Trozos del material más relacionados con las palabras clave (OA del nivel e indicaciones)."""
    if len(texto) <= limite:
        return texto
    trozos = [texto[i:i + 2000] for i in range(0, len(texto), 2000)]
    puntaje = lambda t: sum(1 for p in set(re.findall(r"\w{5,}", t.lower())) if p in claves)
    elegidos = sorted(sorted(range(len(trozos)), key=lambda i: -puntaje(trozos[i]))[:limite // 2000])
    return "\n[…]\n".join(trozos[i] for i in elegidos)


def materiales_para(ensayo):
    from .models import MaterialApoyo

    grado = grado_de_curso(ensayo.curso)
    qs = MaterialApoyo.objects.filter(models_q(prueba=ensayo.prueba) | models_q(prueba=""))
    if grado:
        qs = qs.filter(models_q(grado=grado) | models_q(grado__isnull=True))
    return qs.defer("archivo", "texto")


def _pedido_ia(ensayo, n, indicaciones, materiales=()):
    from .models import ObjetivoAprendizaje

    grado = grado_de_curso(ensayo.curso)
    oas = ObjetivoAprendizaje.objects.filter(establecimiento__isnull=True, asignatura=AREA_CURRICULUM[ensayo.prueba],
                                             grado=grado).order_by("numero")[:40] if grado else []
    lineas = [f"Tipo: {ensayo.get_tipo_display()}", f"Prueba: {ensayo.get_prueba_display()}",
              f"Curso: {ensayo.curso.nivel.nombre}", f"N° de preguntas: {n}",
              "Habilidades a usar: " + ", ".join(HABILIDADES.get(ensayo.prueba, []))]
    if oas:
        lineas.append("OA del nivel (síntesis):")
        lineas += [f"- OA {o.numero}: {o.texto}" for o in oas]
    if indicaciones:
        lineas.append(f"Indicaciones del docente: {indicaciones}")
    if ensayo.cuadernillo.strip():
        lineas.append("Versión anterior de este ensayo. NO repitas sus textos ni sus preguntas: cambia temas, tipos de "
                      "texto, contextos y el orden de las habilidades para diversificar:\n" + ensayo.cuadernillo[:4000])
    claves = set(re.findall(r"\w{5,}", " ".join([indicaciones or ""] + [o.texto for o in oas]).lower()))
    restante = 50000
    for m in materiales:
        if restante <= 0 or not m.texto.strip():
            continue
        extracto = _extracto(m.texto, claves, min(25000, restante))
        restante -= len(extracto)
        lineas.append(f"\nMaterial de apoyo del establecimiento: «{m.nombre}» ({m.get_tipo_display()}). Úsalo como "
                      "referencia de contenidos, vocabulario y estilo; no copies sus textos ni sus ítems literalmente:\n"
                      + extracto)
    return "\n".join(lineas)


def analizar(ensayo):
    """Logro por pregunta, habilidad, OA y estudiante."""
    preguntas = ensayo.preguntas or []
    respuestas = list(ensayo.respuestas.select_related("estudiante"))
    n = len(preguntas)
    aciertos = [0] * n
    contestadas = [0] * n
    estudiantes = []
    for r in respuestas:
        buenas = 0
        for i, p in enumerate(preguntas):
            letra = r.respuestas[i] if i < len(r.respuestas) else "-"
            if p.get("clave"):
                contestadas[i] += 1
                if letra == p["clave"]:
                    aciertos[i] += 1
                    buenas += 1
        con_pauta = sum(1 for p in preguntas if p.get("clave"))
        pct = round(100 * buenas / con_pauta) if con_pauta else None
        estudiantes.append({"est": r.estudiante, "buenas": buenas, "pct": pct, "nivel": nivel_logro(pct, ensayo.tipo),
                            "respuestas": r.respuestas})
    estudiantes.sort(key=lambda e: (e["pct"] is None, -(e["pct"] or 0)))
    filas = []
    for i, p in enumerate(preguntas):
        pct = round(100 * aciertos[i] / contestadas[i]) if contestadas[i] else None
        filas.append({"n": i + 1, "clave": p.get("clave", ""), "habilidad": p.get("habilidad", ""),
                      "oa": p.get("oa", ""), "pct": pct})

    def agrupar(campo):
        grupos = {}
        for f in filas:
            if f[campo] and f["pct"] is not None:
                grupos.setdefault(f[campo], []).append(f["pct"])
        return sorted(((k, round(sum(v) / len(v)), len(v)) for k, v in grupos.items()), key=lambda x: x[1])

    pcts = [e["pct"] for e in estudiantes if e["pct"] is not None]
    promedio = round(sum(pcts) / len(pcts)) if pcts else None
    niveles = {}
    for e in estudiantes:
        if e["nivel"]:
            niveles[e["nivel"]] = niveles.get(e["nivel"], 0) + 1
    return {"preguntas": filas, "habilidades": agrupar("habilidad"), "oas": agrupar("oa"), "estudiantes": estudiantes,
            "promedio": promedio, "nivel": nivel_logro(promedio, ensayo.tipo), "niveles": niveles,
            "n_respuestas": len(respuestas), "criticas": [f for f in filas if f["pct"] is not None and f["pct"] < 50]}


def _simce_oficial(ensayo):
    """Último resultado SIMCE oficial del mismo nivel y prueba, para comparar."""
    if ensayo.tipo != Ensayo.Tipo.SIMCE or ensayo.prueba not in ("LEC", "MAT", "CN", "HIS", "ESC"):
        return None
    nivel = SIMCE_NIVEL.get(grado_de_curso(ensayo.curso))
    return ResultadoSimce.objects.filter(nivel=nivel, prueba=ensayo.prueba).order_by("-anio").first() if nivel else None


# ---------------------------------------------------------------------------------------------- vistas

@login_required
def lista(request):
    visibles = cursos_visibles(request.user)
    ensayos = Ensayo.objects.filter(curso__in=visibles).select_related("curso__nivel")
    tipo = request.GET.get("tipo", "")
    if tipo in Ensayo.Tipo.values:
        ensayos = ensayos.filter(tipo=tipo)
    form = EnsayoForm(request.POST or None, user=request.user, initial={"tipo": tipo or "SIMCE"})
    if request.method == "POST" and form.is_valid():
        exigir(puede_crear(request.user, form.cleaned_data["curso"]))
        ensayo = form.save(commit=False)
        pauta = form.cleaned_data["pauta"]
        ensayo.preguntas = [{"clave": pauta[i] if i < len(pauta) else "", "habilidad": "", "oa": ""}
                            for i in range(form.cleaned_data["n_preguntas"])]
        ensayo.creado_por = request.user
        ensayo.save()
        messages.success(request, "Ensayo creado. Complete la pauta con la habilidad y el OA de cada pregunta.")
        return redirect("ensayo_detalle", pk=ensayo.pk)
    filas = []
    for e in ensayos[:100]:
        a = analizar(e)
        filas.append({"e": e, "promedio": a["promedio"], "nivel": a["nivel"], "n": a["n_respuestas"]})
    return render(request, "academico/ensayos.html", {"filas": filas, "form": form, "tipo": tipo,
                                                       "tipos": Ensayo.Tipo.choices, "nota": NOTA})


@login_required
def detalle(request, pk):
    ensayo = get_object_or_404(Ensayo.objects.select_related("curso__nivel"), pk=pk)
    exigir(cursos_visibles(request.user).filter(pk=ensayo.curso_id).exists())
    editar = puede_crear(request.user, ensayo.curso)
    estudiantes = list(Estudiante.objects.filter(curso=ensayo.curso, activo=True).order_by("apellido_paterno", "nombres"))
    if request.method == "POST":
        exigir(editar)
        accion = request.POST.get("accion")
        if accion == "pauta":
            ensayo.preguntas = [{**{k: v for k, v in p.items() if k == "banco"},
                                 "clave": (request.POST.get(f"clave_{i}") or "").upper()[:1],
                                 "habilidad": (request.POST.get(f"hab_{i}") or "")[:80],
                                 "oa": (request.POST.get(f"oa_{i}") or "").strip().upper()[:20]}
                                for i, p in enumerate(ensayo.preguntas)]
            ensayo.save(update_fields=["preguntas"])
            banco.registrar_resultados(ensayo)
            messages.success(request, "Pauta guardada.")
            return redirect(f"{request.path}#pauta")
        if accion == "respuestas":
            n = 0
            for est in estudiantes:
                valor = re.sub(r"[^A-Ea-e\-]", "", request.POST.get(f"r_{est.pk}", "")).upper()[:len(ensayo.preguntas)]
                if valor:
                    RespuestaEnsayo.objects.update_or_create(ensayo=ensayo, estudiante=est, defaults={"respuestas": valor})
                    n += 1
                else:
                    RespuestaEnsayo.objects.filter(ensayo=ensayo, estudiante=est).delete()
            banco.registrar_resultados(ensayo)
            messages.success(request, f"Respuestas guardadas de {n} estudiante(s).")
            return redirect(f"{request.path}#analisis")
        if accion == "cuadernillo":
            ensayo.cuadernillo = request.POST.get("cuadernillo", "")[:60000]
            _ajustar_pauta(ensayo, leer_cuadernillo(ensayo.cuadernillo)[1])
            ensayo.save(update_fields=["cuadernillo", "preguntas"])
            messages.success(request, "Cuadernillo guardado. Ya puede descargarlo para imprimir.")
            return redirect(f"{request.path}#cuadernillo")
        if accion == "generar_ia":
            from .asistente import consultar_ia, ia_disponible
            exigir(ia_disponible(ensayo.establecimiento))
            n = min(len(ensayo.preguntas), 30)
            elegidos = materiales_para(ensayo).filter(pk__in=request.POST.getlist("materiales")).defer(None)
            texto, error = consultar_ia(SISTEMA_ENSAYO, _pedido_ia(ensayo, n, request.POST.get("indicaciones", "")[:500],
                                                                   list(elegidos)),
                                        "La IA no pudo generar este ensayo.")
            if error:
                messages.error(request, error)
            else:
                ensayo.cuadernillo = texto
                _ajustar_pauta(ensayo, leer_cuadernillo(texto)[1])
                ensayo.save(update_fields=["cuadernillo", "preguntas"])
                messages.success(request, "Cuadernillo generado con IA y pauta completada. Revíselo y corríjalo antes de imprimir.")
            return redirect(f"{request.path}#cuadernillo")
        if accion == "duplicar":
            copia = Ensayo.objects.create(
                tipo=ensayo.tipo, prueba=ensayo.prueba, curso=ensayo.curso, nombre=f"{ensayo.nombre} (otra versión)"[:150],
                preguntas=[{"clave": "", "habilidad": "", "oa": ""} for _ in ensayo.preguntas],
                cuadernillo="", creado_por=request.user)
            messages.success(request, "Se creó una nueva versión vacía. Genérela con IA o escriba su cuadernillo.")
            return redirect("ensayo_detalle", pk=copia.pk)
        if accion == "al_banco":
            n = banco.desde_ensayo(ensayo, request.user)
            if n:
                messages.success(request, f"Se enviaron {n} pregunta(s) al banco del establecimiento. Quedan «por revisar» "
                                          "hasta que UTP las apruebe.")
            else:
                messages.info(request, "No hay preguntas nuevas para enviar al banco (ya están o el cuadernillo está vacío).")
            return redirect(f"{request.path}#cuadernillo")
        if accion == "excel" and request.FILES.get("archivo"):
            try:
                n = importar_excel(ensayo, request.FILES["archivo"], estudiantes)
                banco.registrar_resultados(ensayo)
                messages.success(request, f"Se importaron las respuestas de {n} estudiante(s).")
            except ValueError as e:
                messages.error(request, str(e))
            return redirect(f"{request.path}#analisis")
    a = analizar(ensayo)
    previas = {r.estudiante_id: r.respuestas for r in ensayo.respuestas.all()}
    return render(request, "academico/ensayo_detalle.html", {
        "ensayo": ensayo, "editar": editar, "a": a, "oas_reforzar": [x for x in a["oas"] if x[1] < 50], "nota": NOTA, "oficial": _simce_oficial(ensayo),
        "habilidades": HABILIDADES.get(ensayo.prueba, []), "letras": LETRAS,
        "pauta": list(enumerate(ensayo.preguntas)),
        "n_cuadernillo": sum(1 for b in leer_cuadernillo(ensayo.cuadernillo)[0] if b["tipo"] == "pregunta"),
        "en_banco": bool(ensayo.preguntas) and all(p.get("banco") for p in ensayo.preguntas),
        "ia": editar and _ia(ensayo), "materiales": materiales_para(ensayo) if editar else [],
        "filas_resp": [(e, previas.get(e.pk, "")) for e in estudiantes],
        "g_habilidad": graficos.barras([(h, v) for h, v, _ in a["habilidades"]], maximo=100, sufijo=" %", dec=0,
                                       umbral=50, umbral_txt="50 %", malo=lambda v: v < 50),
        "g_oa": graficos.barras([(o, v) for o, v, _ in a["oas"]], maximo=100, sufijo=" %", dec=0,
                                umbral=50, umbral_txt="50 %", malo=lambda v: v < 50),
    })


def _ia(ensayo):
    from .asistente import ia_disponible

    return ia_disponible(ensayo.establecimiento)


@login_required
@require_POST
def eliminar(request, pk):
    ensayo = get_object_or_404(Ensayo, pk=pk)
    exigir(puede_crear(request.user, ensayo.curso))
    banco.olvidar_ensayo(ensayo)
    ensayo.delete()
    messages.success(request, "Ensayo eliminado.")
    return redirect("ensayos")


@login_required
def plantilla(request, pk):
    """Excel para registrar respuestas: RUT, estudiante y una columna por pregunta."""
    from openpyxl import Workbook

    ensayo = get_object_or_404(Ensayo.objects.select_related("curso"), pk=pk)
    exigir(cursos_visibles(request.user).filter(pk=ensayo.curso_id).exists())
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.datavalidation import DataValidation

    n = len(ensayo.preguntas)
    wb = Workbook()
    ws = wb.active
    ws.title = "Respuestas"
    ws.append(["RUT", "Estudiante"] + [f"P{i + 1}" for i in range(n)])
    previas = {r.estudiante_id: r.respuestas for r in ensayo.respuestas.all()}
    estudiantes = list(Estudiante.objects.filter(curso=ensayo.curso, activo=True).order_by("apellido_paterno", "nombres"))
    for e in estudiantes:
        ws.append([e.rut_formateado, str(e)] + [c if c != "-" else "" for c in previas.get(e.pk, "")])
    borde = Border(*(Side(style="thin", color="BBBBBB"),) * 4)
    for celda in ws[1]:
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = PatternFill("solid", fgColor="1F3B5C")
        celda.alignment = Alignment(horizontal="center")
    for fila in ws.iter_rows(min_row=1, max_row=len(estudiantes) + 1):
        for i, celda in enumerate(fila):
            celda.border = borde
            if i >= 2:
                celda.alignment = Alignment(horizontal="center")
        if fila[0].row % 2 == 0:
            for celda in fila:
                celda.fill = PatternFill("solid", fgColor="F2F5F9")
    ws.column_dimensions["A"].width = 14
    ws.column_dimensions["B"].width = 34
    for i in range(n):
        ws.column_dimensions[get_column_letter(i + 3)].width = 5
    ws.freeze_panes = "C2"
    if estudiantes and n:
        dv = DataValidation(type="list", formula1='"A,B,C,D,E,-"', allow_blank=True,
                            error="Escriba A, B, C, D o E (o «-» si la omitió).", showErrorMessage=True)
        ws.add_data_validation(dv)
        dv.add(f"C2:{get_column_letter(n + 2)}{len(estudiantes) + 1}")
    ayuda = wb.create_sheet("Instrucciones")
    for linea in [f"{ensayo.nombre} · {ensayo.curso.nombre_corto}", "",
                  "1. En la hoja «Respuestas», escriba la alternativa que marcó cada estudiante (A, B, C, D o E).",
                  "2. Deje la celda vacía o escriba «-» si la pregunta quedó sin responder.",
                  "3. No cambie el RUT ni el orden de las columnas.",
                  "4. Guarde el archivo y súbalo en la página del ensayo con «Importar Excel»."]:
        ayuda.append([linea])
    ayuda["A1"].font = Font(bold=True, size=13)
    ayuda.column_dimensions["A"].width = 100
    salida = BytesIO()
    from .propiedad import marcar_xlsx
    marcar_xlsx(wb)
    wb.save(salida)
    r = HttpResponse(salida.getvalue(),
                     content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    r["Content-Disposition"] = f'attachment; filename="respuestas_ensayo_{ensayo.pk}.xlsx"'
    return r


def importar_excel(ensayo, archivo, estudiantes):
    from openpyxl import load_workbook

    from .rut import normalizar_rut

    try:
        ws = load_workbook(archivo, read_only=True, data_only=True).active
    except Exception as e:
        raise ValueError("No se pudo leer el archivo. Use la planilla descargada desde esta página.") from e
    por_rut = {normalizar_rut(e.rut): e for e in estudiantes}
    n = 0
    for i, fila in enumerate(ws.iter_rows(values_only=True)):
        if i == 0 or not fila or not fila[0]:
            continue
        est = por_rut.get(normalizar_rut(str(fila[0])))
        if not est:
            continue
        letras = "".join((str(v).strip().upper()[:1] if v not in (None, "") else "-")
                         for v in fila[2:2 + len(ensayo.preguntas)])
        letras = re.sub(r"[^A-E\-]", "-", letras).rstrip("-")
        if letras:
            RespuestaEnsayo.objects.update_or_create(ensayo=ensayo, estudiante=est, defaults={"respuestas": letras})
            n += 1
    return n


@login_required
def imprimir(request, pk):
    """PDF para imprimir: cuadernillo (si se escribió o generó) y una hoja de respuestas por estudiante."""
    from reportlab.lib import colors
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.platypus import KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from xml.sax.saxutils import escape

    from .exportacion import E_NORMAL

    ensayo = get_object_or_404(Ensayo.objects.select_related("curso__nivel"), pk=pk)
    exigir(cursos_visibles(request.user).filter(pk=ensayo.curso_id).exists())
    parte = request.GET.get("parte", "todo")
    titulo = ParagraphStyle("t", parent=E_NORMAL, fontName="Helvetica-Bold", fontSize=14, leading=18)
    negrita = ParagraphStyle("b", parent=E_NORMAL, fontName="Helvetica-Bold")
    alt = ParagraphStyle("a", parent=E_NORMAL, leftIndent=0.8 * cm, spaceBefore=1)
    lectura = ParagraphStyle("l", parent=E_NORMAL, fontSize=10, leading=14, spaceAfter=3)
    encabezado = f"{ensayo.get_tipo_display()} · {ensayo.get_prueba_display()} · {ensayo.curso.nombre_corto}"
    est = ensayo.establecimiento
    h = []

    def cabecera(nombre=""):
        h.append(Paragraph(escape(ensayo.nombre), titulo))
        h.append(Paragraph(escape(f"{est.nombre if est else ''} · {encabezado}"), E_NORMAL))
        h.append(Spacer(1, 6))
        h.append(Table([[f"Nombre: {nombre}" if nombre else "Nombre: " + "_" * 45, "Fecha: ____________"]],
                       colWidths=[12.5 * cm, 4.5 * cm], style=[("FONT", (0, 0), (-1, -1), "Helvetica", 10)]))
        h.append(Spacer(1, 8))

    bloques, _ = leer_cuadernillo(ensayo.cuadernillo)
    if parte in ("todo", "cuadernillo") and bloques:
        cabecera()
        for b in bloques:
            if b["tipo"] == "texto":
                for linea in b["lineas"]:
                    h.append(Paragraph(escape(linea) or "&nbsp;", negrita if linea.isupper() else lectura))
                h.append(Spacer(1, 6))
            else:
                enunciado, imagenes = _imagenes(b["enunciado"])
                partes = [Paragraph(f"<b>{b['n']}.</b> " + escape(enunciado).replace("\n", "<br/>"), E_NORMAL)]
                partes += imagenes
                partes += [Paragraph(f"{l}) {escape(t)}", alt) for l, t in b["alternativas"]]
                h.append(KeepTogether(partes + [Spacer(1, 8)]))
        h.append(PageBreak())
    if parte in ("todo", "hojas"):
        n = len(ensayo.preguntas)
        letras = LETRAS[:max((len(b["alternativas"]) for b in bloques if b["tipo"] == "pregunta"), default=5) or 5]
        por_col = 15
        columnas = (n + por_col - 1) // por_col or 1
        estudiantes = list(Estudiante.objects.filter(curso=ensayo.curso, activo=True).order_by("apellido_paterno", "nombres"))
        for i, e in enumerate(estudiantes or [None]):
            cabecera(str(e) if e else "")
            h.append(Paragraph("<b>Hoja de respuestas.</b> Rellene el círculo de la alternativa elegida. Use lápiz grafito y "
                               "borre bien si se equivoca.", E_NORMAL))
            h.append(Spacer(1, 8))
            filas = []
            for r in range(min(por_col, n)):
                fila = []
                for c in range(columnas):
                    q = c * por_col + r + 1
                    fila += [f"{q}." if q <= n else ""] + [(f"( {l} )" if q <= n else "") for l in letras] + [""]
                filas.append(fila)
            ancho = [0.9 * cm] + [1.05 * cm] * len(letras) + [0.6 * cm]
            t = Table(filas, colWidths=ancho * columnas, rowHeights=0.72 * cm)
            t.setStyle(TableStyle([("FONT", (0, 0), (-1, -1), "Helvetica", 10), ("TEXTCOLOR", (0, 0), (-1, -1), colors.HexColor("#333333")),
                                   ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
            h.append(t)
            if i < len(estudiantes) - 1:
                h.append(PageBreak())
    if not h:
        cabecera()
        h.append(Paragraph("Este ensayo aún no tiene cuadernillo.", E_NORMAL))
    salida = BytesIO()
    SimpleDocTemplate(salida, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=1.6 * cm, bottomMargin=1.6 * cm,
                      title=ensayo.nombre).build(h)
    r = HttpResponse(salida.getvalue(), content_type="application/pdf")
    nombre = {"cuadernillo": "cuadernillo", "hojas": "hojas_respuesta"}.get(parte, "ensayo")
    r["Content-Disposition"] = f'inline; filename="{nombre}_{ensayo.pk}.pdf"'
    return r


_IMAGEN = re.compile(r"\[\[imagen:(\d+)\]\]")


def _imagenes(enunciado):
    """Quita del enunciado las marcas [[imagen:N]] (preguntas del banco con imagen) y devuelve sus imágenes."""
    from reportlab.lib.units import cm
    from reportlab.lib.utils import ImageReader
    from reportlab.platypus import Image, Spacer

    from .models import PreguntaBanco

    ids = [int(x) for x in _IMAGEN.findall(enunciado)]
    if not ids:
        return enunciado, []
    salida = []
    for p in PreguntaBanco.objects.filter(pk__in=ids).exclude(imagen=None):
        try:
            datos = bytes(p.imagen)
            ancho, alto = ImageReader(BytesIO(datos)).getSize()
        except Exception:
            continue
        escala = min(12 * cm / ancho, 7 * cm / alto, 1.0)
        salida += [Spacer(1, 4), Image(BytesIO(datos), width=ancho * escala, height=alto * escala, hAlign="LEFT")]
    return _IMAGEN.sub("", enunciado).strip(), salida


# --------------------------------------------------------------------------- material de apoyo

class MaterialForm(BootstrapMixin, forms.ModelForm):
    archivo_subido = forms.FileField(label="Archivo", help_text="PDF, Word, Excel o texto. Se guarda el texto para "
                                     "buscar y para la IA; el archivo se guarda si pesa hasta 15 MB.")

    class Meta:
        from .models import MaterialApoyo
        model = MaterialApoyo
        fields = ["nombre", "tipo", "prueba", "grado"]


def puede_subir_material(user):
    from .tareas import puede
    return puede(user, "ensayos") and not es_solo_lectura(user)


@login_required
def material(request):
    from .models import MaterialApoyo
    from .revision_pme import extraer_texto

    puede = puede_subir_material(request.user)
    form = MaterialForm(request.POST or None, request.FILES or None)
    if request.method == "POST":
        exigir(puede)
        if form.is_valid():
            archivo = form.cleaned_data["archivo_subido"]
            contenido = archivo.read()
            try:
                texto = extraer_texto(archivo.name, contenido)
            except ValueError as e:
                messages.error(request, str(e))
                texto = None
            if texto is not None:
                m = form.save(commit=False)
                m.archivo_nombre = archivo.name[:200]
                m.tamano = len(contenido)
                m.archivo = contenido if len(contenido) <= MaterialApoyo.MAX_ARCHIVO else None
                m.texto = texto[:2_000_000]
                m.subido_por = request.user
                m.save()
                aviso = "" if m.archivo is not None else " El archivo pesa más de 15 MB: se guardó solo su texto."
                if not texto.strip():
                    aviso += " No se pudo leer texto (¿PDF escaneado?): la IA no podrá usarlo."
                messages.success(request, f"Material «{m.nombre}» agregado.{aviso}")
                return redirect("ensayos_material")
    lista_m = MaterialApoyo.objects.defer("archivo", "texto").select_related("subido_por")
    return render(request, "academico/ensayos_material.html", {"form": form, "puede": puede, "materiales": lista_m})


@login_required
def material_descargar(request, pk):
    from .models import MaterialApoyo

    m = get_object_or_404(MaterialApoyo, pk=pk)
    if m.archivo is None:
        r = HttpResponse(m.texto, content_type="text/plain; charset=utf-8")
        r["Content-Disposition"] = content_disposition_header(True, f'{m.archivo_nombre.rsplit(".", 1)[0]}.txt')
        return r
    r = HttpResponse(bytes(m.archivo), content_type="application/octet-stream")
    r["Content-Disposition"] = content_disposition_header(True, m.archivo_nombre)
    return r


@login_required
@require_POST
def material_eliminar(request, pk):
    from .models import MaterialApoyo

    exigir(puede_subir_material(request.user))
    get_object_or_404(MaterialApoyo, pk=pk).delete()
    messages.success(request, "Material eliminado.")
    return redirect("ensayos_material")
