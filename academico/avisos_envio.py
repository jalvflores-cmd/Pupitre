"""Envío real de mensajes a apoderados: correo electrónico y WhatsApp (API oficial de WhatsApp Business, de Meta).

Las claves NUNCA se guardan en la base de datos ni en el código: se leen de variables de entorno del servidor.

Correo (basta uno de los tres):
- BREVO_API_KEY: Brevo (recomendado, 300 correos diarios gratis). Funciona en Render gratuito, que bloquea SMTP.
- RESEND_API_KEY: Resend (exige un dominio propio verificado).
- EMAIL_HOST / EMAIL_HOST_USER / EMAIL_HOST_PASSWORD: servidor SMTP (instalación local; Render gratuito lo bloquea).
- AVISOS_CORREO_REMITENTE: dirección que envía (verificada en Brevo o Resend), p. ej. avisos@pupitre.cl.

WhatsApp (API oficial de Meta, WhatsApp Cloud API):
- WHATSAPP_TOKEN: token de acceso permanente (usuario del sistema del Business Manager).
- WHATSAPP_PHONE_NUMBER_ID: identificador del número que envía.
- WHATSAPP_PLANTILLA_ALERTA / WHATSAPP_PLANTILLA_AVISO: nombres de las plantillas aprobadas por Meta
  (por defecto «aviso_apoderado» y «recordatorio_apoderado»), en idioma WHATSAPP_IDIOMA («es»).
- WHATSAPP_VERIFY_TOKEN y WHATSAPP_APP_SECRET: para recibir el estado de entrega (webhook).

Sin claves, o en el sitio de demostración, los mensajes quedan «simulados»: se registran pero no salen.

Propiedad de Javier Álvarez Flores.
"""
import json
import logging
import os
import re
import urllib.error
import urllib.request

from django.conf import settings

log = logging.getLogger(__name__)

TIEMPO = 20  # segundos por mensaje
URL_BREVO = "https://api.brevo.com/v3/smtp/email"
URL_RESEND = "https://api.resend.com/emails"
URL_WHATSAPP = "https://graph.facebook.com/{version}/{numero}/messages"


def _env(nombre, defecto=""):
    return (os.environ.get(nombre) or defecto).strip().strip("\"'").strip()


# ------------------------------------------------------------------ estado de las claves

def proveedor_correo():
    if _env("BREVO_API_KEY"):
        return "brevo"
    if _env("RESEND_API_KEY"):
        return "resend"
    if _env("EMAIL_HOST"):
        return "smtp"
    return ""


def remitente():
    return _env("AVISOS_CORREO_REMITENTE") or _env("DEFAULT_FROM_EMAIL")


def correo_listo():
    return bool(proveedor_correo() and remitente())


def whatsapp_listo():
    return bool(_env("WHATSAPP_TOKEN") and _env("WHATSAPP_PHONE_NUMBER_ID"))


def plantilla_whatsapp(tipo):
    if tipo == "alerta":
        return _env("WHATSAPP_PLANTILLA_ALERTA", "aviso_apoderado")
    return _env("WHATSAPP_PLANTILLA_AVISO", "recordatorio_apoderado")


def estado_claves():
    """Para la pantalla del superadministrador: qué variables están puestas (nunca su valor)."""
    filas = [
        ("Correo · Brevo (recomendado)", "BREVO_API_KEY"), ("Correo · Resend (alternativa)", "RESEND_API_KEY"),
        ("Correo · servidor SMTP (instalación local)", "EMAIL_HOST"),
        ("Correo · dirección que envía", "AVISOS_CORREO_REMITENTE"),
        ("WhatsApp · token de acceso", "WHATSAPP_TOKEN"), ("WhatsApp · ID del número", "WHATSAPP_PHONE_NUMBER_ID"),
        ("WhatsApp · webhook: clave de verificación", "WHATSAPP_VERIFY_TOKEN"),
        ("WhatsApp · webhook: clave secreta de la app", "WHATSAPP_APP_SECRET"),
        ("Revisión externa (cron-job.org)", "AVISOS_CLAVE_REVISION"),
        ("Demo: correos y celulares que sí reciben mensajes reales", "AVISOS_DEMO_DESTINOS"),
    ]
    return [{"nombre": n, "variable": v, "puesta": bool(_env(v))} for n, v in filas]


def envio_real_permitido():
    """En la demo los datos son ficticios: no se envía a sus apoderados (salvo a los destinos de prueba)."""
    return not settings.MODO_DEMO and not getattr(settings, "AVISOS_SIMULAR", False)


def _normalizar_destino(valor):
    valor = (valor or "").strip().lower()
    return valor if "@" in valor else telefono_whatsapp(valor)


def destinos_demo():
    """Correos y celulares que sí reciben mensajes reales desde la demo (AVISOS_DEMO_DESTINOS, separados por coma)."""
    return {d for d in (_normalizar_destino(x) for x in re.split(r"[,;\s]+", _env("AVISOS_DEMO_DESTINOS"))) if d}


def envio_real_a(destino):
    """¿Este mensaje puede salir de verdad? En la demo, solo a los destinos de prueba."""
    if envio_real_permitido():
        return True
    return bool(settings.MODO_DEMO and not getattr(settings, "AVISOS_SIMULAR", False)
                and _normalizar_destino(destino) in destinos_demo())


# ------------------------------------------------------------------ teléfonos

def telefono_whatsapp(texto):
    """Número en formato internacional sin «+» (Chile por defecto): «+56 9 1234 5678» → «56912345678»."""
    digitos = re.sub(r"\D", "", texto or "")
    if digitos.startswith("00"):
        digitos = digitos[2:]
    if len(digitos) == 9 and digitos.startswith("9"):
        digitos = "56" + digitos
    elif len(digitos) == 8:
        digitos = "569" + digitos
    if len(digitos) < 10 or len(digitos) > 15:
        return ""
    return digitos


def _linea(texto, maximo=900):
    """Los parámetros de una plantilla de WhatsApp no aceptan saltos de línea ni tabulaciones."""
    return re.sub(r"\s{2,}", " ", re.sub(r"[\r\n\t]+", " ", texto or "")).strip()[:maximo] or "-"


# ------------------------------------------------------------------ envío

def _post(url, datos, cabeceras):
    pedido = urllib.request.Request(url, data=json.dumps(datos).encode("utf-8"), method="POST",
                                    headers={"Content-Type": "application/json", "Accept": "application/json",
                                             **cabeceras})
    try:
        with urllib.request.urlopen(pedido, timeout=TIEMPO) as r:
            return json.loads(r.read().decode("utf-8") or "{}"), ""
    except urllib.error.HTTPError as e:
        try:
            cuerpo = json.loads(e.read().decode("utf-8") or "{}")
        except ValueError:
            cuerpo = {}
        error = cuerpo.get("error")
        mensaje = error.get("message") if isinstance(error, dict) else (cuerpo.get("message") or error or "")
        return None, f"Error {e.code}: {mensaje or e.reason}"[:300]
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        return None, f"Sin conexión con el servicio: {e}"[:300]


def html_correo(texto, establecimiento):
    from django.utils.html import escape, linebreaks
    return (f'<div style="font-family:Arial,sans-serif;font-size:15px;color:#222;max-width:600px">'
            f'{linebreaks(escape(texto))}'
            f'<hr style="border:none;border-top:1px solid #ddd;margin:24px 0 8px">'
            f'<p style="font-size:12px;color:#888">Mensaje enviado por {escape(establecimiento)} con Pupitre. '
            f'Si no desea recibir estos avisos por correo, avise al establecimiento.<br>'
            f'Pupitre · Propiedad de Javier Álvarez Flores.</p></div>')


def enviar_correo(destino, nombre, asunto, texto, establecimiento="", responder_a="", de=""):
    """Devuelve (id del proveedor, error). «de»: correo remitente propio del establecimiento o sostenedor."""
    proveedor = proveedor_correo()
    de = de or remitente()
    if not proveedor or not de:
        return "", "Falta configurar el correo en el servidor."
    nombre_remitente = (establecimiento or "Pupitre")[:70]
    html = html_correo(texto, establecimiento)
    if proveedor == "brevo":
        datos = {"sender": {"name": nombre_remitente, "email": de}, "to": [{"email": destino, "name": nombre or destino}],
                 "subject": asunto, "textContent": texto, "htmlContent": html}
        if responder_a:
            datos["replyTo"] = {"email": responder_a}
        r, error = _post(URL_BREVO, datos, {"api-key": _env("BREVO_API_KEY")})
        return (r or {}).get("messageId", ""), error
    if proveedor == "resend":
        datos = {"from": f"{nombre_remitente} <{de}>", "to": [destino], "subject": asunto, "text": texto, "html": html}
        if responder_a:
            datos["reply_to"] = responder_a
        r, error = _post(URL_RESEND, datos, {"Authorization": f"Bearer {_env('RESEND_API_KEY')}"})
        return (r or {}).get("id", ""), error
    from django.core.mail import EmailMultiAlternatives
    try:
        m = EmailMultiAlternatives(asunto, texto, f"{nombre_remitente} <{de}>", [destino],
                                   reply_to=[responder_a] if responder_a else None)
        m.attach_alternative(html, "text/html")
        m.send()
        return "smtp", ""
    except Exception as e:  # noqa: BLE001  (cualquier falla del servidor de correo queda registrada)
        return "", f"Error del servidor de correo: {e}"[:300]


def enviar_whatsapp(telefono, plantilla, parametros):
    """Envía una plantilla aprobada por Meta. Devuelve (id del mensaje, error)."""
    if not whatsapp_listo():
        return "", "Falta configurar WhatsApp en el servidor."
    numero = telefono_whatsapp(telefono)
    if not numero:
        return "", f"Teléfono no válido para WhatsApp: {telefono}"
    url = URL_WHATSAPP.format(version=_env("WHATSAPP_API_VERSION", "v25.0"), numero=_env("WHATSAPP_PHONE_NUMBER_ID"))
    datos = {"messaging_product": "whatsapp", "to": numero, "type": "template",
             "template": {"name": plantilla, "language": {"code": _env("WHATSAPP_IDIOMA", "es")},
                          "components": [{"type": "body", "parameters": [
                              {"type": "text", "text": _linea(p)} for p in parametros]}]}}
    r, error = _post(url, datos, {"Authorization": f"Bearer {_env('WHATSAPP_TOKEN')}"})
    mensajes = (r or {}).get("messages") or [{}]
    return mensajes[0].get("id", ""), error


def firma_valida(cuerpo, firma):
    """Comprueba que el aviso de estado venga de Meta (cabecera X-Hub-Signature-256)."""
    import hashlib
    import hmac
    secreto = _env("WHATSAPP_APP_SECRET")
    if not secreto:
        return False
    esperado = "sha256=" + hmac.new(secreto.encode(), cuerpo, hashlib.sha256).hexdigest()
    return hmac.compare_digest(esperado, firma or "")
