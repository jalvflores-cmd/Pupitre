"""Pruebas del sitio de producción (PUPITRE_PRODUCCION=true): sin demostraciones, superadministrador creado al
arrancar, sin asistente de primera configuración abierto y verificación en dos pasos obligatoria para directivos."""
import os
from unittest import mock

from django.contrib.auth.models import User
from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from . import seguridad
from .models import Establecimiento, Perfil
from .tests import BaseDatos

PROD = dict(PRODUCCION=True, MODO_DEMO=False, SEGUNDO_FACTOR=True)


@override_settings(**PROD)
class SitioVacioTests(TestCase):
    def test_sitio_vacio_no_ofrece_crear_cuenta(self):
        from . import primera_vez
        primera_vez._configurada = False
        r = self.client.get(reverse("bienvenida"))
        self.assertContains(r, "se está preparando")
        self.assertNotContains(r, "<form")
        r = self.client.post(reverse("bienvenida"), {"usuario": "intruso", "clave1": "x" * 12, "clave2": "x" * 12})
        self.assertFalse(User.objects.exists())

    def test_crea_superadmin_una_sola_vez(self):
        with mock.patch.dict(os.environ, {"SUPERADMIN_USUARIO": "javier", "SUPERADMIN_CLAVE": "Una-clave-muy-larga-2027"}):
            call_command("preparar_produccion")
        u = User.objects.get(username="javier")
        self.assertEqual(u.perfil.rol, Perfil.Rol.SUPERADMIN)
        self.assertTrue(u.check_password("Una-clave-muy-larga-2027"))
        # Al volver a desplegar con otra clave no se cambia nada
        with mock.patch.dict(os.environ, {"SUPERADMIN_USUARIO": "javier", "SUPERADMIN_CLAVE": "Otra-clave-distinta-99"}):
            call_command("preparar_produccion")
        u.refresh_from_db()
        self.assertTrue(u.check_password("Una-clave-muy-larga-2027"))
        self.assertEqual(User.objects.count(), 1)

    def test_rechaza_clave_vacia_o_debil(self):
        with mock.patch.dict(os.environ, {"SUPERADMIN_CLAVE": ""}):
            with self.assertRaises(CommandError):
                call_command("preparar_produccion")
        with mock.patch.dict(os.environ, {"SUPERADMIN_CLAVE": "12345678"}):
            with self.assertRaises(CommandError):
                call_command("preparar_produccion")
        self.assertFalse(User.objects.exists())

    def test_nunca_carga_demostraciones(self):
        antes = Establecimiento.objects.count()
        with self.assertRaises(CommandError):
            call_command("datos_demo")
        self.assertEqual(Establecimiento.objects.count(), antes)
        self.assertFalse(User.objects.exists())

    def test_enlaces_demo_no_existen(self):
        User.objects.create_user("x", password="y")  # sitio ya configurado
        self.assertEqual(self.client.get("/demo/").status_code, 404)
        self.assertEqual(self.client.get("/demo/basica/").status_code, 404)


class FueraDeProduccionTests(TestCase):
    def test_comando_solo_en_produccion(self):
        with self.assertRaises(CommandError):
            call_command("preparar_produccion")


class SegundoFactorProduccionTests(BaseDatos):
    def test_directivos_siempre_obligados_aunque_el_establecimiento_lo_desactive(self):
        Establecimiento.objects.update(exigir_segundo_factor=False)
        self.utp.perfil.establecimiento.refresh_from_db()
        with override_settings(SEGUNDO_FACTOR=True):
            self.assertFalse(seguridad.exige_segundo_factor(self.utp))
            with override_settings(**PROD):
                self.assertTrue(seguridad.exige_segundo_factor(self.utp))
                self.assertFalse(seguridad.exige_segundo_factor(self.profe_mat))

    def test_configuracion_no_permite_desactivarla(self):
        from .forms import ConfiguracionEstablecimientoForm as EstablecimientoForm
        est = Establecimiento.objects.order_by("pk").first()
        self.assertIn("exigir_segundo_factor", EstablecimientoForm(instance=est).fields)
        with override_settings(**PROD):
            self.assertNotIn("exigir_segundo_factor", EstablecimientoForm(instance=est).fields)


class NuevoEstablecimientoTests(TestCase):
    def test_administrador_inicial_debe_cambiar_su_clave(self):
        su = User.objects.create_user("javier", password="x")
        Perfil.objects.create(usuario=su, rol=Perfil.Rol.SUPERADMIN)
        self.client.force_login(su)
        with override_settings(SEGUNDO_FACTOR=False):
            r = self.client.post(reverse("plataforma_nuevo"), {
                "nombre": "Escuela Real", "oferta": Establecimiento._meta.get_field("oferta").default or "BASICA",
                "comuna": "Chillán", "region": "Ñuble", "activo": "on",
                "rol": "ADMIN", "nombres": "Ana", "apellidos": "Soto", "usuario": "ana.soto", "clave": "inicial-2027"})
        self.assertEqual(r.status_code, 302, getattr(r, "context", None) and r.context["form"].errors)
        self.assertTrue(User.objects.get(username="ana.soto").perfil.debe_cambiar_clave)
