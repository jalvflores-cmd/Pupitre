"""Enlaces de demostración por tipo de establecimiento.

Cada enlace (/demo/<tipo>/) muestra UN establecimiento ficticio y deja entrar con sus cuentas de prueba, sin
contraseña y sin pasar por la pantalla de ingreso. Nunca se puede entrar como superadministrador ni a otro
establecimiento: solo a los usuarios listados aquí, y solo si pertenecen al establecimiento del enlace.
Funciona únicamente con MODO_DEMO=true.
"""
from django.conf import settings
from django.contrib.auth import login, logout
from django.contrib.auth.models import User
from django.http import Http404
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST


def _equipo_liceo(sx, especialidad=(), profesor_jefe="Profesor(a) jefe"):
    """Cargos de un liceo demo: los mismos de la escuela básica, sin educador(a) de párvulos."""
    return [(f"director.{sx}", "Director(a)"), (f"utp.{sx}", "Jefe(a) de UTP"), (f"profe.{sx}", profesor_jefe),
            (f"profe.edfisica.{sx}", "Profesor(a) de asignatura"), *especialidad,
            (f"inspector.{sx}", "Inspector(a) general"), (f"convivencia.{sx}", "Encargado(a) de convivencia"),
            (f"orientador.{sx}", "Orientador(a)"), (f"dupla.{sx}", "Equipo psicosocial"),
            (f"coord.pie.{sx}", "Coordinador(a) PIE"), (f"encargado.sep.{sx}", "Encargado(a) SEP"),
            (f"coord.ciclo.{sx}", "Coordinador(a) de ciclo"), (f"secretaria.{sx}", "Secretaría"),
            (f"admin.{sx}", "Administrador(a) del establecimiento")]


# slug -> datos del enlace. «establecimiento» es el nombre exacto creado por `datos_demo`;
# None = demo del nivel sostenedor (red de establecimientos).
DEMOS = {
    "basica": {
        "titulo": "Escuela de Educación Básica", "establecimiento": "Escuela Gabriela Mistral",
        "descripcion": "Escuela urbana con Educación Parvularia y Básica (NT1 a 8° básico), PIE, SEP y convivencia escolar.",
        "destacados": ["Libro de clases digital: asistencia, leccionario y planificación con OA", "Notas, informes de calificaciones, actas y certificados en PDF", "Convivencia escolar, entrevistas y protocolos", "PIE, SEP, ensayos SIMCE y alertas de bajo rendimiento"],
        "usuarios": [
            ("director", "Director(a)"), ("utp", "Jefe(a) de UTP"), ("profe.lenguaje", "Profesor(a) jefe"),
            ("profe.historia", "Profesor(a) de asignatura"), ("profe.parvularia", "Educador(a) de párvulos"),
            ("inspector", "Inspector(a) general"), ("convivencia", "Encargado(a) de convivencia"),
            ("orientador", "Orientador(a)"), ("dupla", "Equipo psicosocial"), ("coord.pie", "Coordinador(a) PIE"),
            ("encargado.sep", "Encargado(a) SEP"), ("coord.ciclo", "Coordinador(a) de ciclo"),
            ("secretaria", "Secretaría"), ("inventario", "Encargado(a) de inventario"),
            ("admin.escuela", "Administrador(a) del establecimiento"),
            ("sostenedor", "Sostenedor(a)")],
    },
    "rural": {
        "titulo": "Escuela rural multigrado", "establecimiento": "Escuela Rural Los Maitenes",
        "descripcion": "Escuela rural pequeña con cursos combinados y profesor(a) encargado(a) que también hace clases.",
        "destacados": ["Cursos combinados (multigrado) en una sola clase", "Profesor(a) encargado(a) que dirige y también hace clases", "Libro de clases digital y OA actualizados por nivel", "Notas, informes y actas por cada nivel del combinado"],
        "usuarios": [
            ("rural.encargado", "Profesor(a) encargado(a)"), ("rural.profesora", "Profesora (1°-2°-3° combinado)"),
            ("rural.profesor", "Profesor de asignaturas"), ("rural.parvularia", "Educadora de párvulos"),
            ("rural.pie", "Educadora diferencial (PIE)")],
    },
    "unidocente": {
        "titulo": "Escuela rural unidocente", "establecimiento": "Escuela Rural Unidocente Las Quilas",
        "descripcion": "Una sola profesora encargada atiende de 1° a 6° básico en una sala: dirige la escuela y "
                       "dicta todas las asignaturas con clases multigrado.",
        "destacados": ["Una sola docente dirige la escuela y hace todas las clases", "Sala única de 1° a 6° básico con clases multigrado",
                       "Una sola asistencia y una sola firma para todos los niveles", "Notas, actas y certificados por cada nivel"],
        "usuarios": [("unidocente.encargada", "Profesora encargada (única docente)")],
    },
    "cientifico-humanista": {
        "titulo": "Liceo Científico-Humanista", "establecimiento": "Liceo Los Coigües",
        "descripcion": "Liceo de Enseñanza Media Científico-Humanista (I a IV medio) con plan diferenciado.",
        "destacados": ["Plan de estudios oficial de I a IV medio", "Plan diferenciado con electivos", "Libro de clases digital, notas e informes", "Resultados SIMCE y PAES"],
        "usuarios": _equipo_liceo("hc"),
    },
    "tecnico-profesional": {
        "titulo": "Liceo Técnico-Profesional", "establecimiento": "Liceo Industrial y Comercial Las Araucarias",
        "descripcion": "Liceo Técnico-Profesional con especialidades y módulos de formación diferenciada.",
        "destacados": ["Especialidades y módulos de la formación diferenciada", "Actas de IV medio TP", "Libro de clases digital, notas e informes", "Horarios por curso y por profesor"],
        "usuarios": _equipo_liceo("tp", especialidad=[("profe.admin.tp", "Profesor(a) de especialidad: Administración"),
                                                       ("profe.mecanica.tp", "Profesor(a) de especialidad: Mecánica Automotriz")]),
    },
    "polivalente": {
        "titulo": "Liceo Polivalente", "establecimiento": "Liceo Polivalente Río Ñuble",
        "descripcion": "Liceo con formación Científico-Humanista y Técnico-Profesional en el mismo establecimiento.",
        "destacados": ["Cursos HC y TP en el mismo establecimiento", "Plan de estudios oficial por modalidad", "Libro de clases digital, notas e informes", "Convivencia escolar y apoyo a estudiantes"],
        "usuarios": _equipo_liceo("poli", especialidad=[("profe.gastronomia.poli",
                                                         "Profesor(a) de especialidad: Gastronomía")]),
    },
    "epja": {
        "titulo": "Educación de personas jóvenes y adultas (EPJA)", "establecimiento": "Liceo Polivalente Río Ñuble",
        "descripcion": "Modalidad EPJA activa: cursos vespertinos con su plan de estudios (Ord. 4369 / DS 136/2025).",
        "destacados": ["Cursos vespertinos con plan EPJA vigente", "OA de las Bases Curriculares EPJA", "Libro de clases digital EPJA", "Notas e informes por nivel"],
        "usuarios": _equipo_liceo("poli", profesor_jefe="Profesor(a) jefe (también EPJA)"),
    },
    "sostenedor": {
        "titulo": "Sostenedor con varios establecimientos", "establecimiento": None,
        "descripcion": "Vista del sostenedor: personal, planes y resultados de toda su red de establecimientos.",
        "destacados": ["Todos los establecimientos de la red en un solo lugar", "Personal y dotación del sostenedor", "Planes territoriales y alineamiento de PME", "Resultados comparados entre establecimientos"],
        "usuarios": [("sostenedor.red", "Sostenedor(a)"), ("admin.red", "Administrador(a) del sostenedor")],
    },
}

# En una sesión de demostración no se puede cambiar la contraseña ni entrar al panel técnico de Django.
RUTAS_BLOQUEADAS = ("/clave/", "/admin/")


def _demo(slug):
    if not settings.MODO_DEMO or slug not in DEMOS:
        raise Http404
    return DEMOS[slug]


def _establecimiento(demo):
    from .models import Establecimiento

    if demo["establecimiento"] is None:
        return None
    return Establecimiento.objects.filter(nombre=demo["establecimiento"]).first()


def usuario_permitido(demo, username):
    """La cuenta de prueba, solo si está en la lista del enlace, activa, y es del establecimiento del enlace."""
    from .models import Establecimiento, Perfil

    if username not in dict(demo["usuarios"]):
        return None
    user = User.objects.filter(username=username, is_active=True).select_related("perfil").first()
    perfil = getattr(user, "perfil", None) if user else None
    if perfil is None or perfil.rol == Perfil.Rol.SUPERADMIN or user.is_superuser:
        return None
    if demo["establecimiento"] is None:
        return user if perfil.de_sostenedor else None
    if perfil.de_sostenedor:
        return None
    propio = perfil.establecimiento or Establecimiento.objects.order_by("pk").first()
    return user if propio and propio.nombre == demo["establecimiento"] else None


def vitrina(request):
    """Página pública con todos los enlaces de demostración (para compartir una sola dirección)."""
    if not settings.MODO_DEMO:
        raise Http404
    tipos = []
    for slug, demo in DEMOS.items():
        disponible = demo["establecimiento"] is None or _establecimiento(demo) is not None
        tipos.append({"slug": slug, "disponible": disponible, **demo})
    from .herramientas import HERRAMIENTAS
    return render(request, "academico/demo_vitrina.html", {
        "tipos": tipos, "herramientas": [{"codigo": c, **d} for c, d in HERRAMIENTAS.items()],
        "demo_herramientas": SLUG_HERRAMIENTAS})


# Demostración de una sola herramienta: se abre en este establecimiento mostrando solo esa herramienta.
SLUG_HERRAMIENTAS = "basica"


def _herramienta(valor):
    from .herramientas import HERRAMIENTAS
    return valor if valor in HERRAMIENTAS else None


def pagina(request, slug):
    demo = _demo(slug)
    est = _establecimiento(demo)
    disponible = demo["establecimiento"] is None or est is not None
    cuentas = [(u, cargo) for u, cargo in demo["usuarios"] if disponible and usuario_permitido(demo, u)]
    from .context_processors import _marca

    marca = _marca(est) if est is not None else {}
    from .herramientas import HERRAMIENTAS
    herramienta = _herramienta(request.GET.get("herramienta")) if demo["establecimiento"] else None
    return render(request, "academico/demo.html", {
        **marca, "demo": demo, "slug": slug, "cuentas": cuentas, "est_demo": est,
        "herramienta": herramienta, "herramienta_datos": HERRAMIENTAS.get(herramienta),
        "actual": request.user.username if request.user.is_authenticated else ""})


@require_POST
def entrar(request, slug):
    demo = _demo(slug)
    user = usuario_permitido(demo, request.POST.get("usuario", ""))
    if user is None:
        return redirect("demo", slug=slug)
    if request.user.is_authenticated:
        logout(request)
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    request.session["demo"] = slug
    herramienta = _herramienta(request.POST.get("herramienta")) if demo["establecimiento"] else None
    if herramienta:
        request.session["demo_herramienta"] = herramienta
    else:
        request.session.pop("demo_herramienta", None)
    return redirect("inicio")


def contexto(request):
    """Datos para la barra «Demostración · cambiar de cargo» (solo en sesiones abiertas desde un enlace)."""
    if not settings.MODO_DEMO or not hasattr(request, "session"):
        return {}
    slug = request.session.get("demo")
    if slug not in DEMOS:
        return {}
    from .herramientas import HERRAMIENTAS
    herramienta = _herramienta(request.session.get("demo_herramienta"))
    titulo = DEMOS[slug]["titulo"]
    if herramienta:
        titulo = f"{HERRAMIENTAS[herramienta]['nombre']} ({titulo})"
    return {"demo_slug": slug, "demo_titulo": titulo, "demo_herramienta": herramienta or ""}


# ------------------------------------------------------------------ entrada a la demostración
# El enlace que se comparte siempre abre el inicio de la demostración (la vitrina /demo/), aunque la persona ya
# la haya recorrido antes, y nadie llega por accidente a la pantalla de ingreso (que es la del superadministrador).

def _viene_de_fuera(request):
    """La persona abrió el enlace (WhatsApp, correo, barra de direcciones, marcador), no navegó dentro del sitio."""
    sitio = request.headers.get("Sec-Fetch-Site")
    if sitio:
        return sitio in ("none", "cross-site")
    referer = request.headers.get("Referer", "")
    if not referer:  # navegador antiguo sin datos: no se cierra la sesión por si acaso
        return False
    from urllib.parse import urlsplit
    return urlsplit(referer).netloc != request.get_host()


class EntradaDemoMiddleware:
    """Solo con MODO_DEMO (nunca en el sitio de producción, donde MODO_DEMO queda siempre apagado)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not settings.MODO_DEMO:
            return self.get_response(request)
        from django.urls import reverse

        ruta, vitrina = request.path, reverse("demo_vitrina")
        if request.method == "GET" and (ruta == "/" or ruta.startswith(vitrina)) and not ruta.endswith("/entrar/"):
            if request.session.get("demo") and _viene_de_fuera(request):
                # Volvió a abrir el enlace: empieza de nuevo en el inicio, no donde quedó la vez anterior.
                logout(request)
                return redirect(vitrina if ruta == "/" else request.get_full_path())
            if ruta == "/" and not request.user.is_authenticated:
                return redirect(vitrina)
        respuesta = self.get_response(request)
        # Sesión vencida, «Cerrar sesión» o página que pide ingresar: a la demostración, no al ingreso.
        ingreso = reverse("login")
        if (respuesta.status_code in (301, 302) and not request.user.is_authenticated and ruta != ingreso
                and respuesta.get("Location", "").split("?")[0] in (ingreso, request.build_absolute_uri(ingreso))):
            return redirect(vitrina)
        return respuesta
