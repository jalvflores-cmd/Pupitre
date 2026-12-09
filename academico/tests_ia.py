"""Pruebas de la conexión con la IA (Claude o Gemini), elegida por el superadministrador. Propiedad de Javier Álvarez Flores."""
import os
from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse

from . import ia
from .models import ConfiguracionIA, Establecimiento, Perfil
from .tests import BaseDatos

SIN_CLAVES = {"ANTHROPIC_API_KEY": "", "GEMINI_API_KEY": ""}


def respuesta_claude(texto):
    return mock.Mock(stop_reason="end_turn", content=[mock.Mock(type="text", text=texto)])


def respuesta_gemini(texto):
    import io
    import json
    datos = {"candidates": [{"content": {"parts": [{"text": "pensando", "thought": True}, {"text": texto}]},
                             "finishReason": "STOP"}]}
    r = mock.MagicMock()
    r.__enter__.return_value = io.BytesIO(json.dumps(datos).encode())
    return r


def error_gemini(codigo, mensaje="x", status="X"):
    import io
    import json
    import urllib.error
    return urllib.error.HTTPError("https://x", codigo, "error", {}, io.BytesIO(
        json.dumps({"error": {"code": codigo, "message": mensaje, "status": status}}).encode()))


class ProveedorTests(TestCase):
    def test_sin_claves_no_hay_ia(self):
        with mock.patch.dict(os.environ, SIN_CLAVES):
            self.assertIsNone(ia.proveedor_activo())
            self.assertEqual(ia.consultar("s", "x")[0], "")

    @override_settings(PRODUCCION=False)
    def test_automatico_en_demo_prefiere_gemini(self):
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "a", "GEMINI_API_KEY": "g"}):
            self.assertEqual(ia.proveedor_activo(), ia.GEMINI)
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "a", "GEMINI_API_KEY": ""}):
            self.assertEqual(ia.proveedor_activo(), ia.CLAUDE)  # falta la de Gemini: usa la otra

    @override_settings(PRODUCCION=True)
    def test_automatico_en_produccion_prefiere_claude(self):
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "a", "GEMINI_API_KEY": "g"}):
            self.assertEqual(ia.proveedor_activo(), ia.CLAUDE)

    def test_eleccion_fija_y_apagado(self):
        config = ConfiguracionIA.actual()
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "a", "GEMINI_API_KEY": ""}):
            config.proveedor = "gemini"
            config.save()
            self.assertIsNone(ia.proveedor_activo())  # eligió Gemini y falta su clave: no cambia sola de servicio
            config.proveedor = "apagado"
            config.save()
            self.assertIsNone(ia.proveedor_activo())

    def test_limpia_rut_y_correos(self):
        t = ia.limpiar("Ana (12.345.678-5, 9876543-K) escribe a apoderado@correo.cl")
        self.assertNotIn("12.345.678-5", t)
        self.assertNotIn("9876543-K", t)
        self.assertNotIn("apoderado@correo.cl", t)
        self.assertIn("[RUT omitido]", t)

    def test_gemini_envia_modelo_y_sistema_sin_rut(self):
        import json
        config = ConfiguracionIA.actual()
        config.proveedor, config.modelo_gemini = "gemini", "gemini-3.5-flash-lite"
        config.save()
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "g", "ANTHROPIC_API_KEY": ""}), \
                mock.patch("urllib.request.urlopen", return_value=respuesta_gemini("Listo.")) as abrir:
            texto, error = ia.consultar("Sistema", "RUT 12.345.678-5")
        self.assertEqual((texto, error), ("Listo.", ""))  # sin el texto de razonamiento («thought»)
        pedido = abrir.call_args.args[0]
        self.assertIn("/models/gemini-3.5-flash-lite:generateContent", pedido.full_url)
        self.assertEqual(pedido.get_header("X-goog-api-key"), "g")
        cuerpo = json.loads(pedido.data)
        self.assertEqual(cuerpo["systemInstruction"]["parts"][0]["text"], "Sistema")
        self.assertNotIn("12.345.678-5", cuerpo["contents"][0]["parts"][0]["text"])
        self.assertLess(abrir.call_args.kwargs["timeout"], 120)  # bajo el límite de gunicorn

    def test_gemini_errores_en_espanol(self):
        import socket
        ConfiguracionIA.objects.update_or_create(pk=1, defaults={"proveedor": "gemini"})
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "g"}), mock.patch("urllib.request.urlopen") as abrir:
            abrir.side_effect = error_gemini(429, "quota", "RESOURCE_EXHAUSTED")
            self.assertIn("límite de uso", ia.consultar("s", "x")[1])
            abrir.side_effect = error_gemini(404, "not found", "NOT_FOUND")
            self.assertIn("no reconoce el modelo", ia.consultar("s", "x")[1])
            abrir.side_effect = error_gemini(400, "API key not valid", "INVALID_ARGUMENT")
            self.assertIn("clave de Gemini no es válida", ia.consultar("s", "x")[1])
            abrir.side_effect = socket.timeout()
            self.assertIn("tardó demasiado", ia.consultar("s", "x")[1])
            abrir.side_effect = RuntimeError("cualquier cosa")
            self.assertIn("Falla inesperada", ia.consultar("s", "x")[1])  # nunca bota la página

    def test_claude_usa_modelo_elegido_y_respaldo(self):
        ConfiguracionIA.objects.update_or_create(pk=1, defaults={"proveedor": "claude", "modelo_claude": "claude-sonnet-5-5"})
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-prueba"}), mock.patch("anthropic.Anthropic") as cliente:
            cliente.return_value.beta.messages.create.return_value = respuesta_claude("Hola")
            self.assertEqual(ia.consultar("s", "x"), ("Hola", ""))
            kwargs = cliente.return_value.beta.messages.create.call_args.kwargs
            self.assertEqual(kwargs["model"], "claude-sonnet-5-5")
            self.assertEqual(kwargs["fallbacks"], "default")
            ConfiguracionIA.objects.filter(pk=1).update(modelo_claude="claude-haiku-5-5")
            ia.consultar("s", "x")
            self.assertNotIn("fallbacks", cliente.return_value.beta.messages.create.call_args.kwargs)


class ClaveToleranteTests(TestCase):
    def test_acepta_nombres_parecidos_y_comillas(self):
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "", "ANTHROPIC_API_KEY": "", " gemini api key ": '"AIza-1"'}):
            self.assertEqual(ia.clave(ia.GEMINI), "AIza-1")
            self.assertEqual(ia.variable_de(ia.GEMINI), " gemini api key ")
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "", "GOOGLE_API_KEY": "AIza-2"}):
            self.assertEqual(ia.clave(ia.GEMINI), "AIza-2")

    def test_diagnostico_sin_valores(self):
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "AIza-secreta", "GEMINI_API_KEY": "", "GEMINIKEY": "x"}):
            d = ia.diagnostico()
        self.assertIn("ANTHROPIC_API_KEY", d["variables"])
        self.assertIn("GEMINIKEY", d["variables"])
        texto = " ".join(d["avisos"])
        self.assertIn("parece de Gemini", texto)
        self.assertIn("está vacía", texto)
        self.assertNotIn("AIza-secreta", texto)


class PanelSuperadminTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.sa = User.objects.create_user("superadmin", password="x")
        Perfil.objects.create(usuario=cls.sa, rol="SUPERADMIN")
        cls.director = User.objects.create_user("dir", password="x")
        Perfil.objects.create(usuario=cls.director, rol=Perfil.Rol.DIRECTOR, establecimiento=Establecimiento.actual())

    def test_solo_superadmin(self):
        self.client.force_login(self.director)
        self.assertEqual(self.client.get(reverse("plataforma_ia")).status_code, 403)

    def test_guarda_y_no_muestra_claves(self):
        self.client.force_login(self.sa)
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "AIza-secreta-123", "ANTHROPIC_API_KEY": ""}):
            r = self.client.get(reverse("plataforma_ia"))
            self.assertContains(r, "GEMINI_API_KEY")
            self.assertNotContains(r, "AIza-secreta-123")
            r = self.client.post(reverse("plataforma_ia"), {"proveedor": "gemini", "modelo_claude": "claude-opus-5-5",
                                                            "modelo_gemini": "gemini-3.8-flash"})
            self.assertRedirects(r, reverse("plataforma_ia"))
            self.assertContains(self.client.get(reverse("plataforma_ia")), "funcionando con <b>Gemini (Google)</b>")
        config = ConfiguracionIA.actual()
        self.assertEqual((config.proveedor, config.actualizado_por), ("gemini", self.sa))
        r = self.client.post(reverse("plataforma_ia"), {"proveedor": "claude", "modelo_claude": "otro modelo; rm",
                                                        "modelo_gemini": "gemini-3.8-flash"})
        self.assertContains(r, "sin espacios")

    def test_sin_clave_explica_y_deja_probar(self):
        self.client.force_login(self.sa)
        with mock.patch.dict(os.environ, SIN_CLAVES):
            r = self.client.get(reverse("plataforma_ia"))
            self.assertContains(r, "¿Por qué aparece «Falta»?")
            self.assertContains(r, 'name="probar" value="gemini"')  # «Probar conexión» visible aunque falte la clave
            r = self.client.post(reverse("plataforma_ia"), {"probar": "gemini"})
        self.assertContains(r, "Save and deploy")
        self.assertContains(r, "no tiene la clave GEMINI_API_KEY")

    def test_probar_gemini_con_falla_muestra_error(self):
        self.client.force_login(self.sa)
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "AIza-x"}), \
                mock.patch("urllib.request.urlopen", side_effect=MemoryError()):
            r = self.client.post(reverse("plataforma_ia"), {"probar": "gemini"})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Falla inesperada")

    def test_probar_conexion(self):
        self.client.force_login(self.sa)
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-prueba"}), mock.patch("anthropic.Anthropic") as cliente:
            cliente.return_value.beta.messages.create.return_value = respuesta_claude("Conexión correcta con Pupitre.")
            r = self.client.post(reverse("plataforma_ia"), {"probar": "claude"})
        self.assertContains(r, "respondió «Conexión correcta con Pupitre.»")


class PlanificacionConIATests(BaseDatos):
    def test_propuesta_de_clase_con_ia(self):
        from . import curriculo
        oa = curriculo.oas_para(self.mat).first()
        self.client.force_login(self.profe_mat)
        url = reverse("asistente_clase", args=[self.mat.pk])
        with mock.patch.dict(os.environ, SIN_CLAVES):
            self.assertNotContains(self.client.get(reverse("clase_crear", args=[self.mat.pk])), 'id="con-ia"')
            self.assertEqual(self.client.get(url, {"oa": oa.pk, "ia": "1"}).status_code, 403)
        est = Establecimiento.actual()
        est.asistente_ia = True
        est.save()
        texto = ("ACTIVIDADES:\nInicio (15 min): pregunta.\nDesarrollo (60 min): trabajo.\nCierre (15 min): ticket.\n"
                 "INDICADORES:\n- Resuelve problemas\n- Explica su estrategia")
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-prueba", "GEMINI_API_KEY": ""}), \
                mock.patch("anthropic.Anthropic") as cliente:
            cliente.return_value.beta.messages.create.return_value = respuesta_claude(texto)
            self.assertContains(self.client.get(reverse("clase_crear", args=[self.mat.pk])), 'id="con-ia"')
            datos = self.client.get(url, {"oa": oa.pk, "bloques": 2, "ia": "1"}).json()
            enviado = cliente.return_value.beta.messages.create.call_args.kwargs["messages"][0]["content"]
        self.assertTrue(datos["actividades"].startswith("Inicio (15 min)"))
        self.assertEqual(datos["indicadores"], ["Resuelve problemas", "Explica su estrategia"])
        self.assertEqual(datos["con_ia"], "Claude (Anthropic)")
        self.assertIn("Matemática", enviado)
        self.assertNotIn("Pérez", enviado)
