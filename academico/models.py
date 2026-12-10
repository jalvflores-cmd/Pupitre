from datetime import time as datetime_time
from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils import timezone

from .rut import formatear_rut, normalizar_rut, validar_rut
from .tenencia import DeEstablecimiento, PorEstablecimientoManager, establecimiento_actual

NOTA_MINIMA = Decimal("1.0")
NOTA_MAXIMA = Decimal("7.0")
NOTA_APROBACION = Decimal("4.0")


def anio_actual():
    return timezone.localdate().year


# Módulos activables por establecimiento. Cada uno pertenece a una de las seis herramientas de Pupitre
# (ver academico/herramientas.py); una herramienta se contrata activando sus módulos.
MODULOS = [
    ("libro", "Libro de clases digital (asistencia, leccionario, planificación, actividades lectivas)", True),
    ("notas", "Notas e informes (libro de notas, informes, actas, certificados)", True),
    ("convivencia", "Convivencia escolar", True),
    ("protocolos", "Protocolos y normativa de convivencia", True),
    ("pie", "PIE e inclusión (informe de avance, PACI, horas PIE)", True),
    ("utp", "Gestión UTP y curricular (OA, ensayos, horarios, animaciones 3D)", True),
    ("funcionarios", "Funcionarios y dotación", True),
    ("asistencia_personal", "Asistencia del personal", True),
    ("sep", "Gestión PME / SEP", True),
    ("revision_pme", "Revisión del PME (PEI, Marco para la Buena Dirección, planes territoriales)", True),
    ("asistente", "Asistente, calendario y avisos", True),
    ("inventario", "Inventario y recursos", False),
]
# El antiguo módulo «curricular» quedó dividido en estas cuatro herramientas (migración 0049).
MODULO_CURRICULAR_ANTIGUO = ("libro", "notas", "pie", "utp")
MODULOS_DISPONIBLES = [m for m in MODULOS if m[2]]


def modulos_por_defecto():
    return [m[0] for m in MODULOS_DISPONIBLES]


# Cargos de un establecimiento a los que el superadministrador puede habilitar o quitar cada módulo.
ROLES_CON_PERMISOS = ["ADMIN", "DIRECTOR", "UTP", "INSPECTOR", "CONVIVENCIA", "PROFESOR"]


class Sostenedor(models.Model):
    """Entidad sostenedora (corporación, fundación, DAEM/SLEP, etc.) que agrupa uno o más establecimientos.

    Niveles de la plataforma: superadministrador › sostenedor (con su propio administrador de plataforma) ›
    establecimiento (con su administrador de plataforma). Un establecimiento sin sostenedor funciona «solo».
    """

    nombre = models.CharField(max_length=200)
    rut = models.CharField("RUT", max_length=15, blank=True)
    activo = models.BooleanField(default=True)
    es_slep = models.BooleanField("es un Servicio Local de Educación Pública (SLEP)", default=False)
    modulos = models.JSONField("módulos que pueden usar sus establecimientos", default=modulos_por_defecto, blank=True)

    class Meta:
        verbose_name = "sostenedor"
        verbose_name_plural = "sostenedores"
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre


class Establecimiento(models.Model):
    """Un establecimiento de la plataforma, con sus datos, usuarios, cursos y estudiantes."""

    class Oferta(models.TextChoices):
        BASICA = "BASICA", "Escuela básica"
        HC = "HC", "Liceo Científico-Humanista"
        TP = "TP", "Liceo Técnico-Profesional"
        POLIVALENTE = "POLIVALENTE", "Liceo Polivalente (HC y TP)"
        COMPLETO = "COMPLETO", "Básica y Media"

    nombre = models.CharField(max_length=200)
    sostenedor = models.ForeignKey(Sostenedor, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="establecimientos",
                                   help_text="Vacío = establecimiento independiente (con su propio administrador).")
    oferta = models.CharField("tipo de establecimiento", max_length=20, choices=Oferta.choices, default=Oferta.BASICA)
    activo = models.BooleanField(default=True)
    modulos = models.JSONField("módulos activos", default=modulos_por_defecto, blank=True)
    permisos_roles = models.JSONField("cargos con acceso a cada módulo", default=dict, blank=True,
                                      help_text="{módulo: [cargos]}. Un módulo sin entrada queda para todos los cargos.")
    permisos_tareas = models.JSONField("cargos autorizados para cada tarea", default=dict, blank=True,
                                       help_text="{tarea: [cargos]}. Una tarea sin entrada usa los cargos por defecto.")
    rbd = models.CharField("RBD", max_length=20, blank=True)
    direccion = models.CharField("dirección", max_length=200, blank=True)
    comuna = models.CharField(max_length=100, blank=True)
    telefono = models.CharField("teléfono", max_length=50, blank=True)
    director = models.CharField("nombre del director(a)", max_length=200, blank=True)
    jefe_utp = models.CharField("nombre del jefe(a) de UTP", max_length=200, blank=True)
    region = models.CharField("región", max_length=100, blank=True)
    resolucion_reconocimiento = models.CharField(
        "decreto o resolución de reconocimiento oficial", max_length=200, blank=True,
        help_text="Ej.: Resolución Exenta N° 1234 de 1981. Aparece en el certificado anual de estudios.")
    alta_concentracion = models.BooleanField(
        "establecimiento con 80 % o más de alumnos prioritarios", default=False,
        help_text="Si se marca, los docentes de pre-kínder a 4° básico tienen proporción 60/40 (Ley 20.903).")
    pct_prioritarios = models.DecimalField(
        "% de estudiantes prioritarios", max_digits=5, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("100"))],
        help_text="Concentración de alumnos prioritarios (Ley 20.248). Define la asignación por alta concentración.")
    rural = models.BooleanField("establecimiento rural", default=False)
    epja = models.BooleanField(
        "imparte EPJA (educación de personas jóvenes y adultas)", default=False,
        help_text="Módulo opcional que activa la Dirección: habilita los niveles EPJA en el libro de clases, sus "
                  "módulos de formación instrumental y sus OA en el currículum.")
    conceptos_basica = models.BooleanField(
        "evaluar con conceptos de 1° a 4° básico", default=False,
        help_text="Las notas de 1° a 4° básico se ingresan y muestran como MB, B, S o I. El certificado anual y el "
                  "acta siguen en escala 1,0 a 7,0 (Decreto 67/2018), con la equivalencia de cada concepto.")
    hora_asistencia = models.TimeField(
        "hora de la asistencia diaria", default=datetime_time(10, 0),
        help_text="La asistencia del día se toma de la clase que está en curso a esta hora (o la más cercana).")
    asistente_ia = models.BooleanField(
        "sugerencias con inteligencia artificial", default=False,
        help_text="El asistente puede pedir a la IA de la plataforma (Claude o Gemini) sugerencias a partir de los "
                  "avisos del día y propuestas de clase. Solo se envían conteos, títulos de avisos y OA, nunca nombres "
                  "ni RUT de estudiantes. Requiere que el superadministrador haya configurado la IA.")
    logo = models.BinaryField("logo institucional", null=True, blank=True, editable=False)
    color_principal = models.CharField(
        "color institucional", max_length=7, blank=True,
        help_text="Color del menú y los botones. Vacío = azul de Pupitre.")
    color_acento = models.CharField(
        "color de acento", max_length=7, blank=True,
        help_text="Segundo color institucional: detalles del menú y botones destacados. Vacío = amarillo de Pupitre.")
    portada = models.BinaryField("foto de portada", null=True, blank=True, editable=False)
    lema = models.CharField("lema o sello", max_length=150, blank=True,
                            help_text="Aparece bajo el nombre del establecimiento en la portada del inicio.")
    mensaje_inicio = models.TextField(
        "aviso para la comunidad", blank=True,
        help_text="Mensaje que todos los usuarios ven en el inicio (ej.: reunión de apoderados, cambio de horario). "
                  "Vacío = no se muestra.")

    class Noticias(models.TextChoices):
        AMBAS = "AMBAS", "Mineduc y Comunidad Escolar"
        MINEDUC = "MINEDUC", "Solo Mineduc"
        COMUNIDAD = "COMUNIDAD", "Solo Comunidad Escolar"
        NINGUNA = "NINGUNA", "No mostrar noticias"

    noticias = models.CharField(
        "noticias en el inicio", max_length=10, choices=Noticias.choices, default=Noticias.AMBAS,
        help_text="Titulares públicos del Ministerio de Educación, con enlace a la nota original.")
    pie_documentos = models.CharField(
        "texto al pie de los documentos internos", max_length=200, blank=True,
        help_text="Ej.: lema o dirección del establecimiento. Aparece en Excel y entrevistas (no en documentos oficiales).")
    respaldo_carpeta_extra = models.CharField(
        "carpeta adicional para respaldos", max_length=300, blank=True,
        help_text="Opcional. Ej.: E:\\Respaldos Pupitre (disco externo). Cada respaldo también se copia ahí.")
    respaldo_conservar = models.PositiveSmallIntegerField(
        "respaldos a conservar", default=30, help_text="Los más antiguos se borran automáticamente.")
    # Protección de datos personales (Ley 19.628 y Ley 21.719)
    exigir_segundo_factor = models.BooleanField(
        "exigir verificación en dos pasos a los cargos directivos", default=True,
        help_text="Dirección, UTP, Inspectoría, Convivencia y administración deben confirmar su ingreso con un código "
                  "de una aplicación autenticadora del celular.")
    conservacion_anios = models.PositiveSmallIntegerField(
        "años de conservación tras el retiro", default=5,
        help_text="Pasado este plazo desde la fecha de retiro, se anonimizan los datos que no exige la normativa "
                  "(contacto, entrevistas, redes de apoyo, diagnóstico y PACI). Notas, asistencia, anotaciones y actas "
                  "se conservan siempre.")
    privacidad_contacto = models.CharField(
        "contacto para protección de datos", max_length=200, blank=True,
        help_text="Correo o teléfono donde apoderados y estudiantes pueden ejercer sus derechos (aparece en la "
                  "política de privacidad).")

    class Meta:
        verbose_name = "establecimiento"
        verbose_name_plural = "establecimientos"
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre

    @classmethod
    def actual(cls):
        """El establecimiento con que se está trabajando (o el primero, en la instalación de un solo colegio)."""
        est = establecimiento_actual()
        if est is not None:
            return est
        return cls.objects.order_by("pk").first() or cls(nombre="Establecimiento educacional")

    def tiene_modulo(self, codigo):
        """Activo en el establecimiento, permitido por su sostenedor y ofrecido por la instalación."""
        from .herramientas import modulo_permitido

        if codigo not in (self.modulos or []) or not modulo_permitido(codigo):
            return False
        sost = self.sostenedor if self.sostenedor_id else None
        return sost is None or codigo in (sost.modulos or [])

    def tiene_alguno(self, codigos):
        """¿Tiene activo alguno de los módulos? (acepta un código o una tupla de códigos)."""
        if isinstance(codigos, str):
            codigos = (codigos,)
        return any(self.tiene_modulo(c) for c in codigos)

    def rol_puede(self, codigo, rol):
        """¿El cargo puede usar el módulo? Los cargos del sostenedor y el superadministrador no se restringen."""
        if rol not in ROLES_CON_PERMISOS:
            return True
        roles = (self.permisos_roles or {}).get(codigo)
        return roles is None or rol in roles


class Perfil(models.Model):
    class Rol(models.TextChoices):
        SUPERADMIN = "SUPERADMIN", "Superadministrador(a) de la plataforma"
        ADMIN_SOSTENEDOR = "ADMIN_SOSTENEDOR", "Administrador(a) de plataforma del sostenedor"
        SOSTENEDOR = "SOSTENEDOR", "Sostenedor(a)"
        ADMIN = "ADMIN", "Administrador(a) de plataforma del establecimiento"
        DIRECTOR = "DIRECTOR", "Director(a)"
        UTP = "UTP", "Jefe(a) de UTP"
        INSPECTOR = "INSPECTOR", "Inspector(a) general"
        CONVIVENCIA = "CONVIVENCIA", "Encargado(a) de convivencia"
        ORIENTADOR = "ORIENTADOR", "Orientador(a)"
        DUPLA = "DUPLA", "Dupla psicosocial (psicólogo/a o trabajador/a social)"
        PIE = "PIE", "Coordinador(a) PIE"
        SEP = "SEP", "Encargado(a) SEP"
        CICLO = "CICLO", "Coordinador(a) de ciclo"
        SECRETARIA = "SECRETARIA", "Secretaría / administrativo(a)"
        PROFESOR = "PROFESOR", "Profesor(a)"
        EDUCADORA = "EDUCADORA", "Educador(a) de párvulos"

    usuario = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="perfil")
    rol = models.CharField(max_length=20, choices=Rol.choices, default=Rol.PROFESOR)
    rut = models.CharField("RUT", max_length=15, blank=True, validators=[validar_rut])
    establecimiento = models.ForeignKey(Establecimiento, on_delete=models.CASCADE, null=True, blank=True,
                                        related_name="perfiles",
                                        help_text="Vacío solo para el superadministrador y los usuarios de un sostenedor.")
    sostenedor = models.ForeignKey(Sostenedor, on_delete=models.CASCADE, null=True, blank=True,
                                   related_name="perfiles",
                                   help_text="Solo para usuarios del sostenedor: trabajan en todos sus establecimientos.")
    ultima_actividad = models.DateTimeField("última actividad", null=True, blank=True, editable=False)
    debe_cambiar_clave = models.BooleanField(
        "debe cambiar la contraseña", default=False,
        help_text="Se marca al restablecer la contraseña: al ingresar, la persona debe elegir una nueva.")
    # Verificación en dos pasos (TOTP, RFC 6238)
    totp_secreto = models.CharField(max_length=64, blank=True, editable=False)
    totp_activo = models.BooleanField("verificación en dos pasos activa", default=False, editable=False)
    totp_ultimo_paso = models.BigIntegerField(default=0, editable=False)
    codigos_respaldo = models.JSONField(default=list, blank=True, editable=False)

    class Meta:
        verbose_name = "perfil"
        verbose_name_plural = "perfiles"

    def __str__(self):
        return f"{self.usuario.get_full_name() or self.usuario.username} ({self.get_rol_display()})"

    @property
    def es_gestion(self):
        """Equipo directivo pedagógico (Dirección y UTP). Lo técnico (configuración, cuentas) es del administrador."""
        return self.rol in (self.Rol.DIRECTOR, self.Rol.UTP, self.Rol.SUPERADMIN)

    @property
    def es_tecnico(self):
        """Administración técnica de la plataforma."""
        return self.rol in (self.Rol.ADMIN, self.Rol.ADMIN_SOSTENEDOR, self.Rol.SUPERADMIN)

    @property
    def es_docente(self):
        return self.rol in (self.Rol.PROFESOR, self.Rol.EDUCADORA)

    @property
    def es_superadmin(self):
        return self.rol == self.Rol.SUPERADMIN

    @property
    def de_sostenedor(self):
        """Usuario del nivel sostenedor: trabaja en todos los establecimientos de su sostenedor."""
        return bool(self.sostenedor_id) and self.rol in (self.Rol.SOSTENEDOR, self.Rol.ADMIN_SOSTENEDOR)

    @property
    def administra(self):
        """Administradores de plataforma (crean usuarios y configuran el establecimiento)."""
        return self.rol in (self.Rol.SUPERADMIN, self.Rol.ADMIN_SOSTENEDOR, self.Rol.ADMIN)

    @property
    def ve_todo(self):
        """Roles que consultan todos los cursos y niveles."""
        return self.rol not in (self.Rol.PROFESOR, self.Rol.EDUCADORA)

    @property
    def gestiona_convivencia(self):
        return self.rol in (self.Rol.DIRECTOR, self.Rol.UTP, self.Rol.INSPECTOR, self.Rol.CONVIVENCIA,
                            self.Rol.SUPERADMIN, self.Rol.ADMIN, self.Rol.ADMIN_SOSTENEDOR)

    def save(self, *args, **kwargs):
        if self.rut:
            self.rut = normalizar_rut(self.rut)
        if self.rol not in (self.Rol.SOSTENEDOR, self.Rol.ADMIN_SOSTENEDOR):
            self.sostenedor = None
        if not self.establecimiento_id and self.rol != self.Rol.SUPERADMIN and not self.de_sostenedor:
            from .tenencia import establecimiento_por_defecto
            self.establecimiento = establecimiento_por_defecto()
        super().save(*args, **kwargs)
        # Director(a) y Jefe(a) de UTP pueden entrar al panel de administración.
        debe_ser_staff = self.es_gestion or self.es_tecnico or self.usuario.is_superuser
        if self.usuario.is_staff != debe_ser_staff:
            self.usuario.is_staff = debe_ser_staff
            self.usuario.save(update_fields=["is_staff"])


class UsoDiario(models.Model):
    """Un registro por usuario y día con las secciones de la plataforma que usó (para «Funcionarios en la plataforma»)."""
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="uso_diario")
    fecha = models.DateField()
    secciones = models.JSONField(default=list, blank=True)

    class Meta:
        verbose_name = "uso diario"
        verbose_name_plural = "uso diario"
        constraints = [models.UniqueConstraint(fields=["usuario", "fecha"], name="uso_diario_unico")]
        indexes = [models.Index(fields=["fecha"])]

    def __str__(self):
        return f"{self.usuario} · {self.fecha}"


class Nivel(models.Model):
    class Ensenanza(models.TextChoices):
        PARVULARIA = "PARVULARIA", "Educación Parvularia"
        BASICA = "BASICA", "Enseñanza Básica"
        MEDIA = "MEDIA", "Enseñanza Media"
        EPJA_BASICA = "EPJA_BASICA", "Educación Básica de Personas Jóvenes y Adultas"
        EPJA_MEDIA = "EPJA_MEDIA", "Educación Media de Personas Jóvenes y Adultas"

    nombre = models.CharField(max_length=50, unique=True, help_text="Ej.: 1° Básico, III Medio")
    orden = models.PositiveSmallIntegerField(default=0, help_text="Para ordenar los niveles de menor a mayor")
    ensenanza = models.CharField("tipo de enseñanza", max_length=20, choices=Ensenanza.choices, blank=True)
    decreto_plan_estudios = models.CharField(
        "decreto del plan de estudios", max_length=200, blank=True,
        help_text="Aparece en el certificado anual de estudios. Ej.: Decreto Exento N° 2960 de 2012.")

    class Meta:
        ordering = ["orden", "nombre"]
        verbose_name_plural = "niveles"

    def __str__(self):
        return self.nombre


class CursoCombinado(DeEstablecimiento):
    """Curso combinado (multigrado) de una escuela rural: estudiantes de dos o más niveles en una misma sala y con
    un mismo profesor(a).

    Cada nivel sigue siendo un `Curso` propio, como lo exige SIGE y el Decreto 67/2018: sus estudiantes tienen las
    notas, el acta, el certificado y los OA de su nivel. El curso combinado los agrupa para planificar y registrar
    una sola clase multigrado (actividad común y OA de cada nivel) y tomar la asistencia de toda la sala de una vez.
    """

    nombre = models.CharField(max_length=100, blank=True,
                              help_text="Vacío = se arma con los niveles (ej.: «Combinado 1°, 2° y 3° Básico»).")
    anio = models.PositiveSmallIntegerField("año", default=anio_actual)
    profesor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="combinados",
        verbose_name="profesor(a) a cargo",
        help_text="Docente de la sala. Puede ser el profesor(a) encargado(a) o director(a) que también hace clases.")
    observaciones = models.TextField(blank=True)

    class Meta:
        verbose_name = "curso combinado (multigrado)"
        verbose_name_plural = "cursos combinados (multigrado)"
        ordering = ["-anio", "id"]

    def __str__(self):
        return self.nombre_mostrado

    @property
    def niveles(self):
        return [c.nivel for c in self.cursos.select_related("nivel").order_by("nivel__orden")]

    @property
    def nombre_mostrado(self):
        if self.nombre:
            return self.nombre
        if not self.pk:
            return "Curso combinado"
        nombres = [n.nombre for n in self.niveles]
        if not nombres:
            return "Curso combinado (sin niveles)"
        # «1° Básico», «2° Básico», «3° Básico» → «Combinado 1°, 2° y 3° Básico»
        sufijos = {n.split(" ", 1)[1] if " " in n else "" for n in nombres}
        if len(sufijos) == 1 and all("°" in n for n in nombres):
            cortos = [n.split(" ", 1)[0] for n in nombres]
            return f"Combinado {', '.join(cortos[:-1])} y {cortos[-1]} {sufijos.pop()}".strip()
        return "Combinado " + ", ".join(nombres[:-1]) + " y " + nombres[-1] if len(nombres) > 1 else nombres[0]


class Curso(DeEstablecimiento):
    class Modalidad(models.TextChoices):
        HC = "HC", "Científico-Humanista"
        TP = "TP", "Técnico-Profesional"

    nivel = models.ForeignKey(Nivel, on_delete=models.PROTECT, related_name="cursos")
    letra = models.CharField(max_length=5, help_text="Ej.: A, B")
    anio = models.PositiveSmallIntegerField("año", default=anio_actual)
    profesor_jefe = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="jefaturas", verbose_name="profesor(a) jefe",
    )
    modalidad = models.CharField(max_length=2, choices=Modalidad.choices, blank=True,
                                 help_text="Solo Enseñanza Media.")
    especialidad = models.CharField(max_length=120, blank=True, help_text="Solo TP. Ej.: Administración")
    mencion = models.CharField("mención", max_length=120, blank=True, help_text="Solo TP. Ej.: Recursos Humanos")
    decreto_plan_estudios = models.CharField(
        "decreto del plan de estudios", max_length=200, blank=True,
        help_text="Si se deja vacío se usa el del nivel. Útil en Media TP (cada especialidad tiene el suyo).")
    combinado = models.ForeignKey(
        CursoCombinado, on_delete=models.SET_NULL, null=True, blank=True, related_name="cursos",
        verbose_name="curso combinado (multigrado)",
        help_text="Escuelas rurales: el nivel comparte sala y profesor(a) con otros niveles. Notas, acta y "
                  "certificado siguen siendo de este curso.")

    class Meta:
        ordering = ["-anio", "nivel__orden", "letra"]
        constraints = [models.UniqueConstraint(fields=["establecimiento", "nivel", "letra", "anio"],
                                               name="curso_unico_por_establecimiento")]

    def __str__(self):
        return f"{self.nivel} {self.letra} ({self.anio})"

    @property
    def nombre_corto(self):
        return f"{self.nivel} {self.letra}"

    @property
    def es_epja(self):
        """Curso de Educación de Personas Jóvenes y Adultas (módulo opcional EPJA)."""
        if self.nivel.ensenanza in (Nivel.Ensenanza.EPJA_BASICA, Nivel.Ensenanza.EPJA_MEDIA):
            return True
        from .curriculo import es_grado_epja, grado_de_curso
        return es_grado_epja(grado_de_curso(self))

    @property
    def decreto_plan(self):
        return self.decreto_plan_estudios or self.nivel.decreto_plan_estudios

    @property
    def descripcion_modalidad(self):
        if self.modalidad == self.Modalidad.TP and self.especialidad:
            return f"TP · {self.especialidad}" + (f" (mención {self.mencion})" if self.mencion else "")
        return self.get_modalidad_display()


class Religion(models.TextChoices):
    CATOLICA = "CATOLICA", "Católica"
    EVANGELICA = "EVANGELICA", "Evangélica"
    NO_OPTA = "NO_OPTA", "No opta (eximido de Religión)"


class Asignatura(DeEstablecimiento):
    class Tipo(models.TextChoices):
        ASIGNATURA = "ASIGNATURA", "Asignatura del plan de estudios"
        DIFERENCIADA = "DIFERENCIADA", "Plan diferenciado HC (electivo)"
        MODULO_TP = "MODULO_TP", "Módulo de especialidad TP"
        TALLER = "TALLER", "Taller JEC"
        FLEXIBLE = "FLEXIBLE", "Modalidad flexible (adultos, reingreso u otra)"
        MODULO_EPJA = "MODULO_EPJA", "Formación instrumental EPJA"

    nombre = models.CharField(max_length=100)
    codigo = models.CharField("código", max_length=20, blank=True)
    orden = models.PositiveSmallIntegerField(default=0)
    tipo = models.CharField(max_length=20, choices=Tipo.choices, default=Tipo.ASIGNATURA)
    incide_en_promedio = models.BooleanField(
        "incide en el promedio y la promoción", default=True,
        help_text="Desmarcar para Religión u Orientación (Decreto 67/2018).")
    con_concepto = models.BooleanField(
        "se informa con concepto", default=False,
        help_text="Marcar si en los informes se muestra concepto (MB, B, S, I) en vez de nota.")
    religion = models.CharField(
        "credo", max_length=20, choices=[c for c in Religion.choices if c[0] != "NO_OPTA"], blank=True,
        help_text="Solo para Religión: la cursan únicamente los estudiantes de este credo.")

    class Meta:
        ordering = ["orden", "nombre"]
        constraints = [models.UniqueConstraint(fields=["establecimiento", "nombre"],
                                               name="asignatura_unica_por_establecimiento")]

    def __str__(self):
        return self.nombre


class AsignaturaCurso(models.Model):
    """Carga académica: qué asignatura se dicta en qué curso y quién la dicta."""
    objects = PorEstablecimientoManager.por("curso__establecimiento")
    todos = models.Manager()


    curso = models.ForeignKey(Curso, on_delete=models.CASCADE, related_name="asignaturas_curso")
    asignatura = models.ForeignKey(Asignatura, on_delete=models.PROTECT, related_name="cursos")
    profesor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="asignaturas_curso", verbose_name="profesor(a)",
    )
    horas_semanales = models.DecimalField("horas semanales", max_digits=4, decimal_places=1, null=True, blank=True)
    espacio = models.ForeignKey(
        "EspacioEspecial", on_delete=models.SET_NULL, null=True, blank=True, related_name="asignaturas_curso",
        verbose_name="sala o espacio especial",
        help_text="Si la asignatura se hace en un espacio compartido (laboratorio, gimnasio…). Vacío = sala del curso.")

    class Meta:
        verbose_name = "asignatura del curso (carga académica)"
        verbose_name_plural = "carga académica"
        ordering = ["curso", "asignatura__tipo", "asignatura__orden", "asignatura__nombre"]
        constraints = [models.UniqueConstraint(fields=["curso", "asignatura"], name="asignatura_curso_unica")]

    def __str__(self):
        return f"{self.asignatura} – {self.curso.nombre_corto}"


class Estudiante(DeEstablecimiento):
    rut = models.CharField("RUT", max_length=15, validators=[validar_rut])
    nombres = models.CharField(max_length=100)
    apellido_paterno = models.CharField(max_length=100)
    apellido_materno = models.CharField(max_length=100, blank=True)
    fecha_nacimiento = models.DateField("fecha de nacimiento", null=True, blank=True)
    curso = models.ForeignKey(Curso, on_delete=models.SET_NULL, null=True, blank=True, related_name="estudiantes")
    # Contacto
    direccion = models.CharField("dirección", max_length=200, blank=True)
    comuna = models.CharField(max_length=100, blank=True)
    codigo_comuna = models.CharField("código comuna (SIGE)", max_length=10, blank=True)
    telefono = models.CharField("teléfono", max_length=30, blank=True)
    celular = models.CharField(max_length=30, blank=True)
    email = models.EmailField("correo electrónico", blank=True)
    # Datos de la nómina SIGE
    codigo_etnia = models.CharField("código etnia (SIGE)", max_length=5, blank=True,
                                    help_text="0 = no pertenece a pueblo originario.")
    fecha_incorporacion = models.DateField("fecha de incorporación al curso", null=True, blank=True)
    fecha_retiro = models.DateField("fecha de retiro", null=True, blank=True)
    anonimizado_en = models.DateField(
        "datos no obligatorios anonimizados el", null=True, blank=True, editable=False,
        help_text="Fecha en que se aplicó la política de conservación (Ley 21.719).")
    promedio_sige = models.DecimalField("promedio final informado en SIGE", max_digits=2, decimal_places=1,
                                        null=True, blank=True)
    # Apoderado y emergencias
    apoderado_nombre = models.CharField("nombre del apoderado(a)", max_length=200, blank=True)
    apoderado_rut = models.CharField("RUT del apoderado(a)", max_length=15, blank=True, validators=[validar_rut])
    apoderado_telefono = models.CharField("teléfono del apoderado(a)", max_length=30, blank=True)
    telefono_emergencia = models.CharField("teléfono de emergencia", max_length=30, blank=True)
    contacto_emergencia = models.CharField("contacto de emergencia", max_length=200, blank=True)
    genero = models.CharField("género", max_length=1, choices=[("F", "Femenino"), ("M", "Masculino")], blank=True)
    religion = models.CharField("clase de Religión", max_length=20, choices=Religion.choices, blank=True,
                                help_text="Según la encuesta de opción de Religión que firma el apoderado.")
    porcentaje_asistencia = models.DecimalField(
        "% de asistencia", max_digits=5, decimal_places=1, null=True, blank=True,
        validators=[MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("100"))],
        help_text="Asistencia anual; se puede cargar desde la nómina SIGE.")
    activo = models.BooleanField(default=True, help_text="Desmarcar si el estudiante se retiró")
    # Necesidades educativas especiales y Programa de Integración Escolar (lo registra la coordinación PIE).
    # Son dos datos distintos: un estudiante puede tener diagnóstico de NEE sin pertenecer al programa.
    pie = models.CharField("tipo de NEE (según diagnóstico)", max_length=12, blank=True, choices=[
        ("TRANSITORIA", "NEE transitoria"), ("PERMANENTE", "NEE permanente")])
    pie_diagnostico = models.CharField("diagnóstico", max_length=200, blank=True)
    en_pie = models.BooleanField("pertenece al Programa de Integración (PIE)", default=False,
                                 help_text="Solo los estudiantes con diagnóstico que están en el programa tienen "
                                           "informe de avance PIE.")
    pie_fecha_ingreso = models.DateField("fecha de ingreso al PIE", null=True, blank=True)
    pie_apoyos = models.TextField("apoyos y adecuaciones", blank=True)
    # Ley SEP 20.248 (lo registra Dirección o el encargado(a) SEP según la resolución anual del Mineduc)
    sep = models.CharField("condición SEP", max_length=12, blank=True, choices=[
        ("PRIORITARIO", "Prioritario(a)"), ("PREFERENTE", "Preferente")])

    class Meta:
        ordering = ["apellido_paterno", "apellido_materno", "nombres"]
        constraints = [models.UniqueConstraint(fields=["establecimiento", "rut"],
                                               name="estudiante_rut_unico_por_establecimiento")]

    def __str__(self):
        return self.nombre_completo

    def save(self, *args, **kwargs):
        self.rut = normalizar_rut(self.rut)
        if self.apoderado_rut:
            self.apoderado_rut = normalizar_rut(self.apoderado_rut)
        anterior = None
        if self.pk:
            anterior = Estudiante.todos.filter(pk=self.pk).values("curso_id", "activo").first()
        super().save(*args, **kwargs)
        Matricula.sincronizar(self, anterior)

    @property
    def nombre_completo(self):
        return " ".join(p for p in [self.apellido_paterno, self.apellido_materno] if p) + f", {self.nombres}"

    def cursa(self, asignatura):
        """False si la asignatura es Religión de otro credo (o el estudiante no opta por Religión)."""
        return not asignatura.religion or self.religion == asignatura.religion

    @property
    def rut_formateado(self):
        return formatear_rut(self.rut)

    @property
    def diagnosticado(self):
        """Tiene diagnóstico de NEE registrado (esté o no en el PIE)."""
        return bool(self.pie or self.pie_diagnostico)

    @property
    def con_informe_pie(self):
        """Diagnosticado(a) y perteneciente al programa: le corresponde informe de avance PIE."""
        return self.en_pie and self.diagnosticado


class Evaluacion(models.Model):
    objects = PorEstablecimientoManager.por("asignatura_curso__curso__establecimiento")
    todos = models.Manager()

    class Semestre(models.IntegerChoices):
        PRIMERO = 1, "1er semestre"
        SEGUNDO = 2, "2do semestre"

    asignatura_curso = models.ForeignKey(AsignaturaCurso, on_delete=models.CASCADE, related_name="evaluaciones")
    nombre = models.CharField(max_length=100)
    fecha = models.DateField(null=True, blank=True)
    semestre = models.PositiveSmallIntegerField(choices=Semestre.choices, default=Semestre.PRIMERO)
    ponderacion = models.DecimalField(
        "ponderación", max_digits=5, decimal_places=2, default=Decimal("1"),
        validators=[MinValueValidator(Decimal("0.01"))],
        help_text="Peso relativo dentro del semestre. Use 1 para que todas pesen igual, o porcentajes (ej. 30, 70).",
    )

    class Meta:
        verbose_name = "evaluación"
        verbose_name_plural = "evaluaciones"
        ordering = ["semestre", "fecha", "id"]

    def __str__(self):
        return f"{self.nombre} (S{self.semestre})"


class Calificacion(models.Model):
    objects = PorEstablecimientoManager.por("estudiante__establecimiento")
    todos = models.Manager()

    evaluacion = models.ForeignKey(Evaluacion, on_delete=models.CASCADE, related_name="calificaciones")
    estudiante = models.ForeignKey(Estudiante, on_delete=models.CASCADE, related_name="calificaciones")
    nota = models.DecimalField(
        max_digits=2, decimal_places=1,
        validators=[MinValueValidator(NOTA_MINIMA), MaxValueValidator(NOTA_MAXIMA)],
    )

    class Meta:
        verbose_name = "calificación"
        verbose_name_plural = "calificaciones"
        constraints = [models.UniqueConstraint(fields=["evaluacion", "estudiante"], name="calificacion_unica")]

    def __str__(self):
        return f"{self.estudiante} – {self.evaluacion}: {self.nota}"


class CambioNota(models.Model):
    """Historial de cada nota corregida o borrada: valor anterior, valor nuevo, quién y cuándo. Lo registra solo la
    plataforma (libro de notas, importación o panel); nadie lo edita. La primera vez que se ingresa una nota no se
    registra aquí (queda en la bitácora)."""

    objects = PorEstablecimientoManager.por("estudiante__establecimiento")
    todos = models.Manager()

    estudiante = models.ForeignKey(Estudiante, on_delete=models.CASCADE, related_name="cambios_nota")
    evaluacion = models.ForeignKey(Evaluacion, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="cambios_nota")
    asignatura_curso = models.ForeignKey(AsignaturaCurso, on_delete=models.SET_NULL, null=True, blank=True,
                                         related_name="cambios_nota")
    descripcion = models.CharField("evaluación", max_length=250)
    anterior = models.DecimalField("nota anterior", max_digits=2, decimal_places=1)
    nueva = models.DecimalField("nota nueva", max_digits=2, decimal_places=1, null=True, blank=True,
                                help_text="Vacía si la nota se borró.")
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                related_name="+")
    usuario_nombre = models.CharField(max_length=150, blank=True)
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "cambio de nota"
        verbose_name_plural = "historial de cambios de notas"
        ordering = ["-fecha"]

    @classmethod
    def registrar(cls, calificacion, anterior, nueva):
        from .tenencia import usuario_actual

        user = usuario_actual()
        ev = Evaluacion.todos.filter(pk=calificacion.evaluacion_id).select_related(
            "asignatura_curso__asignatura", "asignatura_curso__curso__nivel").first()
        ac = ev.asignatura_curso if ev else None
        descripcion = f"{ac.asignatura} · {ev.nombre} · {ac.curso.nombre_corto}" if ev else "Evaluación eliminada"
        cls.todos.create(estudiante_id=calificacion.estudiante_id, evaluacion=ev, asignatura_curso=ac,
                         descripcion=descripcion[:250], anterior=anterior, nueva=nueva,
                         usuario=user, usuario_nombre=(user.get_full_name() or user.username)[:150] if user else "")


@receiver(models.signals.pre_save, sender=Calificacion)
def _nota_anterior(sender, instance, **kwargs):
    instance._nota_anterior = (Calificacion.todos.filter(pk=instance.pk).values_list("nota", flat=True).first()
                               if instance.pk else None)


@receiver(post_save, sender=Calificacion)
def _registrar_cambio_nota(sender, instance, created, raw=False, **kwargs):
    anterior = getattr(instance, "_nota_anterior", None)
    if not raw and not created and anterior is not None and Decimal(anterior) != Decimal(instance.nota):
        CambioNota.registrar(instance, anterior, instance.nota)


@receiver(models.signals.post_delete, sender=Calificacion)
def _registrar_nota_borrada(sender, instance, origin=None, **kwargs):
    # Solo notas borradas una a una (o en grupo desde el libro). Si se borra la evaluación, el estudiante o el curso
    # completo, las notas caen en cascada y el registro queda en la bitácora.
    if isinstance(origin, Calificacion) or getattr(origin, "model", None) is Calificacion:
        CambioNota.registrar(instance, instance.nota, None)


class EvaluacionPendiente(models.Model):
    """Motivo y recuperación de una evaluación que el estudiante no rindió (sin nota en una evaluación ya aplicada).

    El listado de evaluaciones atrasadas se calcula solo (evaluación aplicada al curso y sin nota del estudiante);
    este registro guarda lo que UTP o el docente anotan: por qué falta y cuándo se recupera.
    """
    objects = PorEstablecimientoManager.por("estudiante__establecimiento")
    todos = models.Manager()

    class Motivo(models.TextChoices):
        AUSENCIA = "AUSENCIA", "Ausencia sin justificar"
        LICENCIA = "LICENCIA", "Licencia médica"
        JUSTIFICADA = "JUSTIFICADA", "Ausencia justificada por el apoderado(a)"
        ACTIVIDAD = "ACTIVIDAD", "Actividad o representación del establecimiento"
        RETIRO = "RETIRO", "Retiro anticipado de clases"
        INGRESO = "INGRESO", "Ingreso posterior a la evaluación"
        NO_ENTREGA = "NO_ENTREGA", "No entregó el trabajo o la prueba"
        OTRO = "OTRO", "Otro"

    class Estado(models.TextChoices):
        PENDIENTE = "PENDIENTE", "Pendiente"
        AGENDADA = "AGENDADA", "Recuperación agendada"
        CERRADA = "CERRADA", "Cerrada sin nota"

    evaluacion = models.ForeignKey(Evaluacion, on_delete=models.CASCADE, related_name="pendientes")
    estudiante = models.ForeignKey(Estudiante, on_delete=models.CASCADE, related_name="evaluaciones_pendientes")
    motivo = models.CharField(max_length=12, choices=Motivo.choices, blank=True)
    detalle = models.CharField("detalle", max_length=250, blank=True,
                               help_text="Ej.: licencia del 3 al 7 de junio, certificado entregado en inspectoría.")
    fecha_recuperacion = models.DateField("fecha de recuperación", null=True, blank=True)
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.PENDIENTE,
                              help_text="«Cerrada sin nota» la saca del listado (por ejemplo, si el estudiante se retiró).")
    registrado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                       related_name="+")
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "evaluación pendiente"
        verbose_name_plural = "evaluaciones pendientes"
        constraints = [models.UniqueConstraint(fields=["evaluacion", "estudiante"], name="evaluacion_pendiente_unica")]

    def __str__(self):
        return f"{self.estudiante} – {self.evaluacion} ({self.get_estado_display()})"


class OpcionCatalogo(DeEstablecimiento):
    """Listas editables por el establecimiento (protocolos de convivencia, redes de apoyo externas)."""

    class Tipo(models.TextChoices):
        PROTOCOLO = "PROTOCOLO", "Protocolo de convivencia"
        RED = "RED", "Institución o red de apoyo externa"

    tipo = models.CharField(max_length=20, choices=Tipo.choices)
    codigo = models.CharField(max_length=30)
    nombre = models.CharField(max_length=150)
    orden = models.PositiveSmallIntegerField(default=0)
    activo = models.BooleanField(default=True, help_text="Desmarque para dejar de ofrecerla (se conserva en los registros).")

    class Meta:
        verbose_name = "opción de lista"
        verbose_name_plural = "listas editables"
        ordering = ["tipo", "orden", "nombre"]
        unique_together = [("establecimiento", "tipo", "codigo")]

    def __str__(self):
        return self.nombre

    @classmethod
    def nombres(cls, tipo):
        return dict(cls.objects.filter(tipo=tipo).values_list("codigo", "nombre"))

    @classmethod
    def opciones(cls, tipo, actual=""):
        qs = cls.objects.filter(tipo=tipo)
        return [(o.codigo, o.nombre) for o in qs if o.activo or o.codigo == actual]

    @classmethod
    def nuevo_codigo(cls, tipo, nombre):
        from django.utils.text import slugify

        base = (slugify(nombre).replace("-", "_").upper() or "OPCION")[:24]
        codigo, n = base, 2
        while cls.objects.filter(tipo=tipo, codigo=codigo).exists():
            codigo, n = f"{base}_{n}", n + 1
        return codigo


def _nombre_catalogo(tipo, codigo):
    if not codigo:
        return ""
    return OpcionCatalogo.nombres(tipo).get(codigo, codigo.replace("_", " ").capitalize())


class EstadoDerivacion(models.TextChoices):
    PENDIENTE = "PENDIENTE", "Pendiente de revisión"
    EN_PROCESO = "EN_PROCESO", "En proceso"
    CERRADA = "CERRADA", "Cerrada"


class Matricula(models.Model):
    """Paso de un estudiante por un curso en un año escolar. Así las actas, certificados e informes de un año siguen
    teniendo a sus estudiantes aunque después pasen a otro curso (o se retiren). Se crea y actualiza sola al guardar el
    estudiante; el curso del estudiante sigue siendo su curso actual."""

    objects = PorEstablecimientoManager.por("estudiante__establecimiento")
    todos = models.Manager()

    class Estado(models.TextChoices):
        ACTIVA = "ACTIVA", "Matriculado(a)"
        RETIRADA = "RETIRADA", "Retirado(a)"
        CAMBIO_CURSO = "CAMBIO_CURSO", "Cambio de curso"

    estudiante = models.ForeignKey("Estudiante", on_delete=models.CASCADE, related_name="matriculas")
    curso = models.ForeignKey(Curso, on_delete=models.CASCADE, related_name="matriculas")
    estado = models.CharField(max_length=15, choices=Estado.choices, default=Estado.ACTIVA)
    fecha_alta = models.DateField("fecha de matrícula o incorporación", null=True, blank=True)
    fecha_retiro = models.DateField("fecha de retiro o cambio", null=True, blank=True)

    class Meta:
        verbose_name = "matrícula"
        verbose_name_plural = "matrículas"
        constraints = [models.UniqueConstraint(fields=["estudiante", "curso"], name="matricula_unica")]

    def __str__(self):
        return f"{self.estudiante} – {self.curso} ({self.get_estado_display()})"

    @classmethod
    def sincronizar(cls, est, anterior=None):
        """Refleja en la matrícula el curso y el estado actuales del estudiante.

        - Curso nuevo: se crea su matrícula. Si el curso anterior era del mismo año, esa matrícula queda como
          «cambio de curso»; si era de un año anterior, queda tal cual (el año terminó con el estudiante en ese curso).
        - Estudiante retirado: su matrícula del curso actual queda «retirada»; si vuelve, se reactiva.
        """
        if not est.curso_id:
            return
        hoy = timezone.localdate()
        curso_antes = (anterior or {}).get("curso_id")
        if curso_antes and curso_antes != est.curso_id:
            previa = cls.todos.filter(estudiante=est, curso_id=curso_antes, estado=cls.Estado.ACTIVA) \
                .select_related("curso").first()
            if previa and previa.curso.anio >= est.curso.anio:
                previa.estado, previa.fecha_retiro = cls.Estado.CAMBIO_CURSO, hoy
                previa.save(update_fields=["estado", "fecha_retiro"])
        m, creada = cls.todos.get_or_create(
            estudiante=est, curso_id=est.curso_id,
            defaults={"fecha_alta": est.fecha_incorporacion or (None if anterior is None else hoy)})
        estado = cls.Estado.ACTIVA if est.activo else cls.Estado.RETIRADA
        retiro = None if est.activo else (est.fecha_retiro or m.fecha_retiro or hoy)
        if m.estado != estado or m.fecha_retiro != retiro:
            m.estado, m.fecha_retiro = estado, retiro
            m.save(update_fields=["estado", "fecha_retiro"])


def estudiantes_del_curso(curso, retirados=False):
    """Estudiantes que cursaron (o cursan) el curso según su matrícula, aunque hoy estén en otro curso.
    retirados=True incluye a quienes se retiraron del establecimiento durante el año (para el acta)."""
    estados = [Matricula.Estado.ACTIVA] + ([Matricula.Estado.RETIRADA] if retirados else [])
    return Estudiante.objects.filter(matriculas__curso=curso, matriculas__estado__in=estados).distinct()


class CierreAnio(DeEstablecimiento):
    """Año escolar cerrado: sus notas ya no se modifican (las actas y certificados quedan fijos)."""

    anio = models.PositiveSmallIntegerField("año")
    cerrado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    cerrado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "cierre del año escolar"
        verbose_name_plural = "cierres del año escolar"
        constraints = [models.UniqueConstraint(fields=["establecimiento", "anio"], name="cierre_anio_unico")]

    @classmethod
    def esta_cerrado(cls, anio):
        return cls.objects.filter(anio=anio).exists()


class Familiar(models.Model):
    """Ficha familiar del estudiante (se llena al matricular): madre, padre, apoderados, tutores y otros contactos.

    Contactos y autorización de retiro: los ven quienes trabajan con el estudiante. Restricciones (orden de
    alejamiento, medida de protección) y observaciones: solo el equipo con acceso a datos confidenciales."""

    objects = PorEstablecimientoManager.por("estudiante__establecimiento")
    todos = models.Manager()

    class Parentesco(models.TextChoices):
        MADRE = "MADRE", "Madre"
        PADRE = "PADRE", "Padre"
        TUTOR = "TUTOR", "Tutor(a) legal"
        ABUELO = "ABUELO", "Abuelo(a)"
        HERMANO = "HERMANO", "Hermano(a)"
        TIO = "TIO", "Tío(a)"
        PAREJA = "PAREJA", "Pareja de la madre o del padre"
        OTRO = "OTRO", "Otro"

    class Apoderado(models.TextChoices):
        TITULAR = "TITULAR", "Apoderado(a) titular"
        SUPLENTE = "SUPLENTE", "Apoderado(a) suplente"

    estudiante = models.ForeignKey("Estudiante", on_delete=models.CASCADE, related_name="familiares")
    nombre = models.CharField("nombre completo", max_length=200)
    rut = models.CharField("RUT", max_length=15, blank=True, validators=[validar_rut])
    parentesco = models.CharField(max_length=10, choices=Parentesco.choices)
    apoderado = models.CharField("rol de apoderado(a)", max_length=10, choices=Apoderado.choices, blank=True)
    telefono = models.CharField("teléfono", max_length=30, blank=True)
    telefono_2 = models.CharField("otro teléfono", max_length=30, blank=True)
    email = models.EmailField("correo electrónico", blank=True)
    direccion = models.CharField("dirección", max_length=200, blank=True)
    vive_con_estudiante = models.BooleanField("vive con el estudiante", default=False)
    contacto_emergencia = models.BooleanField("contacto de emergencia", default=False)
    autorizado_retirar = models.BooleanField("autorizado(a) a retirar al estudiante", default=True)
    restriccion = models.BooleanField(
        "tiene restricción judicial o medida de protección", default=False,
        help_text="Por ejemplo, orden de alejamiento. Los profesores de asignatura solo ven «No autorizado(a) a retirar».")
    restriccion_detalle = models.TextField("detalle de la restricción (confidencial)", blank=True)
    observaciones = models.TextField("observaciones (confidencial)", blank=True)
    # Autorización para recibir avisos de Pupitre (protección de datos: el apoderado(a) elige el canal)
    avisos_correo = models.BooleanField("autoriza recibir avisos por correo", default=False)
    avisos_whatsapp = models.BooleanField("autoriza recibir avisos por WhatsApp", default=False)
    avisos_autorizado = models.DateField("fecha de la autorización de avisos", null=True, blank=True)
    actualizado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                        related_name="+", editable=False)
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "integrante de la familia"
        verbose_name_plural = "ficha familiar"
        ordering = ["apoderado", "parentesco", "nombre"]

    def __str__(self):
        return f"{self.nombre} ({self.get_parentesco_display()})"

    @property
    def rut_formateado(self):
        return formatear_rut(self.rut)

    @property
    def puede_retirar(self):
        return self.autorizado_retirar and not self.restriccion

    def save(self, *args, **kwargs):
        if self.rut:
            self.rut = normalizar_rut(self.rut)
        if self.restriccion:
            self.autorizado_retirar = False
        super().save(*args, **kwargs)
        if self.apoderado == self.Apoderado.TITULAR:
            # El apoderado(a) titular también queda en la ficha del estudiante (informes, nómina, SIGE).
            Familiar.todos.filter(estudiante_id=self.estudiante_id, apoderado=self.Apoderado.TITULAR) \
                .exclude(pk=self.pk).update(apoderado=self.Apoderado.SUPLENTE)
            Estudiante.todos.filter(pk=self.estudiante_id).update(
                apoderado_nombre=self.nombre[:200], apoderado_rut=self.rut, apoderado_telefono=self.telefono)


class Anotacion(models.Model):
    objects = PorEstablecimientoManager.por("estudiante__establecimiento")
    todos = models.Manager()

    class Tipo(models.TextChoices):
        POSITIVA = "POSITIVA", "Positiva"
        NEGATIVA = "NEGATIVA", "Negativa"
        OBSERVACION = "OBSERVACION", "Observación"

    class Gravedad(models.TextChoices):
        LEVE = "LEVE", "Leve"
        GRAVE = "GRAVE", "Grave"
        GRAVISIMA = "GRAVISIMA", "Gravísima"

    estudiante = models.ForeignKey(Estudiante, on_delete=models.CASCADE, related_name="anotaciones")
    fecha = models.DateField(default=timezone.localdate)
    tipo = models.CharField(max_length=20, choices=Tipo.choices, default=Tipo.OBSERVACION)
    gravedad = models.CharField(
        max_length=20, choices=Gravedad.choices, blank=True,
        help_text="Solo para anotaciones negativas (según Reglamento de Convivencia).",
    )
    asignatura = models.ForeignKey(Asignatura, on_delete=models.SET_NULL, null=True, blank=True)
    descripcion = models.TextField("descripción")
    medida = models.TextField("medida o acción tomada", blank=True)
    # Derivación a Convivencia Escolar (datos sensibles)
    derivada = models.BooleanField("derivada a Convivencia Escolar", default=False)
    protocolo = models.CharField("protocolo activado", max_length=30, blank=True)
    estado_derivacion = models.CharField("estado de la derivación", max_length=20, choices=EstadoDerivacion.choices,
                                         blank=True)
    seguimiento = models.TextField("seguimiento de Convivencia", blank=True)
    autor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    creada = models.DateTimeField(auto_now_add=True)

    def get_protocolo_display(self):
        return _nombre_catalogo(OpcionCatalogo.Tipo.PROTOCOLO, self.protocolo)

    # Sugerencia: según el Reglamento Interno, las faltas graves y gravísimas se derivan a Convivencia
    GRAVEDADES_QUE_SE_DERIVAN = ("GRAVE", "GRAVISIMA")

    class Meta:
        verbose_name = "anotación"
        verbose_name_plural = "anotaciones"
        ordering = ["-fecha", "-creada"]

    def __str__(self):
        return f"{self.get_tipo_display()} – {self.estudiante} ({self.fecha:%d-%m-%Y})"


class SolicitudCambio(models.Model):
    """Cambio de datos de un estudiante pedido por su profesor(a) jefe.

    No se aplica hasta que Dirección o UTP lo aprueba.
    """
    objects = PorEstablecimientoManager.por("estudiante__establecimiento")
    todos = models.Manager()


    class Estado(models.TextChoices):
        PENDIENTE = "PENDIENTE", "Pendiente"
        APROBADA = "APROBADA", "Aprobada"
        RECHAZADA = "RECHAZADA", "Rechazada"

    estudiante = models.ForeignKey(Estudiante, on_delete=models.CASCADE, related_name="solicitudes")
    solicitante = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
                                    related_name="solicitudes_cambio")
    cambios = models.JSONField(help_text="{campo: {'antes': valor, 'despues': valor}}")
    motivo = models.TextField(blank=True)
    estado = models.CharField(max_length=20, choices=Estado.choices, default=Estado.PENDIENTE)
    creada = models.DateTimeField(auto_now_add=True)
    revisor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                related_name="solicitudes_revisadas")
    revisada = models.DateTimeField(null=True, blank=True)
    comentario_revision = models.TextField("comentario de la revisión", blank=True)

    class Meta:
        verbose_name = "solicitud de modificación"
        verbose_name_plural = "solicitudes de modificación"
        ordering = ["-creada"]

    def __str__(self):
        return f"Solicitud {self.get_estado_display().lower()} – {self.estudiante}"

    def cambios_legibles(self):
        """[(etiqueta, antes, después)] para mostrar en pantalla."""
        filas = []
        for campo, valores in self.cambios.items():
            try:
                etiqueta = Estudiante._meta.get_field(campo).verbose_name
            except Exception:
                etiqueta = campo
            antes, despues = valores.get("antes"), valores.get("despues")
            if campo == "fecha_nacimiento":
                antes, despues = (_fecha_legible(antes), _fecha_legible(despues))
            elif campo in ("rut", "apoderado_rut"):
                antes, despues = formatear_rut(antes) if antes else "", formatear_rut(despues) if despues else ""
            filas.append((str(etiqueta).capitalize(), antes or "—", despues or "—"))
        return filas

    def aplicar(self):
        """Copia los cambios al estudiante y lo guarda. Lanza ValidationError si ya no son válidos."""
        import datetime as dt

        est = self.estudiante
        for campo, valores in self.cambios.items():
            valor = valores.get("despues") or ""
            if campo == "fecha_nacimiento":
                valor = dt.date.fromisoformat(valor) if valor else None
            setattr(est, campo, valor)
        if est.rut:
            est.rut = normalizar_rut(est.rut)
        est.full_clean()
        est.save()


def _fecha_legible(iso):
    if not iso:
        return ""
    a, m, d = iso.split("-")
    return f"{d}-{m}-{a}"


class Comentario(DeEstablecimiento):
    """Retroalimentación que los usuarios envían desde cualquier pantalla."""

    class Tipo(models.TextChoices):
        PROBLEMA = "PROBLEMA", "Algo no funciona"
        SUGERENCIA = "SUGERENCIA", "Sugerencia o idea"
        OTRO = "OTRO", "Otro comentario"

    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    tipo = models.CharField(max_length=20, choices=Tipo.choices, default=Tipo.SUGERENCIA)
    pagina = models.CharField("página", max_length=300, blank=True)
    texto = models.TextField("comentario")
    creado = models.DateTimeField(auto_now_add=True)
    revisado = models.BooleanField(default=False)

    class Meta:
        verbose_name = "comentario de usuarios"
        verbose_name_plural = "comentarios de usuarios"
        ordering = ["-creado"]

    def __str__(self):
        return f"{self.get_tipo_display()} – {self.usuario} ({self.creado:%d-%m-%Y})"


class Funcionario(DeEstablecimiento):
    """Ficha de docentes y demás funcionarios del establecimiento."""

    class Cargo(models.TextChoices):
        DOCENTE = "DOCENTE", "Docente de aula"
        DIRECTIVO = "DIRECTIVO", "Docente directivo"
        TECNICO = "TECNICO", "Docente técnico-pedagógico"
        ASISTENTE = "ASISTENTE", "Asistente de la educación"

    class Contrato(models.TextChoices):
        TITULAR = "TITULAR", "Titular"
        CONTRATA = "CONTRATA", "Contrata"
        OTRO = "OTRO", "Otro (reemplazo, honorarios, Código del Trabajo)"

    class Proporcion(models.TextChoices):
        AUTOMATICA = "AUTO", "Automática según la Ley 20.903"
        P65 = "65", "65/35"
        P60 = "60", "60/40"

    usuario = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="funcionario", verbose_name="usuario de la plataforma",
                                   help_text="Opcional: vincula la ficha con su cuenta de acceso.")
    rut = models.CharField("RUT", max_length=15, validators=[validar_rut])
    nombres = models.CharField(max_length=100)
    apellido_paterno = models.CharField(max_length=100)
    apellido_materno = models.CharField(max_length=100, blank=True)
    cargo = models.CharField(max_length=20, choices=Cargo.choices, default=Cargo.DOCENTE)
    titulo = models.CharField("título profesional", max_length=200, blank=True)
    mencion = models.CharField("mención o especialidad", max_length=200, blank=True)
    tipo_contrato = models.CharField("tipo de contrato", max_length=20, choices=Contrato.choices,
                                     default=Contrato.TITULAR)
    horas_contrato = models.DecimalField("horas de contrato (semanales)", max_digits=4, decimal_places=1,
                                         validators=[MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("44"))])
    primer_ciclo = models.BooleanField(
        "hace clases entre pre-kínder y 4° básico", default=False,
        help_text="Con alta concentración de alumnos prioritarios, estos docentes tienen proporción 60/40.")
    proporcion = models.CharField("proporción lectiva/no lectiva", max_length=4, choices=Proporcion.choices,
                                  default=Proporcion.AUTOMATICA)
    class Tramo(models.TextChoices):
        INICIAL = "INICIAL", "Inicial"
        TEMPRANO = "TEMPRANO", "Temprano"
        AVANZADO = "AVANZADO", "Avanzado"
        EXPERTO_I = "EXPERTO_I", "Experto I"
        EXPERTO_II = "EXPERTO_II", "Experto II"

    class Evaluacion(models.TextChoices):
        DESTACADO = "DESTACADO", "Destacado"
        COMPETENTE = "COMPETENTE", "Competente"
        BASICO = "BASICO", "Básico"
        INSATISFACTORIO = "INSATISFACTORIO", "Insatisfactorio"

    tramo = models.CharField("tramo de desarrollo profesional", max_length=12, choices=Tramo.choices, blank=True,
                             help_text="Sistema de Desarrollo Profesional Docente (Ley 20.903). Vacío = sin tramo.")
    anios_experiencia = models.PositiveSmallIntegerField(
        "años de experiencia docente", null=True, blank=True,
        help_text="Cada 2 años es un bienio (máximo 15) para el componente de experiencia.")
    evaluacion_docente = models.CharField("resultado de la evaluación docente", max_length=16,
                                          choices=Evaluacion.choices, blank=True)
    evaluacion_anio = models.PositiveSmallIntegerField("año de la evaluación docente", null=True, blank=True)
    brp_mencion = models.BooleanField(
        "BRP con mención", default=False,
        help_text="Marque si su título tiene mención reconocida para la BRP (además del componente por título).")
    telefono = models.CharField("teléfono", max_length=30, blank=True)
    email = models.EmailField("correo electrónico", blank=True)
    fecha_ingreso = models.DateField("fecha de ingreso", null=True, blank=True)
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ["apellido_paterno", "apellido_materno", "nombres"]
        verbose_name = "funcionario(a)"
        verbose_name_plural = "funcionarios"
        constraints = [models.UniqueConstraint(fields=["establecimiento", "rut"],
                                               name="funcionario_rut_unico_por_establecimiento")]

    def __str__(self):
        return self.nombre_completo

    def save(self, *args, **kwargs):
        self.rut = normalizar_rut(self.rut)
        super().save(*args, **kwargs)

    @property
    def nombre_completo(self):
        return " ".join(p for p in [self.nombres, self.apellido_paterno, self.apellido_materno] if p)

    @property
    def rut_formateado(self):
        return formatear_rut(self.rut)

    def porcentaje_lectivo(self, establecimiento=None):
        """65 o 60 (Ley 20.903). None si no corresponde (no es docente de aula)."""
        if self.proporcion == self.Proporcion.P65:
            return 65
        if self.proporcion == self.Proporcion.P60:
            return 60
        if self.cargo != self.Cargo.DOCENTE:
            return None
        establecimiento = establecimiento or Establecimiento.actual()
        if establecimiento.alta_concentracion and self.primer_ciclo:
            return 60
        return 65

    def distribucion(self, establecimiento=None):
        """(porcentaje, horas lectivas, horas no lectivas) en horas cronológicas."""
        pct = self.porcentaje_lectivo(establecimiento)
        if pct is None:
            return None, None, None
        lectivas = (self.horas_contrato * pct / 100).quantize(Decimal("0.01"))
        return pct, lectivas, self.horas_contrato - lectivas


class RedApoyo(models.Model):
    """Programa o institución externa que atiende al estudiante (dato sensible)."""
    objects = PorEstablecimientoManager.por("estudiante__establecimiento")
    todos = models.Manager()


    estudiante = models.ForeignKey(Estudiante, on_delete=models.CASCADE, related_name="redes_apoyo")
    institucion = models.CharField("institución", max_length=30)
    programa = models.CharField("programa o detalle", max_length=150, blank=True,
                                help_text="Ej.: PPF Chillán, PIE, PRM, DAM, residencia, causa RIT P-123-2026.")
    profesional = models.CharField("profesional de contacto", max_length=150, blank=True)
    telefono = models.CharField("teléfono / correo de contacto", max_length=100, blank=True)
    fecha_inicio = models.DateField("desde", null=True, blank=True)
    fecha_termino = models.DateField("hasta", null=True, blank=True)
    vigente = models.BooleanField(default=True)
    observaciones = models.TextField(blank=True)
    registrada_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    creada = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "red de apoyo externa"
        verbose_name_plural = "redes de apoyo externas"
        ordering = ["-vigente", "-fecha_inicio", "-creada"]

    def get_institucion_display(self):
        return _nombre_catalogo(OpcionCatalogo.Tipo.RED, self.institucion)

    def __str__(self):
        return f"{self.get_institucion_display()} – {self.estudiante}"


class Entrevista(models.Model):
    """Registro de entrevista (apoderado/a, estudiante o activación de protocolo)."""
    objects = PorEstablecimientoManager.por("estudiante__establecimiento")
    todos = models.Manager()


    class Tipo(models.TextChoices):
        APODERADO = "APODERADO", "Entrevista con apoderado(a)"
        ESTUDIANTE = "ESTUDIANTE", "Entrevista con estudiante"
        PROTOCOLO = "PROTOCOLO", "Activación de protocolo"
        OTRA = "OTRA", "Otra entrevista"

    estudiante = models.ForeignKey(Estudiante, on_delete=models.CASCADE, related_name="entrevistas")
    tipo = models.CharField(max_length=20, choices=Tipo.choices, default=Tipo.APODERADO)
    fecha = models.DateField(default=timezone.localdate)
    hora = models.TimeField(null=True, blank=True)
    anotacion = models.ForeignKey(Anotacion, on_delete=models.SET_NULL, null=True, blank=True,
                                  related_name="entrevistas", verbose_name="anotación relacionada")
    protocolo = models.CharField("protocolo", max_length=30, blank=True)
    entrevistado = models.CharField("nombre de la persona entrevistada", max_length=150, blank=True)
    parentesco = models.CharField("parentesco o relación con el estudiante", max_length=80, blank=True)
    rut_entrevistado = models.CharField("RUT de la persona entrevistada", max_length=15, blank=True)
    otros_asistentes = models.CharField("otros asistentes", max_length=250, blank=True)
    motivo = models.TextField("motivo de la entrevista")
    desarrollo = models.TextField("desarrollo / relato", blank=True,
                                  help_text="Registre los hechos de forma objetiva, con las palabras de los participantes.")
    acuerdos = models.TextField("acuerdos", blank=True)
    compromisos_apoderado = models.TextField("compromisos del apoderado(a)", blank=True)
    compromisos_estudiante = models.TextField("compromisos del estudiante", blank=True)
    compromisos_establecimiento = models.TextField("compromisos del establecimiento", blank=True)
    derivaciones = models.TextField("derivaciones realizadas", blank=True,
                                    help_text="Ej.: derivación a OLN, denuncia a Fiscalía/Carabineros/PDI, CESFAM.")
    fecha_seguimiento = models.DateField("fecha de seguimiento", null=True, blank=True)
    entrevistador = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
                                      related_name="entrevistas_realizadas")
    creada = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "entrevista"
        verbose_name_plural = "entrevistas"
        ordering = ["-fecha", "-creada"]

    def get_protocolo_display(self):
        return _nombre_catalogo(OpcionCatalogo.Tipo.PROTOCOLO, self.protocolo)

    def __str__(self):
        return f"{self.get_tipo_display()} – {self.estudiante} ({self.fecha:%d-%m-%Y})"


class InformeAvancePIE(models.Model):
    """Informe de avance del Programa de Integración Escolar (Decreto 170/2009 y Decreto 83/2015), por período.

    Lo completa el equipo de aula (educador/a diferencial o profesional PIE junto al profesor/a jefe y de asignatura).
    Las notas y la asistencia no se guardan aquí: se toman de la plataforma al generar el PDF.
    """
    objects = PorEstablecimientoManager.por("estudiante__establecimiento")
    todos = models.Manager()

    class Periodo(models.TextChoices):
        S1 = "S1", "Primer semestre"
        S2 = "S2", "Segundo semestre (anual)"

    class Logro(models.TextChoices):
        LOGRADO = "L", "Logrado"
        DESARROLLO = "ED", "En desarrollo"
        INICIAL = "NL", "No logrado / inicial"
        NO_OBSERVADO = "NO", "No observado"

    class Proyeccion(models.TextChoices):
        CONTINUA = "CONTINUA", "Continúa con apoyos PIE"
        REEVALUACION = "REEVALUACION", "Requiere reevaluación"
        EGRESO = "EGRESO", "Se propone egreso del programa"

    estudiante = models.ForeignKey(Estudiante, on_delete=models.CASCADE, related_name="informes_pie")
    anio = models.PositiveSmallIntegerField("año", default=anio_actual)
    periodo = models.CharField("período", max_length=2, choices=Periodo.choices, default=Periodo.S1)
    fecha = models.DateField("fecha del informe", default=timezone.localdate)
    profesional = models.CharField("profesional responsable", max_length=150, blank=True,
                                   help_text="Educador(a) diferencial o profesional PIE que elabora el informe.")
    equipo = models.CharField("equipo de aula que participa", max_length=300, blank=True,
                              help_text="Ej.: profesor(a) jefe, fonoaudiólogo(a), psicólogo(a).")
    apoyos = models.TextField("apoyos entregados en el período", blank=True,
                              help_text="Modalidad (aula común, aula de recursos), horas semanales, adecuaciones "
                                        "curriculares y de acceso.")
    avances = models.JSONField("avances por asignatura", default=dict, blank=True,
                               help_text="{id asignatura del curso: {logro, fortalezas, dificultades}}")
    otras_areas = models.TextField("otras áreas del desarrollo", blank=True,
                                   help_text="Comunicación y lenguaje, socioemocional, autonomía, motricidad, "
                                             "funciones ejecutivas.")
    sugerencias_familia = models.TextField("sugerencias a la familia", blank=True)
    sugerencias_docentes = models.TextField("sugerencias al equipo docente", blank=True)
    observaciones = models.TextField("observaciones del equipo PIE", blank=True)
    proyeccion = models.CharField("proyección", max_length=15, choices=Proyeccion.choices, blank=True)
    autor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                              related_name="informes_pie")
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "informe de avance PIE"
        verbose_name_plural = "informes de avance PIE"
        ordering = ["-anio", "periodo"]
        constraints = [models.UniqueConstraint(fields=["estudiante", "anio", "periodo"],
                                               name="informe_pie_unico_por_periodo")]

    def __str__(self):
        return f"Informe de avance PIE {self.get_periodo_display()} {self.anio} – {self.estudiante}"


class InformePersonalidad(models.Model):
    """Informe de Desarrollo Personal y Social («informe de personalidad») de un estudiante, por semestre.

    Registra el logro de los Objetivos de Aprendizaje Transversales con conceptos (S, G, O, N, NO). No lleva nota ni
    incide en la promoción. Lo completa el profesor(a) jefe; los indicadores están en informe_personalidad.py.
    """
    objects = PorEstablecimientoManager.por("estudiante__establecimiento")
    todos = models.Manager()

    class Periodo(models.TextChoices):
        S1 = "S1", "Primer semestre"
        S2 = "S2", "Segundo semestre"

    class Concepto(models.TextChoices):
        SIEMPRE = "S", "Siempre"
        GENERALMENTE = "G", "Generalmente"
        OCASIONALMENTE = "O", "Ocasionalmente"
        NUNCA = "N", "Nunca"
        NO_OBSERVADO = "NO", "No observado"

    estudiante = models.ForeignKey(Estudiante, on_delete=models.CASCADE, related_name="informes_personalidad")
    curso = models.ForeignKey("Curso", on_delete=models.SET_NULL, null=True, blank=True,
                              related_name="informes_personalidad", help_text="Curso del estudiante en ese año.")
    anio = models.PositiveSmallIntegerField("año", default=anio_actual)
    periodo = models.CharField("período", max_length=2, choices=Periodo.choices, default=Periodo.S1)
    fecha = models.DateField("fecha del informe", default=timezone.localdate)
    evaluaciones = models.JSONField("conceptos por indicador", default=dict, blank=True,
                                    help_text="{código del indicador: concepto}")
    observaciones = models.TextField("observaciones del profesor(a) jefe", blank=True)
    autor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                              related_name="informes_personalidad")
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "informe de desarrollo personal y social"
        verbose_name_plural = "informes de desarrollo personal y social"
        ordering = ["-anio", "periodo"]
        constraints = [models.UniqueConstraint(fields=["estudiante", "anio", "periodo"],
                                               name="informe_personalidad_unico_por_periodo")]

    def __str__(self):
        return f"Informe de desarrollo personal y social {self.get_periodo_display()} {self.anio} – {self.estudiante}"


class ApoyoPIE(models.Model):
    """Horas semanales de un(a) profesional en un curso con PIE (Decreto 170/2009, arts. 86 b, 87, 88 y 89).

    Sigue los tres usos del tiempo que pide el art. 89: a) apoyo en la sala de clases regular (co-enseñanza),
    b) planificación y evaluación con los profesores de educación regular (trabajo colaborativo) y c) trabajo con
    el estudiante individual o en grupos pequeños, con la familia, otros profesionales y el equipo directivo.
    El cálculo de lo exigido por curso está en academico/pie_horas.py.
    """
    objects = PorEstablecimientoManager.por("curso__establecimiento")
    todos = models.Manager()

    class Funcion(models.TextChoices):
        DIFERENCIAL = "DIFERENCIAL", "Profesor(a) de educación diferencial / especial"
        PSICOPEDAGOGO = "PSICOPEDAGOGO", "Psicopedagogo(a)"
        FONOAUDIOLOGO = "FONOAUDIOLOGO", "Fonoaudiólogo(a)"
        PSICOLOGO = "PSICOLOGO", "Psicólogo(a)"
        TERAPEUTA = "TERAPEUTA", "Terapeuta ocupacional"
        KINESIOLOGO = "KINESIOLOGO", "Kinesiólogo(a)"
        TRABAJADOR_SOCIAL = "TRABAJADOR_SOCIAL", "Trabajador(a) social"
        INTERPRETE = "INTERPRETE", "Intérprete de lengua de señas / asesor(a) sordo(a)"
        ASISTENTE = "ASISTENTE", "Técnico o asistente de aula PIE"
        REGULAR = "REGULAR", "Profesor(a) de aula regular (trabajo colaborativo)"

    curso = models.ForeignKey(Curso, on_delete=models.CASCADE, related_name="apoyos_pie")
    funcionario = models.ForeignKey(Funcionario, on_delete=models.CASCADE, related_name="apoyos_pie",
                                    verbose_name="profesional")
    funcion = models.CharField("función en el curso", max_length=20, choices=Funcion.choices,
                               default=Funcion.DIFERENCIAL)
    horas_aula = models.DecimalField(
        "apoyo en el aula regular (horas pedagógicas)", max_digits=4, decimal_places=1, default=0,
        validators=[MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("44"))],
        help_text="Co-enseñanza en la sala de clases regular (art. 89 a). Mínimo del curso: 8 horas pedagógicas "
                  "con JEC y 6 sin JEC.")
    horas_fuera = models.DecimalField(
        "apoyo fuera del aula (horas cronológicas)", max_digits=4, decimal_places=1, default=0,
        validators=[MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("44"))],
        help_text="Trabajo con el estudiante individual o en grupos pequeños, aula de recursos (art. 89 c).")
    horas_colaborativo = models.DecimalField(
        "trabajo colaborativo (horas cronológicas)", max_digits=4, decimal_places=1, default=0,
        validators=[MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("44"))],
        help_text="Planificación, evaluación y preparación de material con los profesores de aula regular "
                  "(art. 89 b). Los profesores de aula regular tienen 3 horas por curso (art. 86 b).")
    horas_otras = models.DecimalField(
        "familia, otros profesionales y equipo directivo (horas cronológicas)", max_digits=4, decimal_places=1,
        default=0, validators=[MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("44"))],
        help_text="Art. 89 c: trabajo con la familia, con otros profesionales y con el equipo directivo.")
    observaciones = models.CharField(max_length=200, blank=True,
                                     help_text="Ej.: co-enseñanza en Lenguaje y Matemática; aula de recursos martes.")

    class Meta:
        verbose_name = "horas de apoyo PIE"
        verbose_name_plural = "horas de apoyo PIE"
        ordering = ["curso__nivel__orden", "curso__letra", "funcion"]
        constraints = [models.UniqueConstraint(fields=["curso", "funcionario", "funcion"],
                                               name="apoyo_pie_unico")]

    def __str__(self):
        return f"{self.funcionario} · {self.get_funcion_display()} · {self.curso}"

    @property
    def horas_aula_cronologicas(self):
        return (self.horas_aula * Decimal(45) / Decimal(60)).quantize(Decimal("0.01"))

    @property
    def total_cronologicas(self):
        """Tiempo semanal total en el curso, en horas cronológicas (la unidad del art. 87)."""
        return self.horas_aula_cronologicas + self.horas_fuera + self.horas_colaborativo + self.horas_otras


class PACI(models.Model):
    """Plan de Adecuación Curricular Individual (Decreto Exento 83/2015, Anexo, sección III.3).

    El decreto lo llama «Plan de Adecuaciones Curriculares Individualizado (PACI)» y también «Plan de Adecuación
    Curricular Individual (PACI)». Pupitre lo usa solo para estudiantes que pertenecen al PIE. Lo completan los
    profesionales que trabajan con el estudiante (ver paci.py) y lo revisa la coordinación PIE. Un PACI por año.
    """
    objects = PorEstablecimientoManager.por("estudiante__establecimiento")
    todos = models.Manager()

    class Estado(models.TextChoices):
        BORRADOR = "BORRADOR", "En elaboración"
        ENVIADO = "ENVIADO", "Enviado a revisión"
        OBSERVADO = "OBSERVADO", "Con observaciones de la coordinación"
        REVISADO = "REVISADO", "Revisado por la coordinación PIE"

    CRITERIOS_OA = [
        ("GRADUACION", "Graduación del nivel de complejidad"),
        ("PRIORIZACION", "Priorización de objetivos de aprendizaje y contenidos"),
        ("TEMPORALIZACION", "Temporalización"),
        ("ENRIQUECIMIENTO", "Enriquecimiento del currículum"),
        ("ELIMINACION", "Eliminación de aprendizajes (en última instancia)"),
    ]

    estudiante = models.ForeignKey(Estudiante, on_delete=models.CASCADE, related_name="pacis")
    anio = models.PositiveSmallIntegerField("año", default=anio_actual)
    fecha_inicio = models.DateField("aplicación desde", null=True, blank=True)
    fecha_termino = models.DateField("aplicación hasta", null=True, blank=True)
    necesidades = models.TextField("necesidades educativas individuales y contextuales", blank=True,
                                   help_text="Síntesis de la evaluación diagnóstica integral: fortalezas, barreras y "
                                             "apoyos que requiere en el aula y en la familia.")
    acceso_presentacion = models.TextField("presentación de la información", blank=True,
                                           help_text="Ej.: letra o imágenes ampliadas, lengua de señas, Braille, "
                                                     "apoyo visual.")
    acceso_respuesta = models.TextField("formas de respuesta", blank=True,
                                        help_text="Ej.: respuesta oral, computador adaptado, alguien que transcriba.")
    acceso_entorno = models.TextField("entorno", blank=True,
                                      help_text="Ej.: ubicación en la sala, ruido o luminosidad.")
    acceso_tiempo = models.TextField("organización del tiempo y el horario", blank=True,
                                     help_text="Ej.: más tiempo en tareas y evaluaciones, cambio de jornada.")
    criterios_oa = models.JSONField("adecuaciones en los objetivos de aprendizaje", default=list, blank=True)
    detalle_oa = models.TextField("detalle de las adecuaciones en los objetivos de aprendizaje", blank=True,
                                  help_text="Por asignatura: qué OA se gradúan, priorizan, temporalizan, enriquecen o "
                                            "eliminan, sin afectar los aprendizajes básicos imprescindibles.")
    asignaturas = models.ManyToManyField("AsignaturaCurso", blank=True, related_name="pacis",
                                         verbose_name="asignaturas en que se aplica")
    estrategias = models.TextField("herramientas y estrategias metodológicas", blank=True)
    responsables = models.TextField("responsables de su aplicación y seguimiento", blank=True)
    recursos = models.TextField("recursos humanos y materiales", blank=True)
    seguimiento = models.TextField("estrategias de seguimiento y evaluación de las medidas de apoyo", blank=True)
    evaluacion = models.TextField("evaluación de los resultados de aprendizaje", blank=True,
                                  help_text="La evaluación, calificación y promoción se determinan según este PACI y el "
                                            "reglamento de evaluación del establecimiento (Decreto 83, III.4).")
    revision = models.TextField("revisión y ajustes del plan", blank=True)
    familia = models.TextField("participación de la familia y del estudiante", blank=True,
                               help_text="Cómo participó la familia y cuándo se le informó. El PACI debe estar a "
                                         "disposición de la familia.")
    participantes = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="pacis",
                                           verbose_name="profesionales que lo completan",
                                           help_text="Además de los profesionales con horas PIE en el curso.")
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.BORRADOR)
    observaciones_revision = models.TextField("observaciones de la coordinación PIE", blank=True)
    revisado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                     related_name="pacis_revisados")
    fecha_revision = models.DateTimeField(null=True, blank=True)
    actualizado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                        related_name="pacis_editados")
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "PACI"
        verbose_name_plural = "PACI"
        ordering = ["-anio", "estudiante__apellido_paterno"]
        constraints = [models.UniqueConstraint(fields=["estudiante", "anio"], name="paci_unico_por_anio")]

    def __str__(self):
        return f"PACI {self.anio} – {self.estudiante}"

    def criterios_txt(self):
        nombres = dict(self.CRITERIOS_OA)
        return [nombres[c] for c in self.criterios_oa if c in nombres]


class AportePACI(models.Model):
    """Aporte de un(a) profesional al PACI desde su especialidad (fonoaudiología, psicología, kinesiología, etc.)."""
    objects = PorEstablecimientoManager.por("paci__estudiante__establecimiento")
    todos = models.Manager()

    paci = models.ForeignKey(PACI, on_delete=models.CASCADE, related_name="aportes")
    autor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="aportes_paci")
    especialidad = models.CharField(max_length=100, help_text="Ej.: Fonoaudiología, Psicopedagogía, Kinesiología.")
    texto = models.TextField("apoyos y estrategias desde su especialidad")
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "aporte al PACI"
        verbose_name_plural = "aportes al PACI"
        ordering = ["fecha"]


@receiver(post_save, sender=Establecimiento)
def _nuevo_establecimiento(sender, instance, created, raw=False, **kwargs):
    """Cada establecimiento nuevo parte con las listas de protocolos y redes por defecto."""
    if created and not raw:
        from .catalogos import sembrar_catalogos
        sembrar_catalogos(instance)


# --------------------------------------------------------------------------- Libro de clases digital

class Clase(models.Model):
    """Una clase del libro de clases: planificación (leccionario), registro, asistencia y firma del docente."""
    objects = PorEstablecimientoManager.por("asignatura_curso__curso__establecimiento")
    todos = models.Manager()

    asignatura_curso = models.ForeignKey(AsignaturaCurso, on_delete=models.CASCADE, related_name="clases")
    fecha = models.DateField(default=timezone.localdate)
    hora_inicio = models.TimeField("hora de inicio", null=True, blank=True)
    bloques = models.PositiveSmallIntegerField("horas pedagógicas", default=2)
    unidad = models.CharField("unidad", max_length=200, blank=True)
    objetivo = models.TextField("objetivo de aprendizaje (OA)", help_text="Ej.: OA 3 – Leer y comprender textos…")
    actividades = models.TextField(
        "contenidos y actividades", blank=True,
        help_text="Inicio, desarrollo y cierre de la clase. Al planificar se escribe lo previsto; al registrar, lo realizado.")
    recursos = models.CharField("recursos", max_length=250, blank=True)
    observaciones = models.TextField(blank=True)
    evaluacion = models.OneToOneField(Evaluacion, on_delete=models.SET_NULL, null=True, blank=True,
                                      related_name="clase", verbose_name="evaluación de esta clase")
    oas = models.ManyToManyField("ObjetivoAprendizaje", blank=True, related_name="clases",
                                 verbose_name="OA del currículum nacional")
    asistencia_registrada = models.BooleanField(default=False)
    grupo_multigrado = models.UUIDField(
        "clase multigrado", null=True, blank=True, db_index=True, editable=False,
        help_text="Las clases de los niveles de un curso combinado que se hicieron juntas comparten este código.")
    firmada_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name="clases_firmadas")
    firmada_en = models.DateTimeField(null=True, blank=True)
    visado_utp = models.TextField("observación de UTP", blank=True)
    creada_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="+")
    creada = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "clase"
        verbose_name_plural = "libro de clases"
        ordering = ["fecha", "hora_inicio", "id"]

    def __str__(self):
        return f"{self.asignatura_curso} · {self.fecha:%d-%m-%Y}"

    @property
    def clases_del_grupo(self):
        """Esta clase y las de los otros niveles de la misma clase multigrado (por nivel)."""
        if not self.grupo_multigrado:
            return [self]
        return list(Clase.objects.filter(grupo_multigrado=self.grupo_multigrado)
                    .select_related("asignatura_curso__curso__nivel", "asignatura_curso__asignatura",
                                    "asignatura_curso__profesor")
                    .order_by("asignatura_curso__curso__nivel__orden"))

    @property
    def firmada(self):
        return self.firmada_en is not None

    @property
    def estado(self):
        if self.firmada:
            return "Firmada"
        if self.asistencia_registrada:
            return "Realizada (sin firma)"
        return "Planificada"


class AsistenciaClase(models.Model):
    objects = PorEstablecimientoManager.por("clase__asignatura_curso__curso__establecimiento")
    todos = models.Manager()

    class Estado(models.TextChoices):
        PRESENTE = "P", "Presente"
        AUSENTE = "A", "Ausente"
        ATRASO = "T", "Atrasado(a)"
        RETIRADO = "R", "Retirado(a) antes del término"

    clase = models.ForeignKey(Clase, on_delete=models.CASCADE, related_name="asistencias")
    estudiante = models.ForeignKey(Estudiante, on_delete=models.CASCADE, related_name="asistencias_clase")
    estado = models.CharField(max_length=1, choices=Estado.choices, default=Estado.PRESENTE)

    class Meta:
        verbose_name = "asistencia a clase"
        verbose_name_plural = "asistencia a clases"
        constraints = [models.UniqueConstraint(fields=["clase", "estudiante"], name="asistencia_unica")]


ASIGNATURAS_CURRICULUM = [
    ("lenguaje", "Lenguaje y Comunicación / Lengua y Literatura"),
    ("matematica", "Matemática"),
    ("ciencias", "Ciencias Naturales"),
    ("historia", "Historia, Geografía y Ciencias Sociales"),
    ("ingles", "Inglés"),
    ("artes", "Artes Visuales"),
    ("musica", "Música"),
    ("educacion_fisica", "Educación Física y Salud"),
    ("tecnologia", "Tecnología"),
    ("orientacion", "Orientación"),
    ("religion", "Religión"),
    ("ciudadania", "Educación Ciudadana"),
    ("filosofia", "Filosofía"),
    ("ciencias_ciudadania", "Ciencias para la Ciudadanía"),
    ("p_identidad", "Parvularia: Identidad y Autonomía"),
    ("p_convivencia", "Parvularia: Convivencia y Ciudadanía"),
    ("p_corporalidad", "Parvularia: Corporalidad y Movimiento"),
    ("p_lenguaje_verbal", "Parvularia: Lenguaje Verbal"),
    ("p_lenguajes_artisticos", "Parvularia: Lenguajes Artísticos"),
    ("p_entorno_natural", "Parvularia: Exploración del Entorno Natural"),
    ("p_sociocultural", "Parvularia: Comprensión del Entorno Sociocultural"),
    ("p_pensamiento_matematico", "Parvularia: Pensamiento Matemático"),
    ("epja_insercion", "EPJA: Inserción Laboral"),
    ("epja_convivencia", "EPJA: Convivencia Social"),
    ("epja_consumo", "EPJA: Consumo y Calidad de Vida"),
    ("epja_tic", "EPJA: Tecnologías de la Información y Comunicación"),
    ("epja_pensamiento", "EPJA: Pensamiento Computacional"),
    ("epja_responsabilidad", "EPJA: Responsabilidad Personal y Social"),
    ("epja_financiera", "EPJA: Educación Financiera"),
    ("epja_emprendimiento", "EPJA: Emprendimiento y Empleabilidad"),
    ("otra", "Otra (taller, módulo TP, electivo, modalidad flexible)"),
]


def _con_electivos(opciones):
    from .curriculo import electivos

    return opciones[:-1] + [(c, f"Electivo: {n}") for c, n in electivos().items()] + opciones[-1:]


ASIGNATURAS_CURRICULUM = _con_electivos(ASIGNATURAS_CURRICULUM)
GRADOS_CURRICULUM = [(0, "Todos los niveles")] + [(g, f"{g}° básico") for g in range(1, 9)] + [
    (9, "I medio"), (10, "II medio"), (11, "III medio"), (12, "IV medio"),
    (13, "Ed. Parvularia NT1-NT2 (Prekínder y Kínder)")] + [
    (21, "EPJA 1er nivel básico (1° a 4° básico)"), (22, "EPJA 2° nivel básico (5° y 6° básico)"),
    (23, "EPJA 3er nivel básico (7° y 8° básico)"), (24, "EPJA 1er nivel medio (I y II medio)"),
    (25, "EPJA 2° nivel medio (III y IV medio)"), (26, "EPJA 3er nivel medio TP (IV medio)")]
GRADOS_EPJA = [21, 22, 23, 24, 25, 26]


class ObjetivoAprendizaje(models.Model):
    """OA del currículum nacional. Los oficiales (sin establecimiento) los comparten todos los establecimientos;
    cada establecimiento puede agregar los suyos (programas propios, talleres, módulos TP)."""
    establecimiento = models.ForeignKey(Establecimiento, on_delete=models.CASCADE, null=True, blank=True,
                                        editable=False, related_name="objetivos")
    asignatura = models.CharField(max_length=60, choices=ASIGNATURAS_CURRICULUM)
    asignatura_propia = models.ForeignKey(
        "Asignatura", on_delete=models.CASCADE, null=True, blank=True, related_name="objetivos",
        verbose_name="taller, módulo o asignatura del establecimiento",
        help_text="Para talleres JEC, módulos de especialidad, electivos o modalidades flexibles: los OA quedan "
                  "ligados a esa asignatura del establecimiento.")
    grado = models.PositiveSmallIntegerField("nivel", choices=GRADOS_CURRICULUM)
    numero = models.PositiveSmallIntegerField("N° de OA")
    texto = models.TextField("objetivo de aprendizaje")
    basal = models.BooleanField("aprendizaje basal (priorización)", default=False)
    unidad = models.CharField(max_length=120, blank=True)

    class Meta:
        verbose_name = "objetivo de aprendizaje"
        verbose_name_plural = "objetivos de aprendizaje"
        ordering = ["asignatura", "grado", "numero"]
        constraints = [models.UniqueConstraint(fields=["establecimiento", "asignatura", "asignatura_propia", "grado",
                                                       "numero"], name="oa_unico")]

    def __str__(self):
        return f"OA {self.numero}: {self.texto}"

    @property
    def codigo(self):
        return f"OA {self.numero}"

    @classmethod
    def disponibles(cls):
        """OA oficiales de los niveles que imparte el establecimiento (más el anterior, para nivelación) y sus
        OA propios (todos)."""
        from .curriculo import grado_minimo_oficial

        est = Establecimiento.actual()
        oficiales = models.Q(establecimiento__isnull=True)
        minimo = grado_minimo_oficial(est)
        if minimo > 1:
            oficiales &= models.Q(grado=0) | (models.Q(grado__gte=minimo) & ~models.Q(grado=13)) | \
                models.Q(grado__in=GRADOS_EPJA)
        if not est.epja:  # EPJA es un módulo opcional: sin activarlo no aparecen sus OA ni sus módulos
            oficiales &= ~models.Q(grado__in=GRADOS_EPJA) & ~models.Q(asignatura__startswith="epja_")
        return cls.objects.filter(oficiales | models.Q(establecimiento_id=est.pk))


class ResultadoSimce(DeEstablecimiento):
    class Nivel(models.TextChoices):
        B2 = "2B", "2° básico"
        B4 = "4B", "4° básico"
        B6 = "6B", "6° básico"
        B8 = "8B", "8° básico"
        M2 = "2M", "II medio"

    class Prueba(models.TextChoices):
        LECTURA = "LEC", "Lectura"
        MATEMATICA = "MAT", "Matemática"
        CIENCIAS = "CN", "Ciencias Naturales"
        HISTORIA = "HIS", "Historia, Geografía y Cs. Sociales"
        ESCRITURA = "ESC", "Escritura"

    anio = models.PositiveSmallIntegerField("año de aplicación")
    nivel = models.CharField(max_length=2, choices=Nivel.choices)
    prueba = models.CharField(max_length=3, choices=Prueba.choices)
    puntaje = models.PositiveSmallIntegerField("puntaje promedio del establecimiento")
    puntaje_nacional = models.PositiveSmallIntegerField("promedio nacional", null=True, blank=True)
    puntaje_gse = models.PositiveSmallIntegerField("promedio del grupo socioeconómico similar", null=True, blank=True)
    evaluados = models.PositiveSmallIntegerField("estudiantes evaluados", null=True, blank=True)
    pct_adecuado = models.DecimalField("% nivel adecuado", max_digits=4, decimal_places=1, null=True, blank=True)
    pct_insuficiente = models.DecimalField("% nivel insuficiente", max_digits=4, decimal_places=1, null=True, blank=True)

    class Meta:
        ordering = ["nivel", "prueba", "anio"]
        verbose_name = "resultado SIMCE"
        verbose_name_plural = "resultados SIMCE"
        constraints = [models.UniqueConstraint(fields=["establecimiento", "anio", "nivel", "prueba"],
                                               name="simce_unico")]


class ResultadoPaes(DeEstablecimiento):
    class Prueba(models.TextChoices):
        LECTORA = "CL", "Competencia Lectora"
        M1 = "M1", "Competencia Matemática 1 (M1)"
        M2 = "M2", "Competencia Matemática 2 (M2)"
        CIENCIAS = "CI", "Ciencias"
        HISTORIA = "HI", "Historia y Ciencias Sociales"

    anio = models.PositiveSmallIntegerField("año del proceso de admisión")
    prueba = models.CharField(max_length=2, choices=Prueba.choices)
    puntaje = models.PositiveSmallIntegerField("puntaje promedio del establecimiento")
    puntaje_nacional = models.PositiveSmallIntegerField("promedio nacional", null=True, blank=True)
    rindieron = models.PositiveSmallIntegerField("estudiantes que rindieron", null=True, blank=True)

    class Meta:
        ordering = ["prueba", "anio"]
        verbose_name = "resultado PAES"
        verbose_name_plural = "resultados PAES"
        constraints = [models.UniqueConstraint(fields=["establecimiento", "anio", "prueba"], name="paes_unico")]


class ParametrosPersonal(models.Model):
    """Montos mensuales para un contrato de 44 horas con que se estiman las asignaciones docentes de un año.

    Son del sostenedor (o del establecimiento independiente). Los montos se reajustan cada año: se ingresan con
    los valores vigentes informados por Mineduc/CPEIP.
    """

    sostenedor = models.ForeignKey(Sostenedor, on_delete=models.CASCADE, null=True, blank=True,
                                   related_name="parametros_personal")
    establecimiento = models.ForeignKey(Establecimiento, on_delete=models.CASCADE, null=True, blank=True,
                                        related_name="parametros_personal")
    anio = models.PositiveSmallIntegerField("año", default=anio_actual)
    brp_titulo = models.PositiveIntegerField("BRP: componente título", default=0)
    brp_mencion = models.PositiveIntegerField("BRP: componente mención", default=0)
    por_bienio = models.PositiveIntegerField("asignación de tramo: monto por bienio de experiencia", default=0)
    tramo_inicial = models.PositiveIntegerField("tramo Inicial", default=0)
    tramo_temprano = models.PositiveIntegerField("tramo Temprano", default=0)
    tramo_avanzado = models.PositiveIntegerField("tramo Avanzado", default=0)
    tramo_experto_i = models.PositiveIntegerField("tramo Experto I", default=0)
    tramo_experto_ii = models.PositiveIntegerField("tramo Experto II", default=0)
    prioritarios_fijo = models.PositiveIntegerField(
        "prioritarios (60 % o más): monto fijo", default=43726,
        help_text="Además del 20 % de la asignación de tramo. Monto legal base: actualícelo con el valor reajustado.")
    prioritarios_80 = models.PositiveIntegerField(
        "prioritarios (80 % o más): monto adicional para Avanzado, Experto I y II", default=60000,
        help_text="Monto legal base: actualícelo con el valor reajustado.")

    class Meta:
        verbose_name = "parámetros de remuneraciones docentes"
        verbose_name_plural = "parámetros de remuneraciones docentes"
        ordering = ["-anio"]

    def monto_tramo(self, tramo):
        return {"INICIAL": self.tramo_inicial, "TEMPRANO": self.tramo_temprano, "AVANZADO": self.tramo_avanzado,
                "EXPERTO_I": self.tramo_experto_i, "EXPERTO_II": self.tramo_experto_ii}.get(tramo, 0)


DIAS_SEMANA = [(1, "Lunes"), (2, "Martes"), (3, "Miércoles"), (4, "Jueves"), (5, "Viernes")]


class BloqueHorario(DeEstablecimiento):
    """Bloque (hora pedagógica) de la jornada del establecimiento. Los recreos son los espacios entre bloques."""

    numero = models.PositiveSmallIntegerField("bloque")
    inicio = models.TimeField()
    fin = models.TimeField()
    dias = models.CharField("días", max_length=5, default="12345", help_text="Días en que existe el bloque (1 = lunes).")

    class Meta:
        verbose_name = "bloque horario"
        verbose_name_plural = "bloques horarios"
        ordering = ["numero"]
        constraints = [models.UniqueConstraint(fields=["establecimiento", "numero"], name="bloque_unico")]

    def __str__(self):
        return f"{self.numero}° ({self.inicio:%H:%M}–{self.fin:%H:%M})"


class EspacioEspecial(DeEstablecimiento):
    """Sala o espacio compartido por varios cursos (laboratorio, gimnasio, sala de computación, biblioteca, taller…).

    Las asignaturas que lo usan quedan ligadas a él y el horario evita que más cursos que su capacidad lo ocupen a la vez.
    """

    class Tipo(models.TextChoices):
        LABORATORIO = "LAB", "Laboratorio de ciencias"
        GIMNASIO = "GIM", "Gimnasio o multicancha"
        COMPUTACION = "COMP", "Sala de computación o enlaces"
        BIBLIOTECA = "CRA", "Biblioteca o CRA"
        MUSICA = "MUS", "Sala de música"
        ARTES = "ART", "Sala de artes"
        TALLER = "TALL", "Taller de especialidad (TP)"
        OTRO = "OTRO", "Otro espacio"

    nombre = models.CharField(max_length=80)
    tipo = models.CharField(max_length=5, choices=Tipo.choices, default=Tipo.OTRO)
    capacidad = models.PositiveSmallIntegerField(
        "cursos a la vez", default=1,
        help_text="Cuántos cursos pueden usarlo en el mismo bloque (ej.: un gimnasio grande, 2).")
    activo = models.BooleanField(default=True)

    class Meta:
        verbose_name = "sala o espacio especial"
        verbose_name_plural = "salas y espacios especiales"
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre


class HorarioClase(models.Model):
    """Una asignatura del curso en un día y bloque del horario semanal."""
    objects = PorEstablecimientoManager.por("curso__establecimiento")
    todos = models.Manager()

    curso = models.ForeignKey(Curso, on_delete=models.CASCADE, related_name="horario")
    asignatura_curso = models.ForeignKey(AsignaturaCurso, on_delete=models.CASCADE, related_name="horario")
    dia = models.PositiveSmallIntegerField(choices=DIAS_SEMANA)
    bloque = models.ForeignKey(BloqueHorario, on_delete=models.CASCADE, related_name="clases")
    fijo = models.BooleanField(default=False, help_text="Puesto a mano: el generador no lo mueve.")
    espacio = models.ForeignKey(
        EspacioEspecial, on_delete=models.SET_NULL, null=True, blank=True, related_name="clases",
        verbose_name="sala o espacio especial",
        help_text="Solo si este bloque usa un espacio distinto al de la asignatura (ej.: 2 de 4 horas en laboratorio).")
    en_sala_del_curso = models.BooleanField(
        default=False, help_text="Este bloque se hace en la sala del curso aunque la asignatura use un espacio especial.")

    @property
    def espacio_efectivo(self):
        if self.en_sala_del_curso:
            return None
        return self.espacio or self.asignatura_curso.espacio

    class Meta:
        verbose_name = "clase del horario"
        verbose_name_plural = "horario de clases"
        constraints = [models.UniqueConstraint(fields=["curso", "dia", "bloque"], name="horario_celda_unica")]


class AsistenciaFuncionario(models.Model):
    """Registro diario de asistencia de un funcionario(a)."""
    objects = PorEstablecimientoManager.por("funcionario__establecimiento")
    todos = models.Manager()

    class Estado(models.TextChoices):
        PRESENTE = "P", "Presente"
        ATRASO = "T", "Atraso"
        AUSENTE = "A", "Inasistencia"
        LICENCIA = "L", "Licencia médica"
        PERMISO = "PA", "Permiso administrativo"
        COMETIDO = "C", "Cometido o capacitación"
        OTRO = "O", "Otro permiso (con o sin goce)"

    funcionario = models.ForeignKey(Funcionario, on_delete=models.CASCADE, related_name="asistencias")
    fecha = models.DateField()
    estado = models.CharField(max_length=2, choices=Estado.choices, default=Estado.PRESENTE)
    entrada = models.TimeField("hora de entrada", null=True, blank=True)
    salida = models.TimeField("hora de salida", null=True, blank=True)
    minutos_atraso = models.PositiveSmallIntegerField("minutos de atraso", default=0)
    observacion = models.CharField("observación", max_length=200, blank=True)
    registrado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)

    class Meta:
        verbose_name = "asistencia de funcionario(a)"
        verbose_name_plural = "asistencia de funcionarios"
        ordering = ["-fecha"]
        constraints = [models.UniqueConstraint(fields=["funcionario", "fecha"], name="asistencia_funcionario_unica")]


DIMENSIONES_PME = [
    ("PEDAGOGICA", "Gestión pedagógica"),
    ("LIDERAZGO", "Liderazgo"),
    ("CONVIVENCIA", "Convivencia escolar"),
    ("RECURSOS", "Gestión de recursos"),
]


class PlanMejoramiento(DeEstablecimiento):
    """PME de un año: presupuesto SEP y objetivos."""

    anio = models.PositiveSmallIntegerField("año", default=anio_actual)
    presupuesto_sep = models.PositiveBigIntegerField("ingresos SEP estimados del año", default=0)
    saldo_anterior = models.PositiveBigIntegerField("saldo del año anterior", default=0)
    objetivo_general = models.TextField("objetivo estratégico / sello", blank=True)

    class Meta:
        verbose_name = "plan de mejoramiento educativo"
        verbose_name_plural = "planes de mejoramiento educativo"
        ordering = ["-anio"]
        constraints = [models.UniqueConstraint(fields=["establecimiento", "anio"], name="pme_unico")]

    def __str__(self):
        return f"PME {self.anio}"


class AccionPME(models.Model):
    objects = PorEstablecimientoManager.por("plan__establecimiento")
    todos = models.Manager()

    class Estado(models.TextChoices):
        NO_INICIADA = "NO", "No iniciada"
        EN_PROCESO = "PROCESO", "En proceso"
        EJECUTADA = "EJECUTADA", "Ejecutada"

    plan = models.ForeignKey(PlanMejoramiento, on_delete=models.CASCADE, related_name="acciones")
    dimension = models.CharField("dimensión", max_length=12, choices=DIMENSIONES_PME)
    nombre = models.CharField("acción", max_length=200)
    descripcion = models.TextField("descripción", blank=True)
    responsable = models.CharField(max_length=120, blank=True)
    inicio = models.DateField(null=True, blank=True)
    termino = models.DateField("término", null=True, blank=True)
    monto_sep = models.PositiveBigIntegerField("monto SEP planificado", default=0)
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.NO_INICIADA)
    avance = models.PositiveSmallIntegerField("avance (%)", default=0, validators=[MaxValueValidator(100)])
    medios_verificacion = models.TextField("medios de verificación", blank=True)

    class Meta:
        verbose_name = "acción del PME"
        verbose_name_plural = "acciones del PME"
        ordering = ["dimension", "inicio", "nombre"]

    def __str__(self):
        return self.nombre

    @property
    def atrasada(self):
        return bool(self.termino and self.termino < timezone.localdate() and self.estado != self.Estado.EJECUTADA)


class GastoSEP(models.Model):
    objects = PorEstablecimientoManager.por("plan__establecimiento")
    todos = models.Manager()

    class Categoria(models.TextChoices):
        PERSONAL = "PERSONAL", "Remuneraciones y honorarios"
        RECURSOS = "RECURSOS", "Recursos de aprendizaje y materiales"
        EQUIPAMIENTO = "EQUIPAMIENTO", "Equipamiento y tecnología"
        CAPACITACION = "CAPACITACION", "Capacitación y asesoría técnica"
        SALIDAS = "SALIDAS", "Salidas pedagógicas y actividades"
        OTROS = "OTROS", "Otros gastos"

    plan = models.ForeignKey(PlanMejoramiento, on_delete=models.CASCADE, related_name="gastos")
    accion = models.ForeignKey(AccionPME, on_delete=models.SET_NULL, null=True, blank=True, related_name="gastos",
                               verbose_name="acción del PME")
    fecha = models.DateField(default=timezone.localdate)
    categoria = models.CharField("categoría", max_length=14, choices=Categoria.choices, default=Categoria.RECURSOS)
    detalle = models.CharField(max_length=200)
    proveedor = models.CharField(max_length=150, blank=True)
    documento = models.CharField("documento (boleta, factura, N°)", max_length=80, blank=True)
    monto = models.PositiveBigIntegerField()

    class Meta:
        verbose_name = "gasto SEP"
        verbose_name_plural = "gastos SEP"
        ordering = ["-fecha", "-id"]


class Ensayo(DeEstablecimiento):
    """Ensayo o evaluación de preparación SIMCE, DIA o PAES aplicado a un curso, con su pauta por pregunta."""

    class Tipo(models.TextChoices):
        SIMCE = "SIMCE", "Ensayo SIMCE"
        DIA = "DIA", "Diagnóstico Integral de Aprendizajes (DIA)"
        PAES = "PAES", "Ensayo PAES"

    class Prueba(models.TextChoices):
        LECTURA = "LEC", "Lectura / Competencia Lectora"
        MATEMATICA = "MAT", "Matemática"
        MATEMATICA2 = "M2", "Matemática 2 (PAES M2)"
        CIENCIAS = "CN", "Ciencias"
        HISTORIA = "HIS", "Historia y Ciencias Sociales"
        ESCRITURA = "ESC", "Escritura"

    tipo = models.CharField(max_length=5, choices=Tipo.choices)
    prueba = models.CharField(max_length=3, choices=Prueba.choices)
    curso = models.ForeignKey(Curso, on_delete=models.CASCADE, related_name="ensayos")
    nombre = models.CharField(max_length=150)
    fecha = models.DateField(default=timezone.localdate)
    preguntas = models.JSONField(default=list, editable=False,
                                 help_text="[{clave, habilidad, oa}] en el orden de la prueba")
    cuadernillo = models.TextField(
        "cuadernillo (preguntas)", blank=True,
        help_text="Textos y preguntas de la prueba para imprimir: «1. Enunciado» y luego «A) …» a «E) …».")
    creado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, editable=False)

    class Meta:
        verbose_name = "ensayo"
        verbose_name_plural = "ensayos"
        ordering = ["-fecha", "-id"]

    def __str__(self):
        return f"{self.get_tipo_display()} · {self.nombre}"



class MaterialApoyo(DeEstablecimiento):
    """Material que sube el equipo directivo para preparar ensayos: textos escolares, guías docentes, pruebas
    liberadas. Se guarda el texto (para buscar y como contexto de la IA) y, si es liviano, el archivo."""

    class Tipo(models.TextChoices):
        TEXTO_ESTUDIANTE = "TEXTO", "Texto del Estudiante"
        GUIA_DOCENTE = "GUIA", "Guía Didáctica del Docente"
        PRUEBA_LIBERADA = "LIBERADA", "Prueba o ensayo liberado (DEMRE / Agencia)"
        OTRO = "OTRO", "Otro material"

    MAX_ARCHIVO = 15 * 1024 * 1024

    nombre = models.CharField(max_length=200)
    tipo = models.CharField(max_length=10, choices=Tipo.choices, default=Tipo.TEXTO_ESTUDIANTE)
    prueba = models.CharField("prueba o área", max_length=3, choices=Ensayo.Prueba.choices, blank=True)
    grado = models.PositiveSmallIntegerField("nivel", choices=GRADOS_CURRICULUM, null=True, blank=True)
    archivo_nombre = models.CharField(max_length=200, editable=False)
    archivo = models.BinaryField(null=True, editable=False)
    tamano = models.PositiveIntegerField(default=0, editable=False)
    texto = models.TextField(blank=True, editable=False)
    subido_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, editable=False)
    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "material de apoyo"
        verbose_name_plural = "material de apoyo"
        ordering = ["prueba", "grado", "nombre"]

    def __str__(self):
        return self.nombre

class RespuestaEnsayo(models.Model):
    objects = PorEstablecimientoManager.por("ensayo__establecimiento")
    todos = models.Manager()

    ensayo = models.ForeignKey(Ensayo, on_delete=models.CASCADE, related_name="respuestas")
    estudiante = models.ForeignKey(Estudiante, on_delete=models.CASCADE, related_name="respuestas_ensayo")
    respuestas = models.CharField(max_length=200, help_text="Una letra por pregunta; «-» si la omitió.")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["ensayo", "estudiante"], name="respuesta_ensayo_unica")]


class BancoManager(models.Manager):
    """Preguntas del establecimiento actual más las del banco común de Pupitre (sin establecimiento)."""

    def get_queryset(self):
        from .tenencia import establecimiento_actual
        qs = super().get_queryset()
        est = establecimiento_actual()
        if est is not None and getattr(est, "pk", None):
            qs = qs.filter(models.Q(establecimiento=est) | models.Q(establecimiento__isnull=True))
        return qs


class TextoBanco(models.Model):
    """Texto de lectura o estímulo que comparten varias preguntas del banco."""

    establecimiento = models.ForeignKey(Establecimiento, on_delete=models.CASCADE, null=True, blank=True,
                                        editable=False, related_name="+",
                                        help_text="Vacío = banco común de Pupitre (lo carga el superadministrador).")
    titulo = models.CharField("título", max_length=200, blank=True)
    texto = models.TextField()

    objects = BancoManager()
    todos = models.Manager()

    class Meta:
        verbose_name = "texto del banco"
        verbose_name_plural = "textos del banco"

    def __str__(self):
        return self.titulo or self.texto[:60]


class PreguntaBanco(models.Model):
    """Pregunta de selección múltiple reutilizable para armar ensayos SIMCE, DIA y PAES."""

    class Fuente(models.TextChoices):
        LIBERADA = "LIBERADA", "Prueba liberada oficial (DEMRE / Agencia)"
        PROPIA = "PROPIA", "Creada por el establecimiento"
        IA = "IA", "Redactada con IA"
        TERCEROS = "TERCEROS", "Material de terceros (editorial, preuniversitario)"

    class Dificultad(models.TextChoices):
        FACIL = "F", "Fácil"
        MEDIA = "M", "Media"
        DIFICIL = "D", "Difícil"

    class Estado(models.TextChoices):
        BORRADOR = "BORRADOR", "Por revisar"
        APROBADA = "APROBADA", "Aprobada"

    MAX_IMAGEN = 2 * 1024 * 1024

    establecimiento = models.ForeignKey(Establecimiento, on_delete=models.CASCADE, null=True, blank=True,
                                        editable=False, related_name="+",
                                        help_text="Vacío = banco común de Pupitre (lo carga el superadministrador).")
    tipo = models.CharField(max_length=5, choices=Ensayo.Tipo.choices, blank=True,
                            help_text="Vacío = sirve para cualquier tipo de ensayo.")
    prueba = models.CharField("prueba o área", max_length=3, choices=Ensayo.Prueba.choices)
    grado = models.PositiveSmallIntegerField("nivel", choices=GRADOS_CURRICULUM, null=True, blank=True)
    eje = models.CharField("eje temático", max_length=80, blank=True)
    oa = models.CharField("OA", max_length=20, blank=True)
    habilidad = models.CharField(max_length=80, blank=True)
    dificultad = models.CharField(max_length=1, choices=Dificultad.choices, default=Dificultad.MEDIA)
    texto = models.ForeignKey(TextoBanco, on_delete=models.SET_NULL, null=True, blank=True, related_name="preguntas",
                              verbose_name="texto de lectura")
    enunciado = models.TextField()
    alternativas = models.JSONField(default=list, help_text="Textos de las alternativas A, B, C… en orden.")
    clave = models.CharField(max_length=1, blank=True)
    imagen = models.BinaryField(null=True, blank=True, editable=False)
    imagen_tipo = models.CharField(max_length=40, blank=True, editable=False)
    fuente = models.CharField(max_length=10, choices=Fuente.choices, default=Fuente.PROPIA)
    referencia = models.CharField("referencia de la fuente", max_length=200, blank=True,
                                  help_text="Por ejemplo: «DEMRE, PAES M1 2024, pregunta 12».")
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.BORRADOR)
    resultados = models.JSONField(default=dict, editable=False,
                                  help_text="{id de ensayo: [aciertos, respuestas]} para la dificultad real.")
    creada_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, editable=False)
    creada = models.DateTimeField(auto_now_add=True)

    objects = BancoManager()
    todos = models.Manager()

    class Meta:
        verbose_name = "pregunta del banco"
        verbose_name_plural = "preguntas del banco"
        ordering = ["prueba", "grado", "eje", "id"]

    def __str__(self):
        return self.enunciado[:80]

    @property
    def comun(self):
        return self.establecimiento_id is None

    @property
    def veces_aplicada(self):
        return len(self.resultados or {})

    @property
    def logro(self):
        """% de logro real en los ensayos donde se aplicó (None si aún no tiene respuestas)."""
        aciertos = sum(v[0] for v in (self.resultados or {}).values())
        total = sum(v[1] for v in (self.resultados or {}).values())
        return round(100 * aciertos / total) if total else None

    @property
    def dificultad_real(self):
        logro = self.logro
        if logro is None:
            return ""
        return "Fácil" if logro >= 75 else "Media" if logro >= 50 else "Difícil"


class InstrumentoTerritorial(models.Model):
    """Planes del sostenedor que orientan los PME: Plan Estratégico Local (PEL) y Plan Anual Local (PAL) de un SLEP,
    o el plan equivalente de otro sostenedor."""

    class Tipo(models.TextChoices):
        PEL = "PEL", "Plan Estratégico Local (PEL)"
        PAL = "PAL", "Plan Anual Local (PAL)"

    sostenedor = models.ForeignKey(Sostenedor, on_delete=models.CASCADE, related_name="instrumentos")
    tipo = models.CharField(max_length=3, choices=Tipo.choices)
    anio_inicio = models.PositiveSmallIntegerField("año de inicio", default=anio_actual)
    anio_fin = models.PositiveSmallIntegerField("año de término", default=anio_actual)
    objetivos = models.TextField("objetivos, líneas de acción o metas", help_text="Uno por línea.")
    observaciones = models.TextField(blank=True)
    archivo_nombre = models.CharField(max_length=200, blank=True, editable=False)
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "instrumento territorial"
        verbose_name_plural = "instrumentos territoriales"
        ordering = ["tipo", "-anio_inicio"]

    def __str__(self):
        periodo = self.anio_inicio if self.anio_inicio == self.anio_fin else f"{self.anio_inicio}-{self.anio_fin}"
        return f"{self.tipo} {periodo}"

    def lista_objetivos(self):
        return [s.strip(" -•\t") for s in self.objetivos.splitlines() if s.strip(" -•\t")]

    @classmethod
    def vigentes(cls, sostenedor, anio):
        """El PEL y el PAL que rigen en un año (el más reciente de cada tipo)."""
        if not sostenedor:
            return []
        qs = cls.objects.filter(sostenedor=sostenedor, anio_inicio__lte=anio, anio_fin__gte=anio)
        return [x for x in (qs.filter(tipo=t).order_by("-anio_inicio").first() for t in (cls.Tipo.PEL, cls.Tipo.PAL)) if x]


class ProyectoEducativo(DeEstablecimiento):
    """Lo esencial del PEI, para revisar la coherencia del PME con el proyecto del establecimiento."""

    vision = models.TextField("visión", blank=True)
    mision = models.TextField("misión", blank=True)
    sellos = models.TextField("sellos educativos", blank=True, help_text="Uno por línea.")
    valores = models.TextField("valores, competencias y perfil del estudiante", blank=True)
    objetivos = models.TextField("objetivos estratégicos del PEI", blank=True, help_text="Uno por línea.")
    archivo_nombre = models.CharField("archivo del PEI", max_length=200, blank=True, editable=False)
    texto_archivo = models.TextField(blank=True, editable=False)
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "proyecto educativo institucional"
        verbose_name_plural = "proyectos educativos institucionales"

    def lista_sellos(self):
        return [s.strip(" -•\t") for s in self.sellos.splitlines() if s.strip(" -•\t")]

    def lista_objetivos(self):
        return [s.strip(" -•\t") for s in self.objetivos.splitlines() if s.strip(" -•\t")]

    @property
    def completo(self):
        return bool(self.mision.strip() and self.vision.strip() and self.lista_sellos())


class DocumentoPME(models.Model):
    """Archivo del PME (por ejemplo, el que se descarga de la plataforma Comunidad Escolar) y lo que se leyó de él."""
    objects = PorEstablecimientoManager.por("plan__establecimiento")
    todos = models.Manager()

    plan = models.ForeignKey(PlanMejoramiento, on_delete=models.CASCADE, related_name="documentos")
    nombre = models.CharField(max_length=200)
    contenido = models.BinaryField(editable=False)
    texto = models.TextField(blank=True, editable=False)
    datos = models.JSONField(default=dict, editable=False)
    subido_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, editable=False)
    subido = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "archivo del PME"
        verbose_name_plural = "archivos del PME"
        ordering = ["-subido"]

    def __str__(self):
        return self.nombre


class ComentarioPME(models.Model):
    """Comentarios y sugerencias para enriquecer el PME, generales o sobre una acción."""
    objects = PorEstablecimientoManager.por("plan__establecimiento")
    todos = models.Manager()

    class Tipo(models.TextChoices):
        SUGERENCIA = "SUGERENCIA", "Sugerencia"
        COMENTARIO = "COMENTARIO", "Comentario"
        FORTALEZA = "FORTALEZA", "Fortaleza"
        IA = "IA", "Revisión con IA"

    plan = models.ForeignKey(PlanMejoramiento, on_delete=models.CASCADE, related_name="comentarios")
    accion = models.ForeignKey(AccionPME, on_delete=models.CASCADE, null=True, blank=True, related_name="comentarios",
                               verbose_name="acción (opcional)")
    tipo = models.CharField(max_length=12, choices=Tipo.choices, default=Tipo.SUGERENCIA)
    texto = models.TextField()
    autor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, editable=False)
    creado = models.DateTimeField(auto_now_add=True)
    resuelto = models.BooleanField("incorporado / resuelto", default=False)

    class Meta:
        verbose_name = "comentario del PME"
        verbose_name_plural = "comentarios del PME"
        ordering = ["resuelto", "-creado"]


class EventoCalendario(DeEstablecimiento):
    """Evento del calendario del establecimiento (reuniones, consejos, plazos, actividades) o recordatorio propio."""

    class Tipo(models.TextChoices):
        REUNION = "REUNION", "Reunión"
        CONSEJO = "CONSEJO", "Consejo de profesores"
        APODERADOS = "APODERADOS", "Reunión de apoderados"
        PLAZO = "PLAZO", "Plazo o entrega"
        EVALUACION = "EVALUACION", "Evaluación institucional"
        ACTIVIDAD = "ACTIVIDAD", "Actividad o acto"
        FERIADO = "FERIADO", "Feriado o interferiado"
        RECORDATORIO = "RECORDATORIO", "Recordatorio personal"

    titulo = models.CharField("título", max_length=150)
    tipo = models.CharField(max_length=14, choices=Tipo.choices, default=Tipo.REUNION)
    fecha = models.DateField()
    hora = models.TimeField(null=True, blank=True)
    descripcion = models.TextField("descripción", blank=True)
    roles = models.JSONField("dirigido a", default=list, blank=True, help_text="Vacío = toda la comunidad.")
    privado = models.BooleanField("solo para mí", default=False)
    alcance = models.CharField(max_length=15, default="ESTABLECIMIENTO", choices=[
        ("ESTABLECIMIENTO", "Todo el establecimiento"), ("NIVEL", "Un nivel"), ("CURSO", "Un curso"),
        ("AULA", "Una asignatura de un curso (aula)")])
    nivel = models.ForeignKey("Nivel", on_delete=models.CASCADE, null=True, blank=True, related_name="+")
    curso = models.ForeignKey("Curso", on_delete=models.CASCADE, null=True, blank=True, related_name="+")
    asignatura_curso = models.ForeignKey("AsignaturaCurso", on_delete=models.CASCADE, null=True, blank=True,
                                         related_name="+", verbose_name="asignatura")
    creado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="+")

    class Meta:
        verbose_name = "evento del calendario"
        verbose_name_plural = "calendario"
        ordering = ["fecha", "hora"]

    def __str__(self):
        return self.titulo

    def visible_para(self, user, rol):
        if self.privado:
            return self.creado_por_id == user.id
        return not self.roles or rol in self.roles or self.creado_por_id == user.id


class AnioLectivo(DeEstablecimiento):
    """Registro administrativo del año lectivo: régimen (con o sin JEC), fechas del calendario regional y resolución
    que lo aprueba. Con JEC el año lectivo dura 38 semanas y sin JEC 40 (Decreto 289/2010, art. 3°)."""

    SEMANAS_JEC = 38
    SEMANAS_SIN_JEC = 40

    anio = models.PositiveSmallIntegerField("año escolar", default=anio_actual)
    jec = models.BooleanField("adscrito a Jornada Escolar Completa (JEC)", default=True,
                              help_text="Con JEC el año lectivo dura 38 semanas; sin JEC, 40 semanas.")
    resolucion = models.CharField(
        "resolución del calendario regional", max_length=200, blank=True,
        help_text="Ej.: Resolución Exenta N° 1257 de 26/11/2026, SEREMI de Educación Región de Ñuble.")
    inicio_clases = models.DateField("ingreso de estudiantes (inicio de clases)")
    fin_primer_semestre = models.DateField("último día de clases del primer semestre")
    inicio_vacaciones = models.DateField("inicio de vacaciones de invierno")
    fin_vacaciones = models.DateField("fin de vacaciones de invierno")
    inicio_segundo_semestre = models.DateField("inicio de clases del segundo semestre")
    fin_clases = models.DateField("último día de clases")
    observaciones = models.TextField(blank=True)
    archivo_resolucion = models.BinaryField(null=True, editable=False)
    archivo_resolucion_nombre = models.CharField(max_length=200, blank=True, editable=False)

    class Meta:
        verbose_name = "año lectivo"
        verbose_name_plural = "años lectivos"
        ordering = ["-anio"]
        constraints = [models.UniqueConstraint(fields=["establecimiento", "anio"], name="anio_lectivo_unico")]

    def __str__(self):
        return f"Año lectivo {self.anio} ({'con' if self.jec else 'sin'} JEC)"

    @property
    def semanas_requeridas(self):
        return self.SEMANAS_JEC if self.jec else self.SEMANAS_SIN_JEC


class ActividadLectiva(models.Model):
    """Actividad que afecta el año lectivo: jornadas de evaluación, cambios de actividades, suspensiones,
    recuperaciones, feriados. Registro administrativo (no lo ven los docentes)."""

    class Tipo(models.TextChoices):
        EVALUACION_S1 = "EVAL_S1", "Jornada de evaluación del 1er semestre"
        EVALUACION_S2 = "EVAL_S2", "Jornada de evaluación del 2° semestre"
        PLANIFICACION = "PLANIFICACION", "Jornada de planificación (sin clases)"
        CAMBIO = "CAMBIO", "Cambio de actividades (con estudiantes)"
        SUSPENSION = "SUSPENSION", "Suspensión de clases (con recuperación)"
        SUSPENSION_SR = "SUSPENSION_SR", "Suspensión sin recuperación (albergue, SERVEL, PAES, SEREMI de Salud, catástrofe)"
        RECUPERACION = "RECUPERACION", "Recuperación de clases"
        FERIADO = "FERIADO", "Feriado o interferiado"
        MICROCENTRO = "MICROCENTRO", "Reunión de microcentro rural"
        SIMULACRO = "SIMULACRO", "Simulacro de emergencia"
        OTRA = "OTRA", "Otra actividad"

    # Tipos que dejan el día sin clases (restan días lectivos)
    SIN_CLASES = {Tipo.EVALUACION_S1, Tipo.EVALUACION_S2, Tipo.PLANIFICACION, Tipo.SUSPENSION, Tipo.SUSPENSION_SR,
                  Tipo.FERIADO}
    JORNADAS_EVALUACION = {Tipo.EVALUACION_S1, Tipo.EVALUACION_S2}

    # Espacios de evidencia sugeridos por tipo de actividad
    EVIDENCIAS = {
        Tipo.EVALUACION_S1: ["ACTA", "ASISTENCIA", "PRESENTACION", "ACUERDOS", "FOTOS"],
        Tipo.EVALUACION_S2: ["ACTA", "ASISTENCIA", "PRESENTACION", "ACUERDOS", "FOTOS"],
        Tipo.PLANIFICACION: ["ACTA", "ASISTENCIA", "ACUERDOS"],
        Tipo.CAMBIO: ["AUTORIZACION", "OFICIO"],
        Tipo.SUSPENSION: ["OFICIO", "RESOLUCION", "PLAN_RECUPERACION"],
        Tipo.SUSPENSION_SR: ["OFICIO", "RESOLUCION"],
        Tipo.RECUPERACION: ["ASISTENCIA"],
        Tipo.MICROCENTRO: ["ACTA", "ASISTENCIA"],
        Tipo.SIMULACRO: ["ACTA", "FOTOS"],
    }

    anio_lectivo = models.ForeignKey(AnioLectivo, on_delete=models.CASCADE, related_name="actividades")
    tipo = models.CharField(max_length=15, choices=Tipo.choices, default=Tipo.CAMBIO)
    titulo = models.CharField("título", max_length=200)
    fecha = models.DateField("desde")
    fecha_fin = models.DateField("hasta", null=True, blank=True, help_text="Vacío = un solo día.")
    descripcion = models.TextField("descripción u objetivos", blank=True)
    autorizacion = models.CharField(
        "autorización u oficio", max_length=200, blank=True,
        help_text="Ej.: Oficio Ord. N° 45 al Deprov; Resolución Exenta N° 321 de la SEREMI.")
    informado_deprov = models.BooleanField("informado al Departamento Provincial", default=False)
    recupera = models.ForeignKey("self", on_delete=models.SET_NULL, null=True, blank=True, related_name="recuperaciones",
                                 limit_choices_to={"tipo": "SUSPENSION"}, verbose_name="recupera la suspensión")
    registrado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, editable=False,
                                       related_name="+")
    creado = models.DateTimeField(auto_now_add=True)

    objects = PorEstablecimientoManager.por("anio_lectivo__establecimiento")

    class Meta:
        verbose_name = "actividad del año lectivo"
        verbose_name_plural = "actividades del año lectivo"
        ordering = ["fecha", "pk"]

    def __str__(self):
        return self.titulo

    @property
    def hasta(self):
        return self.fecha_fin or self.fecha

    @property
    def sin_clases(self):
        return self.tipo in self.SIN_CLASES

    @property
    def es_jornada_evaluacion(self):
        return self.tipo in self.JORNADAS_EVALUACION

    def dias_habiles(self):
        """Días de lunes a viernes que abarca la actividad."""
        from datetime import timedelta

        dias, d = [], self.fecha
        while d <= self.hasta:
            if d.weekday() < 5:
                dias.append(d)
            d += timedelta(days=1)
        return dias

    def espacios_evidencia(self):
        return self.EVIDENCIAS.get(self.tipo, [])


class EvidenciaActividad(models.Model):
    """Archivo de respaldo de una actividad (acta, asistencia, presentación, fotografías, oficios)."""

    class Tipo(models.TextChoices):
        ACTA = "ACTA", "Acta de la jornada"
        ASISTENCIA = "ASISTENCIA", "Registro de asistencia (firmas)"
        PRESENTACION = "PRESENTACION", "Presentación o material de trabajo"
        ACUERDOS = "ACUERDOS", "Conclusiones, acuerdos y remediales"
        FOTOS = "FOTOS", "Fotografías"
        AUTORIZACION = "AUTORIZACION", "Autorizaciones de apoderados"
        OFICIO = "OFICIO", "Oficio o solicitud enviada"
        RESOLUCION = "RESOLUCION", "Resolución de la SEREMI o Deprov"
        PLAN_RECUPERACION = "PLAN_RECUPERACION", "Calendario de recuperación"
        OTRO = "OTRO", "Otro respaldo"

    MAX_ARCHIVO = 15 * 1024 * 1024

    actividad = models.ForeignKey(ActividadLectiva, on_delete=models.CASCADE, related_name="evidencias")
    tipo = models.CharField(max_length=20, choices=Tipo.choices, default=Tipo.OTRO)
    descripcion = models.CharField("descripción", max_length=200, blank=True)
    archivo_nombre = models.CharField(max_length=200, editable=False)
    archivo = models.BinaryField(editable=False)
    tamano = models.PositiveIntegerField(default=0, editable=False)
    subido_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, editable=False,
                                   related_name="+")
    fecha = models.DateTimeField(auto_now_add=True)

    objects = PorEstablecimientoManager.por("actividad__anio_lectivo__establecimiento")

    class Meta:
        verbose_name = "evidencia de actividad"
        verbose_name_plural = "evidencias de actividades"
        ordering = ["tipo", "fecha"]

    def __str__(self):
        return self.archivo_nombre


class ConfiguracionIA(models.Model):
    """Elección del superadministrador: qué servicio de IA y qué modelo usa toda la plataforma (fila única).
    Las claves no se guardan aquí: van en las variables de entorno ANTHROPIC_API_KEY y GEMINI_API_KEY."""

    class Proveedor(models.TextChoices):
        AUTOMATICO = "auto", "Automático (recomendado)"
        CLAUDE = "claude", "Claude (Anthropic)"
        GEMINI = "gemini", "Gemini (Google)"
        APAGADO = "apagado", "Apagada en toda la plataforma"

    proveedor = models.CharField("servicio de IA", max_length=10, choices=Proveedor.choices, default=Proveedor.AUTOMATICO)
    modelo_claude = models.CharField("modelo de Claude", max_length=80, default="claude-opus-5-5")
    modelo_gemini = models.CharField("modelo de Gemini", max_length=80, default="gemini-3.8-flash")
    actualizado = models.DateTimeField(auto_now=True)
    actualizado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                        editable=False, related_name="+")

    class Meta:
        verbose_name = "configuración de inteligencia artificial"
        verbose_name_plural = "configuración de inteligencia artificial"

    def __str__(self):
        return self.get_proveedor_display()

    @classmethod
    def actual(cls):
        return cls.objects.get_or_create(pk=1)[0]


from .modelos_privacidad import (  # noqa: E402,F401  (modelos de protección de datos)
    Consentimiento, Incidente, RegistroAcceso, SolicitudDerecho)
from .modelos_avisos import (  # noqa: E402,F401  (avisos a apoderados por correo y WhatsApp)
    AvisoManual, ConfiguracionAvisos, EnvioAviso, ReglaAviso)
