"""Seguimiento del libro de clases (UTP y Dirección): leccionario como libro y gráficos de cobertura."""
import datetime

from django.urls import reverse
from django.utils import timezone

from .models import Clase, Evaluacion
from .revision_libro import datos_cobertura
from .tests import BaseDatos


class RevisionLibroTests(BaseDatos):
    def setUp(self):
        hoy = timezone.localdate()
        self.ayer = hoy - datetime.timedelta(days=1)
        self.firmada = Clase.objects.create(asignatura_curso=self.mat, fecha=self.ayer, objetivo="OA 1: Fracciones",
                                            asistencia_registrada=True, firmada_por=self.profe_mat,
                                            firmada_en=timezone.now(), visado_utp="Bien alineada al OA")
        self.sin_firma = Clase.objects.create(asignatura_curso=self.len, fecha=self.ayer, objetivo="OA 2: Leer cuentos",
                                              asistencia_registrada=True)
        Clase.objects.create(asignatura_curso=self.len, fecha=self.ayer - datetime.timedelta(days=1),
                             objetivo="OA 3: Escribir")
        Clase.objects.create(asignatura_curso=self.mat, fecha=hoy + datetime.timedelta(days=2), objetivo="OA 4: Planificada")

    def test_utp_y_director_ven_el_panel_con_graficos(self):
        for u in (self.utp, self.director):
            self.client.force_login(u)
            r = self.client.get(reverse("revision_libro"))
            self.assertEqual(r.status_code, 200)
            self.assertContains(r, "Estado de las clases dictadas por curso")
            self.assertContains(r, "<svg")
            self.assertContains(r, "5° Básico A")
        r = self.client.get(reverse("revision_libro") + f"?curso={self.curso.pk}&semestre=2")
        self.assertContains(r, "Matemática")
        self.assertContains(r, "Lenguaje")

    def test_profesor_no_entra(self):
        self.client.force_login(self.profe_mat)
        self.assertEqual(self.client.get(reverse("revision_libro")).status_code, 403)
        self.assertEqual(self.client.get(reverse("hojear_libro")).status_code, 403)
        self.assertEqual(self.client.get(reverse("hojear_libro_curso", args=[self.curso.pk])).status_code, 403)

    def test_cuenta_firmadas_pendientes_y_planificadas(self):
        filas = {f["ac"].pk: f for f in datos_cobertura([self.mat, self.len])}
        self.assertEqual((filas[self.mat.pk]["firmadas"], filas[self.mat.pk]["futuras"]), (1, 1))
        self.assertEqual((filas[self.len.pk]["sin_firma"], filas[self.len.pk]["falta"]), (1, 1))
        self.assertEqual(filas[self.mat.pk]["ev_sin_notas"] + filas[self.mat.pk]["ev_notas"], 1)

    def test_evaluacion_programada(self):
        Evaluacion.objects.create(asignatura_curso=self.len, nombre="Control", semestre=2,
                                  fecha=timezone.localdate() + datetime.timedelta(days=5))
        filas = {f["ac"].pk: f for f in datos_cobertura([self.len])}
        self.assertEqual(filas[self.len.pk]["ev_programadas"], 1)

    def test_hojear_leccionario_por_dia_y_por_asignatura(self):
        self.client.force_login(self.utp)
        r = self.client.get(reverse("hojear_libro"))
        self.assertContains(r, reverse("hojear_libro_curso", args=[self.curso.pk]))
        r = self.client.get(reverse("hojear_libro_curso", args=[self.curso.pk]) + f"?mes={self.ayer:%Y-%m}")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "OA 1: Fracciones")
        self.assertContains(r, "Firmó el")
        self.assertContains(r, "Sin firma")
        self.assertContains(r, "UTP: Bien alineada al OA")
        r = self.client.get(reverse("hojear_libro_curso", args=[self.curso.pk]) + f"?asignatura={self.len.pk}")
        self.assertContains(r, "OA 2: Leer cuentos")
        self.assertNotContains(r, "OA 1: Fracciones")

    def test_menu_muestra_seguimiento_del_libro_a_utp(self):
        self.client.force_login(self.utp)
        r = self.client.get(reverse("revision_libro"))
        self.assertContains(r, "Gráficos de cobertura")
        self.assertContains(r, "Leccionario como libro")
        self.client.force_login(self.profe_mat)
        self.assertNotContains(self.client.get(reverse("inicio")), "Leccionario como libro")
