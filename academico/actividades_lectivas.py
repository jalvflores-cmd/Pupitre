"""Registro de actividades lectivas: duración del año lectivo según el régimen (con o sin JEC), actividades que lo
afectan (jornadas de evaluación, cambios de actividades, suspensiones y recuperaciones, feriados) y sus evidencias.

Es un registro administrativo: lo ven Dirección, UTP, Inspectoría General y el sostenedor (este último solo
consulta). Los docentes no tienen acceso. Normas: Decreto 289/2010 (art. 3°: 38 semanas con JEC, 40 sin JEC) y la
resolución anual del calendario escolar regional de la SEREMI.
"""
import datetime
from io import BytesIO

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Prefetch
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import content_disposition_header
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import BootstrapMixin
from .models import ActividadLectiva, AnioLectivo, EvidenciaActividad
from .permisos import es_solo_lectura, exigir
from .tareas import puede

T = ActividadLectiva.Tipo
FECHA = {"type": "date"}


def puede_ver(user):
    return puede(user, "actividades_lectivas")


def puede_registrar(user):
    return puede_ver(user) and not es_solo_lectura(user)


# ---------------------------------------------------------------------------------------------------------------
# Calendarios regionales precargados. Cada uno: fechas del régimen semestral y actividades que trae la resolución.
# ---------------------------------------------------------------------------------------------------------------
CALENDARIOS = {
    "nuble-2027": {
        "nombre": "Ñuble 2027 · REX N° 1257 (26/11/2026)",
        "anio": 2027,
        "resolucion": "Resolución Exenta N° 1257 de 26/11/2026, SEREMI de Educación Región de Ñuble",
        "inicio_clases": datetime.date(2027, 3, 3),
        "fin_primer_semestre": datetime.date(2027, 7, 2),
        "inicio_vacaciones": datetime.date(2027, 7, 5),
        "fin_vacaciones": datetime.date(2027, 7, 16),
        "inicio_segundo_semestre": datetime.date(2027, 7, 21),
        "fin_clases_jec": datetime.date(2027, 12, 3),
        "fin_clases_sin_jec": datetime.date(2027, 12, 17),
        "actividades": [
            (T.PLANIFICACION, "Jornada de planificación (inicio del año escolar)", (2027, 3, 1), (2027, 3, 2)),
            (T.FERIADO, "Viernes Santo", (2027, 3, 26), None),
            (T.FERIADO, "Día de las Glorias Navales", (2027, 5, 21), None),
            (T.FERIADO, "Día Nacional de los Pueblos Indígenas", (2027, 6, 21), None),
            (T.FERIADO, "San Pedro y San Pablo", (2027, 6, 28), None),
            (T.EVALUACION_S1, "Jornada de evaluación, planificación y análisis curricular (sin clases: no se recupera)",
             (2027, 7, 19), (2027, 7, 20)),
            (T.FERIADO, "Feriado adicional previo a Fiestas Patrias", (2027, 9, 17), None),
            (T.FERIADO, "Encuentro de Dos Mundos", (2027, 10, 11), None),
            (T.FERIADO, "Día de Todos los Santos", (2027, 11, 1), None),
            (T.FERIADO, "Inmaculada Concepción", (2027, 12, 8), None),
        ],
    },
}


def _fecha(t):
    return datetime.date(*t) if t else None


def _habil_siguiente(d):
    d += datetime.timedelta(days=1)
    while d.weekday() >= 5:
        d += datetime.timedelta(days=1)
    return d


@transaction.atomic
def crear_desde_calendario(clave, jec, usuario=None):
    """Crea el año lectivo con las fechas y actividades del calendario regional y la jornada de evaluación del
    2° semestre (después del último día de clases, editable)."""
    c = CALENDARIOS[clave]
    fin = c["fin_clases_jec"] if jec else c["fin_clases_sin_jec"]
    anio = AnioLectivo.objects.create(
        anio=c["anio"], jec=jec, resolucion=c["resolucion"], inicio_clases=c["inicio_clases"],
        fin_primer_semestre=c["fin_primer_semestre"], inicio_vacaciones=c["inicio_vacaciones"],
        fin_vacaciones=c["fin_vacaciones"], inicio_segundo_semestre=c["inicio_segundo_semestre"], fin_clases=fin)
    for tipo, titulo, desde, hasta in c["actividades"]:
        ActividadLectiva.objects.create(anio_lectivo=anio, tipo=tipo, titulo=titulo, fecha=_fecha(desde),
                                        fecha_fin=_fecha(hasta), registrado_por=usuario)
    d1 = _habil_siguiente(fin)
    ActividadLectiva.objects.create(
        anio_lectivo=anio, tipo=T.EVALUACION_S2, titulo="Jornada de evaluación del 2° semestre y del año escolar",
        fecha=d1, fecha_fin=_habil_siguiente(d1), registrado_por=usuario,
        descripcion="Fecha sugerida (después del último día de clases). Ajústela según la planificación del establecimiento.")
    return anio


# ---------------------------------------------------------------------------------------------------------------
# Cálculo de la duración del año lectivo
# ---------------------------------------------------------------------------------------------------------------
def _dias_habiles(desde, hasta):
    d = desde
    while d <= hasta:
        if d.weekday() < 5:
            yield d
        d += datetime.timedelta(days=1)


def dias_planificados(anio):
    """Días hábiles de clases según el calendario (los dos semestres, sin vacaciones)."""
    dias = set(_dias_habiles(anio.inicio_clases, anio.fin_primer_semestre))
    dias |= set(_dias_habiles(anio.inicio_segundo_semestre, anio.fin_clases))
    dias -= set(_dias_habiles(anio.inicio_vacaciones, anio.fin_vacaciones))
    return dias


def resumen(anio):
    """Semanas lectivas, días con clases, días sin clases por tipo, recuperaciones pendientes y evidencias."""
    planificados = dias_planificados(anio)
    semanas = len({d.isocalendar()[:2] for d in planificados})
    actividades = list(anio.actividades.prefetch_related(
        Prefetch("evidencias", queryset=EvidenciaActividad.objects.defer("archivo").select_related("subido_por"))))
    sin_clases, por_tipo = set(), {}
    suspendidos = recuperados = 0
    for a in actividades:
        habiles = [d for d in a.dias_habiles() if d in planificados]
        if a.sin_clases:
            nuevos = [d for d in habiles if d not in sin_clases]
            sin_clases.update(nuevos)
            if nuevos:
                por_tipo[a.get_tipo_display()] = por_tipo.get(a.get_tipo_display(), 0) + len(nuevos)
        if a.tipo == T.SUSPENSION:
            suspendidos += len(habiles)
        elif a.tipo == T.RECUPERACION:
            # se recupera en días sin clases (sábados, después del término) o extendiendo la jornada
            recuperados += (a.hasta - a.fecha).days + 1
    pendientes = max(0, suspendidos - recuperados)
    efectivos = len(planificados - sin_clases) + recuperados
    requeridas = anio.semanas_requeridas
    jornadas = []
    for a in actividades:
        if a.es_jornada_evaluacion:
            subidos = {e.tipo for e in a.evidencias.all()}
            espacios = [(t, EvidenciaActividad.Tipo(t).label, t in subidos) for t in a.espacios_evidencia()]
            jornadas.append({"a": a, "espacios": espacios, "completas": sum(1 for *_, ok in espacios if ok),
                             "total": len(espacios)})
    return {
        "semanas": semanas, "requeridas": requeridas, "cumple": semanas >= requeridas,
        "faltan_semanas": max(0, requeridas - semanas), "dias_planificados": len(planificados),
        "dias_sin_clases": len(sin_clases), "por_tipo": sorted(por_tipo.items()), "dias_efectivos": efectivos,
        "suspendidos": suspendidos, "recuperados": recuperados, "por_recuperar": pendientes,
        "plazo_recuperacion": datetime.date(anio.anio + 1, 1, 15), "actividades": actividades,
        "jornadas": jornadas,
        "falta_s1": not any(a.tipo == T.EVALUACION_S1 for a in actividades),
        "falta_s2": not any(a.tipo == T.EVALUACION_S2 for a in actividades),
    }


# ---------------------------------------------------------------------------------------------------------------
# Formularios
# ---------------------------------------------------------------------------------------------------------------
class AnioLectivoForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = AnioLectivo
        fields = ["anio", "jec", "resolucion", "inicio_clases", "fin_primer_semestre", "inicio_vacaciones",
                  "fin_vacaciones", "inicio_segundo_semestre", "fin_clases", "observaciones"]
        widgets = {c: forms.DateInput(attrs=FECHA, format="%Y-%m-%d")
                   for c in ("inicio_clases", "fin_primer_semestre", "inicio_vacaciones", "fin_vacaciones",
                             "inicio_segundo_semestre", "fin_clases")}
        widgets["observaciones"] = forms.Textarea(attrs={"rows": 2})

    def clean(self):
        datos = super().clean()
        orden = ["inicio_clases", "fin_primer_semestre", "inicio_vacaciones", "fin_vacaciones",
                 "inicio_segundo_semestre", "fin_clases"]
        fechas = [datos.get(c) for c in orden]
        if all(fechas) and any(a > b for a, b in zip(fechas, fechas[1:])):
            raise forms.ValidationError("Las fechas deben ir en orden: inicio de clases, fin del 1er semestre, "
                                        "vacaciones de invierno, inicio del 2° semestre y último día de clases.")
        anio = datos.get("anio")
        if anio and AnioLectivo.objects.filter(anio=anio).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError(f"El año {anio} ya está registrado.")
        return datos


class ActividadForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = ActividadLectiva
        fields = ["tipo", "titulo", "fecha", "fecha_fin", "descripcion", "autorizacion", "informado_deprov", "recupera"]
        widgets = {"fecha": forms.DateInput(attrs=FECHA, format="%Y-%m-%d"),
                   "fecha_fin": forms.DateInput(attrs=FECHA, format="%Y-%m-%d"),
                   "descripcion": forms.Textarea(attrs={"rows": 2})}

    def __init__(self, *args, anio=None, **kwargs):
        super().__init__(*args, **kwargs)
        anio = anio or getattr(self.instance, "anio_lectivo", None)
        qs = ActividadLectiva.objects.filter(tipo=T.SUSPENSION)
        self.fields["recupera"].queryset = qs.filter(anio_lectivo=anio) if anio else qs.none()
        self.fields["recupera"].help_text = "Solo para una recuperación de clases."

    def clean(self):
        datos = super().clean()
        if datos.get("fecha") and datos.get("fecha_fin") and datos["fecha_fin"] < datos["fecha"]:
            self.add_error("fecha_fin", "La fecha de término es anterior a la de inicio.")
        if datos.get("tipo") != T.RECUPERACION:
            datos["recupera"] = None
        return datos


# ---------------------------------------------------------------------------------------------------------------
# Vistas
# ---------------------------------------------------------------------------------------------------------------
def _anio_elegido(request):
    anios = list(AnioLectivo.objects.defer("archivo_resolucion"))
    try:
        pedido = int(request.GET.get("anio", ""))
    except ValueError:
        pedido = None
    hoy = timezone.localdate().year
    elegido = next((a for a in anios if a.anio == pedido), None)
    if elegido is None and pedido is None:
        elegido = next((a for a in anios if a.anio == hoy), anios[0] if anios else None)
    return anios, elegido, pedido


def _volver(anio):
    return redirect(f"{reverse('actividades_lectivas')}?anio={anio.anio}")


@login_required
def panel(request):
    exigir(puede_ver(request.user))
    anios, anio, pedido = _anio_elegido(request)
    editable = puede_registrar(request.user)
    contexto = {"anios": anios, "anio": anio, "editable": editable, "calendarios": CALENDARIOS,
                "nuevo_anio": pedido or timezone.localdate().year + (1 if timezone.localdate().month >= 10 else 0)}
    if anio is not None:
        contexto.update(resumen(anio))
        hoy = timezone.localdate()
        sugerida = hoy if anio.inicio_clases <= hoy <= anio.fin_clases else anio.inicio_clases
        contexto["form_actividad"] = ActividadForm(anio=anio, initial={"fecha": sugerida})
        contexto["tipos_evidencia"] = EvidenciaActividad.Tipo.choices
    else:
        contexto["form_anio"] = AnioLectivoForm(initial={"anio": contexto["nuevo_anio"]})
    return render(request, "academico/actividades_lectivas.html", contexto)


@login_required
def anio_form(request, pk=None):
    exigir(puede_ver(request.user))
    anio = get_object_or_404(AnioLectivo, pk=pk) if pk else None
    if request.method == "POST":
        exigir(puede_registrar(request.user))
        clave = request.POST.get("calendario")
        if not anio and clave in CALENDARIOS:
            if AnioLectivo.objects.filter(anio=CALENDARIOS[clave]["anio"]).exists():
                messages.error(request, f"El año {CALENDARIOS[clave]['anio']} ya está registrado.")
                return redirect("actividades_lectivas")
            nuevo = crear_desde_calendario(clave, request.POST.get("jec") == "1", request.user)
            messages.success(request, f"Año lectivo {nuevo.anio} creado con las fechas de la {nuevo.resolucion}.")
            return _volver(nuevo)
        form = AnioLectivoForm(request.POST, instance=anio)
        if form.is_valid():
            anio = form.save()
            archivo = request.FILES.get("archivo_resolucion")
            if archivo:
                if archivo.size > EvidenciaActividad.MAX_ARCHIVO:
                    messages.warning(request, "La resolución pesa más de 15 MB y no se guardó.")
                else:
                    anio.archivo_resolucion = archivo.read()
                    anio.archivo_resolucion_nombre = archivo.name[:200]
                    anio.save(update_fields=["archivo_resolucion", "archivo_resolucion_nombre"])
            messages.success(request, f"Año lectivo {anio.anio} guardado.")
            return _volver(anio)
    else:
        form = AnioLectivoForm(instance=anio)
    return render(request, "academico/actividades_lectivas_anio.html",
                  {"form": form, "anio": anio, "editable": puede_registrar(request.user)})


@login_required
@require_POST
def actividad_crear(request, anio_pk):
    exigir(puede_registrar(request.user))
    anio = get_object_or_404(AnioLectivo, pk=anio_pk)
    form = ActividadForm(request.POST, anio=anio)
    if form.is_valid():
        a = form.save(commit=False)
        a.anio_lectivo = anio
        a.registrado_por = request.user
        a.save()
        messages.success(request, f"Actividad «{a.titulo}» registrada.")
        return redirect("actividad_lectiva", a.pk)
    messages.error(request, "Revise la actividad: " + "; ".join(e for errs in form.errors.values() for e in errs))
    return _volver(anio)


def _guardar_evidencias(request, actividad):
    tipo = request.POST.get("tipo_evidencia") or EvidenciaActividad.Tipo.OTRO
    if tipo not in EvidenciaActividad.Tipo.values:
        tipo = EvidenciaActividad.Tipo.OTRO
    guardados, rechazados = 0, []
    for archivo in request.FILES.getlist("archivos"):
        if archivo.size > EvidenciaActividad.MAX_ARCHIVO:
            rechazados.append(archivo.name)
            continue
        EvidenciaActividad.objects.create(actividad=actividad, tipo=tipo, archivo=archivo.read(),
                                          archivo_nombre=archivo.name[:200], tamano=archivo.size,
                                          descripcion=request.POST.get("descripcion_evidencia", "")[:200],
                                          subido_por=request.user)
        guardados += 1
    if guardados:
        messages.success(request, f"{guardados} archivo(s) de evidencia guardado(s).")
    if rechazados:
        messages.warning(request, "Pesan más de 15 MB y no se guardaron: " + ", ".join(rechazados))
    if not guardados and not rechazados:
        messages.error(request, "Elija al menos un archivo.")


@login_required
def actividad(request, pk):
    exigir(puede_ver(request.user))
    a = get_object_or_404(ActividadLectiva.objects.select_related("anio_lectivo", "registrado_por", "recupera"), pk=pk)
    editable = puede_registrar(request.user)
    form = ActividadForm(instance=a)
    if request.method == "POST":
        exigir(editable)
        if request.POST.get("accion") == "evidencia":
            _guardar_evidencias(request, a)
            return redirect("actividad_lectiva", a.pk)
        form = ActividadForm(request.POST, instance=a)
        if form.is_valid():
            form.save()
            messages.success(request, "Actividad actualizada.")
            return redirect("actividad_lectiva", a.pk)
    evidencias = list(a.evidencias.defer("archivo").select_related("subido_por"))
    subidos = {e.tipo for e in evidencias}
    espacios = [(t, EvidenciaActividad.Tipo(t).label, t in subidos) for t in a.espacios_evidencia()]
    return render(request, "academico/actividad_lectiva.html", {
        "a": a, "form": form, "editable": editable, "evidencias": evidencias, "espacios": espacios,
        "tipos_evidencia": EvidenciaActividad.Tipo.choices,
        "tipo_sugerido": next((t for t, _, ok in espacios if not ok), EvidenciaActividad.Tipo.OTRO),
    })


@login_required
@require_POST
def actividad_eliminar(request, pk):
    exigir(puede_registrar(request.user))
    a = get_object_or_404(ActividadLectiva, pk=pk)
    anio = a.anio_lectivo
    a.delete()
    messages.success(request, "Actividad eliminada.")
    return _volver(anio)


@login_required
def evidencia_descargar(request, pk):
    exigir(puede_ver(request.user))
    e = get_object_or_404(EvidenciaActividad, pk=pk)
    r = HttpResponse(bytes(e.archivo), content_type="application/octet-stream")
    r["Content-Disposition"] = content_disposition_header(True, e.archivo_nombre)
    return r


@login_required
@require_POST
def evidencia_eliminar(request, pk):
    exigir(puede_registrar(request.user))
    e = get_object_or_404(EvidenciaActividad.objects.defer("archivo"), pk=pk)
    actividad_pk = e.actividad_id
    e.delete()
    messages.success(request, "Evidencia eliminada.")
    return redirect("actividad_lectiva", actividad_pk)


@login_required
def resolucion_descargar(request, pk):
    exigir(puede_ver(request.user))
    anio = get_object_or_404(AnioLectivo, pk=pk)
    exigir(anio.archivo_resolucion is not None)
    r = HttpResponse(bytes(anio.archivo_resolucion), content_type="application/octet-stream")
    r["Content-Disposition"] = content_disposition_header(True, anio.archivo_resolucion_nombre or "resolucion.pdf")
    return r


@login_required
def exportar(request, pk):
    """Excel con el resumen del año lectivo, las actividades y las evidencias registradas."""
    from openpyxl import Workbook
    from openpyxl.styles import Font

    from .models import Establecimiento
    from .propiedad import marcar_xlsx
    from .views import XLSX, _descarga

    exigir(puede_ver(request.user))
    anio = get_object_or_404(AnioLectivo, pk=pk)
    r = resumen(anio)
    est = Establecimiento.actual()
    libro = Workbook()
    hoja = libro.active
    hoja.title = f"Año lectivo {anio.anio}"
    negrita = Font(bold=True)
    hoja.append([f"Registro de actividades lectivas {anio.anio}"])
    hoja["A1"].font = Font(bold=True, size=13)
    hoja.append([est.nombre + (f" · RBD {est.rbd}" if est.rbd else "")])
    hoja.append([])
    filas = [
        ("Régimen", "Con Jornada Escolar Completa (JEC)" if anio.jec else "Sin Jornada Escolar Completa"),
        ("Resolución del calendario", anio.resolucion),
        ("Inicio de clases", anio.inicio_clases), ("Fin del 1er semestre", anio.fin_primer_semestre),
        ("Vacaciones de invierno", f"{anio.inicio_vacaciones:%d/%m/%Y} al {anio.fin_vacaciones:%d/%m/%Y}"),
        ("Inicio del 2° semestre", anio.inicio_segundo_semestre), ("Último día de clases", anio.fin_clases),
        ("Semanas lectivas exigidas", r["requeridas"]), ("Semanas lectivas del calendario", r["semanas"]),
        ("Días hábiles de clases planificados", r["dias_planificados"]),
        ("Días sin clases (feriados, jornadas, suspensiones)", r["dias_sin_clases"]),
        ("Días recuperados", r["recuperados"]), ("Días por recuperar", r["por_recuperar"]),
        ("Días con clases efectivos", r["dias_efectivos"]),
    ]
    for etiqueta, valor in filas:
        hoja.append([etiqueta, valor])
        hoja.cell(hoja.max_row, 1).font = negrita
        if isinstance(valor, datetime.date):
            hoja.cell(hoja.max_row, 2).number_format = "DD/MM/YYYY"
    hoja.column_dimensions["A"].width = 46
    hoja.column_dimensions["B"].width = 60

    act = libro.create_sheet("Actividades")
    act.append(["Desde", "Hasta", "Tipo", "Actividad", "Sin clases", "Autorización u oficio", "Informado al Deprov",
                "Evidencias", "Descripción"])
    for c in act[1]:
        c.font = negrita
    for a in r["actividades"]:
        act.append([a.fecha, a.hasta, a.get_tipo_display(), a.titulo, "Sí" if a.sin_clases else "No", a.autorizacion,
                    "Sí" if a.informado_deprov else "No", len(a.evidencias.all()), a.descripcion])
        for col in (1, 2):
            act.cell(act.max_row, col).number_format = "DD/MM/YYYY"
    for col, ancho in zip("ABCDEFGHI", (11, 11, 34, 50, 10, 34, 12, 10, 50)):
        act.column_dimensions[col].width = ancho

    ev = libro.create_sheet("Evidencias")
    ev.append(["Actividad", "Fecha", "Evidencia", "Archivo", "Descripción", "Subido por", "Subido el"])
    for c in ev[1]:
        c.font = negrita
    for a in r["actividades"]:
        for e in a.evidencias.all():
            ev.append([a.titulo, a.fecha, e.get_tipo_display(), e.archivo_nombre, e.descripcion,
                       e.subido_por.get_full_name() or e.subido_por.username if e.subido_por else "",
                       timezone.localtime(e.fecha).strftime("%d/%m/%Y %H:%M")])
            ev.cell(ev.max_row, 2).number_format = "DD/MM/YYYY"
    for col, ancho in zip("ABCDEFG", (50, 11, 34, 36, 40, 24, 16)):
        ev.column_dimensions[col].width = ancho

    marcar_xlsx(libro)
    salida = BytesIO()
    libro.save(salida)
    return _descarga(salida.getvalue(), f"actividades-lectivas-{anio.anio}.xlsx", XLSX)
