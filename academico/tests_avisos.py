"""Pruebas de los avisos a apoderados por correo y WhatsApp. Propiedad de Javier Álvarez Flores."""
import datetime
import hashlib
import hmac
import io
import json
import os
from decimal import Decimal
from unittest import mock

from django.contrib.auth.models import User
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from . import avisos, avisos_envio as envio
from .models import (Anotacion, AsignaturaCurso, Asignatura, AvisoManual, Calificacion, ConfiguracionAvisos, EnvioAviso,
                     Establecimiento, Estudiante, Evaluacion, Familiar, Perfil, ReglaAviso)
from .tests import BaseDatos

SIN_CLAVES = {k: "" for k in ("BREVO_API_KEY", "RESEND_API_KEY", "EMAIL_HOST", "AVISOS_CORREO_REMITENTE",
                              "DEFAULT_FROM_EMAIL", "WHATSAPP_TOKEN", "WHATSAPP_PHONE_NUMBER_ID",
                              "WHATSAPP_APP_SECRET", "WHATSAPP_VERIFY_TOKEN", "AVISOS_CLAVE_REVISION")}
CON_CLAVES = {**SIN_CLAVES, "BREVO_API_KEY": "b", "AVISOS_CORREO_REMITENTE": "avisos@pupitre.cl",
              "WHATSAPP_TOKEN": "t", "WHATSAPP_PHONE_NUMBER_ID": "123", "WHATSAPP_APP_SECRET": "secreto"}


def respuesta(datos):
    r = mock.MagicMock()
    r.__enter__.return_value = io.BytesIO(json.dumps(datos).encode())
    return r


class BaseAvisos(BaseDatos):
    def setUp(self):
        self.env = mock.patch.dict(os.environ, SIN_CLAVES)
        self.env.start()
        self.addCleanup(self.env.stop)
        self.est_obj = Establecimiento.objects.order_by("pk").first()
        self.config = ConfiguracionAvisos.de(self.est_obj)
        self.apoderado = Familiar.todos.create(estudiante=self.est, nombre="María Pérez", parentesco="MADRE",
                                               apoderado="TITULAR", telefono="+56 9 1234 5678",
                                               email="maria@ejemplo.cl", avisos_correo=True, avisos_whatsapp=True)

    def regla(self, tipo, **campos):
        r = ReglaAviso.todos.get(establecimiento=self.est_obj, tipo=tipo)
        for k, v in {"activa": True, **campos}.items():
            setattr(r, k, v)
        r.save()
        return r


class UtilidadesTests(BaseAvisos):
    def test_telefono_whatsapp(self):
        self.assertEqual(envio.telefono_whatsapp("+56 9 1234 5678"), "56912345678")
        self.assertEqual(envio.telefono_whatsapp("912345678"), "56912345678")
        self.assertEqual(envio.telefono_whatsapp("1234 5678"), "56912345678")
        self.assertEqual(envio.telefono_whatsapp("123"), "")

    def test_formatear_tolera_errores(self):
        self.assertEqual(avisos.formatear("Hola {apoderado} {otra}", {"apoderado": "Ana"}), "Hola Ana {otra}")
        self.assertEqual(avisos.formatear("llave { suelta", {}), "llave { suelta")

    def test_reglas_creadas_e_inactivas_fuera_de_la_demo(self):
        self.assertEqual(ReglaAviso.todos.filter(establecimiento=self.est_obj).count(), 6)
        self.assertFalse(ReglaAviso.todos.filter(activa=True).exists())
        self.assertFalse(self.config.activo)

    def test_destinatarios_segun_autorizacion(self):
        pares, _ = avisos.destinatarios(self.est, self.config, ["CORREO", "WHATSAPP"])
        self.assertEqual({c for _, c, _ in pares}, {"CORREO", "WHATSAPP"})
        self.apoderado.avisos_whatsapp = False
        self.apoderado.avisos_correo = False
        self.apoderado.save()
        pares, motivo = avisos.destinatarios(self.est, self.config, ["CORREO", "WHATSAPP"])
        self.assertEqual(pares, [])
        self.assertIn("no ha autorizado", motivo)
        pares, motivo = avisos.destinatarios(self.est_b, self.config, ["CORREO"])
        self.assertIn("sin apoderado", motivo)


class ReglasTests(BaseAvisos):
    def test_anotacion_grave_se_avisa_una_vez_y_simulada_sin_claves(self):
        self.regla("ANOTACION_NEGATIVA", gravedad="GRAVE")
        Anotacion.objects.create(estudiante=self.est, tipo="NEGATIVA", gravedad="GRAVE", descripcion="Dato privado")
        Anotacion.objects.create(estudiante=self.est, tipo="NEGATIVA", gravedad="LEVE", descripcion="Leve")
        creados = avisos.revisar_establecimiento(self.est_obj)
        self.assertEqual(len(creados), 2)  # correo y WhatsApp de la anotación grave; la leve no
        self.assertTrue(all(e.estado == "SIMULADO" for e in creados))
        self.assertNotIn("Dato privado", creados[0].mensaje)
        self.assertIn("María Pérez", creados[0].mensaje)
        self.assertEqual(avisos.revisar_establecimiento(self.est_obj), [])  # no se repite

    def test_promedio_bajo(self):
        self.regla("PROMEDIO_BAJO", umbral=Decimal("4.0"))
        ev = Evaluacion.objects.create(asignatura_curso=self.len, nombre="Control", semestre=1)
        Calificacion.objects.create(evaluacion=ev, estudiante=self.est, nota=Decimal("3.2"))
        creados = avisos.revisar_establecimiento(self.est_obj)
        self.assertTrue(creados)
        self.assertIn("Lenguaje (3,2)", creados[0].mensaje)
        self.assertNotIn("Matemática", creados[0].mensaje)

    def test_ausencias_seguidas(self):
        self.regla("AUSENCIAS_SEGUIDAS", umbral=Decimal("3"))
        hoy = timezone.localdate()
        dias = [hoy - datetime.timedelta(days=i) for i in range(5)]
        diario = {(self.est.pk, d): "A" for d in dias[:3]}
        diario[(self.est.pk, dias[3])] = "P"
        with mock.patch("academico.libro.asistencia_diaria", return_value=diario):
            creados = avisos.revisar_establecimiento(self.est_obj)
        self.assertTrue(creados)
        self.assertIn("3 días seguidos", creados[0].mensaje)

    def test_sin_autorizacion_queda_omitido(self):
        self.regla("ANOTACION_NEGATIVA")
        Familiar.todos.filter(pk=self.apoderado.pk).update(avisos_correo=False, avisos_whatsapp=False)
        Anotacion.objects.create(estudiante=self.est, tipo="NEGATIVA", gravedad="GRAVE", descripcion="x")
        creados = avisos.revisar_establecimiento(self.est_obj)
        self.assertEqual([e.estado for e in creados], ["OMITIDO"])
        self.assertEqual(avisos.revisar_establecimiento(self.est_obj), [])

    def test_vista_previa_no_envia(self):
        self.regla("ANOTACION_NEGATIVA")
        Anotacion.objects.create(estudiante=self.est, tipo="NEGATIVA", gravedad="GRAVE", descripcion="x")
        previa = avisos.revisar_establecimiento(self.est_obj, vista_previa=True)
        self.assertEqual(len(previa), 1)
        self.assertFalse(EnvioAviso.todos.exists())


class EnvioRealTests(BaseAvisos):
    @override_settings(MODO_DEMO=False)
    def test_envia_whatsapp_y_correo_con_claves(self):
        self.regla("ANOTACION_NEGATIVA")
        Anotacion.objects.create(estudiante=self.est, tipo="NEGATIVA", gravedad="GRAVE", descripcion="x")
        llamadas = []

        def falso(pedido, timeout=None):
            llamadas.append((pedido.full_url, json.loads(pedido.data)))
            if "graph.facebook.com" in pedido.full_url:
                return respuesta({"messages": [{"id": "wamid.1"}]})
            return respuesta({"messageId": "<brevo-1>"})
        with mock.patch.dict(os.environ, CON_CLAVES), mock.patch("urllib.request.urlopen", side_effect=falso):
            creados = avisos.revisar_establecimiento(self.est_obj)
        self.assertEqual({e.estado for e in creados}, {"ENVIADO"})
        wa = next(d for u, d in llamadas if "graph" in u)
        self.assertEqual(wa["to"], "56912345678")
        self.assertEqual(wa["template"]["name"], "aviso_apoderado")
        self.assertEqual(len(wa["template"]["components"][0]["parameters"]), 4)
        correo = next(d for u, d in llamadas if "brevo" in u)
        self.assertEqual(correo["to"][0]["email"], "maria@ejemplo.cl")
        self.assertIn("Propiedad de Javier Álvarez Flores", correo["htmlContent"])
        self.assertTrue(EnvioAviso.todos.filter(id_proveedor="wamid.1").exists())

    @override_settings(MODO_DEMO=True)
    def test_demo_nunca_envia(self):
        self.regla("ANOTACION_NEGATIVA")
        Anotacion.objects.create(estudiante=self.est, tipo="NEGATIVA", gravedad="GRAVE", descripcion="x")
        with mock.patch.dict(os.environ, CON_CLAVES), mock.patch("urllib.request.urlopen") as url:
            creados = avisos.revisar_establecimiento(self.est_obj)
        url.assert_not_called()
        self.assertEqual({e.estado for e in creados}, {"SIMULADO"})

    def test_webhook_actualiza_estado(self):
        e = EnvioAviso.objects.create(establecimiento=self.est_obj, origen="REGLA", canal="WHATSAPP", estado="ENVIADO",
                                      id_proveedor="wamid.9")
        url = reverse("avisos_webhook_whatsapp")

        def enviar(estado):
            cuerpo = json.dumps({"entry": [{"changes": [{"value": {"statuses": [{"id": "wamid.9", "status": estado}]}}]}]}).encode()
            firma = "sha256=" + hmac.new(b"secreto", cuerpo, hashlib.sha256).hexdigest()
            return self.client.post(url, cuerpo, content_type="application/json", HTTP_X_HUB_SIGNATURE_256=firma)
        with mock.patch.dict(os.environ, {**CON_CLAVES, "WHATSAPP_VERIFY_TOKEN": "v"}):
            self.assertEqual(self.client.get(url, {"hub.mode": "subscribe", "hub.verify_token": "v",
                                                   "hub.challenge": "42"}).content, b"42")
            self.assertEqual(self.client.get(url, {"hub.mode": "subscribe", "hub.verify_token": "x"}).status_code, 403)
            self.assertEqual(self.client.post(url, b"{}", content_type="application/json",
                                              HTTP_X_HUB_SIGNATURE_256="sha256=malo").status_code, 403)
            enviar("read")
            e.refresh_from_db()
            self.assertEqual(e.estado, "LEIDO")
            enviar("delivered")  # llega tarde: no retrocede
            e.refresh_from_db()
            self.assertEqual(e.estado, "LEIDO")


class AutomaticoTests(BaseAvisos):
    def test_revision_diaria_una_vez_y_a_su_hora(self):
        self.regla("ANOTACION_NEGATIVA")
        Anotacion.objects.create(estudiante=self.est, tipo="NEGATIVA", gravedad="GRAVE", descripcion="x")
        ConfiguracionAvisos.todos.filter(pk=self.config.pk).update(activo=True, solo_dias_habiles=False,
                                                                   hora_revision=datetime.time(16, 0))
        temprano = timezone.make_aware(datetime.datetime.combine(timezone.localdate(), datetime.time(9, 0)))
        self.assertEqual(avisos.procesar_pendientes(temprano)["revisados"], 0)
        tarde = temprano.replace(hour=17)
        self.assertEqual(avisos.procesar_pendientes(tarde)["revisados"], 1)
        self.assertEqual(avisos.procesar_pendientes(tarde)["revisados"], 0)
        self.assertEqual(EnvioAviso.todos.count(), 2)

    def test_aviso_programado_y_hermanos(self):
        hermano = Estudiante.objects.create(rut="9.999.999-3", nombres="Pedro", apellido_paterno="Pérez", curso=self.curso)
        Familiar.todos.create(estudiante=hermano, nombre="María Pérez", parentesco="MADRE", apoderado="TITULAR",
                              telefono="+56 9 1234 5678", email="maria@ejemplo.cl", avisos_whatsapp=True)
        aviso = AvisoManual.objects.create(titulo="Reunión", mensaje="Reunión el jueves a las 19:00.",
                                           programado_para=timezone.now() + datetime.timedelta(hours=1))
        aviso.cursos.add(self.curso)
        self.assertEqual(avisos.procesar_pendientes()["mensajes"], 0)
        r = avisos.procesar_pendientes(timezone.now() + datetime.timedelta(hours=2))
        self.assertEqual(r["mensajes"], 2)  # un correo y un WhatsApp: el hermano no duplica el mensaje general
        aviso.refresh_from_db()
        self.assertEqual(aviso.estado, "ENVIADO")

    def test_revision_externa_exige_clave(self):
        url = reverse("avisos_revision_externa")
        self.assertEqual(self.client.get(url).status_code, 403)
        with mock.patch.dict(os.environ, {"AVISOS_CLAVE_REVISION": "larga"}):
            self.assertEqual(self.client.get(url, {"clave": "otra"}).status_code, 403)
            self.assertEqual(self.client.get(url, {"clave": "larga"}).status_code, 200)


class VistasTests(BaseAvisos):
    def test_director_configura(self):
        self.client.force_login(self.director)
        self.assertEqual(self.client.get(reverse("avisos_apoderados")).status_code, 200)
        r = self.client.get(reverse("avisos_configuracion"))
        self.assertEqual(r.status_code, 200)
        datos = {"activo": "on", "correo": "on", "whatsapp": "on", "hora_revision": "17:30", "solo_dias_habiles": "on",
                 "responder_a": "", "firma": "Inspectoría"}
        for regla in ReglaAviso.objects.all():
            p = f"r{regla.pk}-"
            datos.update({p + "umbral": str(regla.umbral), p + "gravedad": regla.gravedad,
                          p + "repetir_dias": regla.repetir_dias, p + "correo": "on", p + "asunto": regla.asunto,
                          p + "texto": regla.texto})
            if regla.tipo == "PROMEDIO_BAJO":
                datos[p + "activa"] = "on"
                datos[p + "umbral"] = "4,5"
        r = self.client.post(reverse("avisos_configuracion"), datos)
        self.assertRedirects(r, reverse("avisos_apoderados"))
        regla = ReglaAviso.objects.get(tipo="PROMEDIO_BAJO")
        self.assertTrue(regla.activa)
        self.assertEqual(regla.umbral, Decimal("4.5"))
        self.assertFalse(regla.whatsapp)
        self.assertEqual(ConfiguracionAvisos.de(self.est_obj).hora_revision, datetime.time(17, 30))

    def test_profesor_sin_jefatura_no_entra_y_jefe_solo_su_curso(self):
        self.client.force_login(self.profe_mat)
        self.assertEqual(self.client.get(reverse("avisos_apoderados")).status_code, 403)
        self.client.force_login(self.profe_len)  # profesor jefe de 5° A
        self.assertEqual(self.client.get(reverse("avisos_apoderados")).status_code, 200)
        self.assertEqual(self.client.get(reverse("avisos_configuracion")).status_code, 403)
        r = self.client.post(reverse("avisos_nuevo"), {"cursos": [self.otro_curso.pk], "titulo": "x", "mensaje": "y",
                                                       "correo": "on"})
        self.assertEqual(r.status_code, 200)  # 5° B no está entre sus cursos
        self.assertFalse(AvisoManual.objects.exists())
        r = self.client.post(reverse("avisos_nuevo"), {"cursos": [self.curso.pk], "titulo": "Paseo",
                                                       "mensaje": "Hola {apoderado}", "correo": "on", "whatsapp": "on"})
        self.assertRedirects(r, reverse("avisos_apoderados"))
        self.assertEqual(EnvioAviso.objects.filter(aviso__titulo="Paseo").count(), 2)
        self.assertIn("Hola María Pérez", EnvioAviso.objects.filter(aviso__titulo="Paseo").first().mensaje)

    def test_autorizaciones(self):
        Familiar.todos.filter(pk=self.apoderado.pk).update(avisos_correo=False, avisos_whatsapp=False,
                                                           avisos_autorizado=None)
        self.client.force_login(self.profe_len)
        url = reverse("avisos_autorizaciones")
        self.assertContains(self.client.get(url), "María Pérez")
        a = self.apoderado.pk
        self.client.post(url + f"?curso={self.curso.pk}", {f"email_{a}": "nuevo@ejemplo.cl", f"telefono_{a}": "987654321",
                                                           f"whatsapp_{a}": "on"})
        self.apoderado.refresh_from_db()
        self.assertTrue(self.apoderado.avisos_whatsapp)
        self.assertFalse(self.apoderado.avisos_correo)
        self.assertEqual(self.apoderado.email, "nuevo@ejemplo.cl")
        self.assertEqual(self.apoderado.avisos_autorizado, timezone.localdate())
        self.client.force_login(self.profe_mat)
        self.assertEqual(self.client.get(url).status_code, 403)

    def test_registro_y_superadmin(self):
        EnvioAviso.objects.create(establecimiento=self.est_obj, origen="REGLA", canal="CORREO", estado="SIMULADO",
                                  estudiante=self.est, destinatario="María", destino="maria@ejemplo.cl", asunto="Hola")
        self.client.force_login(self.director)
        r = self.client.get(reverse("avisos_registro"))
        self.assertContains(r, "ma•••@ejemplo.cl")
        self.assertEqual(self.client.get(reverse("plataforma_avisos")).status_code, 403)
        admin = User.objects.create_user("super", password="x")
        Perfil.objects.create(usuario=admin, rol=Perfil.Rol.SUPERADMIN)
        self.client.force_login(admin)
        r = self.client.get(reverse("plataforma_avisos"))
        self.assertContains(r, "WHATSAPP_TOKEN")
        self.assertContains(r, "{{1}}")


class MatriculaYDemoTests(BaseAvisos):
    def test_matricula_crea_apoderado_titular_con_correo_y_autorizacion(self):
        self.client.force_login(self.utp)
        r = self.client.post(reverse("estudiante_crear"), {
            "rut": "22222222-2", "nombres": "Tomás", "apellido_paterno": "Álvarez", "curso": self.curso.pk,
            "activo": "on", "email": "tomas@colegio.cl", "apoderado_nombre": "Javier Álvarez",
            "apoderado_telefono": "+56 9 8765 4321", "apoderado_email": "javier@correo.cl",
            "avisos_correo": "on", "avisos_whatsapp": "on"})
        self.assertEqual(r.status_code, 302)
        est = Estudiante.objects.get(rut="22222222-2")
        f = Familiar.todos.get(estudiante=est, apoderado="TITULAR")
        self.assertEqual((f.email, f.avisos_correo, f.avisos_whatsapp), ("javier@correo.cl", True, True))
        self.assertEqual(f.avisos_autorizado, timezone.localdate())
        pares, _ = avisos.destinatarios(est, self.config, ["CORREO", "WHATSAPP"])
        self.assertEqual({d for _, _, d in pares}, {"javier@correo.cl", "56987654321"})

    def test_matricula_exige_correo_si_autoriza(self):
        self.client.force_login(self.utp)
        r = self.client.post(reverse("estudiante_crear"), {
            "rut": "22222222-2", "nombres": "Tomás", "apellido_paterno": "Álvarez", "curso": self.curso.pk,
            "activo": "on", "apoderado_nombre": "Javier", "avisos_correo": "on"})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Falta el correo del apoderado")

    @override_settings(MODO_DEMO=True)
    def test_demo_envia_solo_a_destinos_de_prueba(self):
        otro = Familiar.todos.create(estudiante=self.est_b, nombre="Otro", parentesco="PADRE", apoderado="TITULAR",
                                     email="ficticio@ejemplo.cl", avisos_correo=True)
        aviso = AvisoManual.objects.create(titulo="Prueba", mensaje="Hola", whatsapp=False)
        with mock.patch.dict(os.environ, {**CON_CLAVES, "AVISOS_DEMO_DESTINOS": "MARIA@ejemplo.cl, +56 9 1111 1111"}), \
                mock.patch("urllib.request.urlopen", return_value=respuesta({"messageId": "x"})) as url:
            avisos.enviar_aviso_manual(aviso)
        self.assertEqual(url.call_count, 1)
        self.assertEqual(EnvioAviso.todos.get(familiar=self.apoderado).estado, "ENVIADO")
        self.assertEqual(EnvioAviso.todos.get(familiar=otro).estado, "SIMULADO")


class RemitenteInstitucionalTests(BaseAvisos):
    def test_prioridad_establecimiento_sostenedor_general(self):
        from .models import Sostenedor
        with mock.patch.dict(os.environ, {"AVISOS_CORREO_REMITENTE": "general@pupitre.cl"}):
            self.assertEqual(self.config.correo_remitente(), "general@pupitre.cl")
            slep = Sostenedor.objects.create(nombre="SLEP Prueba", es_slep=True, avisos_remitente="avisos@slep.cl")
            Establecimiento.objects.filter(pk=self.est_obj.pk).update(sostenedor=slep)
            config = ConfiguracionAvisos.todos.get(pk=self.config.pk)
            self.assertEqual(config.correo_remitente(), "avisos@slep.cl")
            config.remitente = "escuela@slep.cl"
            self.assertEqual(config.correo_remitente(), "escuela@slep.cl")

    @override_settings(MODO_DEMO=False)
    def test_envio_sale_desde_el_remitente_del_establecimiento(self):
        ConfiguracionAvisos.todos.filter(pk=self.config.pk).update(remitente="inspectoria@escuela.cl")
        aviso = AvisoManual.objects.create(titulo="Prueba", mensaje="Hola", whatsapp=False)
        llamadas = []

        def falso(pedido, timeout=None):
            llamadas.append(json.loads(pedido.data))
            return respuesta({"messageId": "x"})
        with mock.patch.dict(os.environ, CON_CLAVES), mock.patch("urllib.request.urlopen", side_effect=falso):
            avisos.enviar_aviso_manual(aviso)
        self.assertEqual(llamadas[0]["sender"]["email"], "inspectoria@escuela.cl")

    def test_superadmin_guarda_remitentes(self):
        from .models import Sostenedor
        slep = Sostenedor.objects.create(nombre="SLEP Prueba")
        admin = User.objects.create_user("super2", password="x")
        Perfil.objects.create(usuario=admin, rol=Perfil.Rol.SUPERADMIN)
        self.client.force_login(admin)
        r = self.client.post(reverse("plataforma_avisos"), {"accion": "remitentes", f"sost_{slep.pk}": "Avisos@SLEP.cl",
                                                             f"est_{self.est_obj.pk}": "no-es-correo"})
        self.assertRedirects(r, reverse("plataforma_avisos"))
        slep.refresh_from_db()
        self.assertEqual(slep.avisos_remitente, "avisos@slep.cl")
        self.assertEqual(ConfiguracionAvisos.todos.get(pk=self.config.pk).remitente, "")
