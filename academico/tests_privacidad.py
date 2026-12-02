"""Pruebas de protección de datos (Ley 21.719): bitácora, ingreso seguro, verificación en dos pasos, derechos,
incidentes, consentimientos, conservación, portabilidad, documentos y respaldos cifrados."""
import datetime
import tempfile
from io import BytesIO
from pathlib import Path

from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook

from . import seguridad
from .modelos_privacidad import Consentimiento, Incidente, RegistroAcceso, SolicitudDerecho
from .models import Entrevista, Establecimiento, Estudiante, Perfil, RedApoyo
from .tests import BaseDatos

A = RegistroAcceso.Accion


class BitacoraTests(BaseDatos):
    def test_registra_ingreso_fallos_consultas_y_descargas(self):
        self.client.post(reverse("login"), {"username": "director", "password": "mala"})
        self.assertTrue(RegistroAcceso.objects.filter(accion=A.INGRESO_FALLIDO, usuario_nombre="director").exists())
        self.client.post(reverse("login"), {"username": "director", "password": "clave-segura-123"})
        self.assertTrue(RegistroAcceso.objects.filter(accion=A.INGRESO, usuario=self.director).exists())
        self.client.get(reverse("estudiante_detalle", args=[self.est.pk]))
        ver = RegistroAcceso.objects.filter(accion=A.VER, estudiante=self.est).first()
        self.assertIsNotNone(ver)
        self.assertEqual(ver.categoria, "Ficha de estudiante")
        self.client.get(reverse("informe_final_pdf", args=[self.curso.pk]))
        self.assertTrue(RegistroAcceso.objects.filter(accion=A.EXPORTAR, usuario=self.director).exists())
        # Las páginas sin datos personales no llenan la bitácora
        antes = RegistroAcceso.objects.count()
        self.client.get(reverse("inicio"))
        self.assertEqual(RegistroAcceso.objects.count(), antes)

    def test_acceso_denegado_y_cambios(self):
        self.client.force_login(self.profe_mat)
        self.client.get(reverse("estudiante_detalle", args=[self.est_b.pk]))
        self.assertTrue(RegistroAcceso.objects.filter(accion=A.DENEGADO, usuario=self.profe_mat,
                                                      estudiante=self.est_b).exists())
        self.client.post(reverse("anotacion_crear", args=[self.est.pk]),
                         {"tipo": "POSITIVA", "gravedad": "", "descripcion": "Ayuda a sus compañeros",
                          "fecha": "2026-05-04", "asignatura": self.mat.asignatura_id})
        self.assertTrue(RegistroAcceso.objects.filter(usuario=self.profe_mat, estudiante=self.est,
                                                      accion__in=[A.CREAR, A.EDITAR]).exists())

    def test_bitacora_solo_para_direccion_y_exporta(self):
        self.client.force_login(self.profe_mat)
        self.assertEqual(self.client.get(reverse("bitacora")).status_code, 403)
        self.client.force_login(self.director)
        self.client.get(reverse("estudiante_detalle", args=[self.est.pk]))
        r = self.client.get(reverse("bitacora") + "?estudiante=Pérez")
        self.assertContains(r, "Ficha de estudiante")
        r = self.client.get(reverse("bitacora") + "?formato=xlsx")
        hoja = load_workbook(BytesIO(r.content)).active
        self.assertEqual(hoja["A1"].value, "Fecha")
        self.assertGreater(hoja.max_row, 1)

    def test_alertas_de_accesos_inusuales(self):
        est = Establecimiento.objects.order_by("pk").first()
        ahora = timezone.now().replace(minute=5)
        alumnos = [Estudiante.objects.create(rut=f"{10000000 + i}-{_dv(10000000 + i)}", nombres="X",
                                             apellido_paterno=f"A{i}") for i in range(45)]
        RegistroAcceso.objects.bulk_create([
            RegistroAcceso(usuario_nombre="curioso", accion=A.VER, estudiante=a, establecimiento=est, fecha=ahora)
            for a in alumnos])
        alertas = seguridad.alertas_acceso(est)
        self.assertTrue(any("45 fichas" in a["titulo"] for a in alertas))


def _dv(n):
    from .rut import calcular_dv
    return calcular_dv(n)


class IngresoSeguroTests(BaseDatos):
    def test_bloqueo_tras_cinco_fallos(self):
        for _ in range(5):
            self.client.post(reverse("login"), {"username": "utp", "password": "x"})
        r = self.client.post(reverse("login"), {"username": "utp", "password": "clave-segura-123"})
        self.assertContains(r, "Demasiados intentos")
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertTrue(RegistroAcceso.objects.filter(accion=A.BLOQUEO, usuario_nombre="utp").exists())
        # Mientras está bloqueada no se vuelve a probar la contraseña
        self.assertEqual(RegistroAcceso.objects.filter(accion=A.INGRESO_FALLIDO, usuario_nombre="utp").count(), 5)
        # Otra cuenta no queda bloqueada
        r = self.client.post(reverse("login"), {"username": "director", "password": "clave-segura-123"})
        self.assertEqual(r.status_code, 302)

    def test_sesion_por_inactividad_y_enlace_privacidad(self):
        from django.conf import settings
        self.assertEqual(settings.SESSION_COOKIE_AGE, 30 * 60)
        self.assertTrue(settings.SESSION_SAVE_EVERY_REQUEST)
        r = self.client.get(reverse("login"))
        self.assertContains(r, reverse("privacidad"))
        self.client.force_login(self.director)
        self.assertEqual(self.client.post(reverse("sesion_activa")).status_code, 200)


@override_settings(SEGUNDO_FACTOR=True)
class SegundoFactorTests(BaseDatos):
    def test_totp_rfc6238(self):
        # Vector de prueba del RFC 6238 (SHA-1, 8 dígitos → los últimos 6)
        secreto = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
        self.assertEqual(seguridad._codigo(secreto, 59 // 30), "287082")
        paso = seguridad.verificar_totp(secreto, "287082", ahora=59)
        self.assertEqual(paso, 1)
        self.assertIsNone(seguridad.verificar_totp(secreto, "287082", ultimo_paso=1, ahora=59))  # no se reutiliza

    def test_directivo_debe_configurar_y_luego_verificar(self):
        self.client.force_login(self.director)
        r = self.client.get(reverse("inicio"))
        self.assertRedirects(r, reverse("verificacion_configurar"), fetch_redirect_response=False)
        r = self.client.get(reverse("verificacion_configurar"))
        self.assertContains(r, "<svg")
        secreto = self.client.session["totp_nuevo"]
        r = self.client.post(reverse("verificacion_configurar"), {"codigo": seguridad.codigo_actual(secreto)})
        self.assertContains(r, "códigos de respaldo")
        codigos = r.context["codigos"]
        self.assertEqual(self.client.get(reverse("inicio")).status_code, 200)
        perfil = Perfil.objects.get(usuario=self.director)
        self.assertTrue(perfil.totp_activo)
        # Nuevo ingreso: pide el código; sirve un código de respaldo, una sola vez
        self.client.logout()
        self.client.force_login(self.director)
        self.assertEqual(self.client.get(reverse("inicio")).status_code, 302)
        r = self.client.post(reverse("verificacion"), {"codigo": "000000"})
        self.assertContains(r, "no es válido")
        r = self.client.post(reverse("verificacion"), {"codigo": codigos[0], "next": "/estudiantes/"})
        self.assertRedirects(r, "/estudiantes/", fetch_redirect_response=False)
        perfil.refresh_from_db()
        self.assertEqual(len(perfil.codigos_respaldo), 7)

    def test_profesor_no_obligado_y_establecimiento_puede_desactivar(self):
        self.client.force_login(self.profe_mat)
        self.assertEqual(self.client.get(reverse("inicio")).status_code, 200)
        Establecimiento.objects.update(exigir_segundo_factor=False)
        self.client.force_login(self.utp)
        self.assertEqual(self.client.get(reverse("inicio")).status_code, 200)

    def test_restablecer_verificacion_desde_cuentas(self):
        perfil = Perfil.objects.get(usuario=self.utp)
        perfil.totp_secreto, perfil.totp_activo = seguridad.nuevo_secreto(), True
        perfil.save()
        from django.contrib.auth.models import User
        admin = User.objects.create_user("admin", password="x")
        Perfil.objects.create(usuario=admin, rol=Perfil.Rol.ADMIN)
        Establecimiento.objects.update(exigir_segundo_factor=False)
        self.client.force_login(admin)
        r = self.client.post(reverse("cuenta_verificacion", args=[self.utp.pk]))
        self.assertEqual(r.status_code, 302)
        perfil.refresh_from_db()
        self.assertFalse(perfil.totp_activo)


class DerechosTests(BaseDatos):
    def test_formulario_publico_y_bandeja(self):
        est = Establecimiento.objects.order_by("pk").first()
        r = self.client.get(reverse("privacidad"))
        self.assertContains(r, "Política de privacidad")
        self.assertContains(r, "Necesidades educativas especiales")
        datos = {"e": est.pk, "tipo": "ACCESO", "nombre": "María Pérez", "rut": "9.876.543-3",
                 "relacion": "APODERADO", "email": "maria@example.com", "estudiante_rut": "12.345.678-5",
                 "detalle": "Quiero saber qué datos tienen de mi hija.", "declaracion": "on"}
        r = self.client.post(reverse("privacidad_solicitud"), datos)
        self.assertContains(r, "Solicitud recibida")
        s = SolicitudDerecho.objects.get()
        self.assertEqual(s.estudiante, self.est)
        self.assertEqual(s.vence, timezone.localdate() + datetime.timedelta(days=30))
        # Campo trampa: no se guarda
        self.client.post(reverse("privacidad_solicitud"), {**datos, "sitio": "spam"})
        self.assertEqual(SolicitudDerecho.objects.count(), 1)
        # Dirección la ve y la responde
        self.client.force_login(self.director)
        self.assertContains(self.client.get(reverse("solicitudes_derechos")), "María Pérez")
        r = self.client.post(reverse("solicitud_derecho", args=[s.pk]),
                             {"estado": "ACOGIDA", "identidad_verificada": "on", "respuesta": "Se envió la planilla."})
        s.refresh_from_db()
        self.assertEqual(s.respondida_por, self.director)
        self.assertIsNotNone(s.respondida)

    def test_portabilidad_descarga_todos_los_datos(self):
        RedApoyo.objects.create(estudiante=self.est, institucion="OPD", programa="Programa de prevención")
        self.client.force_login(self.profe_mat)
        self.assertEqual(self.client.get(reverse("datos_estudiante", args=[self.est.pk])).status_code, 403)
        self.client.force_login(self.director)
        r = self.client.get(reverse("datos_estudiante", args=[self.est.pk]))
        libro = load_workbook(BytesIO(r.content))
        self.assertIn("Ficha", libro.sheetnames)
        self.assertTrue(any("alificaci" in n for n in libro.sheetnames))
        valores = [c.value for c in libro["Ficha"]["B"]]
        self.assertIn("12345678-5", valores)


class IncidentesYConsentimientosTests(BaseDatos):
    def test_registrar_incidente_y_aviso(self):
        self.client.force_login(self.director)
        r = self.client.post(reverse("incidente_nuevo"), {
            "detectado": "2026-11-30T10:00", "tipo": "DIVULGACION", "descripcion": "Planilla enviada al curso equivocado",
            "titulares_afectados": 30, "datos_menores": "on", "riesgo": "ALTO", "estado": "ABIERTO"})
        self.assertRedirects(r, reverse("incidentes"), fetch_redirect_response=False)
        i = Incidente.objects.get()
        self.assertTrue(i.pendiente_comunicar)
        from .privacidad import avisos
        self.assertTrue(any("sin comunicar" in a[2] for a in avisos(self.director, Establecimiento.objects.first())))
        self.assertEqual(self.client.get(reverse("proteccion_datos")).status_code, 200)

    def test_consentimientos(self):
        self.client.force_login(self.utp)
        r = self.client.post(reverse("consentimientos", args=[self.est.pk]), {
            "tipo": "IMAGEN", "otorgado": "on", "fecha": "2026-03-01", "otorgado_por": "María Pérez"})
        self.assertRedirects(r, reverse("consentimientos", args=[self.est.pk]), fetch_redirect_response=False)
        c = Consentimiento.objects.get()
        self.assertTrue(c.vigente)
        self.client.post(reverse("consentimientos", args=[self.est.pk]), {"revocar": c.pk})
        c.refresh_from_db()
        self.assertFalse(c.vigente)
        self.client.force_login(self.profe_mat)
        self.assertEqual(self.client.post(reverse("consentimientos", args=[self.est.pk]),
                                          {"tipo": "LOGROS", "fecha": "2026-03-01", "otorgado_por": "x"}).status_code, 403)


class ConservacionTests(BaseDatos):
    def test_anonimiza_retirados_vencidos_y_conserva_notas(self):
        e = Estudiante.objects.create(rut=f"15555555-{_dv(15555555)}", nombres="Rosa",
                                      apellido_paterno="Díaz", activo=False, direccion="Calle 1", telefono="912345678",
                                      pie_diagnostico="TEA", fecha_retiro=timezone.localdate() - datetime.timedelta(days=365 * 6))
        Entrevista.objects.create(estudiante=e, motivo="Seguimiento")
        RedApoyo.objects.create(estudiante=e, institucion="CESFAM")
        Consentimiento.objects.create(estudiante=e, tipo="IMAGEN", otorgado=True, otorgado_por="Apoderada")
        reciente = Estudiante.objects.create(rut=f"16666666-{_dv(16666666)}", nombres="Leo", apellido_paterno="Ruiz",
                                             activo=False, direccion="Calle 2", fecha_retiro=timezone.localdate())
        self.client.force_login(self.director)
        r = self.client.get(reverse("proteccion_conservacion"))
        self.assertContains(r, "Rosa")
        self.assertNotContains(r, "Leo Ruiz")
        self.client.post(reverse("proteccion_conservacion"))
        e.refresh_from_db()
        reciente.refresh_from_db()
        self.assertEqual(e.direccion, "")
        self.assertEqual(e.pie_diagnostico, "")
        self.assertEqual(e.rut, f"15555555-{_dv(15555555)}")
        self.assertIsNotNone(e.anonimizado_en)
        self.assertFalse(e.consentimientos.exists())
        self.assertFalse(e.entrevistas.exists())
        self.assertFalse(e.redes_apoyo.exists())
        self.assertEqual(reciente.direccion, "Calle 2")

    def test_documentos_word(self):
        from docx import Document
        self.client.force_login(self.director)
        for clave in ("contrato-encargo", "evaluacion-impacto", "protocolo-incidentes", "politica-privacidad"):
            r = self.client.get(reverse("proteccion_documento", args=[clave]))
            self.assertEqual(r.status_code, 200, clave)
            texto = "\n".join(p.text for p in Document(BytesIO(r.content)).paragraphs)
            self.assertIn("Ley 21.719", texto)
        self.assertEqual(self.client.get(reverse("proteccion_documento", args=["otro"])).status_code, 404)


class RespaldoCifradoTests(BaseDatos):
    def test_respaldo_cifrado_y_restauracion(self):
        import sqlite3
        import zipfile
        from . import respaldos

        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            base = tmp / "base.sqlite3"
            con = sqlite3.connect(base)
            con.execute("create table academico_estudiante (id integer)")
            con.execute("insert into academico_estudiante values (7)")
            con.commit()
            con.close()
            with override_settings(DATOS_DIR=tmp / "datos", RESPALDOS_DIR=tmp / "respaldos"), \
                    _base_falsa(base):
                r, _ = respaldos.crear("prueba")
                with zipfile.ZipFile(r.ruta) as z:
                    self.assertIn(respaldos.NOMBRE_CIFRADO, z.namelist())
                    self.assertNotIn(b"SQLite format", z.read(respaldos.NOMBRE_CIFRADO)[:100])
                destino = tmp / "x"
                destino.mkdir()
                sacado = respaldos._extraer(r.ruta, destino)
                self.assertTrue(sacado.read_bytes().startswith(b"SQLite format"))
                from cryptography.fernet import Fernet
                with self.assertRaises(respaldos.ErrorRespaldo):
                    respaldos._extraer(r.ruta, destino, clave=Fernet.generate_key().decode())


class _base_falsa:
    def __init__(self, ruta):
        from unittest import mock
        from . import respaldos
        self.parches = [mock.patch.object(respaldos, "ruta_base", return_value=ruta),
                        mock.patch.object(respaldos, "usa_sqlite", return_value=True),
                        mock.patch.object(respaldos, "_configuracion", return_value=("", 30))]

    def __enter__(self):
        for p in self.parches:
            p.start()

    def __exit__(self, *a):
        for p in self.parches:
            p.stop()

