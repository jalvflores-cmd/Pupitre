"""Correcciones de la revisión general (diciembre 2026): jerarquía en el panel de administración, convivencia
confidencial, respaldos con varios establecimientos y nombres de archivos descargados."""
from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import Anotacion, Asignatura, AsignaturaCurso, Curso, Establecimiento, Estudiante, Nivel, Perfil


def usuario(nombre, rol, est):
    u = User.objects.create_user(nombre, password="Clave-larga-123", first_name=nombre)
    Perfil.objects.create(usuario=u, rol=rol, establecimiento=est)
    return u


class PanelAdministracionJerarquiaTests(TestCase):
    def setUp(self):
        self.est = Establecimiento.objects.create(nombre="Liceo A")
        self.director = usuario("dir", "DIRECTOR", self.est)
        self.utp = usuario("utp", "UTP", self.est)
        self.profe = usuario("profe", "PROFESOR", self.est)
        self.admin = usuario("adm", "ADMIN", self.est)

    def _cambiar_clave(self, actor, objetivo):
        self.client.force_login(actor)
        r = self.client.post(f"/admin/auth/user/{objetivo.pk}/password/",
                             {"password1": "Nueva-clave-999", "password2": "Nueva-clave-999", "usable_password": "true"})
        objetivo.refresh_from_db()
        return r, objetivo.check_password("Nueva-clave-999")

    def test_utp_no_cambia_la_clave_del_director(self):
        r, cambio = self._cambiar_clave(self.utp, self.director)
        self.assertEqual(r.status_code, 403)
        self.assertFalse(cambio)

    def test_director_cambia_la_clave_de_un_profesor(self):
        _, cambio = self._cambiar_clave(self.director, self.profe)
        self.assertTrue(cambio)

    def test_administrador_gestiona_al_director(self):
        _, cambio = self._cambiar_clave(self.admin, self.director)
        self.assertTrue(cambio)

    def test_nadie_se_cambia_el_cargo_a_si_mismo(self):
        self.client.force_login(self.utp)
        r = self.client.post(f"/admin/auth/user/{self.utp.pk}/change/", {})
        self.assertEqual(r.status_code, 403)

    def test_cargos_asignables_por_utp(self):
        from .admin import roles_asignables_panel
        roles = {r for r, _ in roles_asignables_panel(self.utp)}
        self.assertIn("PROFESOR", roles)
        self.assertNotIn("DIRECTOR", roles)
        self.assertNotIn("UTP", roles)
        self.assertNotIn("SOSTENEDOR", roles)
        self.assertNotIn("SUPERADMIN", roles)
        self.assertIn("DIRECTOR", {r for r, _ in roles_asignables_panel(self.admin)})


class ConvivenciaConfidencialTests(TestCase):
    def setUp(self):
        self.est = Establecimiento.objects.create(nombre="Liceo A")
        self.profe = usuario("profe", "PROFESOR", self.est)
        self.convivencia = usuario("conv", "CONVIVENCIA", self.est)
        nivel = Nivel.objects.create(nombre="7° Básico R", orden=70)
        curso = Curso.objects.create(nivel=nivel, letra="A", establecimiento=self.est)
        asig = Asignatura.objects.create(nombre="Historia R", establecimiento=self.est)
        AsignaturaCurso.objects.create(curso=curso, asignatura=asig, profesor=self.profe)
        self.ana = Estudiante.objects.create(rut="11111111-1", nombres="Ana", apellido_paterno="Paz", curso=curso,
                                             establecimiento=self.est)
        self.beto = Estudiante.objects.create(rut="22222222-2", nombres="Beto", apellido_paterno="Rojas", curso=curso,
                                              establecimiento=self.est)
        self.con_protocolo = Anotacion.objects.create(estudiante=self.ana, descripcion="Hecho grave", autor=self.profe,
                                                      tipo="NEGATIVA", gravedad="GRAVE", derivada=True,
                                                      protocolo="VULNERACION")
        self.simple = Anotacion.objects.create(estudiante=self.beto, descripcion="Olvidó materiales", autor=self.profe)

    def test_profesor_no_filtra_por_protocolo(self):
        self.client.force_login(self.profe)
        r = self.client.get(reverse("convivencia") + "?derivadas=PROTOCOLO")
        self.assertEqual(r.context["total"], 2)  # el filtro se ignora: no revela quién tiene protocolo

    def test_convivencia_filtra_por_protocolo(self):
        self.client.force_login(self.convivencia)
        r = self.client.get(reverse("convivencia") + "?derivadas=PROTOCOLO")
        self.assertEqual(r.context["total"], 1)

    def test_autor_no_borra_una_anotacion_derivada(self):
        self.client.force_login(self.profe)
        self.assertEqual(self.client.post(reverse("anotacion_eliminar", args=[self.con_protocolo.pk])).status_code, 403)
        self.assertTrue(Anotacion.objects.filter(pk=self.con_protocolo.pk).exists())
        self.client.post(reverse("anotacion_eliminar", args=[self.simple.pk]))
        self.assertFalse(Anotacion.objects.filter(pk=self.simple.pk).exists())


class RespaldosVariosEstablecimientosTests(TestCase):
    def test_solo_superadmin_con_varios_establecimientos(self):
        from django.test import override_settings

        from .views import _respaldos_permitidos
        a = Establecimiento.objects.create(nombre="Liceo A")
        Establecimiento.objects.create(nombre="Liceo B")
        admin = usuario("adm", "ADMIN", a)
        self.assertFalse(_respaldos_permitidos(admin))
        with override_settings(MODO_LOCAL=True):
            self.assertTrue(_respaldos_permitidos(admin))
        sa = User.objects.create_user("sa", password="x")
        Perfil.objects.create(usuario=sa, rol="SUPERADMIN")
        self.assertTrue(_respaldos_permitidos(sa))
