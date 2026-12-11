"""Inventario de materiales: stock mínimo y alertas, entregas y préstamos, solicitudes y compras del PME."""
from datetime import timedelta
from io import BytesIO

from django.contrib.auth.models import User
from django.urls import reverse
from django.utils import timezone

from .asistente import calcular
from .models import (AccionPME, GastoSEP, Material, MovimientoInventario, Perfil, PlanMejoramiento, SolicitudCompra,
                     anio_actual)
from .tests import BaseDatos


class InventarioTests(BaseDatos):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.enc = User.objects.create_user("bodega", password="x", first_name="Marta", last_name="Gajardo")
        Perfil.objects.create(usuario=cls.enc, rol=Perfil.Rol.INVENTARIO)

    def _material(self, **extra):
        datos = {"nombre": "Resma carta", "categoria": "OFICINA", "tipo": "CONSUMIBLE", "unidad": "resma",
                 "stock_minimo": "5", "stock_inicial": "8", "activo": "on", **extra}
        self.client.post(reverse("inventario_material_nuevo"), datos)
        return Material.objects.get(nombre=datos["nombre"])

    def test_encargado_ve_el_menu_y_crea_material_con_stock_inicial(self):
        self.client.force_login(self.enc)
        inicio = self.client.get(reverse("inicio"))
        self.assertContains(inicio, "Inventario")
        m = self._material()
        self.assertEqual(m.stock, 8)
        self.assertEqual(m.movimientos.get().tipo, "ENTRADA")
        self.assertContains(self.client.get(reverse("inventario")), "Resma carta")

    def test_entrega_descuenta_y_avisa_bajo_el_minimo(self):
        self.client.force_login(self.enc)
        m = self._material()
        r = self.client.post(reverse("inventario_prestamos"), {
            "material": m.pk, "tipo": "ENTREGA", "cantidad": 4, "fecha": timezone.localdate().isoformat(),
            "funcionario": self.profe_len.pk, "motivo": "Guías"})
        self.assertEqual(r.status_code, 302)
        m.refresh_from_db()
        self.assertEqual(m.stock, 4)
        self.assertTrue(m.bajo_minimo)
        titulos = [a["titulo"] for a in calcular(self.enc)]
        self.assertTrue(any("bajo el stock mínimo" in t for t in titulos), titulos)
        # No se puede entregar más de lo que hay
        r = self.client.post(reverse("inventario_prestamos"), {
            "material": m.pk, "tipo": "ENTREGA", "cantidad": 10, "fecha": timezone.localdate().isoformat(),
            "destinatario": "5° A"})
        self.assertContains(r, "Solo hay 4")
        m.refresh_from_db()
        self.assertEqual(m.stock, 4)
        # Con una solicitud en curso ya no se pide «solicitar»
        SolicitudCompra.objects.create(material=m, cantidad=10)
        titulos = [a["titulo"] for a in calcular(self.enc)]
        self.assertFalse(any("bajo el stock mínimo" in t for t in titulos))

    def test_prestamo_vencido_avisa_y_devolucion_repone_stock(self):
        self.client.force_login(self.enc)
        m = self._material(nombre="Notebook", tipo="DEVOLUTIVO", unidad="unidad", stock_minimo="1",
                           stock_inicial="10")
        hoy = timezone.localdate()
        r = self.client.post(reverse("inventario_material", args=[m.pk]), {
            "tipo": "PRESTAMO", "cantidad": 3, "fecha": (hoy - timedelta(days=5)).isoformat(),
            "devolver_el": (hoy - timedelta(days=1)).isoformat(), "funcionario": self.profe_mat.pk})
        self.assertEqual(r.status_code, 302)
        p = MovimientoInventario.objects.get(tipo="PRESTAMO")
        self.assertTrue(p.vencido)
        self.assertTrue(any("devolución vencida" in a["titulo"] for a in calcular(self.enc)))
        r = self.client.get(reverse("inventario_comprobante", args=[p.pk]))
        self.assertEqual(r["Content-Type"], "application/pdf")
        self.client.post(reverse("inventario_devolver", args=[p.pk]), {"estado": "Buen estado"})
        m.refresh_from_db()
        p.refresh_from_db()
        self.assertEqual((m.stock, p.devuelto_en), (10, hoy))
        self.client.post(reverse("inventario_devolver", args=[p.pk]))  # dos veces no suma dos veces
        m.refresh_from_db()
        self.assertEqual(m.stock, 10)

    def test_solicitud_pme_aprobada_comprada_y_recibida(self):
        plan = PlanMejoramiento.objects.create(anio=anio_actual())
        accion = AccionPME.objects.create(plan=plan, dimension="PEDAGOGICA", nombre="Material concreto")
        self.client.force_login(self.enc)
        self.client.post(reverse("inventario_solicitudes"), {
            "detalle": "Regletas Cuisenaire", "cantidad": 5, "monto_estimado": 100000, "accion_pme": accion.pk})
        s = SolicitudCompra.objects.get()
        # El encargado no aprueba
        self.assertEqual(self.client.post(reverse("inventario_solicitud_accion", args=[s.pk]),
                                          {"accion": "aprobar"}).status_code, 403)
        self.client.force_login(self.director)
        self.assertTrue(any("por aprobar" in a["titulo"] for a in calcular(self.director)))
        self.client.post(reverse("inventario_solicitud_accion", args=[s.pk]), {"accion": "aprobar"})
        s.refresh_from_db()
        self.assertEqual((s.estado, s.resuelto_por), ("APROBADA", self.director))
        self.client.force_login(self.enc)
        self.client.post(reverse("inventario_solicitud_compra", args=[s.pk]), {
            "fecha_compra": timezone.localdate().isoformat(), "proveedor": "Didácticos SpA", "documento": "F 12",
            "monto": 95000, "registrar_gasto": "on", "otro": "1"})
        s.refresh_from_db()
        self.assertEqual(s.estado, "RECIBIDA")
        gasto = GastoSEP.objects.get()
        self.assertEqual((gasto.accion, gasto.monto, s.gasto), (accion, 95000, gasto))
        m = Material.objects.get(nombre="Regletas Cuisenaire")
        self.assertEqual((m.stock, m.accion_pme), (5, accion))
        self.assertContains(self.client.get(reverse("inventario_pme")), "Material concreto")

    def test_permisos_profesor_no_entra_y_utp_solo_consulta(self):
        self.client.force_login(self.profe_mat)
        self.assertEqual(self.client.get(reverse("inventario")).status_code, 403)
        self.client.force_login(self.utp)
        self.assertEqual(self.client.get(reverse("inventario")).status_code, 200)
        self.assertEqual(self.client.get(reverse("inventario_material_nuevo")).status_code, 403)

    def test_excel_pdf_e_importacion(self):
        from openpyxl import Workbook, load_workbook
        from pypdf import PdfReader

        self.client.force_login(self.enc)
        libro = Workbook()
        hoja = libro.active
        hoja.append(["Nombre", "Código", "Categoría", "Tipo", "Unidad", "Stock", "Stock mínimo", "Ubicación"])
        hoja.append(["Balón N°5", "DEP-1", "Deportes", "Devolutivo", "unidad", 6, 2, "Gimnasio"])
        hoja.append(["Tóner", "", "oficina", "consumible", "unidad", "x", 1, ""])
        buf = BytesIO()
        libro.save(buf)
        buf.seek(0)
        buf.name = "inv.xlsx"
        r = self.client.post(reverse("inventario_importar"), {"archivo": buf})
        self.assertContains(r, "Fila 3")
        m = Material.objects.get(codigo="DEP-1")
        self.assertEqual((m.stock, m.categoria, m.tipo), (6, "DEPORTES", "DEVOLUTIVO"))
        x = load_workbook(BytesIO(self.client.get(reverse("inventario") + "?exportar=excel").content))
        self.assertEqual(x.active["B6"].value, "Balón N°5")
        pdf = self.client.get(reverse("inventario") + "?exportar=pdf")
        texto = "".join(p.extract_text() for p in PdfReader(BytesIO(pdf.content)).pages)
        self.assertIn("INVENTARIO DE MATERIALES", texto)
        self.assertIn("Propiedad de Javier Álvarez Flores", texto)
