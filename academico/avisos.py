"""Avisos a apoderados por correo electrónico y WhatsApp: alertas automáticas, avisos y recordatorios.

- Dirección y UTP eligen los canales, activan las reglas (inasistencias seguidas, asistencia baja, promedio bajo,
  anotaciones, evaluaciones atrasadas) y editan el texto de cada aviso.
- Pupitre revisa las reglas una vez al día, a la hora elegida, y avisa al apoderado(a) titular (y al suplente si
  se pide) por los canales que autorizó en su ficha familiar. No repite el mismo aviso antes del plazo de la regla.
- Dirección, UTP, Inspectoría y Convivencia envían avisos o recordatorios a uno o varios cursos (ahora o
  programados); el profesor(a) jefe, a su curso.
- Todo queda en el registro de envíos: qué se envió, a quién, por qué canal y si se entregó (WhatsApp informa
  «entregado» y «leído»).

La revisión diaria se dispara sola con el uso del sitio (cada 10 minutos como máximo se mira si toca), desde un
servicio externo gratuito (/avisos-servicio/revisar/?clave=…, p. ej. cron-job.org) o con el comando
«python manage.py revisar_avisos» (Cron Job de Render).

Los apoderados están bajo todos los cargos en la jerarquía de avisos: cualquier cargo con la tarea puede escribirles,
pero solo a los cursos que le corresponden.

Propiedad de Javier Álvarez Flores.
"""
import datetime
import hmac
import json
import logging
import string
import threading
import time
from decimal import Decimal

from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import connection
from django.db.models import Count, Q
from django.http import HttpResponse, HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt

from . import avisos_envio as envio
from .forms import BootstrapMixin
from .modelos_avisos import AvisoManual, Canal, ConfiguracionAvisos, EnvioAviso, ReglaAviso
from .models import Anotacion, AsignaturaCurso, Curso, Establecimiento, Estudiante, Familiar, anio_actual
from .permisos import es_solo_lectura, exigir
from .tareas import puede
from .tenencia import en_establecimiento

log = logging.getLogger(__name__)
T = ReglaAviso.Tipo
E = EnvioAviso.Estado
GRAVEDADES = {"LEVE": ("LEVE", "GRAVE", "GRAVISIMA", ""), "GRAVE": ("GRAVE", "GRAVISIMA"), "GRAVISIMA": ("GRAVISIMA",)}
DIAS_ANOTACIONES = 3  # al activar la regla no se avisan anotaciones antiguas


# ------------------------------------------------------------------ permisos

def puede_configurar(user):
    return puede(user, "apoderados_configurar")


def ve_todos_los_cursos(user):
    return puede(user, "apoderados_enviar") or puede_configurar(user)


def cursos_permitidos(user):
    qs = Curso.objects.filter(anio=anio_actual()).select_related("nivel").order_by("nivel__orden", "letra")
    if not ve_todos_los_cursos(user):
        qs = qs.filter(profesor_jefe=user)
    return qs


def ve_avisos(user):
    return user.is_authenticated and (ve_todos_los_cursos(user) or cursos_permitidos(user).exists())


# ------------------------------------------------------------------ textos

class _Faltantes(dict):
    def __missing__(self, clave):
        return "{" + clave + "}"


def formatear(texto, datos):
    """Reemplaza {apoderado}, {estudiante}, etc. Un nombre desconocido o una llave suelta no rompen el texto."""
    try:
        return string.Formatter().vformat(texto or "", (), _Faltantes(datos))
    except (ValueError, IndexError):
        return texto or ""


def _nombre_corto(est):
    return f"{est.nombres.split()[0] if est.nombres else ''} {est.apellido_paterno}".strip()


def _datos(est, familiar, config, detalle=""):
    establecimiento = config.establecimiento.nombre if config.establecimiento_id else ""
    return {"apoderado": familiar.nombre if familiar else "apoderado(a)", "estudiante": _nombre_corto(est),
            "curso": est.curso.nombre_corto if est.curso_id else "", "establecimiento": establecimiento,
            "detalle": detalle, "firma": config.firma or establecimiento,
            "fecha": timezone.localdate().strftime("%d/%m/%Y")}


def _fecha(d):
    return d.strftime("%d/%m") if d else ""


def _nota(n):
    return f"{n:.1f}".replace(".", ",")


# ------------------------------------------------------------------ reglas: qué hechos hay que avisar

def hechos(regla, cursos, hoy):
    """[(estudiante, clave, detalle)] que cumplen la regla hoy."""
    return {T.AUSENCIAS_SEGUIDAS: _ausencias_seguidas, T.ASISTENCIA_BAJA: _asistencia_baja,
            T.PROMEDIO_BAJO: _promedio_bajo, T.ANOTACION_NEGATIVA: _anotaciones,
            T.ANOTACION_POSITIVA: _anotaciones, T.EVALUACION_ATRASADA: _evaluaciones_atrasadas}[regla.tipo](
        regla, cursos, hoy)


def _ausencias_seguidas(regla, cursos, hoy):
    from .libro import asistencia_diaria
    minimo = max(int(regla.umbral), 1)
    resultado = []
    for curso in cursos:
        diario = asistencia_diaria(curso, hoy - datetime.timedelta(days=minimo * 3 + 14), hoy)
        dias = sorted({f for _, f in diario}, reverse=True)
        if not dias:
            continue
        for est in curso.estudiantes.filter(activo=True):
            seguidas, inicio = 0, None
            for d in dias:  # desde el último día con asistencia hacia atrás
                estado = diario.get((est.id, d))
                if estado == "A":
                    seguidas, inicio = seguidas + 1, d
                elif estado:
                    break
            if seguidas >= minimo:
                resultado.append((est, f"aus:{inicio:%Y%m%d}",
                                  f"registra {seguidas} días seguidos de inasistencia (desde el {_fecha(inicio)})"))
    return resultado


def _asistencia_baja(regla, cursos, hoy):
    return [(est, "asist", f"tiene una asistencia anual de {_nota(est.porcentaje_asistencia)} %, bajo el "
                           f"{int(regla.umbral)} % (el mínimo para la promoción es 85 %)")
            for est in Estudiante.objects.filter(curso__in=cursos, activo=True, porcentaje_asistencia__isnull=False,
                                                 porcentaje_asistencia__lt=regla.umbral).select_related("curso__nivel")]


def _promedio_bajo(regla, cursos, hoy):
    from .calculos import resumen_curso
    resultado = []
    for curso in cursos:
        _, _, resumenes = resumen_curso(curso)
        for r in resumenes:
            if not r.estudiante.activo:
                continue
            bajas = [f for f in r.asignaturas if f.aplica and not f.con_concepto and f.final is not None
                     and f.final < regla.umbral]
            if bajas:
                ids = "-".join(str(f.asignatura_curso.asignatura_id) for f in bajas)
                lista = ", ".join(f"{f.asignatura_curso.asignatura.nombre} ({_nota(f.final)})" for f in bajas)
                resultado.append((r.estudiante, f"prom:{ids}"[:80],
                                  f"tiene promedio bajo {_nota(regla.umbral)} en {lista}"))
    return resultado


def _anotaciones(regla, cursos, hoy):
    positiva = regla.tipo == T.ANOTACION_POSITIVA
    qs = Anotacion.objects.filter(estudiante__curso__in=cursos, estudiante__activo=True,
                                  fecha__gte=hoy - datetime.timedelta(days=DIAS_ANOTACIONES), fecha__lte=hoy,
                                  tipo=Anotacion.Tipo.POSITIVA if positiva else Anotacion.Tipo.NEGATIVA)
    if not positiva:
        qs = qs.filter(gravedad__in=GRAVEDADES.get(regla.gravedad, GRAVEDADES["GRAVE"]))
    resultado = []
    for a in qs.select_related("estudiante__curso__nivel", "asignatura"):
        if positiva:
            texto = a.descripcion.strip().replace("\n", " ")
            detalle = (f"recibió una anotación positiva el {_fecha(a.fecha)}"
                       f"{' en ' + a.asignatura.nombre if a.asignatura_id else ''}: «{texto[:200]}»")
        else:
            gravedad = f" {a.get_gravedad_display().lower()}" if a.gravedad else ""
            detalle = (f"tiene registrada una anotación{gravedad} el {_fecha(a.fecha)}. Le pedimos comunicarse con "
                       f"el establecimiento para conversar sobre la situación")
        resultado.append((a.estudiante, f"anot:{a.pk}", detalle))
    return resultado


def _evaluaciones_atrasadas(regla, cursos, hoy):
    from .pendientes import calcular
    filas, _ = calcular(AsignaturaCurso.objects.filter(curso__in=cursos), hoy=hoy)
    resultado = []
    for f in filas:
        if f["dias"] is None or f["dias"] < regla.umbral or not f["est"].activo:
            continue
        ev, reg = f["ev"], f["reg"]
        detalle = (f"tiene pendiente la evaluación «{ev.nombre}» de {f['ac'].asignatura.nombre}, "
                   f"que su curso rindió el {_fecha(ev.fecha)}")
        if reg and reg.fecha_recuperacion and reg.fecha_recuperacion >= hoy:
            detalle += f"; debe rendirla el {reg.fecha_recuperacion:%d/%m/%Y}"
        resultado.append((f["est"], f"ev:{ev.pk}", detalle))
    return resultado


# ------------------------------------------------------------------ destinatarios y entrega

def destinatarios(est, config, canales):
    """[(familiar, canal, destino)] autorizados, y el motivo si no hay ninguno."""
    roles = ["TITULAR"] + (["SUPLENTE"] if config.incluir_suplente else [])
    familiares = list(Familiar.todos.filter(estudiante=est, apoderado__in=roles, restriccion=False))
    if not familiares:
        return [], "sin apoderado(a) en la ficha familiar"
    pares = []
    for f in familiares:
        if Canal.CORREO in canales and f.avisos_correo and f.email:
            pares.append((f, Canal.CORREO, f.email))
        telefono = envio.telefono_whatsapp(f.telefono) or envio.telefono_whatsapp(f.telefono_2)
        if Canal.WHATSAPP in canales and f.avisos_whatsapp and telefono:
            pares.append((f, Canal.WHATSAPP, telefono))
    if pares:
        return pares, ""
    if not any(f.avisos_correo or f.avisos_whatsapp for f in familiares):
        return [], "el apoderado(a) no ha autorizado avisos por correo ni WhatsApp"
    return [], "falta el correo o el celular del apoderado(a) para el canal autorizado"


def entregar(canal, destino, asunto, texto, parametros_wa, tipo_wa, config, **campos):
    """Envía (o simula) un mensaje y lo deja en el registro."""
    registro = EnvioAviso(establecimiento=config.establecimiento, canal=canal, destino=destino, asunto=asunto[:200],
                          mensaje=texto, **campos)
    listo = (bool(envio.proveedor_correo() and config.correo_remitente()) if canal == Canal.CORREO
             else envio.whatsapp_listo())
    if not envio.envio_real_a(destino):
        registro.estado = E.SIMULADO
        registro.detalle_estado = ("Sitio de demostración: solo salen mensajes reales a los correos y celulares de "
                                   "prueba que el superadministrador puso en AVISOS_DEMO_DESTINOS.")
    elif not listo:
        registro.estado = E.SIMULADO
        registro.detalle_estado = f"{'El correo' if canal == Canal.CORREO else 'WhatsApp'} aún no está configurado en el servidor."
    else:
        if canal == Canal.CORREO:
            ident, error = envio.enviar_correo(destino, registro.destinatario, asunto, texto,
                                               config.establecimiento.nombre, config.responder_a,
                                               config.correo_remitente())
        else:
            ident, error = envio.enviar_whatsapp(destino, envio.plantilla_whatsapp(tipo_wa), parametros_wa)
        registro.estado = E.FALLIDO if error else E.ENVIADO
        registro.detalle_estado, registro.id_proveedor = error, ident or ""
    registro.save()
    return registro


def _ya_avisado(regla, est, clave, ahora):
    qs = EnvioAviso.todos.filter(regla=regla, estudiante=est, clave=clave)
    if regla.repetir_dias:
        qs = qs.filter(fecha__gte=ahora - datetime.timedelta(days=regla.repetir_dias))
    return qs.exists()


def avisar_hecho(regla, config, est, clave, detalle, ahora=None, usuario=None):
    """Envía el aviso de una regla a los apoderados del estudiante. Devuelve los registros creados."""
    ahora = ahora or timezone.now()
    canales = [c for c in regla.canales if c in config.canales]
    pares, motivo = destinatarios(est, config, canales)
    comunes = {"origen": EnvioAviso.Origen.REGLA, "regla": regla, "clave": clave, "estudiante": est,
               "fecha": ahora, "enviado_por": usuario}
    if not pares:
        datos = _datos(est, None, config, detalle)
        return [EnvioAviso.objects.create(establecimiento=config.establecimiento, estado=E.OMITIDO,
                                          detalle_estado=f"No se avisó: {motivo}.", destinatario=est.apoderado_nombre,
                                          asunto=formatear(regla.asunto, datos)[:200],
                                          mensaje=formatear(regla.texto, datos), **comunes)]
    registros = []
    for familiar, canal, destino in pares:
        datos = _datos(est, familiar, config, detalle)
        estudiante_curso = f"{datos['estudiante']} ({datos['curso']})" if datos["curso"] else datos["estudiante"]
        registros.append(entregar(canal, destino, formatear(regla.asunto, datos), formatear(regla.texto, datos),
                                  [datos["apoderado"], datos["establecimiento"], estudiante_curso, detalle], "alerta",
                                  config, familiar=familiar, destinatario=familiar.nombre, **comunes))
    return registros


def revisar_establecimiento(est, hoy=None, vista_previa=False, usuario=None):
    """Aplica las reglas activas. Con vista_previa no envía nada: devuelve lo que se enviaría."""
    hoy = hoy or timezone.localdate()
    ahora = timezone.now()
    resultado = []
    with en_establecimiento(est):
        config = ConfiguracionAvisos.de(est)
        cursos = list(Curso.objects.filter(anio=hoy.year).select_related("nivel", "establecimiento"))
        for regla in ReglaAviso.objects.filter(activa=True):
            if not [c for c in regla.canales if c in config.canales]:
                continue
            try:
                encontrados = hechos(regla, cursos, hoy)
            except Exception:  # noqa: BLE001  (una regla con problemas no detiene las demás)
                log.exception("Error al revisar la regla %s de %s", regla.tipo, est)
                continue
            for est_, clave, detalle in encontrados:
                if _ya_avisado(regla, est_, clave, ahora):
                    continue
                if vista_previa:
                    pares, motivo = destinatarios(est_, config, [c for c in regla.canales if c in config.canales])
                    resultado.append({"regla": regla, "est": est_, "detalle": detalle, "motivo": motivo,
                                      "canales": sorted({Canal(c).label for _, c, _ in pares})})
                else:
                    resultado.extend(avisar_hecho(regla, config, est_, clave, detalle, ahora, usuario))
    return resultado


def enviar_aviso_manual(aviso):
    """Envía un aviso o recordatorio escrito por un funcionario a los apoderados de sus cursos."""
    est = aviso.establecimiento
    total = 0
    with en_establecimiento(est):
        config = ConfiguracionAvisos.de(est)
        canales = [c for c in aviso.canales if c in config.canales]
        cursos = list(aviso.cursos.all()) or list(Curso.objects.filter(anio=timezone.localdate().year))
        personal = any(f"{{{c}}}" in aviso.mensaje + aviso.titulo for c in ("estudiante", "curso"))
        ya = set()
        for alumno in (Estudiante.objects.filter(curso__in=cursos, activo=True)
                       .select_related("curso__nivel").order_by("curso__nivel__orden", "curso__letra")):
            pares, motivo = destinatarios(alumno, config, canales)
            comunes = {"origen": EnvioAviso.Origen.MANUAL, "aviso": aviso, "estudiante": alumno,
                       "enviado_por": aviso.creado_por, "clave": f"aviso:{aviso.pk}"}
            if not pares:
                datos = _datos(alumno, None, config)
                EnvioAviso.objects.create(establecimiento=est, estado=E.OMITIDO, destinatario=alumno.apoderado_nombre,
                                          detalle_estado=f"No se avisó: {motivo}.",
                                          asunto=formatear(aviso.titulo, datos)[:200],
                                          mensaje=formatear(aviso.mensaje, datos), **comunes)
                continue
            for familiar, canal, destino in pares:
                if not personal and (canal, destino) in ya:
                    continue  # hermanos: el mismo apoderado(a) recibe un solo mensaje general
                ya.add((canal, destino))
                datos = _datos(alumno, familiar, config)
                texto = formatear(aviso.mensaje, datos)
                if config.firma or est.nombre:
                    texto = f"{texto}\n\n{datos['firma']}"
                entregar(canal, destino, formatear(aviso.titulo, datos), texto,
                         [datos["apoderado"], datos["establecimiento"], f"{formatear(aviso.titulo, datos)}. {texto}"],
                         "aviso", config, familiar=familiar, destinatario=familiar.nombre, **comunes)
                total += 1
    AvisoManual.todos.filter(pk=aviso.pk).update(estado=AvisoManual.Estado.ENVIADO, enviados=total)
    return total


# ------------------------------------------------------------------ revisión automática

def toca_revisar(config, ahora):
    local = timezone.localtime(ahora)
    if config.ultima_revision == local.date() or local.time() < config.hora_revision:
        return False
    return not (config.solo_dias_habiles and local.weekday() >= 5)


def procesar_pendientes(ahora=None):
    """Revisión diaria de cada establecimiento (una vez al día, a su hora) y avisos programados vencidos."""
    ahora = ahora or timezone.now()
    hoy = timezone.localtime(ahora).date()
    revisados = enviados = 0
    for config in ConfiguracionAvisos.todos.filter(activo=True, establecimiento__activo=True).select_related(
            "establecimiento"):
        if not toca_revisar(config, ahora):
            continue
        # «Reservar» la revisión de hoy: si dos procesos la toman a la vez, solo uno la hace.
        if not ConfiguracionAvisos.todos.filter(pk=config.pk).exclude(ultima_revision=hoy).update(ultima_revision=hoy):
            continue
        try:
            revisar_establecimiento(config.establecimiento, hoy)
            revisados += 1
        except Exception:  # noqa: BLE001
            log.exception("Error en la revisión de avisos de %s", config.establecimiento)
    for aviso in AvisoManual.todos.filter(estado=AvisoManual.Estado.PROGRAMADO, programado_para__lte=ahora):
        if not AvisoManual.todos.filter(pk=aviso.pk, estado=AvisoManual.Estado.PROGRAMADO).update(
                estado=AvisoManual.Estado.ENVIANDO):
            continue
        try:
            enviados += enviar_aviso_manual(aviso)
        except Exception:  # noqa: BLE001
            log.exception("Error al enviar el aviso %s", aviso.pk)
            AvisoManual.todos.filter(pk=aviso.pk).update(estado=AvisoManual.Estado.PROGRAMADO)
    return {"revisados": revisados, "mensajes": enviados}


def en_segundo_plano(funcion, *args):
    """Ejecuta sin hacer esperar a quien navega (en las pruebas, en el acto)."""
    if not getattr(settings, "AVISOS_SEGUNDO_PLANO", True):
        return funcion(*args)

    def correr():
        try:
            funcion(*args)
        except Exception:  # noqa: BLE001
            log.exception("Error en avisos a apoderados")
        finally:
            connection.close()
    threading.Thread(target=correr, daemon=True).start()
    return None


_ultimo_chequeo = [0.0]
INTERVALO = 600  # segundos


class AvisosMiddleware:
    """Con el uso normal del sitio, cada 10 minutos como máximo mira si toca la revisión diaria o un aviso programado."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        respuesta = self.get_response(request)
        if getattr(settings, "AVISOS_AUTOMATICOS", False) and time.monotonic() - _ultimo_chequeo[0] > INTERVALO:
            _ultimo_chequeo[0] = time.monotonic()
            en_segundo_plano(procesar_pendientes)
        return respuesta


@csrf_exempt
def revision_externa(request):
    """Para un servicio externo gratuito (cron-job.org) que despierta el sitio: /avisos-servicio/revisar/?clave=…"""
    clave = envio._env("AVISOS_CLAVE_REVISION")
    if not clave or not hmac.compare_digest(clave, request.GET.get("clave", "")):
        return HttpResponseForbidden("Clave incorrecta o no configurada.")
    en_segundo_plano(procesar_pendientes)
    return JsonResponse({"ok": True})


ORDEN_ESTADO = {E.ENVIADO: 1, E.ENTREGADO: 2, E.LEIDO: 3}
ESTADOS_META = {"sent": E.ENVIADO, "delivered": E.ENTREGADO, "read": E.LEIDO, "failed": E.FALLIDO}


@csrf_exempt
def webhook_whatsapp(request):
    """Meta avisa aquí si cada WhatsApp se entregó o se leyó (configurar en la app de Meta › WhatsApp › Webhooks)."""
    if request.method == "GET":
        verificacion = envio._env("WHATSAPP_VERIFY_TOKEN")
        if (request.GET.get("hub.mode") == "subscribe" and verificacion
                and hmac.compare_digest(verificacion, request.GET.get("hub.verify_token", ""))):
            return HttpResponse(request.GET.get("hub.challenge", ""), content_type="text/plain")
        return HttpResponseForbidden("Verificación incorrecta.")
    if request.method != "POST" or not envio.firma_valida(request.body, request.headers.get("X-Hub-Signature-256")):
        return HttpResponseForbidden("Firma incorrecta.")
    try:
        datos = json.loads(request.body.decode("utf-8"))
    except ValueError:
        return HttpResponse(status=400)
    for entrada in datos.get("entry", []):
        for cambio in entrada.get("changes", []):
            for st in (cambio.get("value") or {}).get("statuses", []):
                nuevo = ESTADOS_META.get(st.get("status"))
                if not nuevo or not st.get("id"):
                    continue
                for registro in EnvioAviso.todos.filter(id_proveedor=st["id"], canal=Canal.WHATSAPP):
                    if nuevo == E.FALLIDO:
                        errores = st.get("errors") or [{}]
                        registro.estado = E.FALLIDO
                        registro.detalle_estado = (errores[0].get("title") or errores[0].get("message")
                                                   or "WhatsApp no pudo entregar el mensaje.")[:300]
                    elif ORDEN_ESTADO.get(nuevo, 0) > ORDEN_ESTADO.get(registro.estado, 0):
                        registro.estado = nuevo
                    else:
                        continue
                    registro.save(update_fields=["estado", "detalle_estado", "actualizado"])
    return HttpResponse("ok")


# ------------------------------------------------------------------ pantallas

def _estado_canales(config):
    real = envio.envio_real_permitido() or bool(envio.destinos_demo())
    return [{"nombre": "Correo electrónico", "icono": "bi-envelope", "usa": config.correo,
             "listo": bool(envio.proveedor_correo() and config.correo_remitente()), "real": real},
            {"nombre": "WhatsApp", "icono": "bi-whatsapp", "usa": config.whatsapp,
             "listo": envio.whatsapp_listo(), "real": real}]


@login_required
def panel(request):
    exigir(ve_avisos(request.user))
    est = request.establecimiento
    config = ConfiguracionAvisos.de(est)
    cursos = cursos_permitidos(request.user)
    envios = EnvioAviso.objects.select_related("estudiante__curso__nivel", "regla")
    if not ve_todos_los_cursos(request.user):
        envios = envios.filter(estudiante__curso__in=cursos)
    desde = timezone.now() - datetime.timedelta(days=30)
    resumen = dict(envios.filter(fecha__gte=desde).values_list("estado").annotate(n=Count("id")))
    vista_previa = None
    if request.method == "POST" and puede_configurar(request.user) and not es_solo_lectura(request.user):
        if request.POST.get("accion") == "revisar":
            creados = revisar_establecimiento(est, usuario=request.user)
            n = sum(1 for r in creados if r.estado != E.OMITIDO)
            messages.success(request, f"Revisión hecha: {n} mensaje{'s' if n != 1 else ''} registrado{'s' if n != 1 else ''}"
                                      f"{' (simulados)' if not envio.envio_real_permitido() else ''}.")
            return redirect("avisos_apoderados")
    if request.GET.get("vista_previa") and puede_configurar(request.user):
        vista_previa = revisar_establecimiento(est, vista_previa=True)
    programados = AvisoManual.objects.filter(estado=AvisoManual.Estado.PROGRAMADO).order_by("programado_para")
    if not ve_todos_los_cursos(request.user):
        programados = programados.filter(creado_por=request.user)
    autorizados = Familiar.objects.filter(apoderado="TITULAR", estudiante__activo=True,
                                          estudiante__curso__in=cursos)
    return render(request, "academico/avisos_panel.html", {
        "config": config, "canales": _estado_canales(config), "configurar": puede_configurar(request.user),
        "todos": ve_todos_los_cursos(request.user), "recientes": envios[:15], "resumen": resumen,
        "n_mes": sum(resumen.values()), "programados": programados[:10], "vista_previa": vista_previa,
        "reglas": ReglaAviso.objects.all(), "real": envio.envio_real_permitido(),
        "n_destinos_demo": len(envio.destinos_demo()),
        "autorizacion": {"titulares": autorizados.count(),
                         "correo": autorizados.filter(avisos_correo=True).exclude(email="").count(),
                         "whatsapp": autorizados.filter(avisos_whatsapp=True).count()},
    })


class ConfiguracionAvisosForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = ConfiguracionAvisos
        fields = ["activo", "correo", "whatsapp", "hora_revision", "solo_dias_habiles", "incluir_suplente",
                  "responder_a", "firma"]
        widgets = {"hora_revision": forms.TimeInput(attrs={"type": "time"}, format="%H:%M")}


class ReglaForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = ReglaAviso
        fields = ["activa", "umbral", "gravedad", "repetir_dias", "correo", "whatsapp", "asunto", "texto"]
        localized_fields = ["umbral"]
        widgets = {"texto": forms.Textarea(attrs={"rows": 5})}

    def clean_umbral(self):
        umbral = self.cleaned_data["umbral"]
        tipo = self.instance.tipo
        if tipo == T.PROMEDIO_BAJO and not (Decimal("1") <= umbral <= Decimal("7")):
            raise forms.ValidationError("La nota debe estar entre 1,0 y 7,0.")
        if tipo == T.ASISTENCIA_BAJA and not (Decimal("1") <= umbral <= Decimal("100")):
            raise forms.ValidationError("El porcentaje debe estar entre 1 y 100.")
        if tipo in (T.AUSENCIAS_SEGUIDAS, T.EVALUACION_ATRASADA) and not (Decimal("1") <= umbral <= Decimal("60")):
            raise forms.ValidationError("Indique entre 1 y 60 días.")
        return umbral


@login_required
def configuracion(request):
    exigir(puede_configurar(request.user))
    est = request.establecimiento
    config = ConfiguracionAvisos.de(est)
    reglas = list(ReglaAviso.objects.all())
    editable = not es_solo_lectura(request.user)
    datos = request.POST if request.method == "POST" and editable else None
    form = ConfiguracionAvisosForm(datos, instance=config)
    formularios = [ReglaForm(datos, instance=r, prefix=f"r{r.pk}") for r in reglas]
    if datos is not None and form.is_valid() and all(f.is_valid() for f in formularios):
        form.save()
        for f in formularios:
            f.save()
        messages.success(request, "Configuración de avisos a apoderados guardada.")
        return redirect("avisos_apoderados")
    return render(request, "academico/avisos_configuracion.html", {
        "form": form, "reglas": formularios, "editable": editable, "canales": _estado_canales(config),
        "remitente": config.correo_remitente(),
        "variables": ["apoderado", "estudiante", "curso", "establecimiento", "detalle", "firma", "fecha"],
    })


class AvisoManualForm(BootstrapMixin, forms.ModelForm):
    programar = forms.BooleanField(label="Programar para más tarde", required=False)

    class Meta:
        model = AvisoManual
        fields = ["cursos", "titulo", "mensaje", "correo", "whatsapp", "programado_para"]
        widgets = {"mensaje": forms.Textarea(attrs={"rows": 6}),
                   "cursos": forms.CheckboxSelectMultiple,
                   "programado_para": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M")}

    def __init__(self, *args, cursos=None, todos=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["cursos"].queryset = cursos
        self.fields["cursos"].widget.attrs.pop("class", None)
        self.fields["programado_para"].required = False
        self.fields["programado_para"].input_formats = ["%Y-%m-%dT%H:%M"]
        self.todos = todos
        if not todos:
            self.fields["cursos"].help_text = "Elija su curso."

    def clean(self):
        datos = super().clean()
        if not self.todos and not datos.get("cursos"):
            self.add_error("cursos", "Elija al menos un curso.")
        if not datos.get("correo") and not datos.get("whatsapp"):
            raise forms.ValidationError("Elija al menos un canal: correo o WhatsApp.")
        if datos.get("programar"):
            if not datos.get("programado_para"):
                self.add_error("programado_para", "Indique la fecha y hora del envío.")
            elif datos["programado_para"] < timezone.now() - datetime.timedelta(minutes=5):
                self.add_error("programado_para", "La fecha ya pasó.")
        return datos


@login_required
def nuevo_aviso(request):
    exigir(ve_avisos(request.user) and not es_solo_lectura(request.user))
    cursos = cursos_permitidos(request.user)
    todos = ve_todos_los_cursos(request.user)
    inicial = {"correo": True, "whatsapp": True}
    if request.GET.get("curso"):
        inicial["cursos"] = cursos.filter(pk=request.GET["curso"])
    form = AvisoManualForm(request.POST or None, cursos=cursos, todos=todos, initial=inicial)
    config = ConfiguracionAvisos.de(request.establecimiento)
    if request.method == "POST" and form.is_valid():
        aviso = form.save(commit=False)
        aviso.creado_por = request.user
        if not form.cleaned_data.get("programar"):
            aviso.programado_para = timezone.now()
        aviso.save()
        form.save_m2m()
        if form.cleaned_data.get("programar"):
            messages.success(request, f"Aviso programado para el "
                                      f"{timezone.localtime(aviso.programado_para):%d/%m/%Y a las %H:%M}.")
        else:
            AvisoManual.todos.filter(pk=aviso.pk).update(estado=AvisoManual.Estado.ENVIANDO)
            en_segundo_plano(enviar_aviso_manual, aviso)
            messages.success(request, "Aviso en envío. En unos minutos verá cada mensaje en «Últimos envíos» y en el "
                                      "registro. Si un apoderado(a) aparece «Sin autorización», revise que tenga "
                                      "correo o celular y la autorización marcada.")
        return redirect("avisos_apoderados")
    return render(request, "academico/avisos_nuevo.html", {
        "form": form, "todos": todos, "canales": _estado_canales(config)})


@login_required
def cancelar_aviso(request, pk):
    exigir(ve_avisos(request.user) and request.method == "POST" and not es_solo_lectura(request.user))
    aviso = get_object_or_404(AvisoManual, pk=pk, estado=AvisoManual.Estado.PROGRAMADO)
    exigir(ve_todos_los_cursos(request.user) or aviso.creado_por_id == request.user.id)
    aviso.estado = AvisoManual.Estado.CANCELADO
    aviso.save(update_fields=["estado"])
    messages.success(request, f"Aviso «{aviso.titulo}» cancelado.")
    return redirect("avisos_apoderados")


@login_required
def registro(request):
    exigir(ve_avisos(request.user))
    cursos = cursos_permitidos(request.user)
    qs = EnvioAviso.objects.select_related("estudiante__curso__nivel", "regla", "aviso", "enviado_por")
    if not ve_todos_los_cursos(request.user):
        qs = qs.filter(estudiante__curso__in=cursos)
    f = {k: request.GET.get(k, "") for k in ("canal", "estado", "origen", "curso", "q")}
    if f["canal"]:
        qs = qs.filter(canal=f["canal"])
    if f["estado"]:
        qs = qs.filter(estado=f["estado"])
    if f["origen"]:
        qs = qs.filter(origen=f["origen"])
    if f["curso"].isdigit():
        qs = qs.filter(estudiante__curso_id=int(f["curso"]))
    if f["q"]:
        qs = qs.filter(Q(estudiante__nombres__icontains=f["q"]) | Q(estudiante__apellido_paterno__icontains=f["q"])
                       | Q(destinatario__icontains=f["q"]) | Q(asunto__icontains=f["q"]))
    pagina = Paginator(qs, 50).get_page(request.GET.get("p"))
    consulta = "&".join(f"{k}={v}" for k, v in f.items() if v)
    return render(request, "academico/avisos_registro.html", {
        "pagina": pagina, "f": f, "cursos": cursos, "consulta": consulta,
        "canales": Canal.choices, "estados": E.choices, "origenes": EnvioAviso.Origen.choices})


@login_required
def autorizaciones(request):
    """Autorizaciones de los apoderados titulares de un curso para recibir avisos, con su correo y celular."""
    from .permisos import puede_editar_familia
    exigir(request.user.is_authenticated)
    cursos = Curso.objects.filter(anio=anio_actual()).select_related("nivel").order_by("nivel__orden", "letra")
    if not puede(request.user, "familia_editar"):
        cursos = cursos.filter(profesor_jefe=request.user)
    exigir(cursos.exists())
    curso = cursos.filter(pk=request.GET.get("curso") or 0).first() or cursos.first()
    estudiantes = list(Estudiante.objects.filter(curso=curso, activo=True))
    titulares = {f.estudiante_id: f for f in Familiar.objects.filter(estudiante__in=estudiantes, apoderado="TITULAR")}
    editable = not es_solo_lectura(request.user) and (not estudiantes or puede_editar_familia(request.user, estudiantes[0]))
    if request.method == "POST":
        exigir(editable)
        hoy, errores, cambios = timezone.localdate(), [], 0
        validar = forms.EmailField(required=False)
        for est in estudiantes:
            f = titulares.get(est.pk)
            if f is None:
                continue
            correo = request.POST.get(f"email_{f.pk}", f.email).strip()
            try:
                correo = validar.clean(correo)
            except forms.ValidationError:
                errores.append(f"{est}: el correo «{correo}» no es válido.")
                continue
            nuevo = {"email": correo, "telefono": request.POST.get(f"telefono_{f.pk}", f.telefono).strip()[:30],
                     "avisos_correo": bool(request.POST.get(f"correo_{f.pk}")),
                     "avisos_whatsapp": bool(request.POST.get(f"whatsapp_{f.pk}"))}
            if any(getattr(f, k) != v for k, v in nuevo.items()):
                for k, v in nuevo.items():
                    setattr(f, k, v)
                if (f.avisos_correo or f.avisos_whatsapp) and not f.avisos_autorizado:
                    f.avisos_autorizado = hoy
                f.actualizado_por = request.user
                f.save()
                cambios += 1
        for e in errores:
            messages.error(request, e)
        messages.success(request, f"Autorizaciones guardadas ({cambios} apoderado{'s' if cambios != 1 else ''} con cambios).")
        return redirect(f"{request.path}?curso={curso.pk}")
    filas = []
    for est in estudiantes:
        f = titulares.get(est.pk)
        filas.append({"est": est, "f": f, "wa_valido": bool(f and envio.telefono_whatsapp(f.telefono))})
    return render(request, "academico/avisos_autorizaciones.html", {
        "curso": curso, "cursos": cursos, "filas": filas, "editable": editable})


# ------------------------------------------------------------------ superadministrador

@login_required
def plataforma_avisos(request):
    from .permisos import es_superadmin
    exigir(es_superadmin(request.user) or request.user.is_superuser)
    from .models import Sostenedor
    prueba = None
    sostenedores = list(Sostenedor.objects.order_by("nombre"))
    configs = {c.establecimiento_id: c for c in ConfiguracionAvisos.todos.all()}
    establecimientos = list(Establecimiento.objects.filter(activo=True).select_related("sostenedor").order_by("nombre"))
    if request.method == "POST" and request.POST.get("accion") == "remitentes":
        validar, errores, cambios = forms.EmailField(required=False), [], 0
        for s in sostenedores:
            valor = request.POST.get(f"sost_{s.pk}", "").strip().lower()
            try:
                valor = validar.clean(valor)
            except forms.ValidationError:
                errores.append(f"{s}: «{valor}» no es un correo válido.")
                continue
            if valor != s.avisos_remitente:
                Sostenedor.objects.filter(pk=s.pk).update(avisos_remitente=valor)
                cambios += 1
        for e in establecimientos:
            valor = request.POST.get(f"est_{e.pk}", "").strip().lower()
            try:
                valor = validar.clean(valor)
            except forms.ValidationError:
                errores.append(f"{e}: «{valor}» no es un correo válido.")
                continue
            config = configs.get(e.pk) or ConfiguracionAvisos.de(e)
            if valor != config.remitente:
                ConfiguracionAvisos.todos.filter(pk=config.pk).update(remitente=valor)
                cambios += 1
        for error in errores:
            messages.error(request, error)
        messages.success(request, f"Correos remitentes guardados ({cambios} cambio{'s' if cambios != 1 else ''}). "
                                  "Recuerde verificar cada dominio en Brevo y probarlo con «Enviar una prueba».")
        return redirect("plataforma_avisos")
    if request.method == "POST":
        canal, destino = request.POST.get("canal"), request.POST.get("destino", "").strip()
        desde = request.POST.get("desde", "").strip()
        if canal == Canal.CORREO:
            ident, error = envio.enviar_correo(destino, "", "Prueba de Pupitre",
                                               "Este es un correo de prueba de los avisos a apoderados de Pupitre.",
                                               "Pupitre", de=desde)
        else:
            ident, error = envio.enviar_whatsapp(destino, envio.plantilla_whatsapp("aviso"), [
                "Javier", "Pupitre", "Mensaje de prueba de los avisos a apoderados."])
        prueba = {"canal": Canal(canal).label if canal in Canal.values else canal, "destino": destino,
                  "error": error, "id": ident, "desde": (desde or envio.remitente()) if canal == Canal.CORREO else ""}
    desde = timezone.now() - datetime.timedelta(days=30)
    uso = (EnvioAviso.todos.filter(fecha__gte=desde, estado__in=[E.ENVIADO, E.ENTREGADO, E.LEIDO])
           .values("establecimiento__nombre", "canal").annotate(n=Count("id")).order_by("establecimiento__nombre"))
    return render(request, "academico/plataforma_avisos.html", {
        "claves": envio.estado_claves(), "correo_listo": envio.correo_listo(), "whatsapp_listo": envio.whatsapp_listo(),
        "proveedor_correo": envio.proveedor_correo(), "remitente": envio.remitente(), "prueba": prueba,
        "uso": uso, "demo": settings.MODO_DEMO, "plantilla_alerta": envio.plantilla_whatsapp("alerta"),
        "plantilla_aviso": envio.plantilla_whatsapp("aviso"),
        "url_webhook": request.build_absolute_uri("/avisos-servicio/whatsapp/"),
        "url_revision": request.build_absolute_uri("/avisos-servicio/revisar/"),
        "sostenedores": sostenedores,
        "remitentes": [{"est": e, "propio": configs[e.pk].remitente if e.pk in configs else "",
                        "efectivo": (configs[e.pk].correo_remitente() if e.pk in configs else
                                     (e.sostenedor.avisos_remitente if e.sostenedor_id and e.sostenedor.avisos_remitente
                                      else envio.remitente()))} for e in establecimientos],
        "con_avisos": Establecimiento.objects.filter(pk__in=ConfiguracionAvisos.todos.filter(activo=True)
                                                     .values("establecimiento")).order_by("nombre"),
    })
