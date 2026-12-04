"""Historial de cambios de notas, panel de administración por tarea, límite de subida e IA sin texto libre."""
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import (Anotacion, Asignatura, AsignaturaCurso, Calificacion, CambioNota, Curso, Establecimiento,
                     Estudiante, Evaluacion, Nivel, Perfil)


def usuario(nombre, rol, est):
    u = User.objects.create_user(nombre, password="Clave-larga-123", first_name=nombre)
    Perfil.objects.create(usuario=u, rol=rol, establecimiento=est)
    return u


class Base(TestCase):
    def setUp(self):
        self.est = Establecimiento.objects.create(nombre="Escuela H")
        self.profe = usuario("profe", "PROFESOR", self.est)
        self.utp = usuario("utp", "UTP", self.est)
        self.admin = usuario("adm", "ADMIN", self.est)
        nivel = Nivel.objects.create(nombre="4° Básico H", orden=40)
        curso = Curso.objects.create(nivel=nivel, letra="A", establecimiento=self.est)
        asig = Asignatura.objects.create(nombre="Lenguaje H", establecimiento=self.est)
        self.ac = AsignaturaCurso.objects.create(curso=curso, asignatura=asig, profesor=self.profe)
        self.ev = Evaluacion.objects.create(asignatura_curso=self.ac, nombre="Prueba 1", semestre=1, ponderacion=1)
        self.ana = Estudiante.objects.create(rut="11111111-1", nombres="Ana", apellido_paterno="Paz", curso=curso,
                                             establecimiento=self.est)


class HistorialNotasTests(Base):
    def _guardar(self, valor):
        self.client.post(reverse("libro_notas", args=[self.ac.pk]), {f"n_{self.ana.pk}_{self.ev.pk}": valor})

    def test_registra_correccion_y_borrado(self):
        self.client.force_login(self.profe)
        self._guardar("5,0")
        self.assertEqual(CambioNota.objects.count(), 0)  # la primera nota no es una corrección
        self._guardar("6,2")
        self._guardar("")
        cambios = list(CambioNota.objects.order_by("fecha", "pk"))
        self.assertEqual([(c.anterior, c.nueva) for c in cambios], [(Decimal("5.0"), Decimal("6.2")), (Decimal("6.2"), None)])
        self.assertEqual(cambios[0].usuario, self.profe)
        self.assertIn("Prueba 1", cambios[0].descripcion)
        r = self.client.get(reverse("historial_notas", args=[self.ac.pk]))
        self.assertContains(r, "borrada")

    def test_borrar_la_evaluacion_no_falla(self):
        Calificacion.objects.create(evaluacion=self.ev, estudiante=self.ana, nota=Decimal("4.0"))
        self.ev.delete()
        self.ana.delete()
        self.assertEqual(CambioNota.objects.count(), 0)

    def test_otro_profesor_no_ve_el_historial(self):
        otro = usuario("otro", "PROFESOR", self.est)
        self.client.force_login(otro)
        self.assertEqual(self.client.get(reverse("historial_notas", args=[self.ac.pk])).status_code, 403)


class PanelPorTareaTests(Base):
    def test_administrador_tecnico_no_ve_entrevistas_ni_notas(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get("/admin/academico/entrevista/").status_code, 403)
        self.assertEqual(self.client.get("/admin/academico/calificacion/").status_code, 403)
        self.assertEqual(self.client.get("/admin/academico/curso/").status_code, 200)

    def test_utp_ve_notas(self):
        self.client.force_login(self.utp)
        self.assertEqual(self.client.get("/admin/academico/calificacion/").status_code, 200)


class LimiteSubidaTests(Base):
    @override_settings(PUPITRE_MAX_SUBIDA_MB=1)
    def test_rechaza_envios_grandes(self):
        self.client.force_login(self.profe)
        from django.core.files.uploadedfile import SimpleUploadedFile
        grande = SimpleUploadedFile("notas.xlsx", b"x" * (2 * 1024 * 1024))
        r = self.client.post(reverse("importar_notas", args=[self.ac.pk]), {"archivo": grande})
        self.assertEqual(r.status_code, 413)


class IASinTextoLibreTests(TestCase):
    def test_titulos_del_calendario_no_van_a_la_ia(self):
        import datetime

        from .asistente import _aviso, _texto_para_ia
        u = User.objects.create_user("x", password="x")
        avisos = [_aviso("info", "", "Hoy a las 10:00: Entrevista apoderado de Juan Pérez", "Reunión", "", "Calendario")]
        texto = _texto_para_ia(u, avisos, datetime.date(2026, 12, 4))
        self.assertNotIn("Juan", texto)
        self.assertIn("Hoy a las 10:00", texto)
