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
from django.views.decorators.http import require_POST

from . import graficos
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
    return es_gestion(user) or AsignaturaCurso.objects.filter(curso=curso, profesor=user).exists() \
        or curso.profesor_jefe_id == user.id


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
            ensayo.preguntas = [{"clave": (request.POST.get(f"clave_{i}") or "").upper()[:1],
                                 "habilidad": (request.POST.get(f"hab_{i}") or "")[:80],
                                 "oa": (request.POST.get(f"oa_{i}") or "").strip().upper()[:20]}
                                for i in range(len(ensayo.preguntas))]
            ensayo.save(update_fields=["preguntas"])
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
            messages.success(request, f"Respuestas guardadas de {n} estudiante(s).")
            return redirect(f"{request.path}#analisis")
        if accion == "excel" and request.FILES.get("archivo"):
            try:
                n = importar_excel(ensayo, request.FILES["archivo"], estudiantes)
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
        "filas_resp": [(e, previas.get(e.pk, "")) for e in estudiantes],
        "g_habilidad": graficos.barras([(h, v) for h, v, _ in a["habilidades"]], maximo=100, sufijo=" %", dec=0,
                                       umbral=50, umbral_txt="50 %", malo=lambda v: v < 50),
        "g_oa": graficos.barras([(o, v) for o, v, _ in a["oas"]], maximo=100, sufijo=" %", dec=0,
                                umbral=50, umbral_txt="50 %", malo=lambda v: v < 50),
    })


@login_required
@require_POST
def eliminar(request, pk):
    ensayo = get_object_or_404(Ensayo, pk=pk)
    exigir(puede_crear(request.user, ensayo.curso))
    ensayo.delete()
    messages.success(request, "Ensayo eliminado.")
    return redirect("ensayos")


@login_required
def plantilla(request, pk):
    """Excel para registrar respuestas: RUT, estudiante y una columna por pregunta."""
    from openpyxl import Workbook

    ensayo = get_object_or_404(Ensayo.objects.select_related("curso"), pk=pk)
    exigir(cursos_visibles(request.user).filter(pk=ensayo.curso_id).exists())
    wb = Workbook()
    ws = wb.active
    ws.title = "Respuestas"
    ws.append(["RUT", "Estudiante"] + [f"P{i + 1}" for i in range(len(ensayo.preguntas))])
    previas = {r.estudiante_id: r.respuestas for r in ensayo.respuestas.all()}
    for e in Estudiante.objects.filter(curso=ensayo.curso, activo=True).order_by("apellido_paterno", "nombres"):
        ws.append([e.rut_formateado, str(e)] + list(previas.get(e.pk, "")))
    salida = BytesIO()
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
