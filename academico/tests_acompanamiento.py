"""Acompañamiento al aula: observación de clases, retroalimentación y vista del docente."""
from io import BytesIO

from django.contrib.auth.models import User
from django.urls import reverse

from .acompanamiento_pautas import INDICADORES, resumen
from .models import ObservacionClase, Perfil
from .tests import BaseDatos


def _pdf_texto(r):
    from pypdf import PdfReader
    return "".join(p.extract_text() for p in PdfReader(BytesIO(r.content)).pages)


class AcompanamientoTests(BaseDatos):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.ciclo = User.objects.create_user("ciclo", password="x", first_name="Clara", last_name="Ríos")
        Perfil.objects.create(usuario=cls.ciclo, rol=Perfil.Rol.CICLO)
        cls.profe_mat.first_name, cls.profe_mat.last_name = "Mario", "Tapia"
        cls.profe_mat.save()

    def _observar(self, compartir=True, **extra):
        datos = {"docente": self.profe_mat.pk, "asignatura_curso": self.mat.pk, "tipo": "PROGRAMADA",
                 "fecha": "2026-05-10", "hora_inicio": "08:00", "hora_termino": "09:30",
                 "objetivo_clase": "Resolver problemas de fracciones usando representaciones pictóricas.",
                 "v_I1": "3", "v_I2": "4", "v_D3": "2", "v_C2": "1", "v_C3": "0",
                 "e_D3": "Preguntas solo de recordar", "notas_cierre": "Terminó con el timbre.",
                 "fortalezas": "Clima cálido", "aspectos_mejora": "Verificar el logro al cierre", **extra}
        if compartir:
            datos["compartir"] = "1"
        return self.client.post(reverse("acompanamiento_nueva"), datos)

    def test_resumen_no_cuenta_no_observado(self):
        r = resumen({"I1": 3, "I2": 4, "D3": 2, "C2": 1, "C3": 0})
        self.assertEqual((r["inicio"], r["desarrollo"], r["cierre"], r["total"]), (3.5, 2.0, 1.0, 2.5))
        self.assertEqual(len(INDICADORES), 21)

    def test_utp_observa_comparte_y_retroalimenta(self):
        self.client.force_login(self.utp)
        self.assertContains(self.client.get(reverse("inicio")), "Acompañamiento al aula")
        self.assertContains(self.client.get(reverse("acompanamiento")), "Mario Tapia")
        r = self._observar(compartir=False)
        obs = ObservacionClase.objects.get()
        self.assertRedirects(r, reverse("acompanamiento_observacion", args=[obs.pk]))
        self.assertEqual((obs.estado, obs.observador, obs.valoraciones["D3"]), ("BORRADOR", self.utp, 2))
        self.assertEqual(obs.evidencias, {"D3": "Preguntas solo de recordar"})
        # borrador: el docente no lo ve
        self.client.force_login(self.profe_mat)
        self.assertEqual(self.client.get(reverse("acompanamiento_mia", args=[obs.pk])).status_code, 403)
        self.assertNotContains(self.client.get(reverse("acompanamiento_mias")), "10-05-2026")
        # compartir
        self.client.force_login(self.utp)
        datos = {"docente": self.profe_mat.pk, "tipo": "PROGRAMADA", "fecha": "2026-05-10", "v_I1": "3",
                 "compartir": "1"}
        self.client.post(reverse("acompanamiento_observacion", args=[obs.pk]), datos)
        obs.refresh_from_db()
        self.assertEqual(obs.estado, "COMPARTIDA")
        r = self.client.get(reverse("acompanamiento_retro", args=[obs.pk]))
        self.assertContains(r, "Reconocer")
        self.client.post(reverse("acompanamiento_retro", args=[obs.pk]), {
            "fecha": "2026-05-12", "modalidad": "PRESENCIAL", "reconocimiento": "Clima cálido",
            "indicador_foco": "C2", "foco_mejora": "Ticket de salida", "acciones": "Usar ticket de salida cada clase",
            "fecha_seguimiento": "2026-06-01"})
        obs.refresh_from_db()
        self.assertEqual((obs.estado, obs.retroalimentacion.indicador_foco), ("RETROALIMENTADA", "C2"))
        self.assertContains(self.client.get(reverse("acompanamiento")), "Ticket de salida")

    def test_docente_ve_sus_observaciones_y_deja_conformidad(self):
        self.client.force_login(self.utp)
        self._observar()
        obs = ObservacionClase.objects.get()
        self.client.post(reverse("acompanamiento_retro", args=[obs.pk]), {
            "fecha": "2026-05-12", "modalidad": "PRESENCIAL", "reconocimiento": "Clima cálido",
            "foco_mejora": "Cierre", "acciones": "Ticket de salida"})
        self.client.force_login(self.profe_mat)
        inicio = self.client.get(reverse("inicio"))
        self.assertContains(inicio, "Mis observaciones de clase")
        self.assertEqual(self.client.get(reverse("acompanamiento")).status_code, 403)
        self.assertEqual(self.client.get(reverse("acompanamiento_observacion", args=[obs.pk])).status_code, 403)
        self.assertContains(self.client.get(reverse("acompanamiento_mias")), "Nueva")
        r = self.client.get(reverse("acompanamiento_mia", args=[obs.pk]))
        self.assertContains(r, "Ticket de salida")
        self.assertContains(r, "Preguntas solo de recordar")
        self.client.post(reverse("acompanamiento_mia", args=[obs.pk]), {"comentario": "De acuerdo", "conforme": "1"})
        obs.refresh_from_db()
        self.assertIsNotNone(obs.vista_por_docente_en)
        self.assertEqual(obs.retroalimentacion.comentario_docente, "De acuerdo")
        self.assertIsNotNone(obs.retroalimentacion.conforme_docente_en)
        # otro docente no la ve
        self.client.force_login(self.profe_len)
        self.assertEqual(self.client.get(reverse("acompanamiento_mia", args=[obs.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("acompanamiento_mia_pdf", args=[obs.pk])).status_code, 404)

    def test_coordinador_ve_solo_las_suyas_y_director_todas(self):
        self.client.force_login(self.utp)
        self._observar()
        self.client.force_login(self.ciclo)
        self._observar(fecha="2026-06-02", objetivo_clase="Explicar")
        propia = ObservacionClase.objects.get(observador=self.ciclo)
        ajena = ObservacionClase.objects.get(observador=self.utp)
        self.assertEqual(self.client.get(reverse("acompanamiento_observacion", args=[ajena.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("acompanamiento_observacion", args=[propia.pk])).status_code, 200)
        self.client.force_login(self.director)
        r = self.client.get(reverse("acompanamiento_historial", args=[self.profe_mat.pk]))
        self.assertContains(r, "10-05-2026")
        self.assertContains(r, "02-06-2026")
        self.assertContains(r, "Evolución por indicador")

    def test_no_se_observa_a_si_mismo_ni_comparte_vacia(self):
        self.client.force_login(self.utp)
        r = self.client.post(reverse("acompanamiento_nueva"), {"docente": self.utp.pk, "tipo": "PROGRAMADA",
                                                              "fecha": "2026-05-10"})
        self.assertEqual(r.status_code, 200)  # utp no es docente: no está en la lista
        r = self._observar(**{k: "" for k in ("v_I1", "v_I2", "v_D3", "v_C2", "v_C3")})
        self.assertEqual(ObservacionClase.objects.get().estado, "BORRADOR")

    def test_pdf_observacion_historial_y_pauta(self):
        self.client.force_login(self.utp)
        self._observar()
        obs = ObservacionClase.objects.get()
        texto = _pdf_texto(self.client.get(reverse("acompanamiento_pdf", args=[obs.pk])))
        for esperado in ("PAUTA DE OBSERVACIÓN DE CLASE", "Mario Tapia", "INICIO DE LA CLASE", "CIERRE DE LA CLASE",
                         "Preguntas solo de recordar", "Propiedad de Javier Álvarez Flores"):
            self.assertIn(esperado, texto)
        texto = _pdf_texto(self.client.get(reverse("acompanamiento_pauta_pdf")))
        self.assertIn("RETROALIMENTACIÓN AL DOCENTE", texto)
        self.assertIn("Propiedad de Javier Álvarez Flores", texto)
        texto = _pdf_texto(self.client.get(reverse("acompanamiento_historial_pdf", args=[self.profe_mat.pk])))
        self.assertIn("HISTORIAL DE ACOMPAÑAMIENTO", texto)
        self.assertIn("Propiedad de Javier Álvarez Flores", texto)

    def test_profesor_sin_tarea_no_observa(self):
        self.client.force_login(self.profe_len)
        self.assertEqual(self.client.get(reverse("acompanamiento_nueva")).status_code, 403)
        self.assertEqual(self.client.get(reverse("acompanamiento_pautas")).status_code, 403)
