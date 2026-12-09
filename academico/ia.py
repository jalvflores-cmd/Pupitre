"""Conexión de Pupitre con un servicio de inteligencia artificial: Claude (Anthropic) o Gemini (Google).

- Las claves NUNCA se guardan en la base de datos ni en el código: se leen de las variables de entorno
  ANTHROPIC_API_KEY (Claude) y GEMINI_API_KEY (Gemini), que se ingresan una sola vez en Render.
- El superadministrador elige en «Plataforma › Inteligencia artificial» qué proveedor y qué modelo se usan
  (ConfiguracionIA). En «Automático», el sitio de producción prefiere Claude y la demo prefiere Gemini, y si
  falta la clave del preferido se usa el otro.
- Sin ninguna clave, o con la IA apagada, el asistente sigue funcionando como siempre (reglas fijas, sin IA).
- Antes de enviar cualquier texto se borran los RUT y correos que pudiera traer por error (protección de datos).

Propiedad de Javier Álvarez Flores.
"""
import datetime
import logging
import os
import re

from django.conf import settings

log = logging.getLogger(__name__)

CLAUDE, GEMINI = "claude", "gemini"
NOMBRES = {CLAUDE: "Claude (Anthropic)", GEMINI: "Gemini (Google)"}
VARIABLES = {CLAUDE: "ANTHROPIC_API_KEY", GEMINI: "GEMINI_API_KEY"}

# Modelos actuales sugeridos (diciembre 2026). El superadministrador puede escribir otro si el proveedor lanza uno nuevo.
MODELOS_CLAUDE = [
    ("claude-opus-5-5", "Claude Opus 5.5 · el de mejor redacción (recomendado)"),
    ("claude-sonnet-5-5", "Claude Sonnet 5.5 · más económico, muy bueno"),
    ("claude-haiku-5-5", "Claude Haiku 5.5 · el más barato y rápido"),
]
MODELOS_GEMINI = [
    ("gemini-3.8-flash", "Gemini 3.8 Flash · recomendado, con nivel gratuito"),
    ("gemini-3.5-flash-lite", "Gemini 3.5 Flash-Lite · el más rápido y barato"),
    ("gemini-4-argon", "Gemini 4 Argon · el más capaz (solo con pago)"),
]
MODELO_CLAUDE_DEFECTO = MODELOS_CLAUDE[0][0]
MODELO_GEMINI_DEFECTO = MODELOS_GEMINI[0][0]
# Modelos de Claude que aceptan el respaldo automático del servidor si el modelo principal declina responder.
_CLAUDE_CON_RESPALDO = ("claude-opus-5", "claude-sonnet-5-5", "claude-fable-5")

TIEMPO_MAXIMO = 120  # segundos

_RUT = re.compile(r"\b\d{1,2}(?:\.\d{3}){2}-?[\dkK]\b|\b\d{7,8}-[\dkK]\b")
_CORREO = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


def limpiar(texto):
    """Quita RUT y correos electrónicos de un texto antes de enviarlo a la IA."""
    return _CORREO.sub("[correo omitido]", _RUT.sub("[RUT omitido]", texto or ""))


# Otros nombres que se aceptan por si la variable se escribió distinto en Render.
ALIAS = {CLAUDE: ("ANTHROPIC_API_KEY", "CLAUDE_API_KEY", "ANTHROPIC_KEY"),
         GEMINI: ("GEMINI_API_KEY", "GOOGLE_API_KEY", "GEMINI_KEY", "GOOGLE_AI_API_KEY")}
INICIO_SERVIDOR = datetime.datetime.now(datetime.timezone.utc)


def _normalizar(nombre):
    return re.sub(r"[\s\-.]+", "_", (nombre or "").strip()).upper()


def _limpiar_valor(valor):
    return (valor or "").strip().strip("\"'").strip()


def variable_de(proveedor):
    """Nombre real de la variable de entorno que tiene la clave (tolera mayúsculas, espacios y guiones), o ""."""
    aceptados = ALIAS[proveedor]
    for nombre in aceptados:
        if _limpiar_valor(os.environ.get(nombre)):
            return nombre
    for nombre, valor in os.environ.items():
        if _normalizar(nombre) in aceptados and _limpiar_valor(valor):
            return nombre
    return ""


def clave(proveedor):
    nombre = variable_de(proveedor)
    return _limpiar_valor(os.environ.get(nombre)) if nombre else ""


def tiene_clave(proveedor):
    return bool(clave(proveedor))


def _parece_de(valor):
    if valor.startswith("sk-ant-"):
        return CLAUDE
    if valor.startswith("AIza"):
        return GEMINI
    return None


def diagnostico():
    """Ayuda a encontrar por qué falta una clave. Solo nombres de variables y avisos: nunca los valores."""
    patron = re.compile(r"GEMINI|GOOGLE.*KEY|ANTHROPIC.*KEY|CLAUDE.*KEY|API_?KEY")
    variables = sorted(n for n in os.environ if patron.search(_normalizar(n)) and not n.startswith("CLAUDE_CODE"))
    avisos = []
    for n in variables:
        valor = _limpiar_valor(os.environ.get(n))
        normal = _normalizar(n)
        if not valor:
            avisos.append(f"La variable «{n}» existe pero está vacía.")
            continue
        propio = next((p for p, nombres in ALIAS.items() if normal in nombres), None)
        parece = _parece_de(valor)
        if propio and parece and parece != propio:
            avisos.append(f"La variable «{n}» es de {NOMBRES[propio]}, pero la clave pegada parece de {NOMBRES[parece]}.")
        elif not propio and parece:
            avisos.append(f"La variable «{n}» parece tener una clave de {NOMBRES[parece]}, pero su nombre debe ser "
                          f"«{VARIABLES[parece]}».")
    return {"variables": variables, "avisos": avisos, "inicio": INICIO_SERVIDOR}


def configuracion():
    from .models import ConfiguracionIA
    return ConfiguracionIA.actual()


def preferido_automatico():
    """En producción se prefiere Claude (mejor redacción en español); en la demo, Gemini (tiene nivel gratuito)."""
    return CLAUDE if getattr(settings, "PRODUCCION", False) else GEMINI


def proveedor_activo(config=None):
    """Proveedor que se usará ahora, o None si la IA está apagada o falta la clave."""
    config = config or configuracion()
    if config.proveedor == config.Proveedor.APAGADO:
        return None
    if config.proveedor in (CLAUDE, GEMINI):
        return config.proveedor if tiene_clave(config.proveedor) else None
    primero = preferido_automatico()
    for p in (primero, GEMINI if primero == CLAUDE else CLAUDE):
        if tiene_clave(p):
            return p
    return None


def hay_ia():
    return proveedor_activo() is not None


def nombre_activo():
    p = proveedor_activo()
    return NOMBRES.get(p, "")


def modelo_de(proveedor, config=None):
    config = config or configuracion()
    if proveedor == CLAUDE:
        return (config.modelo_claude or MODELO_CLAUDE_DEFECTO).strip()
    return (config.modelo_gemini or MODELO_GEMINI_DEFECTO).strip()


def consultar(sistema, contenido, error_rechazo="La IA no pudo responder.", max_tokens=16000, proveedor=None):
    """Envía un prompt de sistema y un texto al proveedor configurado. Devuelve (texto, error)."""
    config = configuracion()
    proveedor = proveedor or proveedor_activo(config)
    if not proveedor:
        return "", "La inteligencia artificial no está configurada en esta plataforma."
    if not tiene_clave(proveedor):
        return "", (f"El servidor no tiene la clave {VARIABLES[proveedor]}. Revise en Render que esté en este mismo "
                    "servicio, con ese nombre exacto, y que después de guardarla se haya hecho «Deploy».")
    contenido = limpiar(contenido)
    modelo = modelo_de(proveedor, config)
    if proveedor == CLAUDE:
        return _claude(modelo, sistema, contenido, error_rechazo, max_tokens)
    return _gemini(modelo, sistema, contenido, error_rechazo, max_tokens)


def _claude(modelo, sistema, contenido, error_rechazo, max_tokens):
    try:
        import anthropic
    except ImportError:
        return "", "Falta instalar la librería «anthropic» en el servidor."
    client = anthropic.Anthropic(api_key=clave(CLAUDE), timeout=float(TIEMPO_MAXIMO))
    extra = {}
    if modelo.startswith(_CLAUDE_CON_RESPALDO):
        # Si el modelo declina una solicitud legítima, el servidor de Anthropic la reintenta con otro modelo.
        extra = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
    try:
        respuesta = client.beta.messages.create(
            model=modelo, max_tokens=max_tokens, output_config={"effort": "low"}, system=sistema,
            messages=[{"role": "user", "content": contenido}], **extra)
    except anthropic.AuthenticationError:
        return "", "La clave de Claude no es válida. Revise ANTHROPIC_API_KEY en el servidor."
    except anthropic.PermissionDeniedError:
        return "", "La clave de Claude no tiene permiso para usar ese modelo."
    except anthropic.NotFoundError:
        return "", f"Claude no reconoce el modelo «{modelo}». Elija otro en Plataforma › Inteligencia artificial."
    except anthropic.RateLimitError:
        return "", "La IA está con mucha demanda o se agotó el saldo. Intente de nuevo en unos minutos."
    except anthropic.APIConnectionError:
        return "", "No se pudo conectar con el servicio de IA."
    except anthropic.APIStatusError as e:
        log.warning("Error de la API de Claude: %s", e)
        return "", "El servicio de IA respondió con un error. Intente más tarde."
    if respuesta.stop_reason == "refusal":
        return "", error_rechazo
    return "\n".join(b.text for b in respuesta.content if b.type == "text").strip(), ""


def _gemini(modelo, sistema, contenido, error_rechazo, max_tokens):
    try:
        from google import genai
        from google.genai import errors, types
    except ImportError:
        return "", "Falta instalar la librería «google-genai» en el servidor."
    client = genai.Client(api_key=clave(GEMINI),
                          http_options=types.HttpOptions(timeout=TIEMPO_MAXIMO * 1000))
    try:
        respuesta = client.models.generate_content(
            model=modelo, contents=contenido,
            config=types.GenerateContentConfig(system_instruction=sistema, max_output_tokens=max_tokens))
    except errors.ClientError as e:
        if e.code in (401, 403) or "API_KEY" in str(e):
            return "", "La clave de Gemini no es válida. Revise GEMINI_API_KEY en el servidor."
        if e.code == 404:
            return "", f"Gemini no reconoce el modelo «{modelo}». Elija otro en Plataforma › Inteligencia artificial."
        if e.code == 429:
            return "", "Se alcanzó el límite de uso de Gemini (el nivel gratuito tiene un tope diario). Intente más tarde."
        log.warning("Error de la API de Gemini: %s", e)
        return "", "El servicio de IA no aceptó la solicitud. Intente más tarde."
    except errors.APIError as e:
        log.warning("Error de la API de Gemini: %s", e)
        return "", "El servicio de IA respondió con un error. Intente más tarde."
    except Exception as e:  # noqa: BLE001  (errores de red de la librería: timeouts, DNS, conexión)
        log.warning("No se pudo conectar con Gemini: %s", e)
        return "", "No se pudo conectar con el servicio de IA."
    if getattr(respuesta.prompt_feedback, "block_reason", None):
        return "", error_rechazo
    candidatos = respuesta.candidates or []
    if candidatos and str(getattr(candidatos[0].finish_reason, "name", "")) in (
            "SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII", "RECITATION"):
        return "", error_rechazo
    try:
        texto = respuesta.text or ""
    except ValueError:
        texto = ""
    if not texto.strip():
        return "", error_rechazo
    return texto.strip(), ""


def probar(proveedor):
    """Prueba la conexión con una pregunta mínima. Devuelve (texto, error)."""
    return consultar("Responde en español de Chile, en una sola línea.",
                     "Escribe exactamente: «Conexión correcta con Pupitre.»", "La IA no respondió la prueba.",
                     max_tokens=2000, proveedor=proveedor)
