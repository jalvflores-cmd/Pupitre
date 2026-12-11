"""Panel del superadministrador: establecimientos de la plataforma, sus módulos, la inteligencia artificial y los manuales."""
from functools import wraps

from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .forms import BootstrapMixin
from .herramientas import HERRAMIENTAS
from .models import (MODULOS, MODULOS_DISPONIBLES, ROLES_CON_PERMISOS, ConfiguracionIA, Curso, Establecimiento, Estudiante,
                     Perfil, Sostenedor)
from .permisos import es_superadmin
from .tenencia import en_establecimiento


def solo_superadmin(vista):
    @wraps(vista)
    def envoltura(request, *args, **kwargs):
        if not es_superadmin(request.user):
            raise PermissionDenied("Solo el superadministrador de la plataforma.")
        return vista(request, *args, **kwargs)
    return login_required(envoltura)


class ModulosPorHerramientaMixin:
    """Los módulos se eligen agrupados en las seis herramientas. Si la instalación ofrece solo algunas, los
    módulos de las demás no se muestran y se conservan como estaban."""

    def grupos_modulos(self):
        from .herramientas import catalogo
        casillas = {c.data["value"]: c for c in self["modulos"]}
        return [{"codigo": cod, "datos": datos, "casillas": [casillas[m] for m, _ in mods if m in casillas]}
                for cod, datos, mods in catalogo(MODULOS_DISPONIBLES)]

    def clean_modulos(self):
        from .herramientas import modulo_permitido
        elegidos = list(self.cleaned_data.get("modulos") or [])
        ocultos = [m for m in (self.instance.modulos or []) if not modulo_permitido(m) and m not in elegidos] \
            if self.instance.pk else []
        return elegidos + ocultos


class EstablecimientoForm(ModulosPorHerramientaMixin, BootstrapMixin, forms.ModelForm):
    modulos = forms.MultipleChoiceField(
        label="Herramientas y módulos activos", required=False, widget=forms.CheckboxSelectMultiple,
        choices=[(c, n) for c, n, _ in MODULOS_DISPONIBLES])

    class Meta:
        model = Establecimiento
        fields = ["nombre", "sostenedor", "rbd", "oferta", "comuna", "region", "director", "jefe_utp", "activo",
                  "modulos", "epja"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["modulos"].widget.attrs.pop("class", None)
        self.fields["sostenedor"].empty_label = "Sin sostenedor (establecimiento independiente)"



class NuevoAdministradorForm(BootstrapMixin, forms.Form):
    rol = forms.ChoiceField(label="Cargo", choices=[("ADMIN", "Administrador(a) de plataforma"),
                                                     ("DIRECTOR", "Director(a)"), ("UTP", "Jefe(a) de UTP")])
    nombres = forms.CharField(max_length=150)
    apellidos = forms.CharField(max_length=150)
    usuario = forms.RegexField(label="Usuario", max_length=150, regex=r"^[a-zA-Z0-9._-]+$",
                               error_messages={"invalid": "Use solo letras sin tilde, números, punto, guion o guion bajo."})
    clave = forms.CharField(label="Contraseña inicial", min_length=8)
    plan_oficial = forms.BooleanField(label="Crear asignaturas del plan oficial de Básica", required=False, initial=True)

    def clean_usuario(self):
        u = self.cleaned_data["usuario"]
        if User.objects.filter(username=u).exists():
            raise forms.ValidationError("Ese nombre de usuario ya existe en la plataforma.")
        return u


@solo_superadmin
def plataforma(request):
    lista = Establecimiento.objects.select_related("sostenedor").annotate(n_usuarios=Count("perfiles", distinct=True)).order_by("nombre")
    cursos = dict(Curso.todos.values_list("establecimiento").annotate(n=Count("id")))
    estudiantes = dict(Estudiante.todos.filter(activo=True).values_list("establecimiento").annotate(n=Count("id")))
    for e in lista:
        e.n_cursos, e.n_estudiantes = cursos.get(e.pk, 0), estudiantes.get(e.pk, 0)
        e.nombres_modulos = [d["nombre"] for d in HERRAMIENTAS.values() if any(m in (e.modulos or []) for m in d["modulos"])]
    sostenedores = Sostenedor.objects.annotate(n_usuarios=Count("perfiles", distinct=True)).prefetch_related(
        "establecimientos")
    return render(request, "academico/plataforma.html", {
        "establecimientos": lista, "sostenedores": sostenedores, "proximos": [n for _, n, disp in MODULOS if not disp],
        "actual_id": request.session.get("establecimiento_id"),
    })


@solo_superadmin
def establecimiento_form(request, pk=None):
    est = get_object_or_404(Establecimiento, pk=pk) if pk else None
    form = EstablecimientoForm(request.POST or None, instance=est, initial=None if est else {
        "modulos": [c for c, _, _ in MODULOS_DISPONIBLES], "activo": True})
    admin_form = None if est else NuevoAdministradorForm(request.POST or None)
    if request.method == "POST" and form.is_valid() and (admin_form is None or admin_form.is_valid()):
        with transaction.atomic():
            nuevo = form.save()
            from .tareas import guardar_matriz
            guardar_matriz(nuevo, request.POST)
            if admin_form is not None:
                d = admin_form.cleaned_data
                with en_establecimiento(nuevo):
                    u = User.objects.create_user(d["usuario"], password=d["clave"], first_name=d["nombres"],
                                                 last_name=d["apellidos"])
                    # La contraseña inicial la conoce quien la creó: al ingresar, la persona elige una propia.
                    Perfil.objects.create(usuario=u, rol=d["rol"], establecimiento=nuevo, debe_cambiar_clave=True)
                    if d["plan_oficial"]:
                        from .plan_oficial import asegurar_catalogo
                        asegurar_catalogo()
        messages.success(request, f"Establecimiento «{nuevo}» guardado.")
        return redirect("plataforma")
    from .tareas import CARGOS, matriz
    return render(request, "academico/plataforma_form.html", {"form": form, "admin_form": admin_form, "est": est,
                                                               "matriz": matriz(est), "cargos": CARGOS})


@solo_superadmin
@require_POST
def entrar(request, pk):
    est = get_object_or_404(Establecimiento, pk=pk)
    request.session["establecimiento_id"] = est.pk
    messages.info(request, f"Está trabajando en {est}. Para volver al panel use «Plataforma» en el menú.")
    return redirect("inicio")


@solo_superadmin
@require_POST
def salir(request):
    request.session.pop("establecimiento_id", None)
    return redirect("plataforma")


class SostenedorForm(ModulosPorHerramientaMixin, BootstrapMixin, forms.ModelForm):
    establecimientos = forms.ModelMultipleChoiceField(
        label="Establecimientos del sostenedor", required=False, widget=forms.CheckboxSelectMultiple,
        queryset=Establecimiento.objects.order_by("nombre"))

    modulos = forms.MultipleChoiceField(
        label="Herramientas y módulos que pueden usar sus establecimientos", required=False, widget=forms.CheckboxSelectMultiple,
        choices=[(c, n) for c, n, _ in MODULOS_DISPONIBLES])

    class Meta:
        model = Sostenedor
        fields = ["nombre", "rut", "activo", "es_slep", "modulos"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["establecimientos"].widget.attrs.pop("class", None)
        self.fields["modulos"].widget.attrs.pop("class", None)
        if not self.instance.pk:
            self.fields["modulos"].initial = [c for c, _, _ in MODULOS_DISPONIBLES]
        if self.instance.pk:
            self.fields["establecimientos"].initial = list(self.instance.establecimientos.all())


class AdminSostenedorForm(NuevoAdministradorForm):
    rol = forms.ChoiceField(label="Cargo", choices=[("ADMIN_SOSTENEDOR", "Administrador(a) de plataforma del sostenedor"),
                                                     ("SOSTENEDOR", "Sostenedor(a)")])
    plan_oficial = None


@solo_superadmin
def sostenedor_form(request, pk=None):
    sost = get_object_or_404(Sostenedor, pk=pk) if pk else None
    form = SostenedorForm(request.POST or None, instance=sost, initial=None if sost else {"activo": True})
    admin_form = None if sost else AdminSostenedorForm(request.POST or None)
    if request.method == "POST" and form.is_valid() and (admin_form is None or admin_form.is_valid()):
        with transaction.atomic():
            nuevo = form.save()
            elegidos = form.cleaned_data["establecimientos"]
            nuevo.establecimientos.exclude(pk__in=[e.pk for e in elegidos]).update(sostenedor=None)
            Establecimiento.objects.filter(pk__in=[e.pk for e in elegidos]).update(sostenedor=nuevo)
            if admin_form is not None:
                d = admin_form.cleaned_data
                u = User.objects.create_user(d["usuario"], password=d["clave"], first_name=d["nombres"],
                                             last_name=d["apellidos"])
                Perfil.objects.create(usuario=u, rol=d["rol"], sostenedor=nuevo)
        messages.success(request, f"Sostenedor «{nuevo}» guardado.")
        return redirect("plataforma")
    return render(request, "academico/plataforma_form.html", {
        "form": form, "admin_form": admin_form, "est": sost, "es_sostenedor": True})


# ------------------------------------------------------------------ Manuales de uso (solo superadministrador)

MANUALES_DIR = settings.BASE_DIR / "docs" / "manuales"
MANUALES = [
    ("Plataforma y sostenedor", [
        ("00-superadministrador-manual-completo", "Superadministrador(a) · Manual completo",
         "Todos los niveles y módulos, la matriz de tareas por cargo y una guía rápida de cada cargo."),
        ("01-administrador-sostenedor", "Administrador(a) de plataforma del sostenedor", ""),
        ("02-sostenedor", "Sostenedor(a)", ""),
        ("03-administrador-establecimiento", "Administrador(a) de plataforma del establecimiento", ""),
    ]),
    ("Equipo directivo", [
        ("04-director", "Director(a)", ""),
        ("05-jefe-utp", "Jefe(a) de UTP", ""),
        ("06-inspector-general", "Inspector(a) general", ""),
    ]),
    ("Equipos de apoyo y administrativos", [
        ("07-encargado-convivencia", "Encargado(a) de convivencia", ""),
        ("08-orientador", "Orientador(a)", ""),
        ("09-equipo-psicosocial", "Equipo psicosocial", ""),
        ("10-coordinador-pie", "Coordinador(a) PIE", ""),
        ("11-encargado-sep", "Encargado(a) SEP", ""),
        ("12-coordinador-ciclo", "Coordinador(a) de ciclo", ""),
        ("13-secretaria", "Secretaría / administrativo(a)", ""),
        ("21-encargado-inventario", "Encargado(a) de inventario",
         "Materiales y stock mínimo, entregas y préstamos, solicitudes de compra y compras del PME."),
    ]),
    ("Docentes", [
        ("14-educadora-parvulos", "Educador(a) de párvulos", ""),
        ("15-profesor-basica", "Profesor(a) de Educación Básica", ""),
        ("16-profesor-media-hc", "Profesor(a) de Enseñanza Media Científico-Humanista", ""),
        ("17-profesor-media-tp", "Profesor(a) de Enseñanza Media Técnico-Profesional", ""),
        ("18-profesor-epja", "Profesor(a) de EPJA (jóvenes y adultos)", ""),
    ]),
    ("Escuelas rurales", [
        ("19-profesor-encargado-rural", "Profesor(a) encargado(a) de escuela rural (multigrado y unidocente)",
         "Cursos combinados, clase multigrado con una sola firma y la escuela unidocente (una docente para todos los niveles)."),
    ]),
    ("Protección de datos", [
        ("20-proteccion-datos", "Protección de datos personales (Ley 21.719)",
         "Ingreso seguro y verificación en dos pasos, bitácora, derechos de los titulares, incidentes, autorizaciones, "
         "conservación, documentos y respaldos cifrados. Para Dirección, administración y sostenedor."),
    ]),
]
_MANUALES_POR_CLAVE = {clave: titulo for _, lista in MANUALES for clave, titulo, _ in lista}


@solo_superadmin
def manuales(request):
    """Manuales de uso por cargo, para tenerlos a mano y entregarlos a cada establecimiento."""
    grupos = []
    for grupo, lista in MANUALES:
        filas = []
        for clave, titulo, detalle in lista:
            ruta = MANUALES_DIR / f"{clave}.pdf"
            if ruta.exists():
                filas.append({"clave": clave, "titulo": titulo, "detalle": detalle,
                              "mb": ruta.stat().st_size / 1_000_000})
        if filas:
            grupos.append({"nombre": grupo, "manuales": filas})
    return render(request, "academico/manuales.html", {"grupos": grupos})


@solo_superadmin
def manual_pdf(request, clave):
    if clave not in _MANUALES_POR_CLAVE or not (MANUALES_DIR / f"{clave}.pdf").exists():
        raise Http404("Manual no encontrado.")
    return FileResponse(open(MANUALES_DIR / f"{clave}.pdf", "rb"), content_type="application/pdf",
                        as_attachment=bool(request.GET.get("descargar")),
                        filename=f"Manual Pupitre - {_MANUALES_POR_CLAVE[clave].replace('/', '-')}.pdf")


class ConfiguracionIAForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = ConfiguracionIA
        fields = ["proveedor", "modelo_claude", "modelo_gemini"]
        widgets = {"modelo_claude": forms.TextInput(attrs={"list": "modelos-claude"}),
                   "modelo_gemini": forms.TextInput(attrs={"list": "modelos-gemini"})}
        help_texts = {"modelo_claude": "Elija de la lista o escriba el nombre exacto de otro modelo de Anthropic.",
                      "modelo_gemini": "Elija de la lista o escriba el nombre exacto de otro modelo de Google."}

    def clean_modelo_claude(self):
        return _limpiar_modelo(self.cleaned_data["modelo_claude"])

    def clean_modelo_gemini(self):
        return _limpiar_modelo(self.cleaned_data["modelo_gemini"])


def _limpiar_modelo(valor):
    import re
    valor = (valor or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9._\-/@]{3,80}", valor):
        raise forms.ValidationError("Escriba solo el identificador del modelo, sin espacios (por ejemplo, claude-opus-5-5).")
    return valor


@solo_superadmin
def inteligencia_artificial(request):
    """El superadministrador elige el servicio de IA (Claude o Gemini) y el modelo de toda la plataforma.
    Las claves se leen de variables de entorno del servidor: aquí solo se muestra si están puestas, nunca su valor."""
    from . import ia
    config = ConfiguracionIA.actual()
    prueba = None
    if request.method == "POST" and request.POST.get("probar") in (ia.CLAUDE, ia.GEMINI):
        proveedor = request.POST["probar"]
        texto, error = ia.probar(proveedor)
        prueba = {"proveedor": ia.NOMBRES[proveedor], "modelo": ia.modelo_de(proveedor, config), "texto": texto,
                  "error": error}
        form = ConfiguracionIAForm(instance=config)
    elif request.method == "POST":
        form = ConfiguracionIAForm(request.POST, instance=config)
        if form.is_valid():
            config = form.save(commit=False)
            config.actualizado_por = request.user
            config.save()
            messages.success(request, "Configuración de inteligencia artificial guardada.")
            return redirect("plataforma_ia")
    else:
        form = ConfiguracionIAForm(instance=config)
    activo = ia.proveedor_activo(config)
    return render(request, "academico/plataforma_ia.html", {
        "form": form, "config": config, "prueba": prueba, "produccion": settings.PRODUCCION,
        "activo": activo, "activo_nombre": ia.NOMBRES.get(activo, ""), "modelo_activo": ia.modelo_de(activo, config) if activo else "",
        "claves": [{"codigo": p, "nombre": ia.NOMBRES[p], "variable": ia.VARIABLES[p], "puesta": ia.tiene_clave(p),
                    "encontrada": ia.variable_de(p)} for p in (ia.CLAUDE, ia.GEMINI)],
        "diagnostico": ia.diagnostico(),
        "modelos_claude": ia.MODELOS_CLAUDE, "modelos_gemini": ia.MODELOS_GEMINI,
        "con_ia": Establecimiento.objects.filter(asistente_ia=True).order_by("nombre"),
        "sin_ia": Establecimiento.objects.filter(asistente_ia=False, activo=True).order_by("nombre"),
    })
