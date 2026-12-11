"""Informe de Desarrollo Personal y Social (informe de personalidad)."""
from io import BytesIO

from django.contrib.auth.models import User
from django.urls import reverse

from .informe_personalidad import CODIGOS
from .models import CierreAnio, InformePersonalidad, Perfil
from .tests import BaseDatos


class InformePersonalidadTests(BaseDatos):
    def _pdf_texto(self, r):
        from pypdf import PdfReader
        return "".join(p.extract_text() for p in PdfReader(BytesIO(r.content)).pages)

    def _editar(self, periodo="S1", est=None):
        return reverse("informe_personalidad_editar", args=[self.curso.pk, (est or self.est).pk, periodo])

    def test_profesor_jefe_completa_y_descarga(self):
        self.client.force_login(self.profe_len)  # profesor(a) jefe
        self.assertContains(self.client.get(reverse("curso_detalle", args=[self.curso.pk]) + "?ver=informes"), "Informe de personalidad")
        datos = {"fecha": "2026-07-10", "observaciones": "Muy participativa en clases", "ind_mor1": "S",
                 "ind_pro1": "G", "ind_cog1": "XX"}
        self.client.post(self._editar(), datos)
        inf = InformePersonalidad.objects.get(estudiante=self.est, periodo="S1")
        self.assertEqual(inf.evaluaciones, {"mor1": "S", "pro1": "G"})  # el concepto inválido se descarta
        self.assertEqual(inf.curso, self.curso)
        r = self.client.get(reverse("informe_personalidad_pdf", args=[self.curso.pk]) + f"?periodo=S1&estudiante={self.est.pk}")
        texto = self._pdf_texto(r)
        self.assertIn("INFORME DE DESARROLLO PERSONAL Y SOCIAL", texto)
        self.assertIn("Muy participativa", texto)
        self.assertIn("Actúa con honestidad", texto)
        self.assertIn("Propiedad de Javier Álvarez Flores", texto)

    def test_segundo_semestre_parte_del_primero_y_muestra_ambos(self):
        self.client.force_login(self.profe_len)
        self.client.post(self._editar("S1"), {"fecha": "2026-07-10", "ind_mor1": "O"})
        r = self.client.get(self._editar("S2"))
        self.assertTrue(r.context["copiado"])
        self.client.post(self._editar("S2"), {"fecha": "2026-12-10", **{f"ind_{c}": "S" for c in CODIGOS}})
        self.assertEqual(len(InformePersonalidad.objects.get(estudiante=self.est, periodo="S2").evaluaciones), len(CODIGOS))
        texto = self._pdf_texto(self.client.get(reverse("informe_personalidad_pdf", args=[self.curso.pk])
                                                + f"?periodo=S2&estudiante={self.est.pk}"))
        self.assertIn("1er sem.", texto)
        self.assertIn("2do sem.", texto)

    def test_permisos(self):
        lista = reverse("informe_personalidad_curso", args=[self.curso.pk])
        pdf = reverse("informe_personalidad_pdf", args=[self.curso.pk])
        for u in (self.director, self.utp):  # ven y pueden completar
            self.client.force_login(u)
            self.assertEqual(self.client.get(lista).status_code, 200)
            self.assertEqual(self.client.get(self._editar()).status_code, 200)
        self.client.force_login(self.profe_mat)  # profesor(a) de asignatura, no jefe
        self.assertEqual(self.client.get(lista).status_code, 403)
        self.assertEqual(self.client.get(pdf).status_code, 403)
        self.assertEqual(self.client.get(self._editar()).status_code, 403)
        orient = User.objects.create_user("orient", password="x")
        Perfil.objects.create(usuario=orient, rol=Perfil.Rol.ORIENTADOR)
        self.client.force_login(orient)  # ve los informes del curso, pero no los completa
        self.assertEqual(self.client.get(pdf).status_code, 200)
        self.assertEqual(self.client.get(self._editar()).status_code, 403)

    def test_anio_cerrado_queda_fijo(self):
        CierreAnio.objects.create(anio=self.curso.anio)
        self.client.force_login(self.profe_len)
        r = self.client.post(self._editar(), {"fecha": "2026-07-10", "ind_mor1": "S"})
        self.assertRedirects(r, reverse("informe_personalidad_curso", args=[self.curso.pk]) + "?periodo=S1")
        self.assertFalse(InformePersonalidad.objects.exists())
        self.assertEqual(self.client.get(reverse("informe_personalidad_pdf", args=[self.curso.pk])).status_code, 200)

    def test_estudiante_de_otro_curso(self):
        from .models import Curso
        otro = Curso.objects.exclude(pk=self.curso.pk).first()
        self.client.force_login(self.director)
        if otro:
            self.assertEqual(self.client.get(reverse("informe_personalidad_editar",
                                                     args=[otro.pk, self.est.pk, "S1"])).status_code, 404)
        self.assertEqual(self.client.get(self._editar("S3")).status_code, 404)
