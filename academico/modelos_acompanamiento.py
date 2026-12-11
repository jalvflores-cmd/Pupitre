"""Acompañamiento al aula: observaciones de clase del equipo directivo y su retroalimentación al docente.

Una observación queda en borrador mientras el observador la completa; al «compartirla» el docente la ve en
«Mis observaciones de clase». La retroalimentación (una por observación) sigue un modelo de cinco pasos y el
docente deja su reflexión y su conformidad.

Propiedad de Javier Álvarez Flores.
"""
from django.conf import settings
from django.db import models

from .tenencia import DeEstablecimiento


class ObservacionClase(DeEstablecimiento):
    class Tipo(models.TextChoices):
        PROGRAMADA = "PROGRAMADA", "Observación programada (clase completa)"
        BREVE = "BREVE", "Visita breve al aula (caminata, 15-20 min)"
        PARES = "PARES", "Observación entre pares"
        SEGUIMIENTO = "SEGUIMIENTO", "Seguimiento de compromisos"

    class Estado(models.TextChoices):
        BORRADOR = "BORRADOR", "Borrador (solo la ve quien observa)"
        COMPARTIDA = "COMPARTIDA", "Compartida con el docente"
        RETROALIMENTADA = "RETROALIMENTADA", "Retroalimentada"

    docente = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                related_name="observaciones_recibidas", verbose_name="docente observado(a)")
    observador = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="observaciones_realizadas", editable=False)
    asignatura_curso = models.ForeignKey("AsignaturaCurso", on_delete=models.SET_NULL, null=True, blank=True,
                                         related_name="+", verbose_name="curso y asignatura")
    tipo = models.CharField(max_length=12, choices=Tipo.choices, default=Tipo.PROGRAMADA)
    fecha = models.DateField()
    hora_inicio = models.TimeField("hora de inicio", null=True, blank=True)
    hora_termino = models.TimeField("hora de término", null=True, blank=True)
    estudiantes_presentes = models.PositiveSmallIntegerField("estudiantes presentes", null=True, blank=True)
    foco = models.CharField("foco acordado", max_length=250, blank=True,
                            help_text="Opcional. Lo que se acordó mirar con el docente (p. ej. el cierre, o la "
                                      "participación de todos).")
    objetivo_clase = models.TextField("objetivo de la clase (como lo comunicó el docente)", blank=True)

    valoraciones = models.JSONField(default=dict, blank=True, editable=False)  # {código: 0..4}
    evidencias = models.JSONField(default=dict, blank=True, editable=False)  # {código: texto}
    notas_inicio = models.TextField("registro del inicio", blank=True)
    notas_desarrollo = models.TextField("registro del desarrollo", blank=True)
    notas_cierre = models.TextField("registro del cierre", blank=True)
    fortalezas = models.TextField(blank=True)
    aspectos_mejora = models.TextField("aspectos por mejorar", blank=True)

    estado = models.CharField(max_length=16, choices=Estado.choices, default=Estado.BORRADOR, editable=False)
    compartida_en = models.DateTimeField(null=True, blank=True, editable=False)
    vista_por_docente_en = models.DateTimeField(null=True, blank=True, editable=False)
    creado_en = models.DateTimeField(auto_now_add=True)
    modificado_en = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "observación de clase"
        verbose_name_plural = "observaciones de clase"
        ordering = ["-fecha", "-creado_en"]

    def __str__(self):
        return f"Observación de clase {self.fecha:%d-%m-%Y} · {self.docente.get_full_name() or self.docente}"

    @property
    def resumen(self):
        from .acompanamiento_pautas import resumen
        return resumen(self.valoraciones or {})


class RetroalimentacionClase(models.Model):
    class Modalidad(models.TextChoices):
        PRESENCIAL = "PRESENCIAL", "Presencial"
        VIRTUAL = "VIRTUAL", "Videollamada"

    observacion = models.OneToOneField(ObservacionClase, on_delete=models.CASCADE, related_name="retroalimentacion")
    fecha = models.DateField("fecha de la reunión de retroalimentación")
    modalidad = models.CharField(max_length=12, choices=Modalidad.choices, default=Modalidad.PRESENCIAL)
    reconocimiento = models.TextField("fortalezas reconocidas")
    preguntas_reflexion = models.TextField("preguntas de reflexión", blank=True)
    reflexion_docente = models.TextField("reflexión del docente en la reunión", blank=True)
    indicador_foco = models.CharField("indicador de la pauta que se prioriza", max_length=4, blank=True)
    foco_mejora = models.TextField("foco de mejora priorizado")
    acciones = models.TextField("acciones acordadas")
    apoyos = models.TextField("apoyos comprometidos", blank=True)
    fecha_seguimiento = models.DateField("fecha de seguimiento (próxima visita)", null=True, blank=True)
    seguimiento_hecho = models.BooleanField("seguimiento realizado", default=False)

    comentario_docente = models.TextField("comentario del docente", blank=True, editable=False)
    conforme_docente_en = models.DateTimeField(null=True, blank=True, editable=False)
    creado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   editable=False, related_name="+")
    creado_en = models.DateTimeField(auto_now_add=True)
    modificado_en = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "retroalimentación de clase"
        verbose_name_plural = "retroalimentaciones de clase"

    def __str__(self):
        return f"Retroalimentación {self.fecha:%d-%m-%Y}"
