"""Panel de administración: lo usan Director(a), Jefe(a) de UTP y el administrador(a) de plataforma para configurar
usuarios, niveles, cursos, asignaturas y la carga académica (quién dicta qué)."""
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.models import Group, User

from .models import (
    Anotacion, Asignatura, AsignaturaCurso, Calificacion, Curso, CursoCombinado, Establecimiento, Estudiante, Evaluacion, Nivel,
    Comentario, Entrevista, EvaluacionPendiente, Funcionario, Perfil, RedApoyo, SolicitudCambio,
)
from .permisos import administra_establecimiento, es_superadmin, usuarios_establecimiento
from .tareas import puede
from .tenencia import establecimiento_actual

ROLES_RESERVADOS = (Perfil.Rol.SUPERADMIN, Perfil.Rol.SOSTENEDOR, Perfil.Rol.ADMIN_SOSTENEDOR)
ROLES_TECNICOS = (Perfil.Rol.ADMIN, Perfil.Rol.ADMIN_SOSTENEDOR)


def _nivel(rol):
    from .calendario import NIVEL_CARGO
    return NIVEL_CARGO.get(rol, 1)


def _rol(user):
    perfil = getattr(user, "perfil", None)
    return perfil.rol if perfil else None


def _actor_tecnico(user):
    """Superadministrador y administrador(a) de plataforma: gestionan todas las cuentas de su establecimiento."""
    return es_superadmin(user) or user.is_superuser or _rol(user) in ROLES_TECNICOS


def puede_editar_cuenta(actor, objetivo):
    """En el panel, Dirección y UTP gestionan solo cuentas de cargos inferiores al suyo (nunca la propia ni las de
    sus superiores): así nadie cambia la contraseña o el cargo de quien está por encima en la jerarquía."""
    if es_superadmin(actor):
        return True
    if objetivo.pk == actor.pk or objetivo.is_superuser:
        return False
    perfil = getattr(objetivo, "perfil", None)
    if perfil is not None and perfil.rol in ROLES_RESERVADOS:
        return False
    if _actor_tecnico(actor):
        return True
    return perfil is None or _nivel(perfil.rol) < _nivel(_rol(actor))


def roles_asignables_panel(actor):
    roles = [c for c in Perfil.Rol.choices if c[0] not in ROLES_RESERVADOS]
    if not _actor_tecnico(actor):
        tope = _nivel(_rol(actor))
        roles = [c for c in roles if _nivel(c[0]) < tope]
    return roles


class SoloGestion:
    """Da acceso completo a Dirección, UTP y la administración de plataforma, sin configurar permisos de Django.

    `tarea`: si se indica, además hace falta esa tarea del cargo (matriz de permisos). Así el panel no abre a un cargo
    técnico datos que la plataforma no le muestra, como entrevistas, protocolos o notas (Ley 21.719: lo mínimo)."""

    tarea = None

    def _acceso(self, request):
        if not administra_establecimiento(request.user):
            return False
        return self.tarea is None or es_superadmin(request.user) or puede(request.user, self.tarea)

    def has_module_permission(self, request):
        return self._acceso(request)

    def has_view_permission(self, request, obj=None):
        return self._acceso(request)

    def has_add_permission(self, request, *args):
        return self._acceso(request)

    def has_change_permission(self, request, obj=None):
        return self._acceso(request)

    def has_delete_permission(self, request, obj=None):
        return self._acceso(request)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        # Solo usuarios del propio establecimiento (profesores, jefaturas, etc.)
        if db_field.related_model is User:
            kwargs["queryset"] = usuarios_establecimiento(activos=False)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


admin.site.has_permission = lambda request: request.user.is_active and administra_establecimiento(request.user)
admin.site.unregister(Group)
admin.site.unregister(User)


class PerfilInline(SoloGestion, admin.StackedInline):
    """Cargo del usuario. Hereda los permisos del panel: sin ellos Django exige permisos propios y el cargo no se
    mostraba (ni Dirección, ni UTP, ni el administrador podían asignarlo)."""
    model = Perfil
    can_delete = False
    verbose_name_plural = "Rol en la plataforma"

    def has_delete_permission(self, request, obj=None):
        return False

    def get_exclude(self, request, obj=None):
        return None if es_superadmin(request.user) else ("establecimiento", "sostenedor")

    def formfield_for_choice_field(self, db_field, request, **kwargs):
        if db_field.name == "rol" and not es_superadmin(request.user):
            # Los cargos del nivel sostenedor se crean desde «Mis establecimientos» o el panel de la plataforma, y
            # Dirección/UTP solo asignan cargos inferiores al suyo.
            kwargs["choices"] = roles_asignables_panel(request.user)
        return super().formfield_for_choice_field(db_field, request, **kwargs)


@admin.register(User)
class UsuarioAdmin(SoloGestion, UserAdmin):
    inlines = [PerfilInline]
    list_display = ("username", "first_name", "last_name", "email", "rol", "is_active")
    list_filter = ("perfil__rol", "is_active")
    fieldsets = (
        (None, {"fields": ("username", "password")}),
        ("Datos personales", {"fields": ("first_name", "last_name", "email")}),
        ("Estado", {"fields": ("is_active", "last_login", "date_joined")}),
    )
    add_fieldsets = (
        (None, {"classes": ("wide",), "fields": ("username", "first_name", "last_name", "email",
                                                  "password1", "password2")}),
    )
    readonly_fields = ("last_login", "date_joined")

    @admin.display(description="Rol")
    def rol(self, obj):
        if obj.is_superuser:
            return "Administrador"
        perfil = getattr(obj, "perfil", None)
        return perfil.get_rol_display() if perfil else "—"

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        est = establecimiento_actual()
        return qs.filter(perfil__establecimiento=est) if est is not None else qs

    def get_inline_instances(self, request, obj=None):
        return super().get_inline_instances(request, obj) if obj else []

    def has_change_permission(self, request, obj=None):
        if obj is None:
            return super().has_change_permission(request, obj)
        return administra_establecimiento(request.user) and puede_editar_cuenta(request.user, obj)

    def has_delete_permission(self, request, obj=None):
        if obj is None:
            return super().has_delete_permission(request, obj)
        return administra_establecimiento(request.user) and puede_editar_cuenta(request.user, obj)

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        Perfil.objects.get_or_create(usuario=obj)


@admin.register(Establecimiento)
class EstablecimientoAdmin(SoloGestion, admin.ModelAdmin):
    list_display = ("nombre", "rbd", "oferta", "comuna", "director", "activo")

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        est = establecimiento_actual()
        return qs.filter(pk=est.pk) if est is not None and not es_superadmin(request.user) else qs

    def get_exclude(self, request, obj=None):
        return None if es_superadmin(request.user) else ("activo", "modulos", "sostenedor")

    def has_add_permission(self, request, *args):
        return es_superadmin(request.user) or (administra_establecimiento(request.user) and not Establecimiento.objects.exists())

    def has_delete_permission(self, request, obj=None):
        return es_superadmin(request.user)


@admin.register(Nivel)
class NivelAdmin(SoloGestion, admin.ModelAdmin):
    """Los niveles son comunes a todos los establecimientos: solo los modifica el superadministrador
    (o Dirección/UTP cuando la plataforma tiene un solo establecimiento)."""
    list_display = ("nombre", "orden", "ensenanza", "decreto_plan_estudios")

    def _puede(self, request):
        return es_superadmin(request.user) or (administra_establecimiento(request.user) and Establecimiento.objects.count() <= 1)

    def has_add_permission(self, request, *args):
        return self._puede(request)

    def has_change_permission(self, request, obj=None):
        return self._puede(request)

    def has_delete_permission(self, request, obj=None):
        return self._puede(request)


class AsignaturaCursoInline(admin.TabularInline):
    model = AsignaturaCurso
    extra = 1
    autocomplete_fields = ("asignatura",)


@admin.register(Curso)
class CursoAdmin(SoloGestion, admin.ModelAdmin):
    list_display = ("__str__", "nivel", "letra", "anio", "modalidad", "especialidad", "profesor_jefe", "combinado")
    list_filter = ("anio", "nivel")
    inlines = [AsignaturaCursoInline]


class CursoDelCombinadoInline(admin.TabularInline):
    model = Curso
    fk_name = "combinado"
    fields = ("nivel", "letra", "anio", "profesor_jefe")
    readonly_fields = ("nivel", "letra", "anio", "profesor_jefe")
    extra = 0
    can_delete = False
    verbose_name = "nivel del curso combinado"
    verbose_name_plural = "Niveles que forman la sala (se agregan desde cada curso, campo «curso combinado»)"

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(CursoCombinado)
class CursoCombinadoAdmin(SoloGestion, admin.ModelAdmin):
    """Escuelas rurales: agrupa dos o más niveles en una sala con un mismo profesor(a)."""
    list_display = ("__str__", "anio", "profesor")
    list_filter = ("anio",)
    inlines = [CursoDelCombinadoInline]


@admin.register(Asignatura)
class AsignaturaAdmin(SoloGestion, admin.ModelAdmin):
    list_display = ("nombre", "tipo", "incide_en_promedio", "orden")
    list_editable = ("orden", "incide_en_promedio")
    list_filter = ("tipo",)
    search_fields = ("nombre", "codigo")


@admin.register(EvaluacionPendiente)
class EvaluacionPendienteAdmin(SoloGestion, admin.ModelAdmin):
    tarea = "evaluaciones_pendientes"
    list_display = ("estudiante", "evaluacion", "motivo", "fecha_recuperacion", "estado", "registrado_por")
    list_filter = ("estado", "motivo")
    search_fields = ("estudiante__apellido_paterno", "estudiante__rut", "evaluacion__nombre")
    raw_id_fields = ("evaluacion", "estudiante")


@admin.register(AsignaturaCurso)
class AsignaturaCursoAdmin(SoloGestion, admin.ModelAdmin):
    list_display = ("asignatura", "curso", "profesor", "horas_semanales")
    list_filter = ("curso__anio", "curso__nivel", "asignatura__tipo")
    list_editable = ("profesor", "horas_semanales")


@admin.register(Estudiante)
class EstudianteAdmin(SoloGestion, admin.ModelAdmin):
    list_display = ("rut", "apellido_paterno", "apellido_materno", "nombres", "curso", "activo")
    list_filter = ("activo", "curso__anio", "curso__nivel", "curso")
    search_fields = ("rut", "nombres", "apellido_paterno", "apellido_materno")


@admin.register(Evaluacion)
class EvaluacionAdmin(SoloGestion, admin.ModelAdmin):
    tarea = "notas_editar_todas"
    list_display = ("nombre", "asignatura_curso", "semestre", "fecha", "ponderacion")
    list_filter = ("semestre", "asignatura_curso__curso")


@admin.register(Calificacion)
class CalificacionAdmin(SoloGestion, admin.ModelAdmin):
    tarea = "notas_editar_todas"
    list_display = ("estudiante", "evaluacion", "nota")
    list_filter = ("evaluacion__asignatura_curso__curso",)
    search_fields = ("estudiante__rut", "estudiante__apellido_paterno")


@admin.register(Anotacion)
class AnotacionAdmin(SoloGestion, admin.ModelAdmin):
    tarea = "convivencia"
    list_display = ("fecha", "estudiante", "tipo", "gravedad", "derivada", "protocolo", "autor")
    list_filter = ("tipo", "gravedad", "derivada", "estado_derivacion", "protocolo", "estudiante__curso")
    search_fields = ("estudiante__rut", "estudiante__apellido_paterno", "descripcion")


@admin.register(SolicitudCambio)
class SolicitudCambioAdmin(SoloGestion, admin.ModelAdmin):
    tarea = "solicitudes_resolver"
    list_display = ("estudiante", "solicitante", "estado", "creada", "revisor")
    list_filter = ("estado",)
    readonly_fields = ("cambios", "creada", "revisada")


@admin.register(Comentario)
class ComentarioAdmin(SoloGestion, admin.ModelAdmin):
    tarea = "comentarios"
    list_display = ("creado", "usuario", "tipo", "texto", "revisado")
    list_filter = ("tipo", "revisado")
    list_editable = ("revisado",)


@admin.register(Funcionario)
class FuncionarioAdmin(SoloGestion, admin.ModelAdmin):
    tarea = "funcionarios"
    list_display = ("rut", "apellido_paterno", "nombres", "cargo", "tipo_contrato", "horas_contrato", "activo")
    list_filter = ("cargo", "tipo_contrato", "activo")
    search_fields = ("rut", "nombres", "apellido_paterno")


@admin.register(RedApoyo)
class RedApoyoAdmin(SoloGestion, admin.ModelAdmin):
    tarea = "datos_sensibles"
    list_display = ("estudiante", "institucion", "programa", "vigente", "fecha_inicio")
    list_filter = ("institucion", "vigente")
    search_fields = ("estudiante__rut", "estudiante__apellido_paterno", "programa")


@admin.register(Entrevista)
class EntrevistaAdmin(SoloGestion, admin.ModelAdmin):
    tarea = "datos_sensibles"
    list_display = ("fecha", "estudiante", "tipo", "protocolo", "entrevistado", "entrevistador")
    list_filter = ("tipo", "protocolo")
    search_fields = ("estudiante__rut", "estudiante__apellido_paterno", "entrevistado")
