"""Horas de los profesionales del Programa de Integración Escolar (PIE) por curso.

Calcula, para cada curso con estudiantes en el PIE, el tiempo mínimo de apoyo que exige el Decreto 170/2009 y lo
compara con las horas asignadas a cada profesional (modelo ApoyoPIE). Fuentes leídas (ver FUENTES):

- DS 170/2009, art. 87: con JEC, mínimo 10 horas cronológicas semanales de apoyo de profesionales especializados
  «por grupos de no más de 5 alumnos por curso»; sin JEC, mínimo 7. Se aplica también a los estudiantes con TEL.
- Art. 89: ese tiempo se planifica en a) apoyo en la sala de clases regular, b) planificación y evaluación con los
  profesores de educación regular y c) trabajo individual o en grupos pequeños, con la familia, otros
  profesionales y el equipo directivo. El apoyo en la sala regular no puede ser inferior a 8 horas pedagógicas
  semanales con JEC ni a 6 sin JEC.
- Art. 86 b: 3 horas cronológicas para los profesores de educación regular (planificación, evaluación y
  seguimiento). La Cartilla 2 (Trabajo colaborativo, Mineduc 2025) precisa que son 3 por curso con PIE, lectivas
  para los docentes de aula regular y no lectivas para los profesionales PIE.
- Art. 88: estudiantes con TEL reciben atención fonoaudiológica en sesiones individuales o grupos de hasta 3, de
  30 minutos como mínimo.
- Art. 94: por curso, máximo 2 estudiantes con NEE permanentes y 5 con NEE transitorias (excepción: estudiantes
  sordos; otras variaciones las autoriza la Seremi).
- Ayuda Mineduc (Antecedentes generales PIE): en escuelas rurales multigrado el aula multigrado es sinónimo de curso.

Lo que es interpretación de Pupitre (no lo dice textual la norma) está marcado como «inferido» en INFERIDO.
"""
import math
import re
from collections import OrderedDict, defaultdict
from decimal import Decimal

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render

from .forms import BootstrapMixin
from .models import AnioLectivo, ApoyoPIE, Curso, Estudiante, Funcionario, anio_actual
from .permisos import es_solo_lectura, requiere

HORAS_MINIMAS = {True: Decimal(10), False: Decimal(7)}        # cronológicas por grupo (art. 87)
AULA_MINIMA = {True: Decimal(8), False: Decimal(6)}           # pedagógicas en sala regular (art. 89)
COLABORATIVO_REGULAR = Decimal(3)                              # cronológicas por curso (art. 86 b; Cartilla 2)
ALUMNOS_POR_GRUPO = 5                                          # art. 87
MAX_TRANSITORIAS, MAX_PERMANENTES = 5, 2                       # art. 94
FONO_GRUPO, FONO_MINUTOS = 3, 30                               # art. 88
PED_A_CRON = Decimal(45) / Decimal(60)

def _h(valor, dec=1):
    """Número con coma decimal (formato chileno)."""
    return f"{valor:.{dec}f}".replace(".", ",")


TEL = re.compile(r"\bTEL\b|trastorno espec[ií]fico del lenguaje", re.IGNORECASE)

FUENTES = [
    ("Decreto Supremo 170/2009 del Ministerio de Educación (texto en Ley Chile, última versión 25-08-2010)",
     "https://www.bcn.cl/leychile/navegar?idNorma=1012570",
     "Arts. 86 b (3 h de trabajo colaborativo), 87 (10 h con JEC / 7 h sin JEC por grupo de hasta 5), "
     "88 (fonoaudiología), 89 (usos del tiempo y mínimo en aula regular), 92 (informe técnico anual) y 94 (cupos)."),
    ("Cartilla 2: Trabajo colaborativo. Actualización de orientaciones técnicas DS 170 (Mineduc, 2025)",
     "https://especial.mineduc.cl/wp-content/uploads/sites/31/2025/06/Cartilla_2-Trabajo_Colaborativo-0625.pdf",
     "3 horas por curso con PIE; lectivas para los docentes de aula regular y no lectivas para los profesionales "
     "PIE; la coordinación PIE gestiona esas horas y se registran en el libro de registro PIE."),
    ("Cartilla 5: Precisiones sobre requisitos de respaldo documental (Mineduc, 2026)",
     "https://especial.mineduc.cl/wp-content/uploads/sites/31/2026/02/NUEVA-CARTILLA-5-Precisiones.pdf",
     "No fija horas: trata la documentación. El formulario único de reevaluación es responsabilidad de la "
     "educadora diferencial del curso; la reevaluación se hace en noviembre y diciembre (4° medio, en octubre)."),
    ("Ayuda Mineduc: Antecedentes generales PIE",
     "https://www.ayudamineduc.cl/ficha/antecedentes-generales-pie-5",
     "En escuelas rurales multigrado el aula multigrado se considera un curso para el DS 170."),
]

INFERIDO = [
    "Un curso con más de 5 estudiantes en el PIE (por ejemplo 5 con NEE transitorias y 2 con permanentes) se "
    "calcula como dos grupos, con el doble de horas mínimas. Es la lectura literal de «por grupos de no más de 5 "
    "alumnos por curso» (art. 87); confírmelo con su Departamento Provincial.",
    "Las horas pedagógicas se pasan a cronológicas con bloques de 45 minutos (8 pedagógicas = 6 cronológicas).",
    "El apoyo directo fuera del aula (aula de recursos, grupos pequeños) se cuenta como horas lectivas del "
    "profesional; trabajo colaborativo, familia y equipo directivo, como no lectivas (Cartilla 2 lo dice solo para "
    "el trabajo colaborativo).",
    "La sesión fonoaudiológica para estudiantes con TEL se cuenta una vez por semana; el decreto fija el tamaño del "
    "grupo y la duración, no la frecuencia.",
    "La distribución de la jornada de las educadoras diferenciales que cita la Cartilla 2 (REX 467/2018) no se "
    "revisó; Pupitre usa la proporción lectiva de la Ley 20.903 de la ficha del funcionario(a).",
]

FUNCIONES = [
    ("Profesor(a) de educación diferencial", [
        "Co-enseñanza en la sala de clases regular junto al profesor(a) de asignatura (art. 89 a).",
        "Planificación, evaluación y preparación de material con los profesores de aula regular (art. 89 b).",
        "Apoyo individual o en grupos pequeños, trabajo con la familia y con otros profesionales (art. 89 c).",
        "Elabora el formulario único de reevaluación de los estudiantes de su curso (Cartilla 5).",
    ]),
    ("Profesor(a) de aula regular", [
        "3 horas cronológicas por curso con PIE para planificar, evaluar y hacer seguimiento con el equipo PIE, "
        "involucrando a la familia (art. 86 b). Son horas lectivas para el docente (Cartilla 2).",
        "Planifica para todo el curso, no solo para los estudiantes con diagnóstico (Cartilla 2).",
        "Registra esas horas en el libro de registro PIE (Cartilla 2).",
    ]),
    ("Fonoaudiólogo(a)", [
        "Estudiantes con TEL: sesiones individuales o en grupos de hasta 3, de al menos 30 minutos (art. 88).",
    ]),
    ("Coordinación PIE", [
        "Gestiona las horas del DS 170, incluidas las 3 horas de trabajo colaborativo de cada curso, con el equipo "
        "de gestión (Cartilla 2).",
        "Informe técnico de evaluación anual antes del 30 de enero (art. 92).",
    ]),
]


def jec_del_anio(anio, valor=None):
    """Régimen del año: lo que pide la página (?jec=1/0) o el registrado en Actividades lectivas (por defecto, JEC)."""
    if valor in ("0", "1"):
        return valor == "1"
    registro = AnioLectivo.objects.filter(anio=anio).first()
    return registro.jec if registro else True


def _sala(curso):
    return ("combinado", curso.combinado_id) if curso.combinado_id else ("curso", curso.pk)


def calcular(anio, jec):
    """Una fila por curso (o aula multigrado) con estudiantes en el PIE o con horas asignadas."""
    cursos = list(Curso.objects.filter(anio=anio).select_related("nivel", "combinado")
                  .order_by("nivel__orden", "letra"))
    salas = OrderedDict()
    for c in cursos:
        salas.setdefault(_sala(c), []).append(c)
    de_curso = {c.pk: _sala(c) for c in cursos}
    alumnos = defaultdict(list)
    for e in Estudiante.objects.filter(activo=True, en_pie=True, curso__in=cursos):
        alumnos[de_curso[e.curso_id]].append(e)
    apoyos = defaultdict(list)
    for a in ApoyoPIE.objects.filter(curso__in=cursos).select_related("funcionario", "curso__nivel"):
        apoyos[de_curso[a.curso_id]].append(a)

    filas = []
    for clave, lista in salas.items():
        ests, aps = alumnos[clave], apoyos[clave]
        if not ests and not aps:
            continue
        transitorias = sum(1 for e in ests if e.pie == "TRANSITORIA")
        permanentes = sum(1 for e in ests if e.pie == "PERMANENTE")
        tel = sum(1 for e in ests if TEL.search(e.pie_diagnostico or ""))
        grupos = math.ceil(len(ests) / ALUMNOS_POR_GRUPO) if ests else 0
        req_total = HORAS_MINIMAS[jec] * grupos
        req_aula = AULA_MINIMA[jec] * grupos
        profesionales = [a for a in aps if a.funcion != ApoyoPIE.Funcion.REGULAR]
        regulares = [a for a in aps if a.funcion == ApoyoPIE.Funcion.REGULAR]
        total = sum((a.total_cronologicas for a in profesionales), Decimal(0))
        aula = sum((a.horas_aula for a in profesionales), Decimal(0))
        fuera = sum((a.horas_fuera for a in profesionales), Decimal(0))
        colab_pie = sum((a.horas_colaborativo for a in profesionales), Decimal(0))
        otras = sum((a.horas_otras for a in profesionales), Decimal(0))
        colab_regular = sum((a.horas_colaborativo for a in regulares), Decimal(0))
        fono = any(a.funcion == ApoyoPIE.Funcion.FONOAUDIOLOGO for a in profesionales)
        alertas = []
        if permanentes > MAX_PERMANENTES:
            alertas.append(("danger", f"{permanentes} estudiantes con NEE permanentes: el máximo por curso es "
                                      f"{MAX_PERMANENTES} (art. 94; excepción: estudiantes sordos o con "
                                      f"autorización de la Seremi)."))
        if transitorias > MAX_TRANSITORIAS:
            alertas.append(("danger", f"{transitorias} estudiantes con NEE transitorias: el máximo por curso es "
                                      f"{MAX_TRANSITORIAS} (art. 94)."))
        if ests and total < req_total:
            alertas.append(("danger", f"Faltan {_h(req_total - total, 1)} horas cronológicas de apoyo para el mínimo "
                                      f"de {_h(req_total, 0)} (art. 87)."))
        if ests and aula < req_aula:
            alertas.append(("danger", f"Faltan {_h(req_aula - aula, 1)} horas pedagógicas en el aula regular para el "
                                      f"mínimo de {_h(req_aula, 0)} (art. 89)."))
        if ests and colab_regular < COLABORATIVO_REGULAR:
            alertas.append(("warning", f"Los profesores de aula regular tienen {_h(colab_regular, 1)} de las "
                                       f"{_h(COLABORATIVO_REGULAR, 0)} horas de trabajo colaborativo del curso "
                                       f"(art. 86 b; Cartilla 2)."))
        if tel and not fono:
            alertas.append(("warning", f"{tel} estudiante(s) con TEL sin fonoaudiólogo(a) asignado(a): sesiones "
                                       f"individuales o grupos de hasta {FONO_GRUPO}, de {FONO_MINUTOS} min "
                                       f"mínimo (art. 88)."))
        if not ests:
            alertas.append(("secondary", "Tiene horas asignadas pero ningún estudiante en el PIE."))
        filas.append({
            "cursos": lista, "nombre": " + ".join(c.nombre_corto for c in lista), "multigrado": len(lista) > 1,
            "estudiantes": len(ests), "transitorias": transitorias, "permanentes": permanentes, "tel": tel,
            "grupos": grupos, "req_total": req_total, "req_aula": req_aula,
            "req_aula_cron": (req_aula * PED_A_CRON).quantize(Decimal("0.1")),
            "req_resto": (req_total - req_aula * PED_A_CRON).quantize(Decimal("0.1")),
            "req_colab": COLABORATIVO_REGULAR if ests else Decimal(0),
            "sesiones_fono": math.ceil(tel / FONO_GRUPO) if tel else 0,
            "total": total.quantize(Decimal("0.1")), "aula": aula, "fuera": fuera, "colab_pie": colab_pie,
            "otras": otras, "colab_regular": colab_regular, "apoyos": aps,
            "ok": bool(ests) and not any(n in ("danger", "warning") for n, _ in alertas), "alertas": alertas,
        })
    return filas


def por_profesional(anio):
    """Horas PIE de cada profesional en todos sus cursos, comparadas con su contrato."""
    datos = OrderedDict()
    for a in (ApoyoPIE.objects.filter(curso__anio=anio).select_related("funcionario", "curso__nivel")
              .order_by("funcionario__apellido_paterno", "funcionario__nombres")):
        d = datos.setdefault(a.funcionario_id, {"f": a.funcionario, "cursos": [], "aula": Decimal(0),
                                                 "lectivas": Decimal(0), "no_lectivas": Decimal(0)})
        d["cursos"].append(a)
        if a.funcion == ApoyoPIE.Funcion.REGULAR:  # Cartilla 2: lectivas para el docente de aula regular
            d["lectivas"] += a.horas_colaborativo + a.horas_aula_cronologicas + a.horas_fuera
            d["no_lectivas"] += a.horas_otras
        else:
            d["lectivas"] += a.horas_aula_cronologicas + a.horas_fuera
            d["no_lectivas"] += a.horas_colaborativo + a.horas_otras
        d["aula"] += a.horas_aula
    filas = []
    for d in datos.values():
        f = d["f"]
        _, lectivas_contrato, _ = f.distribucion()
        d["total"] = (d["lectivas"] + d["no_lectivas"]).quantize(Decimal("0.1"))
        d["lectivas"] = d["lectivas"].quantize(Decimal("0.1"))
        d["no_lectivas"] = d["no_lectivas"].quantize(Decimal("0.1"))
        d["lectivas_contrato"] = lectivas_contrato
        d["excede_contrato"] = d["total"] > f.horas_contrato
        d["excede_lectivas"] = lectivas_contrato is not None and d["lectivas"] > lectivas_contrato + Decimal("0.5")
        filas.append(d)
    return filas


def lectivas_pedagogicas(anio):
    """{funcionario_id: horas pedagógicas lectivas en el PIE} para la dotación (mismos criterios que por_profesional)."""
    horas = defaultdict(Decimal)
    for a in ApoyoPIE.objects.filter(curso__anio=anio):
        if a.funcion == ApoyoPIE.Funcion.REGULAR:
            cron = a.horas_colaborativo + a.horas_fuera
        else:
            cron = a.horas_fuera
        horas[a.funcionario_id] += a.horas_aula + cron / PED_A_CRON
    return {k: v.quantize(Decimal("0.1")) for k, v in horas.items()}


class ApoyoPIEForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = ApoyoPIE
        fields = ["curso", "funcionario", "funcion", "horas_aula", "horas_fuera", "horas_colaborativo", "horas_otras",
                  "observaciones"]

    def __init__(self, *args, anio=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["curso"].queryset = Curso.objects.filter(anio=anio or anio_actual()).select_related("nivel")
        self.fields["funcionario"].queryset = Funcionario.objects.filter(activo=True)


@login_required
@requiere("pie")
def horas(request):
    anio = int(request.GET.get("anio") or anio_actual())
    jec = jec_del_anio(anio, request.GET.get("jec"))
    editable = not es_solo_lectura(request.user)
    if request.method == "POST" and editable:
        if request.POST.get("borrar"):
            a = get_object_or_404(ApoyoPIE, pk=request.POST["borrar"])
            a.delete()
            messages.success(request, "Asignación eliminada.")
            return redirect(request.get_full_path())
        instancia = get_object_or_404(ApoyoPIE, pk=request.POST["apoyo"]) if request.POST.get("apoyo") else None
        form = ApoyoPIEForm(request.POST, instance=instancia, anio=anio)
        if form.is_valid():
            form.save()
            messages.success(request, "Horas PIE guardadas.")
            return redirect(request.get_full_path())
        for errores in form.errors.values():
            for e in errores:
                messages.error(request, e)
    filas = calcular(anio, jec)
    return render(request, "academico/pie_horas.html", {
        "anio": anio, "jec": jec, "filas": filas, "profesionales": por_profesional(anio), "editable": editable,
        "form": ApoyoPIEForm(anio=anio), "fuentes": FUENTES, "inferido": INFERIDO, "funciones": FUNCIONES,
        "minimo": HORAS_MINIMAS[jec], "aula_minima": AULA_MINIMA[jec],
        "aula_minima_cron": (AULA_MINIMA[jec] * PED_A_CRON).quantize(Decimal("0.1")),
        "n_ok": sum(1 for f in filas if f["ok"]), "n_cursos": sum(1 for f in filas if f["estudiantes"]),
        "req_total": sum(f["req_total"] for f in filas), "asignado": sum(f["total"] for f in filas),
    })
