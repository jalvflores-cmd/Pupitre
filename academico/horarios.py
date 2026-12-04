"""Horarios de clases: jornada (bloques), generador automático y edición a mano.

El generador reparte las horas semanales de cada asignatura del curso (carga académica) en los bloques de la semana:
- un curso tiene una sola clase por bloque y un profesor(a) no puede estar en dos cursos a la vez (salvo los niveles
  de un mismo curso combinado multigrado, que comparten sala, horario y profesor);
- las horas se ubican de a dos bloques seguidos cuando se puede, y la misma asignatura se reparte en días distintos;
- lo puesto a mano queda «fijo» y el generador no lo mueve.
Prueba varias vueltas al azar y se queda con la que deja menos horas sin ubicar.
"""
import math
import random
from collections import defaultdict
from datetime import time

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Q
from django.forms import modelformset_factory
from django.shortcuts import get_object_or_404, redirect, render

from .forms import BootstrapMixin
from .models import (DIAS_SEMANA, AsignaturaCurso, BloqueHorario, Curso, EspacioEspecial, Establecimiento,
                     HorarioClase, anio_actual)
from .tareas import puede
from .permisos import es_gestion, es_solo_lectura, exigir, usuarios_establecimiento, ve_todo

JORNADA_SUGERIDA = [  # bloques de 45 minutos (hora pedagógica)
    (time(8, 0), time(8, 45)), (time(8, 45), time(9, 30)), (time(9, 45), time(10, 30)), (time(10, 30), time(11, 15)),
    (time(11, 30), time(12, 15)), (time(12, 15), time(13, 0)), (time(13, 45), time(14, 30)),
    (time(14, 30), time(15, 15)), (time(15, 25), time(16, 10)),
]
VUELTAS = 25


def asegurar_jornada():
    if not BloqueHorario.objects.exists():
        for i, (ini, fin) in enumerate(JORNADA_SUGERIDA, start=1):
            BloqueHorario.objects.create(numero=i, inicio=ini, fin=fin)
    return list(BloqueHorario.objects.order_by("numero"))


def horas_de(ac):
    return int(math.ceil(float(ac.horas_semanales or 0)))


def _sala(curso):
    """Un curso combinado (multigrado) es una sola sala: sus niveles tienen el mismo horario."""
    return ("combinado", curso.combinado_id) if curso.combinado_id else ("curso", curso.pk)


def espacio_de(h):
    """Id del espacio especial que usa la clase h (o None si se hace en la sala del curso)."""
    if h.en_sala_del_curso:
        return None
    return h.espacio_id or h.asignatura_curso.espacio_id


def capacidades():
    return dict(EspacioEspecial.objects.filter(activo=True).values_list("pk", "capacidad"))


def generar(cursos, semilla=None):
    """Genera el horario de los cursos dados (borra lo no fijo de esos cursos). Devuelve {ac_id: horas sin ubicar}.

    En los cursos combinados (escuelas rurales multigrado) cada asignatura se ubica una vez para toda la sala y
    queda en el horario de cada nivel, con las horas del nivel que más tiene.
    """
    bloques = asegurar_jornada()
    por_dia = {d: [b for b in bloques if str(d) in b.dias] for d, _ in DIAS_SEMANA}
    cursos = list(cursos)
    ids = [c.pk for c in cursos]
    HorarioClase.objects.filter(curso_id__in=ids, fijo=False).delete()
    existentes = list(HorarioClase.objects.filter(curso__anio__in={c.anio for c in cursos})
                      .select_related("asignatura_curso", "curso"))
    capacidad = capacidades()
    cargas = list(AsignaturaCurso.objects.filter(curso_id__in=ids).select_related("asignatura", "curso")
                  .order_by("curso__nivel__orden", "pk"))
    ubicadas = defaultdict(int)
    for h in existentes:
        ubicadas[h.asignatura_curso_id] += 1

    # La misma asignatura en los niveles de una sala multigrado se ubica junta (una sola «carga»).
    grupos = defaultdict(list)
    for ac in cargas:
        grupos[(_sala(ac.curso), ac.asignatura_id)].append(ac)
    hermanos = {}
    for lista in grupos.values():
        lista.sort(key=lambda a: -horas_de(a))
        hermanos[lista[0].pk] = lista

    # trozos a ubicar: de a 2 bloques seguidos y, si sobra, uno suelto
    trozos = []
    carga_profe = defaultdict(int)
    for lista in grupos.values():
        ac = lista[0]
        faltan = horas_de(ac) - max(ubicadas[a.pk] for a in lista)
        carga_profe[ac.profesor_id] += max(faltan, 0)
        while faltan > 0:
            n = 2 if faltan >= 2 else 1
            trozos.append((ac, n))
            faltan -= n

    mejor = None
    rnd = random.Random(semilla)
    for _ in range(VUELTAS):
        sala_ocupada = {(_sala(h.curso), h.dia, h.bloque_id) for h in existentes}
        profe_ocupado = {(h.asignatura_curso.profesor_id, h.dia, h.bloque_id) for h in existentes
                         if h.asignatura_curso.profesor_id}
        espacio_salas = defaultdict(set)  # (espacio, día, bloque) -> salas que lo usan
        for h in existentes:
            if espacio_de(h) in capacidad:
                espacio_salas[(espacio_de(h), h.dia, h.bloque_id)].add(_sala(h.curso))
        dia_asig = defaultdict(int)
        horas_dia = defaultdict(int)
        for h in existentes:
            dia_asig[(h.asignatura_curso_id, h.dia)] += 1
            horas_dia[(_sala(h.curso), h.dia)] += 1
        orden = sorted(trozos, key=lambda t: (-carga_profe[t[0].profesor_id], -t[1], rnd.random()))
        nuevos, sin = [], defaultdict(int)

        def libre(ac, dia, grupo):
            profes = {a.profesor_id for a in hermanos[ac.pk] if a.profesor_id}
            esp = ac.espacio_id if ac.espacio_id in capacidad else None
            return all((_sala(ac.curso), dia, b.pk) not in sala_ocupada and
                       all((p, dia, b.pk) not in profe_ocupado for p in profes) and
                       (esp is None or len(espacio_salas[(esp, dia, b.pk)]) < capacidad[esp]) for b in grupo)

        def poner(ac, n):
            sala = _sala(ac.curso)
            opciones = []
            for dia, lista in por_dia.items():
                for i in range(len(lista) - n + 1):
                    grupo = lista[i:i + n]
                    if n == 2 and grupo[1].numero != grupo[0].numero + 1:
                        continue
                    if libre(ac, dia, grupo):
                        costo = (dia_asig[(ac.pk, dia)] * 10 + horas_dia[(sala, dia)]
                                 + grupo[0].numero * 0.6 + rnd.random())
                        opciones.append((costo, dia, grupo))
            if not opciones:
                return False
            _, dia, grupo = min(opciones, key=lambda o: o[0])
            for b in grupo:
                sala_ocupada.add((sala, dia, b.pk))
                if ac.espacio_id in capacidad:
                    espacio_salas[(ac.espacio_id, dia, b.pk)].add(sala)
                for a in hermanos[ac.pk]:
                    if a.profesor_id:
                        profe_ocupado.add((a.profesor_id, dia, b.pk))
                    nuevos.append(HorarioClase(curso_id=a.curso_id, asignatura_curso=a, dia=dia, bloque=b))
            dia_asig[(ac.pk, dia)] += n
            horas_dia[(sala, dia)] += n
            return True

        for ac, n in orden:
            if poner(ac, n):
                continue
            for _ in range(n):  # sin dos bloques seguidos: se intenta de a uno
                if not poner(ac, 1):
                    for a in hermanos[ac.pk]:
                        sin[a.pk] += 1
        puntaje = sum(sin[pk] for pk in hermanos)
        if mejor is None or puntaje < mejor[0]:
            mejor = (puntaje, nuevos, dict(sin))
        if puntaje == 0:
            break
    with transaction.atomic():
        HorarioClase.objects.bulk_create(mejor[1])
    return mejor[2]


def pendientes(cursos):
    """Asignaturas con horas sin ubicar: [(ac, horas del plan, ubicadas)]."""
    puestas = defaultdict(int)
    for ac_id in HorarioClase.objects.filter(curso__in=cursos).values_list("asignatura_curso_id", flat=True):
        puestas[ac_id] += 1
    filas = []
    for ac in AsignaturaCurso.objects.filter(curso__in=cursos).select_related("curso__nivel", "asignatura", "profesor"):
        if puestas[ac.pk] < horas_de(ac):
            filas.append((ac, horas_de(ac), puestas[ac.pk]))
    return filas


def sobrecargados(cursos, bloques):
    """Profesores con más horas asignadas que bloques en la semana (imposible de ubicar todo)."""
    capacidad = sum(len(b.dias) for b in bloques)
    total = defaultdict(int)
    vistos = defaultdict(int)  # en una sala multigrado la misma asignatura se dicta una vez para todos los niveles
    for ac in AsignaturaCurso.objects.filter(curso__in=cursos, profesor__isnull=False).select_related("profesor", "curso"):
        clave = (ac.profesor_id, _sala(ac.curso), ac.asignatura_id)
        extra = max(horas_de(ac) - vistos[clave], 0)
        vistos[clave] += extra
        total[ac.profesor] += extra
    return [(p, h) for p, h in sorted(total.items(), key=lambda x: -x[1]) if h > capacidad], capacidad


CLAVE_DESHACER = "horario_deshacer"


def _de_la_sala(h):
    """La clase h y, si el curso es combinado (multigrado), la misma clase en los otros niveles de la sala."""
    if not h.curso.combinado_id:
        return [h]
    return list(HorarioClase.objects.filter(curso__combinado_id=h.curso.combinado_id, dia=h.dia, bloque_id=h.bloque_id)
                .select_related("curso", "asignatura_curso__profesor", "asignatura_curso__asignatura"))


def _celda_sala(curso, dia, bloque):
    """Clases que ocupan la sala del curso en ese día y bloque (todos los niveles si es combinado)."""
    filtro = Q(curso__combinado_id=curso.combinado_id) if curso.combinado_id else Q(curso=curso)
    return list(HorarioClase.objects.filter(filtro, dia=dia, bloque=bloque)
                .select_related("curso", "asignatura_curso__profesor", "asignatura_curso__asignatura"))


def _tope(grupo, dia, bloque, ignorar, anio):
    """Primera clase de otro curso que deja a un profesor(a) del grupo en dos salas a la vez (o None)."""
    profes = {h.asignatura_curso.profesor_id for h in grupo if h.asignatura_curso.profesor_id}
    if not profes:
        return None
    return (HorarioClase.objects.filter(asignatura_curso__profesor_id__in=profes, dia=dia, bloque=bloque,
                                        curso__anio=anio)
            .exclude(pk__in=ignorar).select_related("curso__nivel", "asignatura_curso__profesor").first())


def _espacio_lleno(grupo, dia, bloque, ignorar, anio):
    """Texto del problema si el espacio especial del grupo ya está ocupado por otros cursos en ese bloque (o None)."""
    capacidad = capacidades()
    esp = next((espacio_de(h) for h in grupo if espacio_de(h) in capacidad), None)
    if esp is None:
        return None
    sala = _sala(grupo[0].curso)
    otros = [x for x in HorarioClase.objects.filter(dia=dia, bloque=bloque, curso__anio=anio).exclude(pk__in=ignorar)
             .select_related("curso__nivel", "asignatura_curso") if espacio_de(x) == esp and _sala(x.curso) != sala]
    salas = {_sala(x.curso) for x in otros}
    if len(salas) < capacidad[esp]:
        return None
    nombre = EspacioEspecial.objects.get(pk=esp).nombre
    cursos = ", ".join(sorted({x.curso.nombre_corto for x in otros}))
    return f"{nombre} ya está ocupado por {cursos} el {dict(DIAS_SEMANA)[dia].lower()} en el bloque {bloque.numero}°."


def mover(request, origen_id, dia, bloque_id):
    """Mueve una clase a otro día y bloque del mismo curso. Si el destino ya tiene clase, las intercambia.

    Valida que el bloque exista ese día, que ningún profesor(a) quede en dos cursos a la vez y que la sala tenga una
    sola clase por bloque (en un curso combinado se mueven juntos todos los niveles). Lo movido queda fijo.
    Devuelve (ok, mensaje).
    """
    h = get_object_or_404(HorarioClase.objects.select_related("curso", "bloque"), pk=origen_id)
    bloque = get_object_or_404(BloqueHorario, pk=bloque_id)
    try:
        dia = int(dia)
    except (TypeError, ValueError):
        return False, "Día no válido."
    if str(dia) not in bloque.dias or dia not in dict(DIAS_SEMANA):
        return False, "Ese bloque no existe en ese día de la jornada."
    if h.dia == dia and h.bloque_id == bloque.pk:
        return False, "La clase ya está en ese bloque."
    if str(h.dia) not in h.bloque.dias:
        return False, "El bloque de origen no existe ese día."
    moviendo = _de_la_sala(h)
    destino = _celda_sala(h.curso, dia, bloque)
    if any(x.asignatura_curso_id == h.asignatura_curso_id for x in destino):
        return False, "En ese bloque ya está la misma asignatura: no hay nada que intercambiar."
    ignorar = [x.pk for x in moviendo + destino]
    anio = h.curso.anio
    dias = dict(DIAS_SEMANA)

    def nombre(x):
        return x.asignatura_curso.profesor.get_full_name() or x.asignatura_curso.profesor.username

    tope = _tope(moviendo, dia, bloque, ignorar, anio)
    lleno = _espacio_lleno(moviendo, dia, bloque, ignorar, anio)
    if lleno and not tope:
        return False, f"No se movió: {lleno}"
    if tope:
        return False, (f"No se movió: {nombre(tope)} ya tiene clase en {tope.curso.nombre_corto} el "
                       f"{dias[dia].lower()} en el bloque {bloque.numero}°.")
    if destino:
        tope = _tope(destino, h.dia, h.bloque, ignorar, anio)
        lleno = _espacio_lleno(destino, h.dia, h.bloque, ignorar, anio)
        if lleno and not tope:
            return False, f"No se intercambió: {lleno}"
        if tope:
            return False, (f"No se intercambió: {nombre(tope)} ya tiene clase en {tope.curso.nombre_corto} el "
                           f"{dias[h.dia].lower()} en el bloque {h.bloque.numero}°.")
    previo = [(x.pk, x.dia, x.bloque_id, x.fijo) for x in moviendo + destino]
    origen_dia, origen_bloque = h.dia, h.bloque_id
    with transaction.atomic():
        # se sacan primero las del destino para no chocar con la restricción curso-día-bloque
        for n, x in enumerate(destino):  # día de paso, para no chocar con la restricción curso-día-bloque
            HorarioClase.objects.filter(pk=x.pk).update(dia=100 + n)
        HorarioClase.objects.filter(pk__in=[x.pk for x in moviendo]).update(dia=dia, bloque=bloque, fijo=True)
        HorarioClase.objects.filter(pk__in=[x.pk for x in destino]).update(dia=origen_dia, bloque_id=origen_bloque,
                                                                           fijo=True)
    request.session[CLAVE_DESHACER] = previo
    asig = h.asignatura_curso.asignatura.nombre
    if destino:
        return True, (f"Intercambiado: {asig} pasó al {dias[dia].lower()} {bloque.numero}° y "
                      f"{destino[0].asignatura_curso.asignatura.nombre} al {dias[origen_dia].lower()} "
                      f"{h.bloque.numero}°. Ambas quedan fijas.")
    return True, f"{asig} pasó al {dias[dia].lower()} {bloque.numero}° y queda fija."


def deshacer(request):
    """Devuelve las clases del último movimiento a donde estaban."""
    previo = request.session.pop(CLAVE_DESHACER, None)
    if not previo:
        return False, "No hay un movimiento para deshacer."
    ids = [p[0] for p in previo]
    if HorarioClase.objects.filter(pk__in=ids).count() != len(ids):
        return False, "El horario cambió después del movimiento: no se pudo deshacer."
    with transaction.atomic():
        for n, pk in enumerate(ids):  # días de paso, para no chocar con la restricción curso-día-bloque
            HorarioClase.objects.filter(pk=pk).update(dia=100 + n)
        for pk, dia, bloque_id, fijo in previo:
            clase = HorarioClase.objects.get(pk=pk)
            if HorarioClase.objects.filter(curso_id=clase.curso_id, dia=dia, bloque_id=bloque_id).exists():
                transaction.set_rollback(True)
                return False, "El horario cambió después del movimiento: no se pudo deshacer."
            HorarioClase.objects.filter(pk=pk).update(dia=dia, bloque_id=bloque_id, fijo=fijo)
    return True, "Se deshizo el último movimiento."


def ocupado_profes(curso, cargas):
    """{profesor_id: ["día-bloque", ...]} con las horas en que cada profesor(a) del curso ya hace clase en otra sala.

    Sirve para marcar en la grilla, al mover una clase, dónde puede caer sin topes.
    """
    profes = {a.profesor_id for a in cargas if a.profesor_id}
    otra_sala = Q(curso__combinado_id=curso.combinado_id) if curso.combinado_id else Q(curso=curso)
    ocupado = defaultdict(list)
    for p, d, b in (HorarioClase.objects.filter(asignatura_curso__profesor_id__in=profes, curso__anio=curso.anio)
                    .exclude(otra_sala).values_list("asignatura_curso__profesor_id", "dia", "bloque_id")):
        ocupado[p].append(f"{d}-{b}")
    return dict(ocupado)


def espacios_llenos(curso):
    """{espacio_id: ["día-bloque", ...]} donde el espacio ya está lleno con clases de otras salas."""
    capacidad = capacidades()
    salas = defaultdict(set)
    for h in (HorarioClase.objects.filter(curso__anio=curso.anio).select_related("curso", "asignatura_curso")):
        e = espacio_de(h)
        if e in capacidad and _sala(h.curso) != _sala(curso):
            salas[(e, h.dia, h.bloque_id)].add(_sala(h.curso))
    llenos = defaultdict(list)
    for (e, d, b), conjunto in salas.items():
        if len(conjunto) >= capacidad[e]:
            llenos[e].append(f"{d}-{b}")
    return dict(llenos)


def topes(anio):
    """Topes vigentes del horario del año: profesores en dos salas a la vez y espacios especiales sobre su capacidad.

    Devuelve (lista de avisos, ids de las clases involucradas). Cada aviso: {tipo, quien, dia, bloque, clases}.
    """
    capacidad = capacidades()
    nombres = dict(EspacioEspecial.objects.values_list("pk", "nombre"))
    por_profe, por_espacio = defaultdict(list), defaultdict(list)
    for h in (HorarioClase.objects.filter(curso__anio=anio)
              .select_related("curso__nivel", "bloque", "asignatura_curso__profesor", "asignatura_curso__asignatura")):
        if h.asignatura_curso.profesor_id:
            por_profe[(h.asignatura_curso.profesor, h.dia, h.bloque)].append(h)
        if espacio_de(h) in capacidad:
            por_espacio[(espacio_de(h), h.dia, h.bloque)].append(h)
    avisos, ids = [], set()
    for (profe, dia, bloque), lista in por_profe.items():
        if len({_sala(h.curso) for h in lista}) > 1:
            avisos.append({"tipo": "profesor", "quien": profe.get_full_name() or profe.username, "dia": dia,
                           "bloque": bloque, "clases": lista})
    for (esp, dia, bloque), lista in por_espacio.items():
        if len({_sala(h.curso) for h in lista}) > capacidad[esp]:
            avisos.append({"tipo": "espacio", "quien": nombres[esp], "dia": dia, "bloque": bloque, "clases": lista})
    for a in avisos:
        a["dia_nombre"] = dict(DIAS_SEMANA)[a["dia"]]
        ids.update(h.pk for h in a["clases"])
    avisos.sort(key=lambda a: (a["dia"], a["bloque"].numero, a["tipo"]))
    return avisos, ids


def grilla(bloques, clases, clave):
    """Filas por bloque con una celda por día. clave(h) -> texto de la celda."""
    celdas = {(h.dia, h.bloque_id): h for h in clases}
    filas, anterior = [], None
    for b in bloques:
        recreo = anterior is not None and b.inicio > anterior.fin
        filas.append({"bloque": b, "recreo": recreo, "desde": anterior.fin if recreo else None,
                      "celdas": [{"dia": d, "h": celdas.get((d, b.pk)), "existe": str(d) in b.dias}
                                 for d, _ in DIAS_SEMANA]})
        anterior = b
    return filas


@login_required
def horarios(request):
    gestion = puede(request.user, "horarios_editar") and not es_solo_lectura(request.user)
    anio = anio_actual()
    bloques = asegurar_jornada() if gestion else list(BloqueHorario.objects.order_by("numero"))
    cursos = list(Curso.objects.filter(anio=anio).select_related("nivel").order_by("nivel__orden", "letra"))
    todos = ve_todo(request.user)
    if not todos:
        mios = Curso.objects.filter(Q(asignaturas_curso__profesor=request.user) | Q(profesor_jefe=request.user))
        cursos = [c for c in cursos if c in set(mios)]
    profesores = list(usuarios_establecimiento().filter(asignaturas_curso__curso__anio=anio).distinct()) if todos \
        else [request.user]

    if request.method == "POST":
        exigir(gestion)
        accion = request.POST.get("accion")
        if accion == "generar":
            alcance = cursos if request.POST.get("curso") == "todos" else \
                [get_object_or_404(Curso, pk=request.POST.get("curso"))]
            fijas = HorarioClase.objects.filter(curso__in=alcance, fijo=True)
            if request.POST.get("desde_cero") == "1":
                descartadas = fijas.count()
                fijas.update(fijo=False)
                if descartadas:
                    messages.info(request, f"Se descartaron {descartadas} ajuste(s) hechos a mano, como se pidió.")
            else:
                conservadas = fijas.count()
                if conservadas:
                    messages.info(request, f"Se conservaron {conservadas} clase(s) ajustadas a mano "
                                           "(fijas): el generador acomodó el resto alrededor de ellas.")
            request.session.pop(CLAVE_DESHACER, None)
            sin = generar(alcance)
            faltan = sum(sin.values())
            if faltan:
                messages.warning(request, f"Horario generado para {len(alcance)} curso(s). Quedaron {faltan} hora(s) "
                                          "sin ubicar: revise el detalle bajo el horario.")
            else:
                messages.success(request, f"Horario generado para {len(alcance)} curso(s), con todas las horas ubicadas.")
        elif accion == "celda":
            curso = get_object_or_404(Curso, pk=request.POST.get("curso"))
            bloque = get_object_or_404(BloqueHorario, pk=request.POST.get("bloque"))
            dia = int(request.POST.get("dia"))
            HorarioClase.objects.filter(curso=curso, dia=dia, bloque=bloque).delete()
            if request.POST.get("ac"):
                ac = get_object_or_404(AsignaturaCurso, pk=request.POST["ac"], curso=curso)
                choque = HorarioClase.objects.filter(asignatura_curso__profesor=ac.profesor, dia=dia, bloque=bloque,
                                                     curso__anio=curso.anio).select_related("curso__nivel").first() \
                    if ac.profesor_id else None
                nueva = HorarioClase(curso=curso, asignatura_curso=ac, dia=dia, bloque=bloque, fijo=True)
                lleno = _espacio_lleno([nueva], dia, bloque, [], curso.anio)
                if choque:
                    messages.error(request, f"{ac.profesor.get_full_name()} ya tiene clase en {choque.curso.nombre_corto} "
                                            "a esa hora.")
                elif lleno:
                    messages.error(request, f"No se puso {ac.asignatura.nombre}: {lleno}")
                else:
                    nueva.save()
        elif accion == "mover":
            ok, texto = mover(request, request.POST.get("origen"), request.POST.get("dia"), request.POST.get("bloque"))
            (messages.success if ok else messages.error)(request, texto)
        elif accion == "deshacer":
            ok, texto = deshacer(request)
            (messages.info if ok else messages.warning)(request, texto)
        elif accion == "fijar":
            h = get_object_or_404(HorarioClase, pk=request.POST.get("clase"))
            fijo = request.POST.get("valor") == "1"
            HorarioClase.objects.filter(pk__in=[x.pk for x in _de_la_sala(h)]).update(fijo=fijo)
        elif accion == "espacio_celda":
            h = get_object_or_404(HorarioClase.objects.select_related("curso", "bloque", "asignatura_curso"),
                                  pk=request.POST.get("clase"))
            valor = request.POST.get("espacio", "")
            grupo = _de_la_sala(h)
            antes = [(x.espacio_id, x.en_sala_del_curso) for x in grupo]
            for x in grupo:
                x.en_sala_del_curso = valor == "sala"
                x.espacio_id = int(valor) if valor.isdigit() and EspacioEspecial.objects.filter(pk=valor).exists() \
                    else None
            lleno = _espacio_lleno(grupo, h.dia, h.bloque, [x.pk for x in grupo], h.curso.anio)
            if lleno:
                for x, (e, s_) in zip(grupo, antes):
                    x.espacio_id, x.en_sala_del_curso = e, s_
                messages.error(request, f"No se cambió el espacio: {lleno}")
            else:
                for x in grupo:
                    x.fijo = True
                    x.save(update_fields=["espacio", "en_sala_del_curso", "fijo"])
                messages.success(request, "Espacio del bloque actualizado.")
        elif accion == "fijar_curso":
            n = HorarioClase.objects.filter(curso_id=request.POST.get("curso"), fijo=False).update(fijo=True)
            messages.success(request, f"Se fijaron {n} clase(s): al volver a generar, este curso queda tal como está.")
        elif accion == "liberar":
            HorarioClase.objects.filter(curso_id=request.POST.get("curso"), fijo=True).update(fijo=False)
            messages.info(request, "Las clases puestas a mano ya no están fijas: el generador podrá moverlas.")
        elif accion == "vaciar":
            HorarioClase.objects.filter(curso_id=request.POST.get("curso")).delete()
        return redirect(f"{request.path}?{request.META.get('QUERY_STRING', '')}")

    # qué se muestra: un curso o un profesor(a)
    vista_profe = request.GET.get("profesor") or (not todos and not request.GET.get("curso"))
    contexto = {"gestion": gestion, "bloques": bloques, "cursos": cursos, "profesores": profesores,
                "dias": DIAS_SEMANA, "anio": anio}
    if vista_profe:
        profe = request.user if not todos else get_object_or_404(User, pk=request.GET.get("profesor"))
        exigir(todos or profe == request.user)
        clases = HorarioClase.objects.filter(asignatura_curso__profesor=profe, curso__anio=anio).select_related(
            "curso__nivel", "asignatura_curso__asignatura", "asignatura_curso__espacio", "espacio")
        contexto.update({"profe": profe, "filas": grilla(bloques, clases, None), "horas": clases.count()})
    else:
        curso = next((c for c in cursos if str(c.pk) == request.GET.get("curso")), cursos[0] if cursos else None)
        if curso is not None:
            clases = HorarioClase.objects.filter(curso=curso).select_related(
                "asignatura_curso__asignatura", "asignatura_curso__profesor", "asignatura_curso__espacio", "espacio")
            cargas = list(AsignaturaCurso.objects.filter(curso=curso).select_related("asignatura", "profesor"))
            contexto.update({"curso": curso, "filas": grilla(bloques, clases, None), "cargas": cargas,
                             "horas": clases.count(), "horas_plan": sum(horas_de(a) for a in cargas)})
            if gestion:
                contexto["ocupado_profes"] = ocupado_profes(curso, cargas)
                contexto["espacios_llenos"] = espacios_llenos(curso)
                contexto["espacios"] = list(EspacioEspecial.objects.filter(activo=True))
                contexto["fijas"] = sum(1 for h in clases if h.fijo)
                contexto["puede_deshacer"] = bool(request.session.get(CLAVE_DESHACER))
    if gestion and cursos:
        contexto["pendientes"] = pendientes(cursos)
        contexto["sobrecargados"], contexto["capacidad"] = sobrecargados(cursos, bloques)
        contexto["sin_horario"] = not HorarioClase.objects.filter(curso__in=cursos).exists()
        contexto["fijas_total"] = HorarioClase.objects.filter(curso__in=cursos, fijo=True).count()
        contexto["topes"], contexto["ids_tope"] = topes(anio)
        contexto["hay_espacios"] = EspacioEspecial.objects.exists()
    return render(request, "academico/horarios.html", contexto)


class BloqueForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = BloqueHorario
        fields = ["numero", "inicio", "fin", "dias"]
        widgets = {"inicio": forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
                   "fin": forms.TimeInput(attrs={"type": "time"}, format="%H:%M")}


@login_required
def jornada(request):
    exigir(puede(request.user, "horarios_editar") and not es_solo_lectura(request.user))
    asegurar_jornada()
    Bloques = modelformset_factory(BloqueHorario, form=BloqueForm, extra=2, can_delete=True)
    formset = Bloques(request.POST or None, queryset=BloqueHorario.objects.order_by("numero"))
    if request.method == "POST" and formset.is_valid():
        formset.save()
        messages.success(request, "Jornada guardada. Si cambió bloques, vuelva a generar los horarios.")
        return redirect("horarios")
    return render(request, "academico/jornada.html", {"formset": formset,
                                                      "establecimiento_nombre": Establecimiento.actual().nombre})


class EspacioForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = EspacioEspecial
        fields = ["nombre", "tipo", "capacidad", "activo"]


@login_required
def espacios(request):
    """Salas y espacios especiales (laboratorio, gimnasio…) y qué asignaturas de cada curso los usan."""
    exigir(puede(request.user, "horarios_editar") and not es_solo_lectura(request.user))
    anio = anio_actual()
    Espacios = modelformset_factory(EspacioEspecial, form=EspacioForm, extra=2, can_delete=True)
    formset = Espacios(request.POST if request.POST.get("accion") == "espacios" else None,
                       queryset=EspacioEspecial.objects.all())
    cargas = list(AsignaturaCurso.objects.filter(curso__anio=anio).select_related("curso__nivel", "asignatura", "espacio")
                  .order_by("asignatura__nombre", "curso__nivel__orden", "curso__letra"))
    lista = list(EspacioEspecial.objects.filter(activo=True))
    validos = {str(e.pk) for e in lista}
    if request.method == "POST":
        accion = request.POST.get("accion")
        if accion == "espacios":
            if formset.is_valid():
                formset.save()
                messages.success(request, "Espacios guardados.")
                return redirect("horarios_espacios")
        elif accion == "asignar":
            cambios = 0
            for ac in cargas:
                valor = request.POST.get(f"esp_{ac.pk}", "")
                nuevo = int(valor) if valor in validos else None
                if nuevo != ac.espacio_id:
                    AsignaturaCurso.objects.filter(pk=ac.pk).update(espacio=nuevo)
                    cambios += 1
            messages.success(request, f"Se actualizaron {cambios} asignatura(s). Vuelva a generar los horarios o revise "
                                      "los avisos de topes para ajustar lo ya armado.")
            return redirect("horarios_espacios")
        elif accion == "por_asignatura":
            valor = request.POST.get("espacio", "")
            n = AsignaturaCurso.objects.filter(curso__anio=anio, asignatura_id=request.POST.get("asignatura")).update(
                espacio=int(valor) if valor in validos else None)
            messages.success(request, f"Espacio aplicado a {n} curso(s).")
            return redirect("horarios_espacios")
    asignaturas = {}
    for ac in cargas:
        asignaturas.setdefault(ac.asignatura, []).append(ac)
    return render(request, "academico/horarios_espacios.html", {
        "formset": formset, "asignaturas": list(asignaturas.items()), "espacios": lista, "anio": anio})


@login_required
def horarios_pdf(request):
    """Horario imprimible en hoja carta: un curso, un profesor(a), todos los cursos o todos los profesores."""
    from django.http import HttpResponse

    from .exportacion import pdf_horarios

    anio = anio_actual()
    todos = ve_todo(request.user)
    bloques = list(BloqueHorario.objects.order_by("numero"))
    cursos = list(Curso.objects.filter(anio=anio).select_related("nivel", "profesor_jefe").order_by("nivel__orden", "letra"))
    paginas = []
    relacionados = ("curso__nivel", "asignatura_curso__asignatura", "asignatura_curso__profesor",
                    "asignatura_curso__espacio", "espacio")

    def pagina_curso(curso):
        clases = HorarioClase.objects.filter(curso=curso).select_related(*relacionados)
        jefe = curso.profesor_jefe.get_full_name() if curso.profesor_jefe else ""
        paginas.append((f"Horario de clases {anio} · {curso.nombre_corto}",
                        f"Profesor(a) jefe: {jefe}" if jefe else "", grilla(bloques, clases, None), "curso"))

    def pagina_profe(profe):
        clases = HorarioClase.objects.filter(asignatura_curso__profesor=profe, curso__anio=anio).select_related(
            *relacionados)
        paginas.append((f"Horario de clases {anio} · {profe.get_full_name() or profe.username}",
                        f"{clases.count()} horas pedagógicas semanales", grilla(bloques, clases, None), "profesor"))

    if request.GET.get("todos") == "cursos":
        exigir(todos)
        for c in cursos:
            pagina_curso(c)
        nombre = f"horarios-cursos-{anio}.pdf"
    elif request.GET.get("todos") == "profesores":
        exigir(todos)
        for p in usuarios_establecimiento().filter(asignaturas_curso__curso__anio=anio).distinct():
            pagina_profe(p)
        nombre = f"horarios-profesores-{anio}.pdf"
    elif request.GET.get("profesor"):
        profe = get_object_or_404(User, pk=request.GET["profesor"])
        exigir(todos or profe == request.user)
        pagina_profe(profe)
        nombre = f"horario-{profe.username}-{anio}.pdf"
    else:
        curso = get_object_or_404(Curso, pk=request.GET.get("curso"))
        exigir(todos or Curso.objects.filter(Q(asignaturas_curso__profesor=request.user) |
                                             Q(profesor_jefe=request.user), pk=curso.pk).exists())
        pagina_curso(curso)
        nombre = f"horario-{curso.nombre_corto}-{anio}.pdf".replace(" ", "-").replace("°", "")
    respuesta = HttpResponse(pdf_horarios(paginas), content_type="application/pdf")
    respuesta["Content-Disposition"] = f'inline; filename="{nombre}"'
    return respuesta
