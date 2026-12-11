"""Funcionarios en la plataforma: cuentas de acceso y uso de las herramientas.

- Superadministrador(a): ve las cuentas de toda la plataforma (todos los establecimientos y sostenedores), edita sus
  fichas y restablece contraseñas.
- Administración del establecimiento (tarea «cuentas_usuarios», por defecto el administrador de plataforma): lo mismo,
  solo con las cuentas de su establecimiento. Nunca toca cuentas del sostenedor ni del superadministrador.
- Dirección, UTP y administración (tarea «uso_plataforma»): quién ingresa y qué herramientas usa. Cada cargo ve su
  nivel jerárquico y los inferiores, nunca hacia arriba (UTP no ve el uso de Dirección); la administración técnica ve
  todo su establecimiento.
- En una demostración (/demo/) se puede mirar, pero no editar ni restablecer contraseñas.

El uso se registra en UsoDiario (un registro por persona y día con las secciones que abrió) y en
Perfil.ultima_actividad, con pocas escrituras: solo al abrir una sección nueva en el día o cada 5 minutos.
"""
import secrets
from collections import Counter
from datetime import timedelta

from django import forms
from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import BootstrapMixin
from .models import Establecimiento, Perfil, UsoDiario
from .permisos import es_solo_lectura, es_superadmin, exigir
from .rut import formatear_rut
from .tareas import puede

ROLES_SOSTENEDOR = (Perfil.Rol.SOSTENEDOR, Perfil.Rol.ADMIN_SOSTENEDOR)
ROLES_TECNICOS = (Perfil.Rol.ADMIN, Perfil.Rol.ADMIN_SOSTENEDOR)

# Primer tramo de la ruta → herramienta (lo que se muestra en «herramientas usadas»)
SECCIONES = {
    "cursos": "Cursos y notas", "notas": "Cursos y notas", "evaluaciones": "Cursos y notas", "talleres": "Cursos y notas",
    "libro": "Libro de clases", "clases": "Libro de clases", "evaluacion-unidad": "Libro de clases",
    "evaluaciones-atrasadas": "Evaluaciones atrasadas", "curriculum": "Currículum (OA)", "epja": "EPJA",
    "horarios": "Horarios", "informes": "Informes", "ensayos": "Ensayos", "resultados": "Resultados",
    "estudiantes": "Estudiantes", "convivencia": "Convivencia", "anotaciones": "Convivencia",
    "entrevistas": "Convivencia", "redes": "Convivencia", "seguimiento": "Seguimiento de estudiantes",
    "pie": "PIE", "prioritarios": "Prioritarios (SEP)", "asistente": "Asistente", "calendario": "Calendario",
    "alertas": "Alertas", "solicitudes": "Solicitudes", "funcionarios": "Funcionarios",
    "actividades-lectivas": "Actividades lectivas", "asistencia-personal": "Asistencia del personal",
    "personal": "Gestión de personal", "documentos": "Documentos oficiales", "pme": "PME / SEP", "inventario": "Inventario", "importar": "Importar Excel",
    "configuracion": "Configuración", "cuentas": "Funcionarios en la plataforma", "noticias": "Noticias",
    "carga": "Cursos y notas", "plantillas": "Importar Excel", "admin": "Panel de administración",
    "red": "Red de establecimientos", "plataforma": "Panel de la plataforma",
}
IGNORAR = ("/static/", "/logo.png", "/portada.jpg", "/favicon", "/salir/", "/ingresar/", "/demo/")
CADA = 300  # segundos entre escrituras de «última actividad»


def seccion_de(ruta):
    tramo = ruta.strip("/").split("/", 1)[0]
    return SECCIONES.get(tramo)


def registrar_uso(request):
    user = request.user
    if not user.is_authenticated or request.path.startswith(IGNORAR) or not hasattr(request, "session"):
        return
    seccion = seccion_de(request.path)
    ahora = timezone.now()
    hoy = timezone.localdate().isoformat()
    marca = request.session.get("uso") or {}
    if marca.get("f") != hoy:
        marca = {"f": hoy, "s": [], "t": 0}
    nueva = bool(seccion) and seccion not in marca["s"]
    if not nueva and ahora.timestamp() - marca["t"] < CADA:
        return
    try:
        with transaction.atomic():
            uso, _ = UsoDiario.objects.get_or_create(usuario=user, fecha=timezone.localdate())
    except IntegrityError:  # dos peticiones simultáneas crearon el registro del día
        uso = UsoDiario.objects.get(usuario=user, fecha=timezone.localdate())
    if nueva and seccion not in uso.secciones:
        uso.secciones = uso.secciones + [seccion]
        uso.save(update_fields=["secciones"])
    Perfil.objects.filter(usuario=user).update(ultima_actividad=ahora)
    if nueva:
        marca["s"] = marca["s"] + [seccion]
    marca["t"] = ahora.timestamp()
    request.session["uso"] = marca


LIBRES_CLAVE = ("/clave/", "/salir/", "/static/", "/logo.png", "/portada.jpg")


class UsoMiddleware:
    """Registra el uso y, tras un restablecimiento de contraseña, obliga a elegir una nueva antes de seguir."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = request.user
        if user.is_authenticated and not request.session.get("demo"):
            perfil = getattr(user, "perfil", None)
            if perfil and perfil.debe_cambiar_clave and not request.path.startswith(LIBRES_CLAVE):
                messages.warning(request, "Su contraseña fue restablecida. Elija una contraseña nueva para continuar.")
                return redirect("password_change")
        respuesta = self.get_response(request)
        if respuesta.status_code < 400:
            registrar_uso(request)
        return respuesta


class CambiarClave(auth_views.PasswordChangeView):
    success_url = "/"

    def form_valid(self, form):
        respuesta = super().form_valid(form)
        Perfil.objects.filter(usuario=self.request.user).update(debe_cambiar_clave=False)
        messages.success(self.request, "Contraseña actualizada.")
        return respuesta


# ------------------------------------------------------------------ Quién ve y gestiona qué


def _rol(user):
    perfil = getattr(user, "perfil", None)
    return perfil.rol if perfil else None


def _nivel(rol):
    from .calendario import NIVEL_CARGO
    return NIVEL_CARGO.get(rol, 1)


def _tecnico(user):
    return es_superadmin(user) or _rol(user) in ROLES_TECNICOS


def ve_uso(user):
    return puede(user, "uso_plataforma") or puede(user, "cuentas_usuarios")


def gestiona_cuentas(user):
    return puede(user, "cuentas_usuarios") and not es_solo_lectura(user)


def cuentas_visibles(user, est, filtro_est=None):
    """Cuentas que el usuario puede ver. `filtro_est` solo lo usa el superadministrador ("todos", "sost" o un pk)."""
    qs = User.objects.select_related("perfil__establecimiento", "perfil__sostenedor").filter(perfil__isnull=False)
    if es_superadmin(user):
        qs = qs.exclude(perfil__rol=Perfil.Rol.SUPERADMIN)
        if filtro_est == "sost":
            return qs.filter(perfil__establecimiento__isnull=True)
        if filtro_est and filtro_est != "todos":
            return qs.filter(perfil__establecimiento_id=filtro_est)
        return qs
    if est is None or not est.pk:
        return qs.none()
    qs = qs.filter(perfil__establecimiento=est).exclude(perfil__rol__in=(Perfil.Rol.SUPERADMIN, *ROLES_SOSTENEDOR)) \
        .exclude(is_superuser=True)
    if not _tecnico(user):  # cada cargo ve su nivel y los inferiores
        tope = _nivel(_rol(user))
        qs = qs.filter(perfil__rol__in=[r for r in Perfil.Rol.values if _nivel(r) <= tope])
    return qs


def puede_gestionar(actor, objetivo, est):
    if objetivo.pk == actor.pk:
        return False  # la propia contraseña se cambia en «Cambiar contraseña»
    perfil = getattr(objetivo, "perfil", None)
    if perfil is None or perfil.rol == Perfil.Rol.SUPERADMIN:
        return False
    if es_superadmin(actor):
        return True
    return gestiona_cuentas(actor) and cuentas_visibles(actor, est).filter(pk=objetivo.pk).exists()


def roles_asignables(actor, objetivo):
    perfil = objetivo.perfil
    if perfil.de_sostenedor or perfil.rol in ROLES_SOSTENEDOR:
        return [c for c in Perfil.Rol.choices if c[0] in ROLES_SOSTENEDOR]
    roles = [c for c in Perfil.Rol.choices if c[0] not in (Perfil.Rol.SUPERADMIN, *ROLES_SOSTENEDOR)]
    if not _tecnico(actor):
        tope = _nivel(_rol(actor))
        roles = [c for c in roles if _nivel(c[0]) <= tope]
    return roles


# ------------------------------------------------------------------ Resumen de uso


def _uso(usuarios, dias=30):
    """{usuario_id: {"dias": n, "herramientas": [(nombre, días)], "hoy": bool}} de los últimos `dias` días."""
    desde = timezone.localdate() - timedelta(days=dias - 1)
    datos = {}
    for uid, fecha, secciones in UsoDiario.objects.filter(usuario__in=usuarios, fecha__gte=desde) \
            .values_list("usuario_id", "fecha", "secciones"):
        d = datos.setdefault(uid, {"dias": 0, "contador": Counter(), "fechas": set()})
        d["dias"] += 1
        d["fechas"].add(fecha)
        d["contador"].update(secciones or [])
    for d in datos.values():
        d["herramientas"] = d.pop("contador").most_common()
    return datos


def _estado(user, uso, hoy):
    """(clave, texto, color) del uso reciente."""
    perfil = user.perfil
    ultimo = max([x for x in (user.last_login, perfil.ultima_actividad) if x], default=None)
    if not user.is_active:
        return "inactiva", "Cuenta desactivada", "secondary"
    if ultimo is None:
        return "nunca", "Nunca ha ingresado", "danger"
    dias = (hoy - timezone.localtime(ultimo).date()).days
    if dias <= 7:
        return "activo", "Activo esta semana", "success"
    if dias <= 30:
        return "poco", "Sin uso esta semana", "warning"
    return "sin_uso", "Más de 30 días sin uso", "danger"


@login_required
def lista(request):
    user = request.user
    est = getattr(request, "establecimiento", None)
    superadmin = es_superadmin(user)
    if not superadmin and (est is None or not est.pk):
        return redirect("red" if getattr(getattr(user, "perfil", None), "de_sostenedor", False) else "inicio")
    exigir(ve_uso(user))
    filtro_est = request.GET.get("est") or (str(est.pk) if superadmin and est is not None and est.pk else "todos")
    qs = cuentas_visibles(user, est, filtro_est if superadmin else None)
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(Q(first_name__icontains=q) | Q(last_name__icontains=q) | Q(username__icontains=q)
                       | Q(email__icontains=q) | Q(perfil__rut__icontains=q.replace(".", "")))
    cargo = request.GET.get("cargo", "")
    if cargo:
        qs = qs.filter(perfil__rol=cargo)
    cuentas = list(qs.order_by("first_name", "last_name"))
    uso = _uso(cuentas)
    hoy = timezone.localdate()
    filas, totales = [], Counter()
    gestiona = superadmin or gestiona_cuentas(user)
    for u in cuentas:
        clave, texto, color = _estado(u, uso.get(u.pk), hoy)
        totales[clave] += 1
        d = uso.get(u.pk) or {"dias": 0, "herramientas": [], "fechas": set()}
        filas.append({"u": u, "estado": clave, "estado_texto": texto, "color": color, "dias": d["dias"],
                      "herramientas": [n for n, _ in d["herramientas"]],
                      "ultimo": max([x for x in (u.last_login, u.perfil.ultima_actividad) if x], default=None),
                      "gestiona": gestiona and puede_gestionar(user, u, est)})
    filtro_uso = request.GET.get("uso", "")
    if filtro_uso:
        filas = [f for f in filas if f["estado"] == filtro_uso]
    cargos_presentes = sorted({u.perfil.rol for u in cuentas_visibles(user, est, filtro_est if superadmin else None)},
                              key=lambda r: Perfil.Rol.values.index(r))
    return render(request, "academico/cuentas.html", {
        "filas": filas, "total": len(cuentas), "totales": totales, "superadmin": superadmin,
        "gestiona": gestiona, "q": q, "cargo": cargo, "filtro_uso": filtro_uso, "filtro_est": filtro_est,
        "cargos": [(r, Perfil.Rol(r).label) for r in cargos_presentes],
        "establecimientos": Establecimiento.objects.order_by("nombre") if superadmin else [],
        "en_demo": bool(request.session.get("demo")),
        "ve_todo_nivel": _tecnico(user) or _nivel(_rol(user)) >= 4,
    })


class FichaCuentaForm(BootstrapMixin, forms.Form):
    first_name = forms.CharField(label="Nombres", max_length=150)
    last_name = forms.CharField(label="Apellidos", max_length=150, required=False)
    email = forms.EmailField(label="Correo electrónico", required=False)
    rut = forms.CharField(label="RUT", max_length=15, required=False)
    rol = forms.ChoiceField(label="Cargo en la plataforma")
    is_active = forms.BooleanField(label="Cuenta activa (puede ingresar)", required=False)

    def __init__(self, *args, roles=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["rol"].choices = roles

    def clean_rut(self):
        from .rut import normalizar_rut, rut_es_valido
        rut = self.cleaned_data["rut"].strip()
        if rut and not rut_es_valido(rut):
            raise forms.ValidationError("RUT no válido.")
        return normalizar_rut(rut) if rut else ""


def _objetivo(request, pk):
    """La cuenta pedida, solo si el usuario puede verla (si no, 404 para no revelar que existe)."""
    est = getattr(request, "establecimiento", None)
    exigir(ve_uso(request.user))
    if not es_superadmin(request.user) and (est is None or not est.pk):
        raise PermissionDenied("Entre a un establecimiento para ver sus funcionarios.")
    return get_object_or_404(cuentas_visibles(request.user, est, "todos"), pk=pk), est


@login_required
def ficha(request, pk):
    objetivo, est = _objetivo(request, pk)
    perfil = objetivo.perfil
    en_demo = bool(request.session.get("demo"))
    gestiona = puede_gestionar(request.user, objetivo, est)
    roles = roles_asignables(request.user, objetivo) if gestiona else []
    inicial = {"first_name": objetivo.first_name, "last_name": objetivo.last_name, "email": objetivo.email,
               "rut": formatear_rut(perfil.rut) if perfil.rut else "", "rol": perfil.rol,
               "is_active": objetivo.is_active}
    form = FichaCuentaForm(request.POST or None, initial=inicial, roles=roles) if gestiona else None
    if request.method == "POST":
        if en_demo:
            messages.warning(request, "En la demostración no se pueden modificar cuentas.")
            return redirect("cuenta_ficha", pk=pk)
        exigir(gestiona)
        if form.is_valid():
            d = form.cleaned_data
            objetivo.first_name, objetivo.last_name, objetivo.email = d["first_name"], d["last_name"], d["email"]
            objetivo.is_active = d["is_active"]
            objetivo.save(update_fields=["first_name", "last_name", "email", "is_active"])
            perfil.rut, perfil.rol = d["rut"], d["rol"]
            perfil.save()
            messages.success(request, f"Ficha de {objetivo.get_full_name() or objetivo.username} actualizada.")
            return redirect("cuenta_ficha", pk=pk)
    return render(request, "academico/cuenta_ficha.html", _contexto_ficha(request, objetivo, est, form, gestiona))


def _contexto_ficha(request, objetivo, est, form, gestiona, clave_temporal=None):
    from .models import AsignaturaCurso, Curso

    uso = _uso([objetivo]).get(objetivo.pk) or {"dias": 0, "herramientas": [], "fechas": set()}
    hoy = timezone.localdate()
    dias = [{"fecha": hoy - timedelta(days=i), "uso": (hoy - timedelta(days=i)) in uso["fechas"]}
            for i in range(29, -1, -1)]
    detalle = list(UsoDiario.objects.filter(usuario=objetivo, fecha__gte=hoy - timedelta(days=29)).order_by("-fecha"))
    funcionario = getattr(objetivo, "funcionario", None)
    mismo_est = est is not None and est.pk and objetivo.perfil.establecimiento_id == est.pk
    clave, texto, color = _estado(objetivo, uso, hoy)
    return {
        "obj": objetivo, "perfil": objetivo.perfil, "form": form, "gestiona": gestiona,
        "en_demo": bool(request.session.get("demo")), "clave_temporal": clave_temporal,
        "uso": uso, "dias": dias, "detalle": detalle, "estado_texto": texto, "estado_color": color,
        "funcionario": funcionario if mismo_est else None,
        "edita_funcionario": mismo_est and funcionario is not None and puede(request.user, "funcionarios"),
        "asignaturas": AsignaturaCurso.objects.filter(profesor=objetivo).select_related("curso__nivel", "asignatura")
        if mismo_est else [],
        "jefaturas": Curso.objects.filter(profesor_jefe=objetivo) if mismo_est else [],
    }


ALFABETO = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # sin letras que se confunden (l, 1, O, 0)


def clave_temporal():
    return "".join(secrets.choice(ALFABETO) for _ in range(10))


@login_required
@require_POST
def restablecer_verificacion(request, pk):
    """Quita la verificación en dos pasos de una cuenta (perdió el celular y los códigos de respaldo)."""
    from .seguridad import A, registrar, restablecer_segundo_factor

    if request.session.get("demo"):
        raise PermissionDenied("No disponible en la demostración.")
    objetivo, est = _objetivo(request, pk)
    exigir(puede_gestionar(request.user, objetivo, est))
    restablecer_segundo_factor(objetivo.perfil)
    registrar(request, A.SEGUNDO_FACTOR, "Cuentas de funcionarios",
              f"Verificación en dos pasos restablecida para {objetivo.get_username()}")
    messages.success(request, "Verificación en dos pasos restablecida. La persona deberá configurarla de nuevo al "
                              "ingresar, si su cargo la exige.")
    return redirect("cuenta_ficha", pk=objetivo.pk)


@login_required
@require_POST
def restablecer_clave(request, pk):
    if request.session.get("demo"):
        raise PermissionDenied("En la demostración no se pueden restablecer contraseñas.")
    objetivo, est = _objetivo(request, pk)
    exigir(puede_gestionar(request.user, objetivo, est))
    nueva = clave_temporal()
    objetivo.set_password(nueva)  # cierra las sesiones abiertas de esa cuenta
    objetivo.save(update_fields=["password"])
    Perfil.objects.filter(usuario=objetivo).update(debe_cambiar_clave=True)
    objetivo.perfil.refresh_from_db()
    return render(request, "academico/cuenta_ficha.html",
                  _contexto_ficha(request, objetivo, est, None, False, clave_temporal=nueva))
