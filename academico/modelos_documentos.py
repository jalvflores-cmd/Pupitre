"""Documentos oficiales de Secretaría: oficios, memorándums, actas, actas de reunión y registros de entrevista.

Cada tipo lleva su propia numeración correlativa por establecimiento y año (Oficio N° 015/2026). El número se
asigna al guardar por primera vez y no se reutiliza: un documento emitido por error no se borra, se anula con su
motivo, para que el archivo no tenga saltos.

Propiedad de Javier Álvarez Flores.
"""
from django.conf import settings
from django.db import models

from .tenencia import DeEstablecimiento


class DocumentoOficial(DeEstablecimiento):
    class Tipo(models.TextChoices):
        OFICIO = "OFICIO", "Oficio"
        MEMO = "MEMO", "Memorándum"
        ACTA = "ACTA", "Acta"
        REUNION = "REUNION", "Acta de reunión"
        ENTREVISTA = "ENTREVISTA", "Registro de entrevista"

    tipo = models.CharField(max_length=12, choices=Tipo.choices)
    anio = models.PositiveSmallIntegerField("año", editable=False)
    numero = models.PositiveIntegerField("número correlativo", editable=False)
    fecha = models.DateField()
    materia = models.CharField("materia", max_length=250)
    antecedentes = models.TextField("antecedentes (ANT.)", blank=True)

    # De / A (oficio, memorándum; en actas y reuniones «de» es quien preside o convoca, en entrevistas quien entrevista)
    remitente_nombre = models.CharField("de (nombre)", max_length=150, blank=True)
    remitente_cargo = models.CharField("de (cargo)", max_length=150, blank=True)
    destinatario_nombre = models.CharField("a (nombre)", max_length=150, blank=True)
    destinatario_cargo = models.CharField("a (cargo)", max_length=150, blank=True)
    destinatario_institucion = models.CharField("a (institución)", max_length=200, blank=True)

    # Actas y reuniones
    lugar = models.CharField(max_length=150, blank=True)
    hora_inicio = models.TimeField("hora de inicio", null=True, blank=True)
    hora_termino = models.TimeField("hora de término", null=True, blank=True)
    asistentes = models.TextField(blank=True, help_text="Uno por línea, con su cargo.")
    tabla = models.TextField("tabla o temas", blank=True, help_text="Un tema por línea.")

    # Entrevistas
    entrevistado = models.CharField("persona entrevistada", max_length=150, blank=True)
    rut_entrevistado = models.CharField("RUT de la persona entrevistada", max_length=15, blank=True)
    calidad = models.CharField("en calidad de", max_length=100, blank=True,
                               help_text="Apoderado(a), funcionario(a), postulante, proveedor, otro.")
    estudiante = models.ForeignKey("Estudiante", on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="+", verbose_name="estudiante relacionado")

    cuerpo = models.TextField("texto", blank=True)
    acuerdos = models.TextField(blank=True)
    distribucion = models.TextField("distribución", blank=True, help_text="Uno por línea. Ej.: Destinatario, Archivo.")
    confidencial = models.BooleanField(
        "confidencial", default=False,
        help_text="Solo lo abren quien lo registró y la Dirección. En el archivo se ve el número, no el contenido.")

    anulado = models.BooleanField(default=False, editable=False)
    motivo_anulacion = models.CharField("motivo de la anulación", max_length=250, blank=True, editable=False)
    anulado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                    editable=False, related_name="+")
    anulado_en = models.DateTimeField(null=True, blank=True, editable=False)
    creado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   editable=False, related_name="+")
    creado_en = models.DateTimeField(auto_now_add=True)
    modificado_en = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "documento oficial"
        verbose_name_plural = "documentos oficiales"
        ordering = ["-anio", "tipo", "-numero"]
        constraints = [models.UniqueConstraint(fields=["establecimiento", "tipo", "anio", "numero"],
                                               name="documento_correlativo_unico")]

    def __str__(self):
        return self.codigo

    @property
    def codigo(self):
        return f"{self.get_tipo_display()} N° {self.numero:03d}/{self.anio}"
