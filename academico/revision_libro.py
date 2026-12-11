"""Seguimiento del libro de clases para UTP y Dirección.

- Leccionario «como libro»: el registro de clases de un curso se hojea como el libro de clases en papel, con una
  página por día (todas las asignaturas, horas, objetivo, actividades, evaluaciones y firma del docente) o, por
  asignatura, las páginas del leccionario de esa asignatura en orden.
- Panel de cobertura con gráficos: clases firmadas o pendientes, planificación de la próxima semana,
  evaluaciones y cobertura de OA, por curso y por docente.

No guarda datos propios: todo se lee del libro de clases (Clase, Evaluacion, HorarioClase).

Propiedad de Javier Álvarez Flores.
"""
import datetime
from collections import OrderedDict, defaultdict

from django.contrib.auth.decorators import login_required
from django.db.models import Count, F, Q
from django.shortcuts import get_object_or_404, render
from django.utils import timezone

from . import curriculo, graficos
from .libro import EPJA, NOMBRES_MES, PRIMER_MES_LECTIVO, ULTIMO_MES_LECTIVO, exigir_epja, semestre_de
from .models import AsignaturaCurso, Clase, Curso, Establecimiento, Evaluacion, HorarioClase, anio_actual
from .permisos import exigir, puede, puede_ver_libro_curso

TAREA = "revision_libro"
FILAS_POR_PAGINA = 7  # renglones del leccionario de una asignatura por página (como el libro en papel)
DIAS_SEMANA = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]


def _exigir(user):
    exigir(puede(user, TAREA))


def _cursos_del_anio():
    qs = Curso.objects.filter(anio=anio_actual()).select_related("nivel", "profesor_jefe")
    if not Establecimiento.actual().epja:
        qs = qs.exclude(nivel__ensenanza__in=EPJA)
    return qs.order_by("nivel__orden", "letra")


def _nombre(user):
    return (user.get_full_name() or user.username) if user else "Sin docente"


# --------------------------------------------------------------------------- leccionario como libro

@login_required
def hojear_inicio(request):
    """Elegir el curso cuyo leccionario se quiere hojear."""
    _exigir(request.user)
    cursos = list(_cursos_del_anio().annotate(
        n_clases=Count("asignaturas_curso__clases", distinct=True),
        n_firmadas=Count("asignaturas_curso__clases", filter=Q(asignaturas_curso__clases__firmada_en__isnull=False),
                         distinct=True)))
    return render(request, "academico/libro_hojear_inicio.html", {"cursos": cursos})


def _mes_de(request, curso, fechas):
    """Mes a mostrar: el pedido, o el último mes con clases hasta hoy (o el actual)."""
    hoy = timezone.localdate()
    try:
        anio, mes = (int(x) for x in request.GET.get("mes", "").split("-"))
        datetime.date(anio, mes, 1)
        if anio != curso.anio:
            raise ValueError
    except ValueError:
        pasadas = [f for f in fechas if f <= hoy]
        if pasadas:
            mes = max(pasadas).month
        else:
            mes = hoy.month if hoy.year == curso.anio else PRIMER_MES_LECTIVO
    return curso.anio, min(max(mes, PRIMER_MES_LECTIVO), ULTIMO_MES_LECTIVO)


def _fila(c, hoy):
    if c.firmada:
        estado, clase_css = "Firmada", "firmada"
    elif c.asistencia_registrada:
        estado, clase_css = "Sin firma", "sin-firma"
    elif c.fecha > hoy:
        estado, clase_css = "Planificada", "planificada"
    else:
        estado, clase_css = "Falta asistencia", "falta"
    return {"c": c, "estado": estado, "css": clase_css}


@login_required
def hojear_curso(request, pk):
    """El leccionario del curso como un libro: dos páginas a la vista, se hojea con flechas, teclado o deslizando."""
    _exigir(request.user)
    curso = get_object_or_404(Curso.objects.select_related("nivel", "profesor_jefe"), pk=pk)
    exigir(puede_ver_libro_curso(request.user, curso))
    exigir_epja(curso)
    hoy = timezone.localdate()
    acs = list(curso.asignaturas_curso.select_related("asignatura", "profesor")
               .order_by("asignatura__orden", "asignatura__nombre"))
    asig = request.GET.get("asignatura", "")
    ac_sel = next((a for a in acs if str(a.pk) == asig), None)
    base = (Clase.objects.filter(asignatura_curso__curso=curso)
            .select_related("asignatura_curso__asignatura", "asignatura_curso__profesor", "firmada_por", "evaluacion")
            .annotate(ausentes=Count("asistencias", filter=Q(asistencias__estado="A")))
            .order_by("fecha", F("hora_inicio").asc(nulls_last=True), "id"))
    paginas, mes_txt, previo, proximo, mes_param = [], "", "", "", ""
    if ac_sel:
        # Leccionario de una asignatura: renglones en orden, varias clases por página, como el libro en papel.
        clases = [_fila(c, hoy) for c in base.filter(asignatura_curso=ac_sel)]
        for i in range(0, len(clases), FILAS_POR_PAGINA):
            trozo = clases[i:i + FILAS_POR_PAGINA]
            paginas.append({"tipo": "asignatura", "filas": trozo,
                            "titulo": f"{ac_sel.asignatura.nombre}",
                            "sub": f"{trozo[0]['c'].fecha:%d-%m} al {trozo[-1]['c'].fecha:%d-%m-%Y}"})
    else:
        fechas = list(base.values_list("fecha", flat=True).distinct())
        anio, mes = _mes_de(request, curso, fechas)
        mes_txt, mes_param = f"{NOMBRES_MES[mes]} {anio}", f"{anio}-{mes:02d}"
        previo = f"{anio}-{mes - 1:02d}" if mes > PRIMER_MES_LECTIVO else ""
        proximo = f"{anio}-{mes + 1:02d}" if mes < ULTIMO_MES_LECTIVO else ""
        por_dia = OrderedDict()
        for c in base.filter(fecha__year=anio, fecha__month=mes):
            por_dia.setdefault(c.fecha, []).append(_fila(c, hoy))
        for fecha, filas in por_dia.items():
            paginas.append({"tipo": "dia", "filas": filas, "fecha": fecha,
                            "titulo": f"{DIAS_SEMANA[fecha.weekday()].capitalize()} {fecha.day} de {NOMBRES_MES[fecha.month]}",
                            "sub": f"{sum(f['c'].bloques for f in filas)} horas pedagógicas",
                            "hoy": fecha == hoy})
    for n, p in enumerate(paginas, start=1):
        p["numero"] = n
        p["firmadas"] = sum(1 for f in p["filas"] if f["c"].firmada)
    # Al abrir, el libro queda en la página de hoy (o la última ya dictada), no en la primera.
    inicio = 0
    for i, p in enumerate(paginas):
        fecha = p.get("fecha") or p["filas"][0]["c"].fecha
        if fecha <= hoy:
            inicio = i
    from .propiedad import pie
    return render(request, "academico/libro_hojear.html", {
        "curso": curso, "acs": acs, "ac_sel": ac_sel, "paginas": paginas, "objetivo": inicio,
        # la página de hoy queda a la izquierda y la siguiente a la derecha; si es la última, se ve junto a la anterior
        "inicio": inicio if inicio + 1 < len(paginas) else max(0, inicio - 1),
        "mes_txt": mes_txt, "mes_param": mes_param, "previo": previo, "proximo": proximo, "pie": pie(),
        "establecimiento_nombre": curso.establecimiento.nombre if curso.establecimiento_id else "",
    })


# --------------------------------------------------------------------------- panel de cobertura

def _semestre(request):
    s = request.GET.get("semestre", "")
    return int(s) if s in ("1", "2") else None


def datos_cobertura(acs, semestre=None, hoy=None):
    """Indicadores por asignatura-curso: estado de las clases, planificación, evaluaciones y cobertura de OA."""
    hoy = hoy or timezone.localdate()
    ids = [ac.pk for ac in acs]
    d = {ac.pk: {"ac": ac, "firmadas": 0, "sin_firma": 0, "falta": 0, "futuras": 0, "anticipadas": 0, "total": 0,
                 "semana": 0, "semana_horario": 0, "ev_notas": 0, "ev_sin_notas": 0, "ev_programadas": 0,
                 "oa_total": 0, "oa_cubiertos": 0} for ac in acs}
    clases = Clase.objects.filter(asignatura_curso_id__in=ids)
    evals = Evaluacion.objects.filter(asignatura_curso_id__in=ids)
    if semestre == 1:
        clases = clases.filter(fecha__month__lt=7)
    elif semestre == 2:
        clases = clases.filter(fecha__month__gte=7)
    if semestre:
        evals = evals.filter(semestre=semestre)
    proxima = (hoy + datetime.timedelta(days=1), hoy + datetime.timedelta(days=7))
    for ac_id, fecha, registrada, firmada_en, creada in clases.values_list(
            "asignatura_curso_id", "fecha", "asistencia_registrada", "firmada_en", "creada"):
        x = d[ac_id]
        x["total"] += 1
        if firmada_en:
            x["firmadas"] += 1
        elif registrada:
            x["sin_firma"] += 1
        elif fecha > hoy:
            x["futuras"] += 1
        else:
            x["falta"] += 1
        if creada and timezone.localtime(creada).date() < fecha:
            x["anticipadas"] += 1
    # Próxima semana: clases ya planificadas frente a los días con clase en el horario.
    for ac_id, n in (Clase.objects.filter(asignatura_curso_id__in=ids, fecha__range=proxima)
                     .values("asignatura_curso_id").annotate(n=Count("fecha", distinct=True))
                     .values_list("asignatura_curso_id", "n")):
        d[ac_id]["semana"] = n
    for ac_id, n in (HorarioClase.objects.filter(asignatura_curso_id__in=ids)
                     .values("asignatura_curso_id").annotate(n=Count("dia", distinct=True))
                     .values_list("asignatura_curso_id", "n")):
        d[ac_id]["semana_horario"] = n
    for ac_id, fecha, n_notas in evals.annotate(n=Count("calificaciones")).values_list(
            "asignatura_curso_id", "fecha", "n"):
        x = d[ac_id]
        if n_notas:
            x["ev_notas"] += 1
        elif fecha and fecha > hoy:
            x["ev_programadas"] += 1
        else:
            x["ev_sin_notas"] += 1
    # Cobertura de OA: OA del nivel de la asignatura tratados en al menos una clase (en el período elegido).
    tratados = defaultdict(set)
    for ac_id, oa_id in (Clase.oas.through.objects.filter(clase__in=clases)
                         .values_list("clase__asignatura_curso_id", "objetivoaprendizaje_id")):
        tratados[ac_id].add(oa_id)
    cache = {}
    for ac in acs:
        clave = (ac.asignatura_id, curriculo.grado_de_curso(ac.curso))
        if clave not in cache:
            cache[clave] = set(curriculo.oas_para(ac).values_list("pk", flat=True))
        del_nivel = cache[clave]
        d[ac.pk]["oa_total"] = len(del_nivel)
        d[ac.pk]["oa_cubiertos"] = len(del_nivel & tratados[ac.pk])
        if d[ac.pk]["semana_horario"]:  # lo planificado fuera del horario no suma más del 100 %
            d[ac.pk]["semana"] = min(d[ac.pk]["semana"], d[ac.pk]["semana_horario"])
    return list(d.values())


CAMPOS = ("firmadas", "sin_firma", "falta", "futuras", "anticipadas", "total", "semana", "semana_horario",
          "ev_notas", "ev_sin_notas", "ev_programadas", "oa_total", "oa_cubiertos")


def _sumar(filas, clave, etiqueta):
    grupos = OrderedDict()
    for f in filas:
        k = clave(f)
        g = grupos.setdefault(k, {"etiqueta": etiqueta(f), "ac": f["ac"], "n_asig": 0, **{c: 0 for c in CAMPOS}})
        g["n_asig"] += 1
        for c in CAMPOS:
            g[c] += f[c]
    for g in grupos.values():
        _porcentajes(g)
    return list(grupos.values())


def _pct(a, b):
    return round(a * 100 / b) if b else None


def _porcentajes(g):
    pasadas = g["firmadas"] + g["sin_firma"] + g["falta"]
    g["pasadas"] = pasadas
    g["pct_firmadas"] = _pct(g["firmadas"], pasadas)
    g["pct_anticipadas"] = _pct(g["anticipadas"], g["total"])
    g["pct_semana"] = _pct(min(g["semana"], g["semana_horario"]), g["semana_horario"])
    g["pct_oa"] = _pct(g["oa_cubiertos"], g["oa_total"])
    g["evaluaciones"] = g["ev_notas"] + g["ev_sin_notas"] + g["ev_programadas"]
    return g


ESTADOS_CLASE = [("Firmadas", graficos.ESTADO_BIEN), ("Realizadas sin firma", graficos.ESTADO_ALERTA),
                 ("Sin asistencia registrada", graficos.ESTADO_CRITICO)]
ESTADOS_EVAL = [("Con notas", graficos.ESTADO_BIEN), ("Aplicadas sin notas", graficos.ESTADO_ALERTA),
                ("Programadas", graficos.ESTADO_NEUTRO)]


@login_required
def panel(request):
    """Gráficos de cobertura del libro de clases para UTP y Dirección."""
    _exigir(request.user)
    hoy = timezone.localdate()
    semestre = _semestre(request)
    cursos = list(_cursos_del_anio())
    curso_sel = next((c for c in cursos if str(c.pk) == request.GET.get("curso", "")), None)
    acs = (AsignaturaCurso.objects.filter(curso__in=[curso_sel] if curso_sel else cursos)
           .select_related("curso__nivel", "asignatura", "profesor")
           .order_by("curso__nivel__orden", "curso__letra", "asignatura__orden", "asignatura__nombre"))
    filas = datos_cobertura(list(acs), semestre, hoy)
    for f in filas:
        _porcentajes(f)
    if curso_sel:  # un curso: cada barra es una asignatura
        por_grupo = [{**f, "etiqueta": f["ac"].asignatura.nombre, "n_asig": 1} for f in filas]
        grupo_txt = "asignatura"
    else:
        por_grupo = _sumar(filas, lambda f: f["ac"].curso_id, lambda f: f["ac"].curso.nombre_corto)
        grupo_txt = "curso"
    por_docente = sorted(_sumar([f for f in filas if f["ac"].profesor_id], lambda f: f["ac"].profesor_id,
                                lambda f: _nombre(f["ac"].profesor)), key=lambda g: g["etiqueta"].lower())
    total = _porcentajes({c: sum(f[c] for f in filas) for c in CAMPOS})
    con_clases = [g for g in por_grupo if g["total"]]
    docentes_con_clases = [g for g in por_docente if g["pasadas"]]
    graf = {
        "estado": graficos.barras_apiladas(
            [(g["etiqueta"], [g["firmadas"], g["sin_firma"], g["falta"]]) for g in con_clases], ESTADOS_CLASE),
        "firmadas_docente": graficos.barras(
            [(g["etiqueta"], g["pct_firmadas"]) for g in docentes_con_clases], maximo=100, sufijo=" %", dec=0,
            umbral=90, umbral_txt="meta 90 %", malo=lambda v: v < 90),
        "semana_docente": graficos.barras(
            [(g["etiqueta"], g["pct_semana"]) for g in por_docente if g["semana_horario"]], maximo=100,
            sufijo=" %", dec=0, malo=lambda v: v < 50),
        "oa": graficos.barras(
            [(g["etiqueta"], g["pct_oa"]) for g in por_grupo if g["oa_total"]], maximo=100, sufijo=" %", dec=0),
        "evaluaciones": graficos.barras_apiladas(
            [(g["etiqueta"], [g["ev_notas"], g["ev_sin_notas"], g["ev_programadas"]]) for g in por_grupo
             if g["evaluaciones"]], ESTADOS_EVAL),
    }
    return render(request, "academico/libro_revision.html", {
        "cursos": cursos, "curso_sel": curso_sel, "semestre": semestre, "total": total, "graf": graf,
        "por_grupo": por_grupo, "por_docente": por_docente, "grupo_txt": grupo_txt, "hoy": hoy,
        "semestre_actual": semestre_de(hoy), "hay_horario": any(f["semana_horario"] for f in filas),
    })
