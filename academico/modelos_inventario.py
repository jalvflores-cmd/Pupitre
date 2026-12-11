"""Inventario de materiales del establecimiento: stock con mínimo y alertas, entregas y préstamos (a quién se
facilitó cada material), solicitudes de compra y compras ligadas a acciones del PME.

- Material: lo que hay en bodega. Los «consumibles» se entregan y no vuelven (resmas, plumones); los «devolutivos»
  se prestan y se devuelven (notebooks, proyectores, balones). El stock es lo que queda disponible en bodega.
- MovimientoInventario: cada entrada (compra, donación), entrega, préstamo o baja. Un préstamo queda abierto hasta
  que se registra la devolución, y se avisa cuando pasa la fecha comprometida.
- SolicitudCompra: pedido de materiales con su recorrido (solicitada › aprobada › comprada › recibida). Si se
  asocia a una acción del PME, la compra puede registrarse además como gasto SEP de esa acción.

Propiedad de Javier Álvarez Flores.
"""
from django.conf import settings
from django.db import models
from django.utils import timezone

from .tenencia import DeEstablecimiento


class Material(DeEstablecimiento):
    class Categoria(models.TextChoices):
        OFICINA = "OFICINA", "Oficina y papelería"
        ESCOLAR = "ESCOLAR", "Útiles escolares"
        DIDACTICO = "DIDACTICO", "Material didáctico"
        TECNOLOGIA = "TECNOLOGIA", "Tecnología"
        DEPORTES = "DEPORTES", "Deportes"
        LABORATORIO = "LABORATORIO", "Laboratorio y ciencias"
        ARTE = "ARTE", "Arte y música"
        ASEO = "ASEO", "Aseo e higiene"
        MOBILIARIO = "MOBILIARIO", "Mobiliario"
        OTRO = "OTRO", "Otro"

    class Tipo(models.TextChoices):
        CONSUMIBLE = "CONSUMIBLE", "Consumible (se entrega)"
        DEVOLUTIVO = "DEVOLUTIVO", "Devolutivo (se presta y se devuelve)"

    nombre = models.CharField(max_length=150)
    codigo = models.CharField("código de inventario", max_length=40, blank=True)
    categoria = models.CharField("categoría", max_length=12, choices=Categoria.choices, default=Categoria.OFICINA)
    tipo = models.CharField(max_length=10, choices=Tipo.choices, default=Tipo.CONSUMIBLE)
    unidad = models.CharField("unidad de medida", max_length=30, default="unidad",
                              help_text="Unidad, resma, caja, paquete, litro…")
    stock = models.PositiveIntegerField("stock disponible", default=0, editable=False)
    stock_minimo = models.PositiveIntegerField(
        "stock mínimo", default=0,
        help_text="Al llegar a esta cantidad o menos, la plataforma avisa que hay que solicitar más.")
    ubicacion = models.CharField("ubicación", max_length=120, blank=True, help_text="Bodega, sala, laboratorio…")
    accion_pme = models.ForeignKey("academico.AccionPME", on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="materiales", verbose_name="acción del PME",
                                   help_text="Si el material se adquirió para una acción del PME.")
    observaciones = models.TextField(blank=True)
    activo = models.BooleanField(default=True, help_text="Desmárquelo si el material ya no se usa (no se borra el historial).")
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "material"
        verbose_name_plural = "materiales"
        ordering = ["categoria", "nombre"]

    def __str__(self):
        return self.nombre

    @property
    def agotado(self):
        return self.stock == 0

    @property
    def bajo_minimo(self):
        """Stock en el mínimo o bajo él (o agotado, aunque no tenga mínimo)."""
        return self.activo and (self.stock <= self.stock_minimo if self.stock_minimo else self.stock == 0)

    @property
    def devolutivo(self):
        return self.tipo == self.Tipo.DEVOLUTIVO


class MovimientoInventario(DeEstablecimiento):
    class Tipo(models.TextChoices):
        ENTRADA = "ENTRADA", "Entrada (compra, donación, ingreso)"
        ENTREGA = "ENTREGA", "Entrega (no se devuelve)"
        PRESTAMO = "PRESTAMO", "Préstamo (se devuelve)"
        BAJA = "BAJA", "Baja (pérdida, deterioro, vencimiento)"

    SUMA = {Tipo.ENTRADA: 1, Tipo.ENTREGA: -1, Tipo.PRESTAMO: -1, Tipo.BAJA: -1}

    material = models.ForeignKey(Material, on_delete=models.CASCADE, related_name="movimientos")
    tipo = models.CharField(max_length=10, choices=Tipo.choices)
    cantidad = models.PositiveIntegerField()
    fecha = models.DateField(default=timezone.localdate)
    funcionario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name="materiales_recibidos", verbose_name="entregado a (funcionario)")
    destinatario = models.CharField("entregado a (otra persona o curso)", max_length=150, blank=True,
                                    help_text="Si no es un funcionario con cuenta: estudiante, curso, apoderado, taller…")
    curso = models.ForeignKey("academico.Curso", on_delete=models.SET_NULL, null=True, blank=True,
                              related_name="materiales_recibidos", verbose_name="para el curso")
    motivo = models.CharField("motivo o uso", max_length=200, blank=True)
    devolver_el = models.DateField("devolver a más tardar el", null=True, blank=True)
    devuelto_en = models.DateField("devuelto el", null=True, blank=True)
    estado_devolucion = models.CharField("estado al devolver", max_length=120, blank=True)
    solicitud = models.ForeignKey("academico.SolicitudCompra", on_delete=models.SET_NULL, null=True, blank=True,
                                  related_name="movimientos")
    registrado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                       related_name="+")
    registrado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "movimiento de inventario"
        verbose_name_plural = "movimientos de inventario"
        ordering = ["-fecha", "-id"]

    def __str__(self):
        return f"{self.get_tipo_display()} · {self.cantidad} {self.material}"

    @property
    def receptor(self):
        partes = [self.funcionario.get_full_name() or self.funcionario.username] if self.funcionario else []
        if self.destinatario:
            partes.append(self.destinatario)
        if self.curso_id:
            partes.append(self.curso.nombre_corto)
        return " · ".join(partes)

    @property
    def prestamo_abierto(self):
        return self.tipo == self.Tipo.PRESTAMO and self.devuelto_en is None

    @property
    def vencido(self):
        return self.prestamo_abierto and bool(self.devolver_el) and self.devolver_el < timezone.localdate()


class SolicitudCompra(DeEstablecimiento):
    class Estado(models.TextChoices):
        SOLICITADA = "SOLICITADA", "Solicitada"
        APROBADA = "APROBADA", "Aprobada"
        COMPRADA = "COMPRADA", "Comprada"
        RECIBIDA = "RECIBIDA", "Recibida en bodega"
        RECHAZADA = "RECHAZADA", "Rechazada"

    ABIERTAS = (Estado.SOLICITADA, Estado.APROBADA, Estado.COMPRADA)

    material = models.ForeignKey(Material, on_delete=models.SET_NULL, null=True, blank=True,
                                 related_name="solicitudes", verbose_name="material del inventario")
    detalle = models.CharField("detalle", max_length=200, blank=True,
                               help_text="Descripción del material (obligatoria si aún no está en el inventario).")
    cantidad = models.PositiveIntegerField(default=1)
    monto_estimado = models.PositiveBigIntegerField("monto estimado ($)", default=0)
    motivo = models.TextField("motivo o uso", blank=True)
    accion_pme = models.ForeignKey("academico.AccionPME", on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="solicitudes_compra", verbose_name="acción del PME",
                                   help_text="Si la compra es para llevar a cabo una acción del PME.")
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.SOLICITADA)
    solicitado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                       related_name="+")
    solicitado_en = models.DateField(default=timezone.localdate)
    resuelto_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                     related_name="+", verbose_name="aprobado o rechazado por")
    resuelto_en = models.DateField(null=True, blank=True)
    observacion_resolucion = models.CharField(max_length=250, blank=True)
    # Compra
    fecha_compra = models.DateField("fecha de compra", null=True, blank=True)
    proveedor = models.CharField(max_length=150, blank=True)
    documento = models.CharField("documento (boleta, factura, N°)", max_length=80, blank=True)
    monto = models.PositiveBigIntegerField("monto pagado ($)", default=0)
    gasto = models.OneToOneField("academico.GastoSEP", on_delete=models.SET_NULL, null=True, blank=True,
                                 related_name="solicitud_compra", verbose_name="gasto SEP registrado")
    recibido_en = models.DateField("recibido el", null=True, blank=True)

    class Meta:
        verbose_name = "solicitud de compra"
        verbose_name_plural = "solicitudes de compra"
        ordering = ["-solicitado_en", "-id"]

    def __str__(self):
        return f"{self.cantidad} × {self.descripcion}"

    @property
    def descripcion(self):
        return self.detalle or (self.material.nombre if self.material_id else "Material")

    @property
    def abierta(self):
        return self.estado in self.ABIERTAS
