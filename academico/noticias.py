"""Banner de noticias del inicio: titulares públicos del Mineduc y de Comunidad Escolar.

Se leen los canales RSS públicos de cada sitio, se guardan en caché una hora y solo se muestran el titular, la
fecha y el enlace a la nota original. Si una fuente no responde, el inicio sigue funcionando: el banner muestra
los enlaces a los sitios en vez de los titulares, y se vuelve a intentar a los 15 minutos.

Cada fuente tiene un canal de respaldo (Google Noticias, filtrado por el sitio oficial) para cuando el sitio
rechaza la conexión desde el servidor (bloqueo de robots, certificado incompleto, etc.).

Las fuentes se pueden cambiar con la variable de entorno NOTICIAS_FUENTES («nombre|url_rss|url_sitio;...»).

Propiedad de Javier Álvarez Flores.
"""
import html
import logging
import os
import re
import urllib.request
from email.utils import parsedate_to_datetime
from datetime import datetime
from xml.etree import ElementTree

from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.shortcuts import render

log = logging.getLogger(__name__)

def _google(sitio):
    return f"https://news.google.com/rss/search?q=site:{sitio}&hl=es-419&gl=CL&ceid=CL:es-419"


# código: (nombre, [canales en orden de preferencia], página de noticias)
FUENTES = {
    "MINEDUC": ("Mineduc", ["https://www.mineduc.cl/feed/", _google("mineduc.cl")], "https://www.mineduc.cl/noticias/"),
    "COMUNIDAD": ("Comunidad Escolar", ["https://www.comunidadescolar.cl/feed/", _google("comunidadescolar.cl")],
                  "https://www.comunidadescolar.cl/"),
}
# Navegador común: algunos sitios de gobierno rechazan agentes desconocidos.
AGENTE = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
          "Chrome/131.0 Safari/537.36 Pupitre/1.0")
POR_OPCION = {"AMBAS": ("MINEDUC", "COMUNIDAD"), "MINEDUC": ("MINEDUC",), "COMUNIDAD": ("COMUNIDAD",), "NINGUNA": ()}
DURACION_OK = 60 * 60
DURACION_ERROR = 15 * 60
MAX_BYTES = 2 * 1024 * 1024
POR_FUENTE = 6


def _fuentes():
    """Fuentes configuradas. NOTICIAS_FUENTES reemplaza las de Mineduc/Comunidad Escolar si está definida."""
    extra = os.environ.get("NOTICIAS_FUENTES", "").strip()
    if not extra:
        return FUENTES
    fuentes = {}
    for i, parte in enumerate(p for p in extra.split(";") if p.strip()):
        nombre, rss, sitio = (list(map(str.strip, parte.split("|"))) + ["", ""])[:3]
        if rss.startswith("https://"):
            fuentes[f"F{i}"] = (nombre or rss, [rss], sitio or rss)
    return fuentes or FUENTES


def _contexto_ssl():
    import ssl
    try:
        import certifi  # certificados actualizados (viene con las dependencias de la plataforma)
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def _descargar(url):
    pedido = urllib.request.Request(url, headers={
        "User-Agent": AGENTE, "Accept-Language": "es-CL,es;q=0.9",
        "Accept": "application/rss+xml, application/atom+xml, application/xml;q=0.9, text/xml;q=0.9, */*;q=0.8"})
    with urllib.request.urlopen(pedido, timeout=6, context=_contexto_ssl()) as r:
        return r.read(MAX_BYTES + 1)[:MAX_BYTES]


def _texto(nodo, *nombres):
    for n in nombres:
        hallado = nodo.find(n)
        if hallado is not None and (hallado.text or hallado.get("href")):
            return (hallado.text or hallado.get("href") or "").strip()
    return ""


def _fecha(texto):
    if not texto:
        return None
    try:
        return parsedate_to_datetime(texto)  # RSS
    except (TypeError, ValueError):
        pass
    try:
        return datetime.fromisoformat(texto.replace("Z", "+00:00"))  # Atom
    except ValueError:
        return None


def leer_canal(contenido, fuente):
    """Titulares de un canal RSS 2.0 o Atom."""
    raiz = ElementTree.fromstring(contenido)
    atom = "{http://www.w3.org/2005/Atom}"
    items = raiz.findall("./channel/item") or raiz.findall(f"{atom}entry")
    noticias = []
    for it in items[:POR_FUENTE]:
        titulo = _texto(it, "title", f"{atom}title")
        enlace = _texto(it, "link", f"{atom}link")
        titulo = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", html.unescape(titulo))).strip()
        medio = _texto(it, "source")
        if medio and titulo.endswith(f" - {medio}"):  # Google Noticias agrega « - Medio» al titular
            titulo = titulo[: -len(medio) - 3].strip()
        if not titulo or not enlace.startswith(("https://", "http://")):
            continue
        noticias.append({"titulo": titulo, "url": enlace, "fuente": fuente,
                         "fecha": _fecha(_texto(it, "pubDate", f"{atom}updated", f"{atom}published"))})
    return noticias


def titulares(codigo):
    """Titulares de una fuente, desde la caché o el sitio (o su respaldo). Lista vacía si nada responde."""
    nombre, canales, _ = _fuentes()[codigo]
    clave = f"noticias:{codigo}:{canales[0]}"
    guardado = cache.get(clave)
    if guardado is not None:
        return guardado
    errores = []
    for url in canales:
        try:
            noticias = leer_canal(_descargar(url), nombre)
        except Exception as e:  # red caída, sitio bloqueado, certificado o XML inválido: se prueba el respaldo
            errores.append(f"{url.split('/')[2]}: {type(e).__name__}: {e}"[:200])
            continue
        if noticias:
            cache.set(clave, noticias, DURACION_OK)
            if errores:
                log.warning("Noticias de %s desde el respaldo. Falló: %s", nombre, " | ".join(errores))
            cache.set(f"noticias:error:{codigo}", "", DURACION_OK)
            return noticias
        errores.append(f"{url.split('/')[2]}: canal sin titulares")
    log.warning("No se pudieron leer las noticias de %s: %s", nombre, " | ".join(errores))
    cache.set(f"noticias:error:{codigo}", " | ".join(errores), DURACION_OK)
    cache.set(clave, [], DURACION_ERROR)
    return []


def codigos_de(est):
    opcion = getattr(est, "noticias", "AMBAS") or "AMBAS"
    fuentes = _fuentes()
    if fuentes is not FUENTES:  # fuentes propias de la instalación
        return list(fuentes) if opcion != "NINGUNA" else []
    return list(POR_OPCION.get(opcion, ()))


@login_required
def banner(request):
    """Fragmento HTML del banner (el inicio lo pide aparte, así una fuente lenta no demora la página)."""
    from .models import Establecimiento

    est = getattr(request, "establecimiento", None) or Establecimiento.actual()
    codigos = codigos_de(est)
    fuentes = _fuentes()
    noticias = []
    for c in codigos:
        noticias += titulares(c)
    sin_fecha = datetime.min
    noticias.sort(key=lambda n: n["fecha"].replace(tzinfo=None) if n["fecha"] else sin_fecha, reverse=True)
    from .tareas import puede
    detalle = []
    if not noticias and puede(request.user, "configuracion", est if est.pk else None):
        detalle = [f"{fuentes[c][0]}: {cache.get(f'noticias:error:{c}') or 'sin datos'}" for c in codigos]
    return render(request, "academico/_noticias.html", {
        "noticias": noticias[:10], "sitios": [(fuentes[c][0], fuentes[c][2]) for c in codigos], "detalle": detalle})
