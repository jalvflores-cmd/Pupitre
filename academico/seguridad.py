"""Seguridad del acceso (Ley 21.719, art. 14 quinquies: medidas adecuadas al riesgo y demostrables).

- Bitácora (RegistroAcceso): ingresos, salidas, intentos fallidos y, por cada petición relevante, quién consultó,
  cambió o descargó información. Las consultas se registran solo en secciones con datos personales o sensibles;
  los cambios (POST) y las descargas, en todas.
- Bloqueo de ingreso: tras 5 intentos fallidos para un usuario (o 20 desde una misma IP) en 15 minutos.
- Verificación en dos pasos (TOTP, RFC 6238) con una aplicación autenticadora (Google Authenticator, Microsoft
  Authenticator, etc.). Obligatoria para el superadministrador y los cargos del sostenedor; para los cargos directivos,
  según la configuración del establecimiento.
- Alertas de accesos inusuales a partir de la bitácora.
"""
import base64
import hashlib
import hmac
import re
import secrets
import struct
import time
from datetime import timedelta
from urllib.parse import quote

from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import signals as auth_signals
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.dispatch import receiver
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .modelos_privacidad import RegistroAcceso

A = RegistroAcceso.Accion

# ----------------------------------------------------------------------------------------------- bitácora

# Secciones cuyas consultas se registran (contienen datos personales de estudiantes o funcionarios).
CONSULTAS_REGISTRADAS = [
    (re.compile(r"^/estudiantes/\d+/"), "Ficha de estudiante"),
    (re.compile(r"^/convivencia/(?!documentos/)"), "Convivencia"),
    (re.compile(r"^/(anotaciones|entrevistas|redes)/"), "Convivencia"),
    (re.compile(r"^/pie/"), "Programa de Integración"),
    (re.compile(r"^/paci/"), "PACI"),
    (re.compile(r"^/informes/pie/"), "Informe PIE"),
    (re.compile(r"^/seguimiento/"), "Seguimiento de estudiantes"),
    (re.compile(r"^/prioritarios/"), "Prioritarios (SEP)"),
    (re.compile(r"^/funcionarios/\d+"), "Ficha de funcionario"),
    (re.compile(r"^/cuentas/\d+"), "Cuenta de funcionario"),
    (re.compile(r"^/proteccion-datos/"), "Protección de datos"),
    (re.compile(r"^/admin/academico/(estudiante|anotacion|entrevista|redapoyo|paci)"), "Panel de administración"),
]
# Categoría de cambios y descargas según el comienzo de la ruta (la más larga que calce).
CATEGORIAS = {
    "/estudiantes/": "Estudiantes", "/convivencia/": "Convivencia", "/anotaciones/": "Convivencia",
    "/entrevistas/": "Convivencia", "/redes/": "Convivencia", "/pie/": "Programa de Integración",
    "/paci/": "PACI", "/informes/pie/": "Informe PIE", "/informes/": "Informes", "/notas/": "Notas",
    "/evaluaciones": "Notas", "/libro/": "Libro de clases", "/clases/": "Libro de clases", "/cursos/": "Cursos",
    "/importar/": "Importación", "/funcionarios/": "Funcionarios", "/cuentas/": "Cuentas de funcionarios",
    "/configuracion/": "Configuración", "/respaldos/": "Respaldos", "/proteccion-datos/": "Protección de datos",
    "/admin/": "Panel de administración", "/asistencia-personal/": "Asistencia del personal",
    "/seguimiento/": "Seguimiento de estudiantes", "/prioritarios/": "Prioritarios (SEP)", "/clave/": "Contraseña",
    "/verificacion/": "Verificación en dos pasos", "/solicitudes/": "Solicitudes de cambio",
    "/plataforma/": "Plataforma", "/personal/": "Gestión de personal", "/ensayos/": "Ensayos",
    "/horarios/": "Horarios", "/alertas/": "Alertas",
    "/documentos/": "Documentos oficiales", "/inventario/": "Inventario",
}
NO_REGISTRAR = ("/static/", "/logo.png", "/portada.jpg", "/ingresar/", "/salir/", "/sesion/", "/asistente/", "/verificacion/",
                "/comentarios/enviar/", "/privacidad/")
RUTAS_ESTUDIANTE = [re.compile(p) for p in (r"^/estudiantes/(\d+)/", r"^/paci/estudiante/(\d+)/",
                                            r"^/informes/pie/estudiante/(\d+)/", r"^/evaluaciones-atrasadas/\d+/(\d+)/")]


def ip_de(request):
    if not settings.MODO_LOCAL and getattr(settings, "SECURE_PROXY_SSL_HEADER", None):
        reenviada = request.META.get("HTTP_X_FORWARDED_FOR", "")
        if reenviada:
            return reenviada.split(",")[0].strip()[:45]
    return (request.META.get("REMOTE_ADDR") or "")[:45]


def _categoria(ruta):
    mejor = ""
    for prefijo in CATEGORIAS:
        if ruta.startswith(prefijo) and len(prefijo) > len(mejor):
            mejor = prefijo
    return CATEGORIAS.get(mejor, "Otra sección")


def _estudiante_id(request):
    from .models import Estudiante

    candidato = None
    for patron in RUTAS_ESTUDIANTE:
        m = patron.match(request.path)
        if m:
            candidato = m.group(1)
            break
    if candidato is None:
        valor = request.GET.get("estudiante", "")
        candidato = valor if valor.isdigit() else None
    if candidato and Estudiante.todos.filter(pk=int(candidato)).exists():
        return int(candidato)
    return None


def registrar(request, accion, categoria="", detalle="", usuario=None, usuario_nombre=None, estudiante_id=None,
              establecimiento=None):
    """Guarda una línea en la bitácora. Nunca interrumpe la petición si falla."""
    try:
        user = usuario if usuario is not None else getattr(request, "user", None)
        autenticado = bool(user and user.is_authenticated)
        perfil = getattr(user, "perfil", None) if autenticado else None
        est = establecimiento if establecimiento is not None else getattr(request, "establecimiento", None)
        if est is None and perfil is not None and perfil.establecimiento_id:
            est = perfil.establecimiento
        RegistroAcceso.objects.create(
            usuario=user if autenticado else None,
            usuario_nombre=(usuario_nombre if usuario_nombre is not None else (user.get_username() if autenticado else ""))[:150],
            rol=perfil.rol if perfil else "", establecimiento=est if est is not None and est.pk else None,
            accion=accion, categoria=categoria[:60], estudiante_id=estudiante_id,
            ruta=request.get_full_path()[:300] if request is not None else "", ip=ip_de(request) if request is not None else "",
            detalle=detalle[:300])
    except Exception:  # la bitácora no debe botar la plataforma
        import logging
        logging.getLogger(__name__).exception("No se pudo registrar en la bitácora")


def _es_descarga(respuesta):
    disposicion = respuesta.get("Content-Disposition", "")
    tipo = respuesta.get("Content-Type", "")
    return "attachment" in disposicion or tipo.startswith(("application/pdf", "application/vnd.openxmlformats",
                                                            "application/vnd.ms-excel", "application/zip",
                                                            "text/csv"))


def _nombre_archivo(respuesta):
    m = re.search(r'filename\*?=(?:UTF-8\'\')?"?([^";]+)', respuesta.get("Content-Disposition", ""))
    return m.group(1) if m else ""


class AuditoriaMiddleware:
    """Registra consultas de datos personales, cambios, descargas y accesos denegados."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        respuesta = self.get_response(request)
        try:
            self._registrar(request, respuesta)
        except Exception:
            pass
        return respuesta

    def _registrar(self, request, respuesta):
        user = getattr(request, "user", None)
        ruta = request.path
        if not user or not user.is_authenticated or ruta.startswith(NO_REGISTRAR) or request.method == "HEAD":
            return
        estado = respuesta.status_code
        if estado == 403:
            registrar(request, A.DENEGADO, _categoria(ruta), estudiante_id=_estudiante_id(request))
            return
        if estado >= 400:
            return
        if request.method == "POST":
            texto = (ruta + " " + request.POST.get("accion", "")).lower()
            if "eliminar" in texto or "borrar" in texto:
                accion = A.ELIMINAR
            elif "nuev" in texto or "crear" in texto or "importar" in texto:
                accion = A.CREAR
            else:
                accion = A.EDITAR
            if _es_descarga(respuesta):
                accion = A.EXPORTAR
            registrar(request, accion, _categoria(ruta), _nombre_archivo(respuesta) or request.POST.get("accion", ""),
                      estudiante_id=_estudiante_id(request))
            return
        if request.method != "GET" or estado >= 300:
            return
        if _es_descarga(respuesta):
            registrar(request, A.EXPORTAR, _categoria(ruta), _nombre_archivo(respuesta),
                      estudiante_id=_estudiante_id(request))
            return
        for patron, categoria in CONSULTAS_REGISTRADAS:
            if patron.match(ruta):
                registrar(request, A.VER, categoria, estudiante_id=_estudiante_id(request))
                return


@receiver(auth_signals.user_logged_in)
def _al_ingresar(sender, request, user, **kwargs):
    if request is not None:
        registrar(request, A.INGRESO, "Sesión", usuario=user,
                  detalle="Demostración" if request.session.get("demo") else "")


@receiver(auth_signals.user_logged_out)
def _al_salir(sender, request, user, **kwargs):
    if request is not None and user is not None:
        registrar(request, A.SALIDA, "Sesión", usuario=user)


@receiver(auth_signals.user_login_failed)
def _al_fallar(sender, credentials, request=None, **kwargs):
    if request is not None:
        nombre = (credentials or {}).get("username", "")
        registrar(request, A.INGRESO_FALLIDO, "Sesión", usuario_nombre=nombre, establecimiento=_est_de_cuenta(nombre))


def _est_de_cuenta(nombre):
    """Establecimiento de una cuenta (para que Dirección vea los intentos fallidos contra sus usuarios)."""
    from .models import Perfil
    perfil = Perfil.objects.filter(usuario__username__iexact=nombre).select_related("establecimiento").first() if nombre else None
    return perfil.establecimiento if perfil and perfil.establecimiento_id else None


# ----------------------------------------------------------------------------------------------- bloqueo

MAX_FALLOS_USUARIO = 5
MAX_FALLOS_IP = 20
VENTANA_MINUTOS = 15


def bloqueado(usuario_nombre, ip):
    """Minutos de espera si el usuario o la IP superaron los intentos fallidos permitidos (0 si no)."""
    desde = timezone.now() - timedelta(minutes=VENTANA_MINUTOS)
    fallos = RegistroAcceso.objects.filter(accion=A.INGRESO_FALLIDO, fecha__gte=desde)
    if usuario_nombre:
        exito = (RegistroAcceso.objects.filter(accion=A.INGRESO, usuario_nombre__iexact=usuario_nombre,
                                               fecha__gte=desde).order_by("-fecha").values_list("fecha", flat=True)
                 .first())
        propios = fallos.filter(usuario_nombre__iexact=usuario_nombre)
        if exito:
            propios = propios.filter(fecha__gt=exito)
        if propios.count() >= MAX_FALLOS_USUARIO:
            return _espera(propios)
    if ip:
        de_ip = fallos.filter(ip=ip)
        if de_ip.count() >= MAX_FALLOS_IP:
            return _espera(de_ip)
    return 0


def _espera(qs):
    ultimo = qs.order_by("-fecha").values_list("fecha", flat=True).first()
    restante = (ultimo + timedelta(minutes=VENTANA_MINUTOS) - timezone.now()).total_seconds()
    return max(1, int(restante // 60) + 1)


class IngresoSeguro(auth_views.LoginView):
    """Ingreso con bloqueo temporal tras varios intentos fallidos."""

    def post(self, request, *args, **kwargs):
        nombre = request.POST.get("username", "").strip()
        minutos = bloqueado(nombre, ip_de(request))
        if minutos:
            registrar(request, A.BLOQUEO, "Sesión", usuario_nombre=nombre, establecimiento=_est_de_cuenta(nombre))
            form = self.get_form_class()(request)  # sin datos: no intenta autenticar
            return self.render_to_response(self.get_context_data(form=form, bloqueo_minutos=minutos))
        return super().post(request, *args, **kwargs)

    def form_valid(self, form):
        respuesta = super().form_valid(form)
        self.request.session.pop(CLAVE_SESION, None)
        return respuesta


# ----------------------------------------------------------------------------------------------- dos pasos

CLAVE_SESION = "segundo_factor_ok"
PASO = 30
DIGITOS = 6
LIBRES = ("/verificacion/", "/salir/", "/static/", "/logo.png", "/portada.jpg", "/privacidad/", "/sesion/")
ROLES_DIRECTIVOS = ("DIRECTOR", "UTP", "INSPECTOR", "CONVIVENCIA", "ADMIN")
ROLES_SIEMPRE = ("SUPERADMIN", "ADMIN_SOSTENEDOR", "SOSTENEDOR")


def nuevo_secreto():
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def _codigo(secreto, paso):
    relleno = "=" * (-len(secreto) % 8)
    clave = base64.b32decode(secreto.upper() + relleno)
    digest = hmac.new(clave, struct.pack(">Q", paso), hashlib.sha1).digest()
    desfase = digest[-1] & 0x0F
    numero = struct.unpack(">I", digest[desfase:desfase + 4])[0] & 0x7FFFFFFF
    return str(numero % (10 ** DIGITOS)).zfill(DIGITOS)


def codigo_actual(secreto, ahora=None):
    return _codigo(secreto, int((ahora or time.time()) // PASO))


def verificar_totp(secreto, codigo, ultimo_paso=0, ahora=None):
    """Devuelve el paso aceptado (para impedir reutilizar un código) o None. Tolera ±30 segundos."""
    codigo = re.sub(r"\D", "", codigo or "")
    if len(codigo) != DIGITOS or not secreto:
        return None
    actual = int((ahora or time.time()) // PASO)
    for paso in (actual - 1, actual, actual + 1):
        if paso > ultimo_paso and hmac.compare_digest(_codigo(secreto, paso), codigo):
            return paso
    return None


def _hash_respaldo(codigo):
    return hashlib.sha256((settings.SECRET_KEY + "|" + codigo.replace("-", "").lower()).encode()).hexdigest()


def nuevos_codigos_respaldo(n=8):
    codigos = [f"{secrets.token_hex(3)}-{secrets.token_hex(3)}" for _ in range(n)]
    return codigos, [_hash_respaldo(c) for c in codigos]


def usar_codigo_respaldo(perfil, codigo):
    h = _hash_respaldo(codigo.strip())
    if h in (perfil.codigos_respaldo or []):
        perfil.codigos_respaldo = [x for x in perfil.codigos_respaldo if x != h]
        perfil.save(update_fields=["codigos_respaldo"])
        return True
    return False


def exige_segundo_factor(user):
    """¿El cargo de esta persona debe usar verificación en dos pasos?"""
    if not getattr(settings, "SEGUNDO_FACTOR", True) or not user.is_authenticated:
        return False
    perfil = getattr(user, "perfil", None)
    if perfil is None:
        return user.is_superuser
    if perfil.rol in ROLES_SIEMPRE or user.is_superuser:
        return True
    if settings.MODO_DEMO:  # en la versión de prueba solo se exige a quienes administran la plataforma
        return False
    if perfil.rol in ROLES_DIRECTIVOS and perfil.establecimiento_id:
        if getattr(settings, "PRODUCCION", False):  # sitio con colegios reales: siempre obligatoria
            return True
        return bool(perfil.establecimiento.exigir_segundo_factor)
    return False


def uri_autenticador(user, secreto):
    emisor = "Pupitre"
    cuenta = quote(f"{emisor}:{user.get_username()}")
    return f"otpauth://totp/{cuenta}?secret={secreto}&issuer={emisor}&digits={DIGITOS}&period={PASO}"


def qr_svg(texto):
    try:
        import segno
    except ImportError:
        return ""
    return segno.make(texto, error="m").svg_inline(scale=5, dark="#1f2937", light="#ffffff")


class SegundoFactorMiddleware:
    """Tras ingresar con contraseña, pide el código del autenticador (o configurarlo si el cargo lo exige)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = request.user
        if (user.is_authenticated and getattr(settings, "SEGUNDO_FACTOR", True) and not request.session.get("demo")
                and not request.path.startswith(LIBRES) and not request.session.get(CLAVE_SESION)):
            perfil = getattr(user, "perfil", None)
            if perfil is not None and perfil.totp_activo:
                return redirect(f"/verificacion/?next={quote(request.get_full_path())}")
            if exige_segundo_factor(user):
                return redirect("verificacion_configurar")
        return self.get_response(request)


class CodigoForm(forms.Form):
    codigo = forms.CharField(label="Código de 6 dígitos o código de respaldo", max_length=20,
                             widget=forms.TextInput(attrs={"autocomplete": "one-time-code", "inputmode": "numeric",
                                                           "class": "form-control form-control-lg", "autofocus": True}))


def _next_seguro(request):
    destino = request.GET.get("next") or request.POST.get("next") or "/"
    return destino if destino.startswith("/") and not destino.startswith("//") else "/"


@login_required
def verificar(request):
    perfil = getattr(request.user, "perfil", None)
    if perfil is None or not perfil.totp_activo:
        return redirect("verificacion_configurar")
    if request.session.get(CLAVE_SESION):
        return redirect(_next_seguro(request))
    form = CodigoForm(request.POST or None)
    error = ""
    if request.method == "POST" and form.is_valid():
        minutos = bloqueado(request.user.get_username(), "")
        codigo = form.cleaned_data["codigo"]
        paso = None if minutos else verificar_totp(perfil.totp_secreto, codigo, perfil.totp_ultimo_paso)
        if paso is not None:
            perfil.totp_ultimo_paso = paso
            perfil.save(update_fields=["totp_ultimo_paso"])
        if paso is not None or (not minutos and usar_codigo_respaldo(perfil, codigo)):
            request.session[CLAVE_SESION] = True
            registrar(request, A.SEGUNDO_FACTOR, "Sesión",
                      "Código del autenticador" if paso is not None else "Código de respaldo")
            if paso is None:
                messages.warning(request, f"Usó un código de respaldo. Le quedan {len(perfil.codigos_respaldo)}.")
            return redirect(_next_seguro(request))
        registrar(request, A.INGRESO_FALLIDO, "Verificación en dos pasos", usuario_nombre=request.user.get_username())
        error = (f"Demasiados intentos. Espere {minutos} minutos." if minutos
                 else "El código no es válido. Revise que la hora del celular esté correcta.")
    return render(request, "academico/verificacion.html", {"form": form, "error": error, "next": _next_seguro(request)})


@login_required
def configurar(request):
    """Activa la verificación en dos pasos: muestra el QR, confirma un código y entrega códigos de respaldo."""
    perfil = getattr(request.user, "perfil", None)
    if perfil is None or request.session.get("demo"):
        return render(request, "academico/aviso.html", {"titulo": "No disponible",
                                                        "texto": "Esta cuenta no puede configurar la verificación."})
    if perfil.totp_activo and not request.session.get(CLAVE_SESION):
        return redirect("verificacion")
    secreto = request.session.get("totp_nuevo") or nuevo_secreto()
    request.session["totp_nuevo"] = secreto
    form = CodigoForm(request.POST or None)
    error = ""
    if request.method == "POST" and form.is_valid():
        paso = verificar_totp(secreto, form.cleaned_data["codigo"])
        if paso is None:
            error = "El código no coincide. Escanee de nuevo el código QR y escriba el número que aparece ahora."
        else:
            codigos, hashes = nuevos_codigos_respaldo()
            perfil.totp_secreto, perfil.totp_activo, perfil.totp_ultimo_paso = secreto, True, paso
            perfil.codigos_respaldo = hashes
            perfil.save(update_fields=["totp_secreto", "totp_activo", "totp_ultimo_paso", "codigos_respaldo"])
            request.session.pop("totp_nuevo", None)
            request.session[CLAVE_SESION] = True
            registrar(request, A.SEGUNDO_FACTOR, "Verificación en dos pasos", "Activada")
            return render(request, "academico/verificacion_codigos.html", {"codigos": codigos})
    uri = uri_autenticador(request.user, secreto)
    return render(request, "academico/verificacion_configurar.html", {
        "form": form, "error": error, "qr": qr_svg(uri), "secreto": " ".join(secreto[i:i + 4] for i in range(0, len(secreto), 4)),
        "obligatoria": exige_segundo_factor(request.user), "activa": perfil.totp_activo})


@login_required
@require_POST
def desactivar(request):
    """La propia persona la desactiva (solo si su cargo no la exige)."""
    perfil = request.user.perfil
    if exige_segundo_factor(request.user):
        messages.error(request, "Su cargo exige la verificación en dos pasos; no se puede desactivar.")
    else:
        restablecer_segundo_factor(perfil)
        registrar(request, A.SEGUNDO_FACTOR, "Verificación en dos pasos", "Desactivada por la persona")
        messages.success(request, "Verificación en dos pasos desactivada.")
    return redirect("password_change")


def restablecer_segundo_factor(perfil):
    perfil.totp_secreto, perfil.totp_activo, perfil.totp_ultimo_paso, perfil.codigos_respaldo = "", False, 0, []
    perfil.save(update_fields=["totp_secreto", "totp_activo", "totp_ultimo_paso", "codigos_respaldo"])


@login_required
@require_POST
def mantener_sesion(request):
    """El navegador avisa que la persona sigue trabajando (escribe o mueve el mouse) para que no se cierre la sesión."""
    return JsonResponse({"ok": True})


# ----------------------------------------------------------------------------------------------- alertas

def alertas_acceso(est=None, dias=7):
    """Patrones de acceso inusuales en la bitácora: [{nivel, titulo, detalle, usuario}]."""
    from collections import Counter, defaultdict

    desde = timezone.now() - timedelta(days=dias)
    qs = RegistroAcceso.objects.filter(fecha__gte=desde)
    if est is not None and est.pk:
        qs = qs.filter(establecimiento=est)
    alertas = []
    # Muchas fichas de estudiantes distintas consultadas en una hora
    fichas = defaultdict(set)
    for nombre, fecha, est_id in qs.filter(accion=A.VER, estudiante__isnull=False).values_list(
            "usuario_nombre", "fecha", "estudiante_id"):
        fichas[(nombre, timezone.localtime(fecha).strftime("%Y-%m-%d %H"))].add(est_id)
    for (nombre, hora), ids in sorted(fichas.items()):
        if len(ids) >= 40:
            alertas.append({"nivel": "warning", "usuario": nombre,
                            "titulo": f"{nombre} consultó {len(ids)} fichas de estudiantes en una hora",
                            "detalle": f"{hora[8:10]}-{hora[5:7]}-{hora[:4]} entre {hora[11:]}:00 y {hora[11:]}:59"})
    # Muchas descargas en un día
    descargas = Counter((n, timezone.localtime(f).date()) for n, f in
                        qs.filter(accion=A.EXPORTAR).values_list("usuario_nombre", "fecha"))
    for (nombre, dia), n in sorted(descargas.items()):
        if n >= 30:
            alertas.append({"nivel": "warning", "usuario": nombre, "titulo": f"{nombre} descargó {n} archivos en un día",
                            "detalle": f"{dia:%d-%m-%Y}"})
    # Accesos denegados repetidos
    denegados = Counter((n, timezone.localtime(f).date()) for n, f in
                        qs.filter(accion=A.DENEGADO).values_list("usuario_nombre", "fecha"))
    for (nombre, dia), n in sorted(denegados.items()):
        if n >= 10:
            alertas.append({"nivel": "info", "usuario": nombre,
                            "titulo": f"{nombre} intentó {n} veces entrar a secciones sin permiso",
                            "detalle": f"{dia:%d-%m-%Y}"})
    # Bloqueos por contraseñas incorrectas (en la plataforma, sin filtro de establecimiento si la cuenta no existe)
    bloqueos = RegistroAcceso.objects.filter(fecha__gte=desde, accion=A.BLOQUEO)
    if est is not None and est.pk:
        bloqueos = bloqueos.filter(establecimiento=est)
    for nombre, n in Counter(bloqueos.values_list("usuario_nombre", flat=True)).items():
        alertas.append({"nivel": "danger", "usuario": nombre,
                        "titulo": f"La cuenta «{nombre}» fue bloqueada {n} {'vez' if n == 1 else 'veces'} por contraseñas incorrectas",
                        "detalle": "Puede ser un olvido o un intento de adivinar la contraseña."})
    # Ingresos fuera de horario (de 23:00 a 6:00)
    nocturnos = Counter(n for n, f in qs.filter(accion=A.INGRESO).values_list("usuario_nombre", "fecha")
                        if timezone.localtime(f).hour >= 23 or timezone.localtime(f).hour < 6)
    for nombre, n in nocturnos.items():
        if n >= 3:
            alertas.append({"nivel": "info", "usuario": nombre,
                            "titulo": f"{nombre} ingresó {n} veces entre las 23:00 y las 6:00",
                            "detalle": "Revise si corresponde a trabajo habitual."})
    orden = {"danger": 0, "warning": 1, "info": 2}
    return sorted(alertas, key=lambda a: orden[a["nivel"]])

