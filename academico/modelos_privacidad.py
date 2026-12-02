"""Modelos de protección de datos personales (Ley 19.628 y Ley 21.719, vigente desde el 15-10-2027).

- RegistroAcceso: bitácora de quién ingresa, ve, cambia o exporta información (art. 14 quinquies: el responsable
  debe poder acreditar sus medidas de seguridad).
- Incidente: registro de vulneraciones de seguridad y de su comunicación a la Agencia y a los titulares
  (art. 14 sexies).
- SolicitudDerecho: solicitudes de acceso, rectificación, supresión, oposición, portabilidad y bloqueo.
- Consentimiento: autorizaciones de los apoderados para tratamientos que ninguna ley exige (art. 16 quáter).
"""
import datetime

from django.conf import settings
from django.db import models
from django.utils import timezone

from .tenencia import DeEstablecimiento, PorEstablecimientoManager


class RegistroAcceso(models.Model):
    class Accion(models.TextChoices):
        INGRESO = "INGRESO", "Ingreso"
        INGRESO_FALLIDO = "INGRESO_FALLIDO", "Ingreso fallido"
        BLOQUEO = "BLOQUEO", "Ingreso bloqueado"
        SALIDA = "SALIDA", "Cierre de sesión"
        SEGUNDO_FACTOR = "SEGUNDO_FACTOR", "Verificación en dos pasos"
        VER = "VER", "Consulta"
        CREAR = "CREAR", "Creación"
        EDITAR = "EDITAR", "Modificación"
        ELIMINAR = "ELIMINAR", "Eliminación"
        EXPORTAR = "EXPORTAR", "Descarga o exportación"
        DENEGADO = "DENEGADO", "Acceso denegado"

    fecha = models.DateTimeField(default=timezone.now, db_index=True)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                related_name="+")
    usuario_nombre = models.CharField("usuario", max_length=150, blank=True, db_index=True)
    rol = models.CharField(max_length=20, blank=True)
    establecimiento = models.ForeignKey("academico.Establecimiento", on_delete=models.SET_NULL, null=True,
                                        blank=True, related_name="+")
    accion = models.CharField("acción", max_length=20, choices=Accion.choices)
    categoria = models.CharField("categoría", max_length=60, blank=True)
    estudiante = models.ForeignKey("academico.Estudiante", on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="+")
    ruta = models.CharField(max_length=300, blank=True)
    ip = models.CharField("IP", max_length=45, blank=True)
    detalle = models.CharField(max_length=300, blank=True)

    class Meta:
        verbose_name = "registro de acceso"
        verbose_name_plural = "registro de accesos"
        ordering = ["-fecha"]
        indexes = [models.Index(fields=["establecimiento", "fecha"]), models.Index(fields=["usuario", "fecha"]),
                   models.Index(fields=["accion", "fecha"])]

    def __str__(self):
        return f"{self.fecha:%d-%m-%Y %H:%M} {self.usuario_nombre} {self.get_accion_display()}"


class Incidente(DeEstablecimiento):
    class Tipo(models.TextChoices):
        ACCESO = "ACCESO", "Acceso no autorizado a la plataforma o a una cuenta"
        DIVULGACION = "DIVULGACION", "Envío o divulgación por error (correo, impresión, redes)"
        PERDIDA = "PERDIDA", "Pérdida o robo de equipo, pendrive o documentos"
        MALWARE = "MALWARE", "Virus, secuestro de datos (ransomware) o ataque informático"
        ALTERACION = "ALTERACION", "Alteración o eliminación indebida de datos"
        OTRO = "OTRO", "Otro"

    class Riesgo(models.TextChoices):
        BAJO = "BAJO", "Bajo: datos no sensibles, pocas personas, sin daño probable"
        MEDIO = "MEDIO", "Medio"
        ALTO = "ALTO", "Alto: datos sensibles o de menores, o daño probable"

    class Estado(models.TextChoices):
        ABIERTO = "ABIERTO", "Abierto"
        CERRADO = "CERRADO", "Cerrado"

    detectado = models.DateTimeField("detectado el", default=timezone.now)
    tipo = models.CharField(max_length=20, choices=Tipo.choices, default=Tipo.ACCESO)
    descripcion = models.TextField("qué ocurrió")
    datos_afectados = models.TextField("datos afectados", blank=True,
                                       help_text="Qué información quedó expuesta, alterada o perdida.")
    titulares_afectados = models.PositiveIntegerField("personas afectadas (aprox.)", default=0)
    datos_sensibles = models.BooleanField("incluye datos sensibles (salud, NEE, convivencia, etnia, religión)",
                                          default=False)
    datos_menores = models.BooleanField("incluye datos de niños, niñas o adolescentes", default=True)
    riesgo = models.CharField(max_length=10, choices=Riesgo.choices, default=Riesgo.MEDIO)
    medidas = models.TextField("medidas adoptadas", blank=True,
                               help_text="Contención (cambio de claves, bloqueo de cuentas), recuperación y "
                                         "prevención para que no se repita.")
    notificado_agencia = models.DateField("comunicado a la Agencia de Protección de Datos el", null=True, blank=True)
    notificado_titulares = models.DateField("comunicado a los afectados el", null=True, blank=True)
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.ABIERTO)
    registrado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
                                       editable=False, related_name="+")
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "incidente de seguridad"
        verbose_name_plural = "incidentes de seguridad"
        ordering = ["-detectado"]

    def __str__(self):
        return f"{self.detectado:%d-%m-%Y} {self.get_tipo_display()}"

    @property
    def debe_comunicar_titulares(self):
        """Datos sensibles, de menores o riesgo alto: también hay que avisar a los afectados."""
        return self.datos_sensibles or self.datos_menores or self.riesgo == self.Riesgo.ALTO

    @property
    def pendiente_comunicar(self):
        return self.notificado_agencia is None or (self.debe_comunicar_titulares and self.notificado_titulares is None)


class SolicitudDerecho(DeEstablecimiento):
    PLAZO_DIAS = 30  # días corridos para responder (prorrogables una vez por igual período)

    class Tipo(models.TextChoices):
        ACCESO = "ACCESO", "Acceso: saber qué datos tienen y para qué"
        RECTIFICACION = "RECTIFICACION", "Rectificación: corregir datos inexactos o incompletos"
        SUPRESION = "SUPRESION", "Supresión: eliminar datos"
        OPOSICION = "OPOSICION", "Oposición: que no se usen para un fin determinado"
        PORTABILIDAD = "PORTABILIDAD", "Portabilidad: recibir una copia de los datos"
        BLOQUEO = "BLOQUEO", "Bloqueo: suspender temporalmente su uso"

    class Relacion(models.TextChoices):
        APODERADO = "APODERADO", "Apoderado(a), madre, padre o representante legal"
        ESTUDIANTE = "ESTUDIANTE", "Estudiante (14 años o más)"
        EXESTUDIANTE = "EXESTUDIANTE", "Ex estudiante"
        FUNCIONARIO = "FUNCIONARIO", "Funcionario(a)"
        OTRO = "OTRO", "Otro"

    class Estado(models.TextChoices):
        RECIBIDA = "RECIBIDA", "Recibida"
        EN_PROCESO = "EN_PROCESO", "En proceso"
        ACOGIDA = "ACOGIDA", "Respondida: acogida"
        RECHAZADA = "RECHAZADA", "Respondida: rechazada (con fundamento)"

    recibida = models.DateTimeField("recibida el", default=timezone.now)
    tipo = models.CharField("derecho", max_length=20, choices=Tipo.choices)
    nombre = models.CharField("nombre de quien solicita", max_length=200)
    rut = models.CharField("RUT de quien solicita", max_length=15)
    relacion = models.CharField("relación con el establecimiento", max_length=20, choices=Relacion.choices,
                                default=Relacion.APODERADO)
    email = models.EmailField("correo electrónico")
    telefono = models.CharField("teléfono", max_length=30, blank=True)
    estudiante_rut = models.CharField("RUT del estudiante (si corresponde)", max_length=15, blank=True)
    estudiante = models.ForeignKey("academico.Estudiante", on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="+")
    detalle = models.TextField("detalle de la solicitud")
    estado = models.CharField(max_length=20, choices=Estado.choices, default=Estado.RECIBIDA)
    prorrogada = models.BooleanField("plazo prorrogado", default=False)
    identidad_verificada = models.BooleanField(
        "identidad verificada", default=False,
        help_text="Se verificó presencialmente o con documentos que quien solicita es el titular o su representante.")
    respuesta = models.TextField(blank=True)
    respondida = models.DateTimeField(null=True, blank=True)
    respondida_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                       related_name="+")

    class Meta:
        verbose_name = "solicitud de derechos"
        verbose_name_plural = "solicitudes de derechos"
        ordering = ["-recibida"]

    def __str__(self):
        return f"{self.get_tipo_display()} – {self.nombre}"

    @property
    def vence(self):
        dias = self.PLAZO_DIAS * (2 if self.prorrogada else 1)
        return timezone.localtime(self.recibida).date() + datetime.timedelta(days=dias)

    @property
    def abierta(self):
        return self.estado in (self.Estado.RECIBIDA, self.Estado.EN_PROCESO)

    @property
    def dias_restantes(self):
        return (self.vence - timezone.localdate()).days


class Consentimiento(models.Model):
    class Tipo(models.TextChoices):
        IMAGEN = "IMAGEN", "Uso de imagen y voz en publicaciones, sitio web y redes del establecimiento"
        LOGROS = "LOGROS", "Publicación de nombre y logros (cuadro de honor, premiaciones)"
        SALIDAS = "SALIDAS", "Entrega de datos a terceros en salidas pedagógicas o actividades externas"
        EXTERNOS = "EXTERNOS", "Uso de plataformas o aplicaciones externas que requieren datos del estudiante"
        OTRO = "OTRO", "Otro tratamiento no exigido por la normativa"

    estudiante = models.ForeignKey("academico.Estudiante", on_delete=models.CASCADE, related_name="consentimientos")
    tipo = models.CharField(max_length=20, choices=Tipo.choices)
    descripcion = models.CharField("descripción (si es «otro»)", max_length=200, blank=True)
    otorgado = models.BooleanField("autoriza", default=False)
    fecha = models.DateField(default=timezone.localdate)
    otorgado_por = models.CharField("nombre de quien autoriza", max_length=200,
                                    help_text="Apoderado(a) o representante legal; el propio estudiante si tiene 14 "
                                              "años o más y no se trata de datos sensibles.")
    rut_otorgante = models.CharField("RUT de quien autoriza", max_length=15, blank=True)
    revocado = models.DateField("revocado el", null=True, blank=True)
    registrado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
                                       editable=False, related_name="+")

    objects = PorEstablecimientoManager.por("estudiante__establecimiento")

    class Meta:
        verbose_name = "consentimiento"
        verbose_name_plural = "consentimientos"
        ordering = ["tipo", "-fecha"]

    def __str__(self):
        return f"{self.get_tipo_display()}: {'sí' if self.vigente else 'no'}"

    @property
    def vigente(self):
        return self.otorgado and self.revocado is None
