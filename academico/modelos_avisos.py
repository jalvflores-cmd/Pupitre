"""Modelos de avisos a apoderados por correo electrónico y WhatsApp.

- ConfiguracionAvisos: qué canales usa el establecimiento, a qué hora se revisan las alertas y quién responde.
- ReglaAviso: alertas automáticas (inasistencias seguidas, asistencia baja, promedio bajo, anotaciones,
  evaluaciones atrasadas) con su umbral, sus canales y el texto que recibe el apoderado(a).
- AvisoManual: aviso o recordatorio escrito por un funcionario para uno o varios cursos, ahora o programado.
- EnvioAviso: registro de cada mensaje (qué se envió, a quién, por qué canal y si se entregó).

La autorización de cada apoderado(a) para recibir avisos por correo o WhatsApp está en la ficha familiar
(Familiar.avisos_correo / avisos_whatsapp), como exige la protección de datos.

Propiedad de Javier Álvarez Flores.
"""
import datetime
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone

from .tenencia import DeEstablecimiento


class Canal(models.TextChoices):
    CORREO = "CORREO", "Correo electrónico"
    WHATSAPP = "WHATSAPP", "WhatsApp"


class ConfiguracionAvisos(DeEstablecimiento):
    activo = models.BooleanField(
        "revisar las alertas automáticamente todos los días", default=False,
        help_text="Pupitre revisa las reglas activas una vez al día, a la hora indicada, y avisa a los apoderados.")
    correo = models.BooleanField("usar correo electrónico", default=True)
    whatsapp = models.BooleanField("usar WhatsApp", default=True)
    hora_revision = models.TimeField("hora de la revisión diaria", default=datetime.time(16, 0),
                                     help_text="Conviene después de la jornada, cuando ya se pasó la asistencia.")
    solo_dias_habiles = models.BooleanField("solo de lunes a viernes", default=True)
    incluir_suplente = models.BooleanField(
        "avisar también al apoderado(a) suplente", default=False,
        help_text="Si no se marca, solo recibe el apoderado(a) titular.")
    responder_a = models.EmailField(
        "correo para respuestas", blank=True,
        help_text="Si el apoderado(a) responde el correo, la respuesta llega aquí (por ejemplo, inspectoría).")
    firma = models.CharField("firma de los mensajes", max_length=200, blank=True,
                             help_text="Por ejemplo: «Inspectoría General». Si se deja vacío, se usa el nombre "
                                       "del establecimiento.")
    ultima_revision = models.DateField("última revisión automática", null=True, blank=True, editable=False)
    remitente = models.EmailField(
        "correo remitente propio", blank=True,
        help_text="Lo define el superadministrador. Correo institucional desde el que salen los avisos de este "
                  "establecimiento (su dominio debe estar verificado en Brevo). Vacío: el del sostenedor o el general.")

    class Meta:
        verbose_name = "configuración de avisos a apoderados"
        verbose_name_plural = "configuración de avisos a apoderados"
        constraints = [models.UniqueConstraint(fields=["establecimiento"], name="config_avisos_unica")]

    def __str__(self):
        return f"Avisos a apoderados · {self.establecimiento}"

    @classmethod
    def de(cls, est):
        """Configuración del establecimiento, con sus reglas (se crean la primera vez)."""
        config, creada = cls.todos.get_or_create(establecimiento=est, defaults={"activo": settings.MODO_DEMO})
        existentes = set(ReglaAviso.todos.filter(establecimiento=est).values_list("tipo", flat=True))
        for tipo, datos in REGLAS_POR_DEFECTO.items():
            if tipo not in existentes:
                ReglaAviso.todos.create(establecimiento=est, tipo=tipo, activa=settings.MODO_DEMO and datos["demo"],
                                        umbral=datos["umbral"], repetir_dias=datos["repetir"],
                                        asunto=datos["asunto"], texto=TEXTO_ALERTA)
        return config

    @property
    def canales(self):
        return [c for c, usa in ((Canal.CORREO, self.correo), (Canal.WHATSAPP, self.whatsapp)) if usa]

    def correo_remitente(self):
        """Desde qué correo salen sus avisos: el propio, el de su sostenedor o el general de la plataforma."""
        from .avisos_envio import remitente
        est = self.establecimiento
        sostenedor = getattr(est, "sostenedor", None) if est else None
        return self.remitente or (sostenedor.avisos_remitente if sostenedor else "") or remitente()


TEXTO_ALERTA = ("Estimado(a) {apoderado}:\n\n"
                "Le escribimos de {establecimiento} para informarle que {estudiante} ({curso}) {detalle}.\n\n"
                "Ante cualquier duda, comuníquese con el establecimiento.\n\n{firma}")


class ReglaAviso(DeEstablecimiento):
    class Tipo(models.TextChoices):
        AUSENCIAS_SEGUIDAS = "AUSENCIAS_SEGUIDAS", "Inasistencias seguidas"
        ASISTENCIA_BAJA = "ASISTENCIA_BAJA", "Asistencia anual baja"
        PROMEDIO_BAJO = "PROMEDIO_BAJO", "Promedio bajo en una asignatura"
        ANOTACION_NEGATIVA = "ANOTACION_NEGATIVA", "Anotación negativa"
        ANOTACION_POSITIVA = "ANOTACION_POSITIVA", "Anotación positiva (felicitación)"
        EVALUACION_ATRASADA = "EVALUACION_ATRASADA", "Evaluación atrasada (sin rendir)"

    class Gravedad(models.TextChoices):
        LEVE = "LEVE", "Todas (leves, graves y gravísimas)"
        GRAVE = "GRAVE", "Graves y gravísimas"
        GRAVISIMA = "GRAVISIMA", "Solo gravísimas"

    tipo = models.CharField(max_length=30, choices=Tipo.choices)
    activa = models.BooleanField(default=False)
    umbral = models.DecimalField(max_digits=5, decimal_places=1, default=Decimal("0"),
                                 help_text="Días, porcentaje o nota según la regla.")
    gravedad = models.CharField("gravedad mínima", max_length=10, choices=Gravedad.choices, default=Gravedad.GRAVE,
                                help_text="Solo para anotaciones negativas.")
    repetir_dias = models.PositiveSmallIntegerField(
        "volver a avisar después de (días)", default=30,
        help_text="No se repite el mismo aviso al mismo apoderado(a) antes de estos días.")
    correo = models.BooleanField("por correo", default=True)
    whatsapp = models.BooleanField("por WhatsApp", default=True)
    asunto = models.CharField("asunto del correo", max_length=150)
    texto = models.TextField("texto del aviso")

    class Meta:
        verbose_name = "regla de aviso a apoderados"
        verbose_name_plural = "reglas de aviso a apoderados"
        ordering = ["pk"]
        constraints = [models.UniqueConstraint(fields=["establecimiento", "tipo"], name="regla_aviso_unica")]

    def __str__(self):
        return self.get_tipo_display()

    @property
    def unidad(self):
        return REGLAS_POR_DEFECTO[self.tipo]["unidad"]

    @property
    def explicacion(self):
        return REGLAS_POR_DEFECTO[self.tipo]["explicacion"]

    @property
    def canales(self):
        return [c for c, usa in ((Canal.CORREO, self.correo), (Canal.WHATSAPP, self.whatsapp)) if usa]


REGLAS_POR_DEFECTO = {
    ReglaAviso.Tipo.AUSENCIAS_SEGUIDAS: {
        "umbral": Decimal("3"), "repetir": 7, "unidad": "días seguidos", "demo": True,
        "asunto": "Inasistencias de {estudiante}",
        "explicacion": "Avisa cuando el estudiante suma este número de días seguidos ausente (según el libro de clases)."},
    ReglaAviso.Tipo.ASISTENCIA_BAJA: {
        "umbral": Decimal("85"), "repetir": 30, "unidad": "%", "demo": True,
        "asunto": "Asistencia de {estudiante}",
        "explicacion": "Avisa cuando la asistencia anual queda bajo este porcentaje (85 % es el mínimo para la promoción)."},
    ReglaAviso.Tipo.PROMEDIO_BAJO: {
        "umbral": Decimal("4.0"), "repetir": 30, "unidad": "de promedio", "demo": True,
        "asunto": "Rendimiento de {estudiante}",
        "explicacion": "Avisa cuando el promedio de una asignatura queda bajo esta nota."},
    ReglaAviso.Tipo.ANOTACION_NEGATIVA: {
        "umbral": Decimal("0"), "repetir": 0, "unidad": "", "demo": True,
        "asunto": "Registro de convivencia de {estudiante}",
        "explicacion": "Avisa cuando se registra una anotación negativa de la gravedad elegida. El mensaje no incluye "
                       "la descripción: invita a comunicarse con el establecimiento."},
    ReglaAviso.Tipo.ANOTACION_POSITIVA: {
        "umbral": Decimal("0"), "repetir": 0, "unidad": "", "demo": False,
        "asunto": "¡Felicitaciones para {estudiante}!",
        "explicacion": "Comparte con la familia las anotaciones positivas."},
    ReglaAviso.Tipo.EVALUACION_ATRASADA: {
        "umbral": Decimal("3"), "repetir": 0, "unidad": "días sin rendir", "demo": True,
        "asunto": "Evaluación pendiente de {estudiante}",
        "explicacion": "Avisa cuando el estudiante lleva estos días sin rendir una evaluación que su curso ya rindió; "
                       "si UTP agendó la recuperación, el aviso incluye la fecha."},
}


class AvisoManual(DeEstablecimiento):
    class Estado(models.TextChoices):
        PROGRAMADO = "PROGRAMADO", "Programado"
        ENVIANDO = "ENVIANDO", "Enviando"
        ENVIADO = "ENVIADO", "Enviado"
        CANCELADO = "CANCELADO", "Cancelado"

    titulo = models.CharField("asunto", max_length=150,
                              help_text="Por ejemplo: «Reunión de apoderados» o «Prueba de Matemática el jueves».")
    mensaje = models.TextField(
        "mensaje", help_text="Puede usar {apoderado}, {estudiante} y {curso}: se reemplazan en cada mensaje.")
    cursos = models.ManyToManyField("academico.Curso", blank=True, related_name="+",
                                    help_text="Si no elige ninguno, se envía a todo el establecimiento.")
    correo = models.BooleanField("por correo", default=True)
    whatsapp = models.BooleanField("por WhatsApp", default=True)
    programado_para = models.DateTimeField("enviar el", default=timezone.now)
    estado = models.CharField(max_length=12, choices=Estado.choices, default=Estado.PROGRAMADO)
    creado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, editable=False,
                                   related_name="+")
    creado = models.DateTimeField(auto_now_add=True)
    enviados = models.PositiveIntegerField(default=0, editable=False)

    class Meta:
        verbose_name = "aviso o recordatorio a apoderados"
        verbose_name_plural = "avisos y recordatorios a apoderados"
        ordering = ["-programado_para"]

    def __str__(self):
        return self.titulo

    @property
    def canales(self):
        return [c for c, usa in ((Canal.CORREO, self.correo), (Canal.WHATSAPP, self.whatsapp)) if usa]


class EnvioAviso(DeEstablecimiento):
    class Estado(models.TextChoices):
        SIMULADO = "SIMULADO", "Simulado (sin envío real)"
        ENVIADO = "ENVIADO", "Enviado"
        ENTREGADO = "ENTREGADO", "Entregado"
        LEIDO = "LEIDO", "Leído"
        FALLIDO = "FALLIDO", "No se pudo enviar"
        OMITIDO = "OMITIDO", "Sin destinatario autorizado"

    class Origen(models.TextChoices):
        REGLA = "REGLA", "Alerta automática"
        MANUAL = "MANUAL", "Aviso o recordatorio"
        PRUEBA = "PRUEBA", "Prueba"

    fecha = models.DateTimeField(default=timezone.now, db_index=True)
    origen = models.CharField(max_length=10, choices=Origen.choices)
    regla = models.ForeignKey(ReglaAviso, on_delete=models.SET_NULL, null=True, blank=True, related_name="envios")
    aviso = models.ForeignKey(AvisoManual, on_delete=models.SET_NULL, null=True, blank=True, related_name="envios")
    clave = models.CharField(max_length=80, blank=True, db_index=True,
                             help_text="Identifica el hecho avisado (para no repetir el mismo aviso).")
    estudiante = models.ForeignKey("academico.Estudiante", on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="avisos")
    familiar = models.ForeignKey("academico.Familiar", on_delete=models.SET_NULL, null=True, blank=True,
                                 related_name="+")
    destinatario = models.CharField(max_length=200, blank=True)
    canal = models.CharField(max_length=10, choices=Canal.choices, blank=True)
    destino = models.CharField("correo o teléfono", max_length=200, blank=True)
    asunto = models.CharField(max_length=200, blank=True)
    mensaje = models.TextField(blank=True)
    estado = models.CharField(max_length=10, choices=Estado.choices)
    detalle_estado = models.CharField(max_length=300, blank=True)
    id_proveedor = models.CharField(max_length=200, blank=True, db_index=True)
    enviado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name="+")
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "envío a apoderado(a)"
        verbose_name_plural = "registro de envíos a apoderados"
        ordering = ["-fecha", "-pk"]
        indexes = [models.Index(fields=["establecimiento", "fecha"]), models.Index(fields=["regla", "clave"])]

    def __str__(self):
        return f"{self.fecha:%d-%m-%Y %H:%M} {self.get_canal_display()} → {self.destinatario}"

    @property
    def destino_oculto(self):
        """Correo o teléfono parcialmente oculto para el registro en pantalla."""
        d = self.destino or ""
        if "@" in d:
            nombre, dominio = d.split("@", 1)
            return f"{nombre[:2]}•••@{dominio}"
        return f"•••{d[-4:]}" if len(d) > 4 else d


