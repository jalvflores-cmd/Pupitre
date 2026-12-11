"""Protección de datos personales: política de privacidad, registro de tratamiento, derechos de los titulares,
incidentes de seguridad, bitácora, consentimientos, conservación y portabilidad.

Referencias: Ley 19.628 (vigente) y Ley 21.719, que la modifica y rige desde el 15 de octubre de 2027 (Ley 21.855).
Las bases legales del catálogo son una orientación para el establecimiento; conviene validarlas con su asesor jurídico.
"""
import datetime
from io import BytesIO

from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.core.paginator import Paginator
from django.db import transaction
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import seguridad
from .modelos_privacidad import Consentimiento, Incidente, RegistroAcceso, SolicitudDerecho
from .forms import BootstrapMixin
from .models import Establecimiento, Estudiante, Perfil
from .permisos import exigir, puede_ver_estudiante, requiere
from .rut import normalizar_rut, rut_es_valido
from .tareas import puede
from .tenencia import en_establecimiento

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
VIGENCIA_LEY = datetime.date(2027, 10, 15)
MESES_BITACORA = 24  # la bitácora se conserva dos años

# ------------------------------------------------------------------ Registro de actividades de tratamiento

TODOS = "Todos los funcionarios que atienden al curso"
GESTION = "Dirección, UTP"
CONV = "Dirección, UTP, Inspectoría, Convivencia, Orientación, equipo psicosocial y profesor(a) jefe"
PERMANENTE = "Permanente (documentos oficiales del establecimiento)"
PLAZO = "Hasta {anios} años después del retiro; luego se anonimiza"

CATALOGO = [
    {"categoria": "Identificación del estudiante", "sensible": False,
     "datos": "RUN, nombres, apellidos, fecha de nacimiento, género, curso, fechas de incorporación y retiro",
     "finalidad": "Matrícula, registro de calificaciones y asistencia, actas y certificados",
     "base": "Obligación legal: DFL 2/2009 (Ley General de Educación), Decreto 67/2018 de evaluación, "
             "declaración en SIGE del Ministerio de Educación",
     "acceso": TODOS, "conservacion": PERMANENTE},
    {"categoria": "Contacto y apoderado(a)", "sensible": False,
     "datos": "Dirección, comuna, teléfonos, correo, nombre y RUT del apoderado(a), contacto de emergencia",
     "finalidad": "Comunicación con la familia y protección del estudiante en emergencias",
     "base": "Ejecución del contrato o vínculo educativo y reglamento interno del establecimiento",
     "acceso": "Profesor(a) jefe, Dirección, UTP, Inspectoría, Convivencia, Secretaría", "conservacion": PLAZO},
    {"categoria": "Calificaciones y evaluaciones", "sensible": False,
     "datos": "Notas, conceptos, promedios, evaluaciones pendientes, situación final",
     "finalidad": "Evaluación, calificación y promoción", "base": "Obligación legal: Decreto 67/2018",
     "acceso": "Profesor(a) de la asignatura, profesor(a) jefe, Dirección, UTP", "conservacion": PERMANENTE},
    {"categoria": "Asistencia", "sensible": False, "datos": "Asistencia por clase y porcentaje anual",
     "finalidad": "Control de asistencia, promoción y subvención",
     "base": "Obligación legal: DFL 2/1998 (Ley de Subvenciones), Decreto 67/2018 y normativa del libro de clases",
     "acceso": TODOS, "conservacion": PERMANENTE},
    {"categoria": "Anotaciones (hoja de vida)", "sensible": False,
     "datos": "Anotaciones positivas, negativas y observaciones",
     "finalidad": "Registro del desarrollo del estudiante en el libro de clases",
     "base": "Obligación legal: normativa del libro de clases de la Superintendencia de Educación y reglamento interno",
     "acceso": TODOS, "conservacion": "Igual que el libro de clases"},
    {"categoria": "Convivencia escolar", "sensible": True,
     "datos": "Derivaciones, protocolos activados (vulneración de derechos, maltrato, connotación sexual, drogas, "
              "autolesión), entrevistas y redes de apoyo externas (OPD, Tribunal de Familia, CESFAM, etc.)",
     "finalidad": "Aplicar los protocolos de actuación y proteger los derechos del estudiante",
     "base": "Obligación legal: Ley 20.536 sobre violencia escolar, Ley 21.430 de garantías de la niñez, "
             "normativa de la Superintendencia sobre reglamentos internos; protección de la vida e integridad "
             "(art. 16 letra c)",
     "acceso": CONV, "conservacion": PLAZO},
    {"categoria": "Necesidades educativas especiales (PIE y PACI)", "sensible": True,
     "datos": "Tipo de NEE, diagnóstico, apoyos y adecuaciones, informes de avance, PACI",
     "finalidad": "Entregar los apoyos del Programa de Integración y las adecuaciones curriculares",
     "base": "Obligación legal: Decreto 170/2009 (PIE) y Decreto 83/2015 (adecuaciones curriculares)",
     "acceso": "Coordinación PIE, Dirección, UTP y profesor(a) jefe", "conservacion": PLAZO},
    {"categoria": "Pertenencia a pueblo originario", "sensible": True, "datos": "Código de etnia de la nómina SIGE",
     "finalidad": "Mantener la nómina coincidente con SIGE",
     "base": "Dato que informa el Ministerio de Educación en la nómina SIGE",
     "acceso": GESTION, "conservacion": PLAZO},
    {"categoria": "Opción de clase de Religión", "sensible": True,
     "datos": "Credo de la clase de Religión que cursa (o si no opta)",
     "finalidad": "Asignar la clase de Religión elegida por la familia",
     "base": "Obligación legal: Decreto 924/1983 (encuesta de opción que firma el apoderado)",
     "acceso": TODOS, "conservacion": PERMANENTE},
    {"categoria": "Condición socioeconómica (SEP)", "sensible": True,
     "datos": "Condición de estudiante prioritario o preferente",
     "finalidad": "Planificar y rendir los recursos de la Subvención Escolar Preferencial",
     "base": "Obligación legal: Ley 20.248 (SEP)", "acceso": "Dirección y encargado(a) SEP", "conservacion": PLAZO},
    {"categoria": "Funcionarios", "sensible": False,
     "datos": "Identificación, contrato, horas, asistencia, uso de la plataforma",
     "finalidad": "Gestión de personal y seguridad de la plataforma",
     "base": "Código del Trabajo, Estatuto Docente (Ley 19.070) y Ley 20.903",
     "acceso": "Dirección, Secretaría y sostenedor", "conservacion": "Mientras dure la relación laboral y los plazos legales"},
    {"categoria": "Bitácora de accesos", "sensible": False,
     "datos": "Quién ingresó, consultó, modificó o descargó información, cuándo y desde qué dirección IP",
     "finalidad": "Seguridad de la información y detección de accesos indebidos",
     "base": "Deber de seguridad (art. 14 quinquies de la Ley 19.628 modificada)",
     "acceso": "Dirección y administración de la plataforma", "conservacion": f"{MESES_BITACORA} meses"},
    {"categoria": "Autorizaciones voluntarias", "sensible": False,
     "datos": "Uso de imagen, publicación de logros, entrega de datos a terceros en actividades externas",
     "finalidad": "Lo que el apoderado(a) autorice", "base": "Consentimiento del apoderado(a) o del estudiante "
                                                           "(art. 16 quáter); revocable en cualquier momento",
     "acceso": GESTION + ", Secretaría", "conservacion": "Mientras esté vigente"},
]


def catalogo(est):
    anios = getattr(est, "conservacion_anios", 5) or 5
    return [{**c, "conservacion": c["conservacion"].format(anios=anios)} for c in CATALOGO]


# ------------------------------------------------------------------ Páginas públicas

def _establecimiento_publico(request):
    pk = request.GET.get("e") or request.POST.get("e")
    if pk and str(pk).isdigit():
        return Establecimiento.objects.filter(pk=int(pk), activo=True).first()
    if request.user.is_authenticated and getattr(request, "establecimiento", None) is not None:
        return request.establecimiento
    activos = Establecimiento.objects.filter(activo=True)
    return activos.first() if activos.count() == 1 else None


def politica(request):
    """Política de privacidad del establecimiento (pública)."""
    est = _establecimiento_publico(request)
    if est is None:
        return render(request, "academico/privacidad_elegir.html", {
            "establecimientos": Establecimiento.objects.filter(activo=True).order_by("nombre"),
            "destino": "privacidad"})
    return render(request, "academico/privacidad.html", {
        "est": est, "catalogo": catalogo(est), "operador": settings.PUPITRE_OPERADOR, "vigencia": VIGENCIA_LEY,
        "plazo": SolicitudDerecho.PLAZO_DIAS, "responsable": est.sostenedor.nombre if est.sostenedor_id else est.nombre})


class SolicitudPublicaForm(BootstrapMixin, forms.ModelForm):
    sitio = forms.CharField(required=False, widget=forms.TextInput(attrs={"tabindex": "-1", "autocomplete": "off"}))
    declaracion = forms.BooleanField(
        label="Declaro que soy el titular de los datos o su representante legal, y que lo acreditaré si el "
              "establecimiento lo solicita.")

    class Meta:
        model = SolicitudDerecho
        fields = ["tipo", "nombre", "rut", "relacion", "email", "telefono", "estudiante_rut", "detalle"]
        widgets = {"detalle": forms.Textarea(attrs={"rows": 4})}

    def clean_rut(self):
        rut = self.cleaned_data["rut"]
        if not rut_es_valido(rut):
            raise forms.ValidationError("RUT no válido.")
        return normalizar_rut(rut)

    def clean_estudiante_rut(self):
        rut = self.cleaned_data.get("estudiante_rut", "")
        if rut and not rut_es_valido(rut):
            raise forms.ValidationError("RUT no válido.")
        return normalizar_rut(rut) if rut else ""


def solicitud_publica(request):
    """Formulario público para ejercer los derechos de acceso, rectificación, supresión, oposición, portabilidad
    y bloqueo."""
    est = _establecimiento_publico(request)
    if est is None:
        return render(request, "academico/privacidad_elegir.html", {
            "establecimientos": Establecimiento.objects.filter(activo=True).order_by("nombre"),
            "destino": "privacidad_solicitud"})
    form = SolicitudPublicaForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        if form.cleaned_data.get("sitio"):  # campo trampa: lo llenan solo los robots
            return redirect(f"/privacidad/?e={est.pk}")
        clave = f"solicitud-derechos-{seguridad.ip_de(request)}"
        enviadas = cache.get(clave, 0)
        if enviadas >= 5:
            form.add_error(None, "Se recibieron demasiadas solicitudes desde esta conexión. Intente más tarde o "
                                 "acérquese al establecimiento.")
        else:
            cache.set(clave, enviadas + 1, 3600)
            with en_establecimiento(est):
                s = form.save(commit=False)
                s.establecimiento = est
                if s.estudiante_rut:
                    s.estudiante = Estudiante.objects.filter(rut=s.estudiante_rut).first()
                s.save()
            seguridad.registrar(request, RegistroAcceso.Accion.CREAR, "Protección de datos",
                                f"Solicitud de derechos N° {s.pk} (formulario público)", establecimiento=est,
                                usuario_nombre="")
            return render(request, "academico/privacidad_enviada.html", {"s": s, "est": est})
    return render(request, "academico/privacidad_solicitud.html", {"form": form, "est": est,
                                                                    "plazo": SolicitudDerecho.PLAZO_DIAS})


# ------------------------------------------------------------------ Panel de protección de datos

def resumen(est):
    """Pendientes de protección de datos para el panel y el asistente."""
    hoy = timezone.localdate()
    abiertas = [s for s in SolicitudDerecho.objects.filter(estado__in=[SolicitudDerecho.Estado.RECIBIDA,
                                                                       SolicitudDerecho.Estado.EN_PROCESO])]
    incidentes = list(Incidente.objects.filter(estado=Incidente.Estado.ABIERTO))
    directivos = Perfil.objects.filter(establecimiento=est, rol__in=seguridad.ROLES_DIRECTIVOS,
                                       usuario__is_active=True) if est is not None and est.pk else Perfil.objects.none()
    return {
        "solicitudes_abiertas": len(abiertas),
        "solicitudes_vencidas": sum(1 for s in abiertas if s.vence < hoy),
        "solicitudes_por_vencer": sum(1 for s in abiertas if 0 <= s.dias_restantes <= 7),
        "incidentes_abiertos": len(incidentes),
        "incidentes_sin_comunicar": sum(1 for i in incidentes if i.pendiente_comunicar),
        "alertas": seguridad.alertas_acceso(est),
        "por_anonimizar": len(candidatos_conservacion(est)) if est is not None and est.pk else 0,
        "directivos": directivos.count(),
        "directivos_sin_2fa": directivos.filter(totp_activo=False).count(),
        "directivos_con_2fa": directivos.filter(totp_activo=True).count(),
    }


@login_required
@requiere("proteccion_datos")
def panel(request):
    est = request.establecimiento
    return render(request, "academico/proteccion_panel.html", {
        "r": resumen(est), "est": est, "vigencia": VIGENCIA_LEY,
        "dias_vigencia": (VIGENCIA_LEY - timezone.localdate()).days,
        "ve_auditoria": puede(request.user, "auditoria"), "documentos": DOCUMENTOS})


@login_required
@requiere("proteccion_datos")
def tratamiento(request):
    est = request.establecimiento
    return render(request, "academico/proteccion_tratamiento.html", {"catalogo": catalogo(est), "est": est})


# ------------------------------------------------------------------ Bitácora

class FiltroBitacora(BootstrapMixin, forms.Form):
    desde = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))
    hasta = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))
    usuario = forms.CharField(required=False)
    accion = forms.ChoiceField(label="Acción", required=False,
                               choices=[("", "Todas")] + list(RegistroAcceso.Accion.choices))
    categoria = forms.CharField(label="Sección", required=False)
    estudiante = forms.CharField(label="Estudiante (RUT o apellido)", required=False)


def _bitacora(request):
    est = request.establecimiento
    form = FiltroBitacora(request.GET or None)
    qs = RegistroAcceso.objects.select_related("estudiante")
    if est is not None and est.pk:
        qs = qs.filter(establecimiento=est)
    if form.is_valid():
        d = form.cleaned_data
        if d["desde"]:
            qs = qs.filter(fecha__date__gte=d["desde"])
        if d["hasta"]:
            qs = qs.filter(fecha__date__lte=d["hasta"])
        if d["usuario"]:
            qs = qs.filter(usuario_nombre__icontains=d["usuario"])
        if d["accion"]:
            qs = qs.filter(accion=d["accion"])
        if d["categoria"]:
            qs = qs.filter(categoria__icontains=d["categoria"])
        if d["estudiante"]:
            texto = d["estudiante"].strip()
            if any(c.isdigit() for c in texto):
                qs = qs.filter(estudiante__rut__startswith=normalizar_rut(texto).split("-")[0])
            else:
                qs = qs.filter(estudiante__apellido_paterno__icontains=texto)
    return form, qs


@login_required
@requiere("auditoria")
def bitacora(request):
    form, qs = _bitacora(request)
    if request.GET.get("formato") == "xlsx":
        return _bitacora_xlsx(qs[:50000])
    pagina = Paginator(qs, 100).get_page(request.GET.get("pagina"))
    params = request.GET.copy()
    params.pop("pagina", None)
    return render(request, "academico/proteccion_bitacora.html", {
        "form": form, "pagina": pagina, "params": params.urlencode(),
        "alertas": seguridad.alertas_acceso(request.establecimiento)})


def _bitacora_xlsx(qs):
    from openpyxl import Workbook
    from .propiedad import marcar_xlsx

    libro = Workbook()
    hoja = libro.active
    hoja.title = "Bitácora"
    hoja.append(["Fecha", "Usuario", "Cargo", "Acción", "Categoría", "Estudiante", "Detalle", "Ruta", "IP"])
    roles = dict(Perfil.Rol.choices)
    for r in qs:
        hoja.append([timezone.localtime(r.fecha).strftime("%d-%m-%Y %H:%M:%S"), r.usuario_nombre, roles.get(r.rol, r.rol),
                     r.get_accion_display(), r.categoria, r.estudiante.nombre_completo if r.estudiante else "",
                     r.detalle, r.ruta, r.ip])
    for col, ancho in zip("ABCDEFGHI", (19, 18, 22, 20, 24, 30, 30, 40, 16)):
        hoja.column_dimensions[col].width = ancho
    marcar_xlsx(libro)
    salida = BytesIO()
    libro.save(salida)
    r = HttpResponse(salida.getvalue(), content_type=XLSX)
    r["Content-Disposition"] = f'attachment; filename="bitacora_{timezone.localdate():%Y-%m-%d}.xlsx"'
    return r


# ------------------------------------------------------------------ Incidentes

class IncidenteForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Incidente
        fields = ["detectado", "tipo", "descripcion", "datos_afectados", "titulares_afectados", "datos_sensibles",
                  "datos_menores", "riesgo", "medidas", "notificado_agencia", "notificado_titulares", "estado"]
        widgets = {"detectado": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
                   "notificado_agencia": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
                   "notificado_titulares": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
                   "descripcion": forms.Textarea(attrs={"rows": 3}),
                   "datos_afectados": forms.Textarea(attrs={"rows": 2}), "medidas": forms.Textarea(attrs={"rows": 3})}


@login_required
@requiere("proteccion_datos")
def incidentes(request):
    return render(request, "academico/proteccion_incidentes.html", {"lista": Incidente.objects.all(),
                                                                     "pasos": PASOS_INCIDENTE})


@login_required
@requiere("proteccion_datos")
def incidente_form(request, pk=None):
    obj = get_object_or_404(Incidente, pk=pk) if pk else None
    form = IncidenteForm(request.POST or None, instance=obj)
    if request.method == "POST" and form.is_valid():
        nuevo = form.save(commit=False)
        if not nuevo.pk:
            nuevo.registrado_por = request.user
        nuevo.save()
        messages.success(request, "Incidente guardado.")
        if nuevo.pendiente_comunicar and nuevo.estado == Incidente.Estado.ABIERTO:
            messages.warning(request, "Recuerde comunicar el incidente a la Agencia de Protección de Datos"
                                      + (" y a las personas afectadas" if nuevo.debe_comunicar_titulares else "") + ".")
        return redirect("incidentes")
    return render(request, "academico/proteccion_incidente_form.html", {"form": form, "obj": obj,
                                                                         "pasos": PASOS_INCIDENTE})


PASOS_INCIDENTE = [
    ("Contener", "Cambie las contraseñas comprometidas, desactive cuentas sospechosas (Funcionarios en la plataforma), "
                 "desconecte el equipo afectado y recupere documentos enviados por error."),
    ("Registrar", "Anote aquí qué pasó, cuándo se detectó, qué datos y cuántas personas se vieron afectadas. Revise la "
                  "bitácora de accesos para saber quién vio o descargó qué."),
    ("Evaluar el riesgo", "Si hay datos sensibles (salud, NEE, convivencia, etnia, religión) o de niños, niñas y "
                          "adolescentes, el riesgo es alto."),
    ("Comunicar", "Informe a la Agencia de Protección de Datos Personales por los medios que ella disponga, sin "
                  "dilaciones indebidas. Si hay datos sensibles o de menores, informe también a los apoderados "
                  "afectados en lenguaje claro: qué pasó, qué datos y qué pueden hacer. Avise al sostenedor y, si la "
                  "plataforma está en internet, al proveedor."),
    ("Corregir", "Registre las medidas para que no se repita y cierre el incidente. Ocultar una vulneración es una "
                 "infracción gravísima (art. 34 quáter)."),
]


# ------------------------------------------------------------------ Solicitudes de derechos

class SolicitudInternaForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = SolicitudDerecho
        fields = ["tipo", "nombre", "rut", "relacion", "email", "telefono", "estudiante_rut", "detalle",
                  "identidad_verificada"]
        widgets = {"detalle": forms.Textarea(attrs={"rows": 3})}


class RespuestaForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = SolicitudDerecho
        fields = ["estado", "identidad_verificada", "prorrogada", "respuesta"]
        widgets = {"respuesta": forms.Textarea(attrs={"rows": 5})}


@login_required
@requiere("proteccion_datos")
def solicitudes(request):
    lista = SolicitudDerecho.objects.select_related("estudiante")
    return render(request, "academico/proteccion_solicitudes.html", {
        "lista": lista, "plazo": SolicitudDerecho.PLAZO_DIAS,
        "enlace": request.build_absolute_uri(f"/privacidad/solicitud/?e={request.establecimiento.pk}")
        if request.establecimiento is not None else ""})


@login_required
@requiere("proteccion_datos")
def solicitud_nueva(request):
    """Registra una solicitud recibida en forma presencial, por correo o carta."""
    form = SolicitudInternaForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        s = form.save(commit=False)
        s.rut = normalizar_rut(s.rut)
        if s.estudiante_rut:
            s.estudiante_rut = normalizar_rut(s.estudiante_rut)
            s.estudiante = Estudiante.objects.filter(rut=s.estudiante_rut).first()
        s.save()
        messages.success(request, f"Solicitud N° {s.pk} registrada. Vence el {s.vence:%d-%m-%Y}.")
        return redirect("solicitud_derecho", pk=s.pk)
    return render(request, "academico/form.html", {
        "form": form, "titulo": "Registrar solicitud de derechos", "volver": ("solicitudes_derechos",),
        "ayuda": "Para solicitudes recibidas en forma presencial, por correo o por carta. El plazo de respuesta "
                 f"({SolicitudDerecho.PLAZO_DIAS} días corridos) se cuenta desde hoy."})


@login_required
@requiere("proteccion_datos")
def solicitud(request, pk):
    s = get_object_or_404(SolicitudDerecho, pk=pk)
    form = RespuestaForm(request.POST or None, instance=s)
    if request.method == "POST" and form.is_valid():
        s = form.save(commit=False)
        if not s.abierta and s.respondida is None:
            s.respondida, s.respondida_por = timezone.now(), request.user
        s.save()
        messages.success(request, "Solicitud actualizada.")
        return redirect("solicitudes_derechos")
    return render(request, "academico/proteccion_solicitud.html", {"s": s, "form": form,
                                                                    "guia": GUIA_DERECHOS.get(s.tipo, "")})


GUIA_DERECHOS = {
    "ACCESO": "Verifique la identidad y entregue la planilla «Descargar todos sus datos» de la ficha del estudiante, "
              "explicando para qué se usan (ver Registro de tratamiento).",
    "RECTIFICACION": "Corrija el dato en la ficha. Nombre, RUT y fecha de nacimiento deben coincidir con SIGE y el "
                     "Registro Civil.",
    "SUPRESION": "Solo se pueden eliminar los datos que ninguna norma obliga a conservar. Notas, asistencia, actas, "
                 "certificados y libro de clases deben mantenerse; explíquelo en la respuesta.",
    "OPOSICION": "Revise si el uso se basa en una obligación legal (no procede) o en un consentimiento (se puede "
                 "revocar en la sección Autorizaciones de la ficha).",
    "PORTABILIDAD": "Entregue la planilla «Descargar todos sus datos» de la ficha del estudiante.",
    "BLOQUEO": "Mientras se resuelve una rectificación u oposición, deje constancia en la respuesta de que el dato "
               "no se usará.",
}


# ------------------------------------------------------------------ Conservación

def candidatos_conservacion(est):
    """Estudiantes retirados hace más del plazo de conservación con datos aún sin anonimizar."""
    anios = est.conservacion_anios or 5
    limite = timezone.localdate() - datetime.timedelta(days=365 * anios)
    return list(Estudiante.objects.filter(activo=False, anonimizado_en__isnull=True, fecha_retiro__isnull=False,
                                          fecha_retiro__lte=limite).order_by("fecha_retiro"))


CAMPOS_ANONIMIZAR = ["direccion", "comuna", "codigo_comuna", "telefono", "celular", "email", "apoderado_nombre",
                     "apoderado_rut", "apoderado_telefono", "telefono_emergencia", "contacto_emergencia",
                     "codigo_etnia", "pie_diagnostico", "pie_apoyos"]


@transaction.atomic
def anonimizar(est_obj):
    """Borra los datos no obligatorios de un estudiante retirado (incluida la ficha familiar). Conserva identificación,
    matrícula, notas, asistencia, anotaciones y la opción de Religión (necesarios para actas y certificados)."""
    for campo in CAMPOS_ANONIMIZAR:
        setattr(est_obj, campo, "")
    est_obj.anonimizado_en = timezone.localdate()
    est_obj.save()
    est_obj.entrevistas.all().delete()
    est_obj.redes_apoyo.all().delete()
    est_obj.familiares.all().delete()  # ficha familiar (la matrícula se conserva: la necesitan actas y certificados)
    from .models import PACI
    PACI.objects.filter(estudiante=est_obj).delete()
    est_obj.consentimientos.all().delete()


def purgar_bitacora():
    limite = timezone.now() - datetime.timedelta(days=30 * MESES_BITACORA)
    return RegistroAcceso.objects.filter(fecha__lt=limite).delete()[0]


@login_required
@requiere("proteccion_datos")
def conservacion(request):
    est = request.establecimiento
    lista = candidatos_conservacion(est)
    if request.method == "POST":
        n = 0
        for e in lista:
            anonimizar(e)
            n += 1
        borrados = purgar_bitacora()
        seguridad.registrar(request, RegistroAcceso.Accion.ELIMINAR, "Protección de datos",
                            f"Conservación: {n} estudiantes anonimizados, {borrados} registros antiguos de la bitácora")
        messages.success(request, f"Se anonimizaron los datos no obligatorios de {n} estudiante(s) retirado(s).")
        return redirect("proteccion_conservacion")
    sin_fecha = Estudiante.objects.filter(activo=False, fecha_retiro__isnull=True, anonimizado_en__isnull=True).count()
    return render(request, "academico/proteccion_conservacion.html", {
        "lista": lista, "est": est, "sin_fecha": sin_fecha, "campos": CAMPOS_ANONIMIZAR})


# ------------------------------------------------------------------ Portabilidad (descargar todos los datos)

@login_required
@requiere("proteccion_datos")
def datos_estudiante(request, pk):
    """Planilla con todos los datos que la plataforma guarda de un estudiante (acceso y portabilidad)."""
    from openpyxl import Workbook
    from openpyxl.styles import Font
    from .propiedad import marcar_xlsx

    est = get_object_or_404(Estudiante, pk=pk)
    libro = Workbook()
    hoja = libro.active
    hoja.title = "Ficha"
    hoja.append([f"Datos personales de {est.nombre_completo} registrados en Pupitre"])
    hoja["A1"].font = Font(bold=True, size=13)
    hoja.append([f"Generado el {timezone.localtime():%d-%m-%Y %H:%M} por {request.user.get_full_name() or request.user.username}"])
    hoja.append([])
    for campo in Estudiante._meta.concrete_fields:
        if campo.name in ("id", "establecimiento"):
            continue
        valor = getattr(est, campo.name)
        if campo.choices:
            valor = getattr(est, f"get_{campo.name}_display")()
        hoja.append([str(campo.verbose_name).capitalize(), _valor(valor)])
    hoja.column_dimensions["A"].width = 38
    hoja.column_dimensions["B"].width = 60
    relaciones = [(r.related_model, r.field.name) for r in Estudiante._meta.related_objects
                  if r.related_model is not RegistroAcceso and r.related_model is not SolicitudDerecho]
    for modelo, campo_fk in relaciones:
        filas = list(modelo._default_manager.filter(**{campo_fk: est}))
        if not filas:
            continue
        nombre = str(modelo._meta.verbose_name_plural).capitalize()[:31]
        h = libro.create_sheet(nombre)
        campos = [f for f in modelo._meta.concrete_fields if f.name not in ("id", campo_fk)
                  and f.get_internal_type() != "BinaryField"]
        h.append([str(f.verbose_name).capitalize() for f in campos])
        for c in h[1]:
            c.font = Font(bold=True)
        for fila in filas:
            h.append([_valor(getattr(fila, f"get_{f.name}_display")() if f.choices else
                             (str(getattr(fila, f.name)) if f.is_relation and getattr(fila, f.name) is not None
                              else getattr(fila, f.name))) for f in campos])
        for i in range(len(campos)):
            h.column_dimensions[h.cell(1, i + 1).column_letter].width = 22
    marcar_xlsx(libro)
    salida = BytesIO()
    libro.save(salida)
    r = HttpResponse(salida.getvalue(), content_type=XLSX)
    r["Content-Disposition"] = f'attachment; filename="datos_{est.rut}.xlsx"'
    return r


def _valor(v):
    if v is None:
        return ""
    if isinstance(v, datetime.datetime):
        return timezone.localtime(v).strftime("%d-%m-%Y %H:%M") if timezone.is_aware(v) else v.strftime("%d-%m-%Y %H:%M")
    if isinstance(v, datetime.date):
        return v.strftime("%d-%m-%Y")
    if isinstance(v, (dict, list)):
        return str(v)
    if isinstance(v, bool):
        return "Sí" if v else "No"
    return v if isinstance(v, (int, float, str)) else str(v)


# ------------------------------------------------------------------ Consentimientos

class ConsentimientoForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Consentimiento
        fields = ["tipo", "descripcion", "otorgado", "fecha", "otorgado_por", "rut_otorgante"]
        widgets = {"fecha": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}


def puede_consentimientos(user):
    return puede(user, "consentimientos")


@login_required
def consentimientos(request, pk):
    est = get_object_or_404(Estudiante, pk=pk)
    exigir(puede_ver_estudiante(request.user, est))
    editable = puede_consentimientos(request.user)
    form = ConsentimientoForm(request.POST or None) if editable else None
    if request.method == "POST":
        exigir(editable)
        if request.POST.get("revocar"):
            c = get_object_or_404(Consentimiento, pk=request.POST["revocar"], estudiante=est)
            c.revocado = timezone.localdate()
            c.save(update_fields=["revocado"])
            messages.success(request, "Autorización revocada.")
            return redirect("consentimientos", pk=est.pk)
        if form.is_valid():
            c = form.save(commit=False)
            c.estudiante, c.registrado_por = est, request.user
            c.save()
            messages.success(request, "Autorización registrada.")
            return redirect("consentimientos", pk=est.pk)
    edad = None
    if est.fecha_nacimiento:
        hoy, n = timezone.localdate(), est.fecha_nacimiento
        edad = hoy.year - n.year - ((hoy.month, hoy.day) < (n.month, n.day))
    return render(request, "academico/consentimientos.html", {
        "est": est, "lista": est.consentimientos.all(), "form": form, "editable": editable, "edad": edad,
        "descarga": puede(request.user, "proteccion_datos")})


# ------------------------------------------------------------------ Documentos (Word)

DOCUMENTOS = [
    ("contrato-encargo", "Contrato de encargo de tratamiento de datos (sostenedor y proveedor de la plataforma)"),
    ("evaluacion-impacto", "Evaluación de impacto en protección de datos (plantilla con los riesgos de Pupitre)"),
    ("protocolo-incidentes", "Protocolo de respuesta ante vulneraciones de seguridad"),
    ("politica-privacidad", "Política de privacidad (para el reglamento interno y la página web)"),
]


@login_required
@requiere("proteccion_datos")
def documento(request, clave):
    from .documentos_privacidad import generar

    est = request.establecimiento
    if clave not in dict(DOCUMENTOS):
        raise Http404
    contenido = generar(clave, est, catalogo(est))
    r = HttpResponse(contenido, content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    r["Content-Disposition"] = f'attachment; filename="{clave}.docx"'
    return r



def avisos(user, est):
    """Avisos del asistente para quienes tienen la tarea de protección de datos."""
    if est is None or not est.pk or not puede(user, "proteccion_datos", est):
        return []
    r = resumen(est)
    salida = []
    if r["solicitudes_vencidas"]:
        salida.append(("danger", "bi-person-lock", f"{r['solicitudes_vencidas']} solicitud(es) de derechos con el plazo "
                                                   "vencido", "/proteccion-datos/solicitudes/"))
    elif r["solicitudes_abiertas"]:
        salida.append(("warning", "bi-person-lock", f"{r['solicitudes_abiertas']} solicitud(es) de derechos por responder",
                       "/proteccion-datos/solicitudes/"))
    if r["incidentes_sin_comunicar"]:
        salida.append(("danger", "bi-shield-exclamation",
                       f"{r['incidentes_sin_comunicar']} incidente(s) de seguridad sin comunicar", "/proteccion-datos/incidentes/"))
    if r["alertas"]:
        salida.append(("warning", "bi-eye", f"{len(r['alertas'])} alerta(s) de accesos inusuales esta semana",
                       "/proteccion-datos/auditoria/"))
    if r["por_anonimizar"]:
        salida.append(("info", "bi-eraser", f"{r['por_anonimizar']} estudiante(s) retirado(s) cumplieron el plazo de "
                                            "conservación", "/proteccion-datos/conservacion/"))
    if r["directivos_sin_2fa"] and est.exigir_segundo_factor:
        salida.append(("info", "bi-phone", f"{r['directivos_sin_2fa']} directivo(s) aún no activan la verificación en "
                                           "dos pasos", "/proteccion-datos/"))
    return salida

