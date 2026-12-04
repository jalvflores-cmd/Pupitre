"""Fija el establecimiento con que trabaja cada petición y controla los módulos activos."""
from django.shortcuts import redirect, render

from . import herramientas, tenencia

# Rutas permitidas al superadministrador sin haber elegido un establecimiento
LIBRES_SUPERADMIN = ("/verificacion/", "/sesion/", "/privacidad/", "/plataforma/", "/cuentas/", "/demo/", "/red/", "/personal/", "/asistente/", "/static/", "/salir/", "/ingresar/", "/clave/", "/admin/", "/logo.png", "/portada.jpg")
def es_superadmin(user):
    perfil = getattr(user, "perfil", None) if user.is_authenticated else None
    return bool(perfil and perfil.rol == "SUPERADMIN")


def perfil_de_sostenedor(user):
    perfil = getattr(user, "perfil", None) if user.is_authenticated else None
    return perfil if perfil and perfil.de_sostenedor else None


def establecimiento_de(request):
    from .models import Establecimiento

    user = request.user
    if not user.is_authenticated:
        return None
    if es_superadmin(user):
        pk = request.session.get("establecimiento_id")
        return Establecimiento.objects.filter(pk=pk).first() if pk else None
    perfil = getattr(user, "perfil", None)
    if perfil and perfil.de_sostenedor:  # elige entre los establecimientos de su sostenedor
        propios = Establecimiento.objects.filter(sostenedor_id=perfil.sostenedor_id)
        pk = request.session.get("establecimiento_id")
        est = propios.filter(pk=pk).first() if pk else None
        if est is None and propios.count() == 1:
            est = propios.first()
        return est
    if perfil and perfil.establecimiento_id:
        return perfil.establecimiento
    return Establecimiento.objects.order_by("pk").first()


class EstablecimientoMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        from django.conf import settings
        demo = request.session.get("demo_herramienta") if settings.MODO_DEMO and hasattr(request, "session") else None
        token_demo = herramientas.fijar_demo(demo)
        try:
            return self._atender(request)
        finally:
            herramientas.restaurar_demo(token_demo)

    def _atender(self, request):
        est = establecimiento_de(request)
        request.establecimiento = est
        ruta = request.path
        if request.user.is_authenticated:
            from .demo import RUTAS_BLOQUEADAS
            if request.session.get("demo") and ruta.startswith(RUTAS_BLOQUEADAS):
                return render(request, "academico/aviso.html", {
                    "titulo": "No disponible en la demostración",
                    "texto": "Esta sección no está disponible en la versión de demostración."}, status=403)
            if es_superadmin(request.user) and est is None and not ruta.startswith(LIBRES_SUPERADMIN):
                return redirect("plataforma")
            perfil_sost = perfil_de_sostenedor(request.user)
            if perfil_sost and not perfil_sost.sostenedor.activo and not ruta.startswith(("/salir/", "/static/")):
                return render(request, "academico/aviso.html", {
                    "titulo": "Sostenedor desactivado",
                    "texto": "El acceso de este sostenedor está suspendido. Contacte al administrador de la plataforma."},
                    status=403)
            if est is None and perfil_sost and not ruta.startswith(LIBRES_SUPERADMIN):
                return redirect("red")
            if est is not None and not est.activo and not es_superadmin(request.user) \
                    and not ruta.startswith(("/salir/", "/static/")):
                return render(request, "academico/aviso.html", {
                    "titulo": "Establecimiento desactivado",
                    "texto": "El acceso de este establecimiento está suspendido. Contacte al administrador de la plataforma."},
                    status=403)
            if est is not None:
                modulos = herramientas.modulos_de_ruta(ruta)
                if modulos and not est.tiene_alguno(modulos):
                    nombre = herramientas.HERRAMIENTAS[herramientas.HERRAMIENTA_DE_MODULO[modulos[0]]]["nombre"]
                    return render(request, "academico/aviso.html", {
                        "titulo": "Herramienta no habilitada",
                        "texto": f"La herramienta «{nombre}» no está activa para su establecimiento."}, status=403)
                from .tareas import es_docente, puede, tarea_de_ruta
                tarea, de_docente = tarea_de_ruta(ruta)
                if tarea and not puede(request.user, tarea, est) and not (de_docente and es_docente(request.user)):
                    return render(request, "academico/aviso.html", {
                        "titulo": "Sin acceso a esta sección",
                        "texto": "Su cargo no tiene habilitada esta tarea. Consulte a la administración del establecimiento."},
                        status=403)
        token = tenencia.fijar(est)
        token_usuario = tenencia._usuario.set(request.user if request.user.is_authenticated else None)
        try:
            return self.get_response(request)
        finally:
            tenencia._usuario.reset(token_usuario)
            tenencia.restaurar(token)


class LimiteSubidaMiddleware:
    """Rechaza de entrada los envíos más grandes que PUPITRE_MAX_SUBIDA_MB (50 MB por defecto): un archivo enorme se
    leería entero en memoria y podría botar el servidor."""

    def __init__(self, get_response):
        from django.conf import settings
        self.get_response = get_response
        self.maximo = settings.PUPITRE_MAX_SUBIDA_MB * 1024 * 1024

    def __call__(self, request):
        try:
            largo = int(request.META.get("CONTENT_LENGTH") or 0)
        except ValueError:
            largo = 0
        if largo > self.maximo:
            from django.http import HttpResponse
            mb = self.maximo // (1024 * 1024)
            return HttpResponse(
                f"<!doctype html><meta charset=utf-8><title>Archivo demasiado grande</title>"
                f"<p style='font-family:sans-serif;margin:2rem'>El archivo supera el máximo de {mb} MB. "
                f"Redúzcalo (por ejemplo, comprimiendo el PDF) e inténtelo de nuevo. <a href='javascript:history.back()'>Volver</a></p>",
                status=413)
        return self.get_response(request)
