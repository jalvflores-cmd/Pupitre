from io import StringIO
from unittest import mock
from decimal import Decimal
from io import BytesIO

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from openpyxl import Workbook, load_workbook

from . import importacion
from .calculos import promedio_ponderado, redondear, situacion_final
from .models import (
    Anotacion, Asignatura, AsignaturaCurso, Calificacion, Curso, Estudiante, Evaluacion, InformeAvancePIE, Nivel, Perfil,
)
from .rut import calcular_dv, formatear_rut, normalizar_rut, rut_es_valido


def xlsx(filas, nombre="archivo.xlsx"):
    libro = Workbook()
    hoja = libro.active
    for fila in filas:
        hoja.append(fila)
    salida = BytesIO()
    libro.save(salida)
    return SimpleUploadedFile(nombre, salida.getvalue())


class RutTests(TestCase):
    def test_validacion(self):
        self.assertTrue(rut_es_valido("12.345.678-5"))
        self.assertTrue(rut_es_valido("123456785"))
        self.assertFalse(rut_es_valido("12.345.678-9"))
        self.assertFalse(rut_es_valido("abc"))
        self.assertEqual(calcular_dv(23040237), "K")
        self.assertTrue(rut_es_valido("23.040.237-k"))

    def test_formatos(self):
        self.assertEqual(normalizar_rut("12.345.678-5"), "12345678-5")
        self.assertEqual(formatear_rut("123456785"), "12.345.678-5")


class CalculosTests(TestCase):
    def test_redondeo_chileno(self):
        self.assertEqual(redondear(Decimal("3.95")), Decimal("4.0"))
        self.assertEqual(redondear(Decimal("3.94")), Decimal("3.9"))

    def test_ponderado(self):
        self.assertEqual(promedio_ponderado([(Decimal("4.0"), 30), (Decimal("6.0"), 70)]), Decimal("5.4"))
        self.assertIsNone(promedio_ponderado([]))

    def test_situacion_final(self):
        uno = [object()]
        self.assertEqual(situacion_final(Decimal("5.0"), []), "Promovido(a)")
        self.assertEqual(situacion_final(Decimal("4.5"), uno), "Promovido(a)")
        self.assertEqual(situacion_final(Decimal("4.4"), uno), "Reprobado(a)")
        self.assertEqual(situacion_final(Decimal("5.0"), uno * 2), "Promovido(a)")
        self.assertEqual(situacion_final(Decimal("6.0"), uno * 3), "Reprobado(a)")


class BaseDatos(TestCase):
    @classmethod
    def setUpTestData(cls):
        def usuario(nombre, rol):
            u = User.objects.create_user(nombre, password="clave-segura-123")
            Perfil.objects.create(usuario=u, rol=rol)
            return u

        cls.director = usuario("director", Perfil.Rol.DIRECTOR)
        cls.utp = usuario("utp", Perfil.Rol.UTP)
        cls.profe_mat = usuario("mate", Perfil.Rol.PROFESOR)
        cls.profe_len = usuario("lenguaje", Perfil.Rol.PROFESOR)
        nivel = Nivel.objects.create(nombre="5° Básico", orden=5)
        cls.curso = Curso.objects.create(nivel=nivel, letra="A", anio=2026, profesor_jefe=cls.profe_len)
        cls.otro_curso = Curso.objects.create(nivel=nivel, letra="B", anio=2026)
        cls.mat = AsignaturaCurso.objects.create(curso=cls.curso, asignatura=Asignatura.objects.create(nombre="Matemática"),
                                                 profesor=cls.profe_mat)
        cls.len = AsignaturaCurso.objects.create(curso=cls.curso, asignatura=Asignatura.objects.create(nombre="Lenguaje"),
                                                 profesor=cls.profe_len)
        cls.est = Estudiante.objects.create(rut="12.345.678-5", nombres="Ana", apellido_paterno="Pérez", curso=cls.curso)
        cls.est_b = Estudiante.objects.create(rut="11.111.111-1", nombres="Luis", apellido_paterno="Soto",
                                              curso=cls.otro_curso)
        ev = Evaluacion.objects.create(asignatura_curso=cls.mat, nombre="Prueba 1", semestre=1)
        Calificacion.objects.create(evaluacion=ev, estudiante=cls.est, nota=Decimal("6.0"))
        cls.ev = ev


class PermisosTests(BaseDatos):
    def test_director_y_utp_ven_todo(self):
        for u in (self.director, self.utp):
            self.client.force_login(u)
            self.assertEqual(self.client.get(reverse("libro_notas", args=[self.mat.pk])).status_code, 200)
            self.assertEqual(self.client.get(reverse("estudiante_detalle", args=[self.est_b.pk])).status_code, 200)
            self.assertEqual(self.client.get(reverse("acta_final_pdf", args=[self.curso.pk])).status_code, 200)
            self.assertEqual(self.client.get("/admin/").status_code, 200)

    def test_profesor_solo_su_asignatura(self):
        self.client.force_login(self.profe_mat)
        self.assertEqual(self.client.get(reverse("libro_notas", args=[self.mat.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("libro_notas", args=[self.len.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("estudiante_detalle", args=[self.est_b.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("informe_final_pdf", args=[self.curso.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("estudiante_crear")).status_code, 403)
        self.assertEqual(self.client.get("/admin/").status_code, 302)
        r = self.client.get(reverse("cursos") + "?anio=2026")
        self.assertContains(r, "5° Básico A")
        self.assertNotContains(r, "5° Básico B")

    def test_profesor_jefe_ve_pero_no_edita_otras_asignaturas(self):
        self.client.force_login(self.profe_len)
        r = self.client.get(reverse("libro_notas", args=[self.mat.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertNotContains(r, 'name="n_')
        r = self.client.post(reverse("libro_notas", args=[self.mat.pk]), {f"n_{self.est.pk}_{self.ev.pk}": "2,0"})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.client.get(reverse("informe_final_pdf", args=[self.curso.pk])).status_code, 200)

    def test_detalle_estudiante_oculta_otras_asignaturas(self):
        self.client.force_login(self.profe_mat)
        r = self.client.get(reverse("estudiante_detalle", args=[self.est.pk]))
        self.assertContains(r, "Matemática")
        self.assertNotContains(r, ">Lenguaje<")


class NotasTests(BaseDatos):
    def test_guardar_notas_desde_grilla(self):
        self.client.force_login(self.profe_mat)
        campo = f"n_{self.est.pk}_{self.ev.pk}"
        self.client.post(reverse("libro_notas", args=[self.mat.pk]), {campo: "5,5"})
        self.assertEqual(Calificacion.objects.get(evaluacion=self.ev, estudiante=self.est).nota, Decimal("5.5"))
        self.client.post(reverse("libro_notas", args=[self.mat.pk]), {campo: "8"})  # inválida: no cambia
        self.assertEqual(Calificacion.objects.get(evaluacion=self.ev, estudiante=self.est).nota, Decimal("5.5"))
        self.client.post(reverse("libro_notas", args=[self.mat.pk]), {campo: ""})  # vacío: borra
        self.assertFalse(Calificacion.objects.filter(evaluacion=self.ev, estudiante=self.est).exists())

    def test_leer_nota(self):
        self.assertEqual(importacion.leer_nota("5,5"), Decimal("5.5"))
        self.assertEqual(importacion.leer_nota(55), Decimal("5.5"))
        self.assertEqual(importacion.leer_nota(7), Decimal("7.0"))
        self.assertIsNone(importacion.leer_nota(""))
        with self.assertRaises(ValueError):
            importacion.leer_nota("0.5")


class ImportacionTests(BaseDatos):
    def test_importar_estudiantes_crea_y_actualiza(self):
        archivo = xlsx([
            ["RUT", "Nombres", "Apellido paterno", "Apellido materno", "Nivel", "Letra", "Año", "Teléfono apoderado"],
            ["12.345.678-5", "Ana María", "Pérez", "Soto", "5° Básico", "A", 2026, "+56911112222"],
            ["9.876.543-3", "Pedro", "Rojas", "", "6° Básico", "A", 2026, ""],
        ])
        self.client.force_login(self.utp)
        self.client.post(reverse("importar_estudiantes"), {"archivo": archivo})
        self.assertEqual(Estudiante.objects.get(rut="12345678-5").nombres, "Ana María")
        pedro = Estudiante.objects.get(rut="9876543-3")
        self.assertEqual(str(pedro.curso.nivel), "6° Básico")

    def test_importar_estudiantes_con_error_no_guarda_nada(self):
        archivo = xlsx([["RUT", "Nombres", "Apellido paterno"], ["9.876.543-3", "Pedro", "Rojas"],
                        ["12.345.678-0", "Malo", "Rut"]])
        self.client.force_login(self.utp)
        r = self.client.post(reverse("importar_estudiantes"), {"archivo": archivo}, follow=True)
        self.assertContains(r, "no válido")
        self.assertFalse(Estudiante.objects.filter(rut="9876543-3").exists())

    def test_profesor_no_importa_estudiantes(self):
        self.client.force_login(self.profe_mat)
        r = self.client.post(reverse("importar_estudiantes"), {"archivo": xlsx([["RUT"]])})
        self.assertEqual(r.status_code, 403)

    def test_plantilla_de_notas_ida_y_vuelta(self):
        self.client.force_login(self.utp)  # Importar Excel: solo UTP
        r = self.client.get(reverse("plantilla_notas", args=["notas", self.mat.pk]))
        libro = load_workbook(BytesIO(r.content))
        hoja = libro.worksheets[0]
        self.assertEqual(hoja.cell(1, 3).value, "Prueba 1")
        self.assertEqual(hoja.cell(4, 1).value, "12.345.678-5")
        hoja.cell(4, 3, 4.5)
        hoja.cell(1, 4, "Prueba 2")
        hoja.cell(2, 4, 2)
        hoja.cell(3, 4, 1)
        hoja.cell(4, 4, "6,8")
        salida = BytesIO()
        libro.save(salida)
        r = self.client.post(reverse("importar_notas", args=[self.mat.pk]),
                             {"archivo": SimpleUploadedFile("n.xlsx", salida.getvalue())})
        self.assertEqual(Calificacion.objects.get(evaluacion=self.ev, estudiante=self.est).nota, Decimal("4.5"))
        nueva = Evaluacion.objects.get(asignatura_curso=self.mat, nombre="Prueba 2")
        self.assertEqual(nueva.semestre, 2)
        self.assertEqual(Calificacion.objects.get(evaluacion=nueva).nota, Decimal("6.8"))

    def test_importar_notas_de_estudiante_ajeno_falla(self):
        self.client.force_login(self.utp)
        archivo = xlsx([["RUT", "Estudiante", "Prueba 1"], ["Semestre", "", 1], ["Ponderación", "", 1],
                        ["11.111.111-1", "Luis", 7]])
        r = self.client.post(reverse("importar_notas", args=[self.mat.pk]), {"archivo": archivo}, follow=True)
        self.assertContains(r, "no corresponde a un estudiante del curso")

    def test_importar_anotaciones(self):
        self.assertEqual(self.client.get(reverse("importar")).status_code, 302)  # sin sesión
        self.client.force_login(self.profe_mat)
        self.assertEqual(self.client.get(reverse("importar")).status_code, 403)  # Importar Excel: solo UTP
        self.client.force_login(self.utp)
        archivo = xlsx([["RUT", "Fecha", "Tipo", "Gravedad", "Asignatura", "Descripción"],
                        ["12.345.678-5", "20-05-2026", "Negativa", "Leve", "Matemática", "Interrumpe la clase"],
                        ["12.345.678-5", "21-05-2026", "positiva", "", "", "Ayuda a sus compañeros"]])
        self.client.post(reverse("importar_anotaciones"), {"archivo": archivo})
        self.assertEqual(Anotacion.objects.filter(estudiante=self.est).count(), 2)
        self.assertEqual(Anotacion.objects.get(tipo="NEGATIVA").gravedad, "LEVE")


class ExportacionTests(BaseDatos):
    def test_informes(self):
        self.client.force_login(self.director)
        for nombre, tipo in [("informe_notas_pdf", "application/pdf"), ("informe_final_pdf", "application/pdf"),
                             ("acta_final_pdf", "application/pdf"), ("informe_final_excel", "spreadsheetml")]:
            r = self.client.get(reverse(nombre, args=[self.curso.pk]))
            self.assertEqual(r.status_code, 200, nombre)
            self.assertIn(tipo, r["Content-Type"])
        r = self.client.get(reverse("informe_final_excel", args=[self.curso.pk]))
        hoja = load_workbook(BytesIO(r.content)).worksheets[0]
        self.assertEqual(hoja.cell(6, 3).value, "Pérez, Ana")
        self.assertEqual(hoja.cell(5, 5).value, "Matemática")
        self.assertEqual(hoja.cell(6, 5).value, 6.0)

    def test_anotacion_desde_ficha(self):
        self.client.force_login(self.profe_mat)
        self.client.post(reverse("anotacion_crear", args=[self.est.pk]),
                         {"fecha": "2026-05-01", "tipo": "POSITIVA", "descripcion": "Excelente trabajo"})
        a = Anotacion.objects.get()
        self.assertEqual(a.autor, self.profe_mat)


class SolicitudCambioTests(BaseDatos):
    def datos(self, **cambios):
        base = {"rut": "12.345.678-5", "nombres": "Ana", "apellido_paterno": "Pérez", "motivo": "Corrección"}
        base.update(cambios)
        return base

    def test_profesor_jefe_solicita_y_no_se_aplica_hasta_aprobar(self):
        from .models import SolicitudCambio
        self.client.force_login(self.profe_len)  # jefe del 5° A
        self.client.post(reverse("solicitud_crear", args=[self.est.pk]),
                         self.datos(nombres="Ana María", direccion="Los Aromos 12"))
        self.est.refresh_from_db()
        self.assertEqual(self.est.nombres, "Ana")
        s = SolicitudCambio.objects.get()
        self.assertEqual(set(s.cambios), {"nombres", "direccion"})
        self.assertEqual(s.cambios["nombres"], {"antes": "Ana", "despues": "Ana María"})
        # El profesor jefe no puede aprobar su propia solicitud
        self.assertEqual(self.client.post(reverse("solicitud_resolver", args=[s.pk]), {"accion": "aprobar"}).status_code, 403)
        self.client.force_login(self.utp)
        self.client.post(reverse("solicitud_resolver", args=[s.pk]), {"accion": "aprobar"})
        self.est.refresh_from_db()
        self.assertEqual((self.est.nombres, self.est.direccion), ("Ana María", "Los Aromos 12"))
        s.refresh_from_db()
        self.assertEqual((s.estado, s.revisor), ("APROBADA", self.utp))

    def test_rechazo_no_cambia_datos(self):
        from .models import SolicitudCambio
        self.client.force_login(self.profe_len)
        self.client.post(reverse("solicitud_crear", args=[self.est.pk]), self.datos(nombres="Otra"))
        s = SolicitudCambio.objects.get()
        self.client.force_login(self.director)
        self.client.post(reverse("solicitud_resolver", args=[s.pk]), {"accion": "rechazar", "comentario": "No corresponde"})
        self.est.refresh_from_db()
        self.assertEqual(self.est.nombres, "Ana")
        s.refresh_from_db()
        self.assertEqual((s.estado, s.comentario_revision), ("RECHAZADA", "No corresponde"))

    def test_solo_profesor_jefe_puede_solicitar(self):
        self.client.force_login(self.profe_mat)  # no es jefe del curso
        self.assertEqual(self.client.get(reverse("solicitud_crear", args=[self.est.pk])).status_code, 403)
        self.client.force_login(self.profe_len)
        self.assertEqual(self.client.get(reverse("estudiante_editar", args=[self.est.pk])).status_code, 403)
        r = self.client.get(reverse("estudiante_detalle", args=[self.est.pk]))
        self.assertContains(r, "Solicitar modificación")

    def test_rut_invalido_no_genera_solicitud(self):
        from .models import SolicitudCambio
        self.client.force_login(self.profe_len)
        self.client.post(reverse("solicitud_crear", args=[self.est.pk]), self.datos(rut="12.345.678-0"))
        self.assertFalse(SolicitudCambio.objects.exists())


class RolesAdicionalesTests(BaseDatos):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        def usuario(nombre, rol):
            u = User.objects.create_user(nombre, password="clave-segura-123")
            Perfil.objects.create(usuario=u, rol=rol)
            return u
        cls.sostenedor = usuario("sostenedor", Perfil.Rol.SOSTENEDOR)
        cls.inspector = usuario("inspector", Perfil.Rol.INSPECTOR)
        cls.convivencia = usuario("convivencia", Perfil.Rol.CONVIVENCIA)

    def test_sostenedor_ve_todo_sin_modificar(self):
        self.client.force_login(self.sostenedor)
        r = self.client.get(reverse("libro_notas", args=[self.mat.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertNotContains(r, 'name="n_')
        self.assertEqual(self.client.get(reverse("estudiante_detalle", args=[self.est_b.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("acta_final_pdf", args=[self.curso.pk])).status_code, 200)
        self.assertEqual(self.client.post(reverse("libro_notas", args=[self.mat.pk]),
                                          {f"n_{self.est.pk}_{self.ev.pk}": "2,0"}).status_code, 403)
        self.assertEqual(self.client.post(reverse("anotacion_crear", args=[self.est.pk]),
                                          {"fecha": "2026-05-01", "tipo": "POSITIVA", "descripcion": "x"}).status_code, 403)
        self.assertEqual(self.client.get(reverse("estudiante_editar", args=[self.est.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("solicitud_crear", args=[self.est.pk])).status_code, 403)
        self.assertEqual(self.client.get("/admin/").status_code, 302)

    def test_convivencia_e_inspector(self):
        for u in (self.inspector, self.convivencia):
            self.client.force_login(u)
            # Inspectoría ve notas de todos los cursos, sin editarlas; Convivencia no ve notas ni libro de clases
            r = self.client.get(reverse("libro_notas", args=[self.mat.pk]))
            if u == self.inspector:
                self.assertEqual(r.status_code, 200)
                self.assertNotContains(r, 'name="n_')
            else:
                self.assertEqual(r.status_code, 403)
                self.assertNotContains(self.client.get(reverse("inicio")), 'href="/libro/"')
            # Anotan en cualquier curso
            self.client.post(reverse("anotacion_crear", args=[self.est_b.pk]),
                             {"fecha": "2026-05-01", "tipo": "NEGATIVA", "gravedad": "GRAVE", "descripcion": "Pelea"})
            # Editan contacto directo, pero no el nombre
            self.client.post(reverse("estudiante_contacto", args=[self.est_b.pk]),
                             {"apoderado_telefono": f"+56 9 {u.pk}"})
            self.est_b.refresh_from_db()
            self.assertEqual(self.est_b.apoderado_telefono, f"+56 9 {u.pk}")
            self.assertEqual(self.client.get(reverse("estudiante_editar", args=[self.est_b.pk])).status_code, 403)
            self.assertEqual(self.client.get(reverse("solicitud_crear", args=[self.est_b.pk])).status_code, 200)
        self.assertEqual(Anotacion.objects.filter(estudiante=self.est_b).count(), 2)
        # Pueden eliminar anotaciones de otros
        a = Anotacion.objects.filter(autor=self.inspector).get()
        self.client.post(reverse("anotacion_eliminar", args=[a.pk]))
        self.assertFalse(Anotacion.objects.filter(pk=a.pk).exists())

    def test_profesor_no_edita_contacto(self):
        self.client.force_login(self.profe_mat)
        self.assertEqual(self.client.get(reverse("estudiante_contacto", args=[self.est.pk])).status_code, 403)

    def test_comentarios(self):
        from .models import Comentario
        self.client.force_login(self.profe_mat)
        self.client.post(reverse("comentario_enviar"), {"texto": "Me gusta", "tipo": "SUGERENCIA", "pagina": "/cursos/"})
        self.client.post(reverse("comentario_enviar"), {"texto": "x", "pagina": "javascript:alert(1)"})
        self.assertEqual(Comentario.objects.count(), 2)
        self.assertEqual(Comentario.objects.get(texto="x").pagina, "")
        self.assertEqual(self.client.get(reverse("comentarios")).status_code, 403)
        self.client.force_login(self.director)
        self.assertContains(self.client.get(reverse("comentarios")), "Me gusta")


class FuncionariosTests(BaseDatos):
    def crear(self, **extra):
        from .models import Funcionario
        datos = {"rut": "12.345.678-5", "nombres": "Rosa", "apellido_paterno": "Díaz", "horas_contrato": Decimal("44"),
                 "cargo": "DOCENTE"}
        datos.update(extra)
        return Funcionario.objects.create(**datos)

    def test_distribucion_ley_20903(self):
        from .models import Establecimiento
        est = Establecimiento.objects.create(nombre="Escuela", alta_concentracion=True)
        f = self.crear(primer_ciclo=True)
        self.assertEqual(f.distribucion(est), (60, Decimal("26.40"), Decimal("17.60")))
        f.primer_ciclo = False
        self.assertEqual(f.distribucion(est), (65, Decimal("28.60"), Decimal("15.40")))
        est.alta_concentracion = False
        f.primer_ciclo = True
        self.assertEqual(f.distribucion(est)[0], 65)
        f.proporcion = "60"
        self.assertEqual(f.distribucion(est)[0], 60)
        f.proporcion, f.cargo = "AUTO", "ASISTENTE"
        self.assertEqual(f.distribucion(est), (None, None, None))

    def test_acceso(self):
        self.crear()
        self.client.force_login(self.director)
        r = self.client.get(reverse("funcionarios"))
        self.assertContains(r, "Rosa Díaz")
        self.assertContains(r, "28 h 36 min")
        self.assertEqual(self.client.get(reverse("funcionarios") + "?exportar=excel").status_code, 200)
        r = self.client.post(reverse("funcionario_crear"), {
            "rut": "9.876.543-3", "nombres": "Luis", "apellido_paterno": "Soto", "cargo": "DOCENTE",
            "tipo_contrato": "CONTRATA", "horas_contrato": "30", "proporcion": "AUTO", "activo": "on"})
        self.assertEqual(r.status_code, 302)
        self.client.post(reverse("prioritarios"), {"alta_concentracion": "on"})
        from .models import Establecimiento
        self.assertTrue(Establecimiento.actual().alta_concentracion)
        self.client.force_login(self.profe_mat)
        self.assertEqual(self.client.get(reverse("funcionarios")).status_code, 403)
        self.assertEqual(self.client.post(reverse("prioritarios"), {}).status_code, 403)


class DemoYListadoTests(BaseDatos):
    def test_datos_demo_no_pisa_cambios(self):
        from django.core.management import call_command
        from .models import Establecimiento
        Establecimiento.objects.order_by("pk").update(nombre="Escuela Gabriela Mistral", director="Nombre editado")
        call_command("datos_demo", stdout=StringIO())
        u = User.objects.get(username="director")
        u.perfil.rol = Perfil.Rol.UTP
        u.perfil.save()
        call_command("datos_demo", stdout=StringIO())
        self.assertEqual(Establecimiento.objects.order_by("pk").first().director, "Nombre editado")
        self.assertEqual(User.objects.get(username="director").perfil.rol, Perfil.Rol.UTP)

    def test_estudiantes_agrupados_por_curso(self):
        self.client.force_login(self.director)
        r = self.client.get(reverse("estudiantes"))
        html = r.content.decode()
        self.assertLess(html.index("5° Básico A"), html.index("5° Básico B"))
        self.assertLess(html.index("Pérez, Ana"), html.index("Soto, Luis"))


SIGE_HTML = """<!DOCTYPE html><html><head><title>.:SIGE:.</title></head><body><table>
<tr><td>Año</td><td>RBD</td><td>Cod Tipo Enseñanza</td><td>Cod Grado</td><td>Desc Grado</td><td>Letra Curso</td>
<td>Run</td><td>Dígito Ver.</td><td>Genero</td><td>Nombres</td><td>Apellido Paterno</td><td>Apellido Materno</td>
<td>Dirección</td><td>Comuna Residencia</td><td>Código Comuna Residencia</td><td>Email</td><td>Telefono</td>
<td>Celular</td><td>Fecha Nacimiento</td><td>Código Etnia</td><td>Fecha Incorporación Curso</td><td>Fecha Retiro</td>
<td>%Asistenca</td><td>Promedio Final</td></tr>
<tr><td>2026</td><td>3660</td><td>10</td><td>4</td><td>1er nivel de Transición (Pre-kinder)</td><td>A</td><td>22222222</td>
<td>2</td><td>F</td><td>MARÍA DE LOS ÁNGELES</td><td>PÉREZ</td><td>SOTO</td><td>CALLE UNO 123</td><td>CHILLÁN</td>
<td>16101</td><td></td><td></td><td>912345678</td><td>2021-05-11</td><td>0</td><td>2026-03-01</td><td>1900-01-01</td><td>0</td><td>0.0</td></tr>
<tr><td>2026</td><td>3660</td><td>110</td><td>5</td><td>5° básico</td><td>A</td><td>100502822</td>
<td>8</td><td>M</td><td>JUAN</td><td>ROJAS</td><td>DÍAZ</td><td></td><td>CHILLÁN VIEJO</td>
<td>16103</td><td></td><td></td><td></td><td>2015-02-01</td><td>0</td><td>2026-03-01</td><td>2026-04-30</td><td>91.5</td><td>5.8</td></tr>
</table></body></html>"""


class SigeYFormatosTests(BaseDatos):
    def subir(self, contenido, nombre, usuario=None):
        self.client.force_login(usuario or self.utp)
        return self.client.post(reverse("importar_estudiantes"),
                                {"archivo": SimpleUploadedFile(nombre, contenido)}, follow=True)

    def test_nomina_sige_tal_como_viene(self):
        r = self.subir(SIGE_HTML.encode("latin-1"), "nomina_excel.xls")
        self.assertContains(r, "Nómina SIGE reconocida")
        maria = Estudiante.objects.get(rut="22222222-2")
        self.assertEqual((maria.nombres, maria.apellido_paterno, maria.comuna), ("María de los Ángeles", "Pérez", "Chillán"))
        self.assertEqual((maria.genero, maria.celular, maria.codigo_comuna), ("F", "912345678", "16101"))
        self.assertEqual(maria.curso.nivel.nombre, "Pre-kínder")
        self.assertTrue(maria.activo)
        juan = Estudiante.objects.get(rut="100502822-8")  # IPE de 9 dígitos
        self.assertFalse(juan.activo)
        self.assertEqual((juan.porcentaje_asistencia, juan.promedio_sige), (Decimal("91.5"), Decimal("5.8")))
        self.assertEqual(juan.curso.nivel.nombre, "5° Básico")  # se reutiliza el nivel existente
        self.assertEqual(juan.curso.nivel.orden, 7)

    def test_rbd_de_otro_establecimiento(self):
        from .models import Establecimiento
        Establecimiento.objects.update(rbd="9999")
        r = self.subir(SIGE_HTML.encode("latin-1"), "nomina.xls")
        self.assertContains(r, "no corresponde a este establecimiento")
        self.assertFalse(Estudiante.objects.filter(rut="22222222-2").exists())

    def test_profesor_jefe_no_importa(self):
        # Importar Excel quedó solo para UTP (también para el profesor jefe)
        self.assertEqual(self.subir(SIGE_HTML.encode("latin-1"), "nomina.xls", self.profe_len).status_code, 403)
        self.assertEqual(self.subir(b"x", "a.csv", self.profe_mat).status_code, 403)

    def test_csv_y_docx(self):
        csv_txt = "RUT;Nombres;Apellido paterno;Nivel;Letra;Año\n9.876.543-3;Pedro;Rojas;6° Básico;A;2026\n"
        self.subir(csv_txt.encode("cp1252"), "lista.csv")
        self.assertTrue(Estudiante.objects.filter(rut="9876543-3").exists())
        import docx
        documento = docx.Document()
        tabla = documento.add_table(rows=2, cols=3)
        for i, v in enumerate(["RUT", "Nombres", "Apellido paterno"]):
            tabla.cell(0, i).text = v
        for i, v in enumerate(["7.654.321-6", "Rosa", "Vera"]):
            tabla.cell(1, i).text = v
        salida = BytesIO()
        documento.save(salida)
        self.subir(salida.getvalue(), "lista.docx")
        self.assertTrue(Estudiante.objects.filter(rut="7654321-6").exists())

    def test_certificado_y_acta(self):
        from .calculos import nota_en_palabras
        self.assertEqual(nota_en_palabras(Decimal("6.5")), "seis coma cinco")
        self.client.force_login(self.director)
        for nombre in ("informe_final_pdf", "acta_final_pdf", "informe_notas_pdf"):
            self.assertEqual(self.client.get(reverse(nombre, args=[self.curso.pk])).status_code, 200)


class TalleresYConceptosTests(BaseDatos):
    def test_religion_no_incide_en_promedio(self):
        from .calculos import resumen_curso
        rel = AsignaturaCurso.objects.create(curso=self.curso, profesor=self.profe_mat,
                                             asignatura=Asignatura.objects.create(nombre="Religión", incide_en_promedio=False))
        ev = Evaluacion.objects.create(asignatura_curso=rel, nombre="R1")
        Calificacion.objects.create(evaluacion=ev, estudiante=self.est, nota=Decimal("2.0"))
        _, _, resumenes = resumen_curso(self.curso)
        r = resumenes[0]
        self.assertEqual(r.promedio_general, Decimal("6.0"))  # solo Matemática
        self.assertEqual(r.situacion, "Promovido(a)")
        no_incide = [p for p in r.asignaturas if not p.incide]
        self.assertEqual([p.final for p in no_incide], [Decimal("2.0")])  # se califica con nota
        self.assertFalse(no_incide[0].con_concepto)

    def test_religion_segun_credo(self):
        from .calculos import resumen_curso
        from .models import Religion
        cat = AsignaturaCurso.objects.create(curso=self.curso, profesor=self.profe_mat, asignatura=Asignatura.objects.create(
            nombre="Religión Católica", incide_en_promedio=False, religion=Religion.CATOLICA))
        evg = AsignaturaCurso.objects.create(curso=self.curso, profesor=self.profe_mat, asignatura=Asignatura.objects.create(
            nombre="Religión Evangélica", incide_en_promedio=False, religion=Religion.EVANGELICA))
        self.est.religion = Religion.EVANGELICA
        self.est.save()
        Calificacion.objects.create(evaluacion=Evaluacion.objects.create(asignatura_curso=evg, nombre="E1"),
                                    estudiante=self.est, nota=Decimal("6.5"))
        self.assertTrue(self.est.cursa(evg.asignatura))
        self.assertFalse(self.est.cursa(cat.asignatura))
        _, _, resumenes = resumen_curso(self.curso)
        filas = {p.asignatura_curso.asignatura.nombre: p for p in resumenes[0].asignaturas}
        self.assertFalse(filas["Religión Católica"].aplica)
        self.assertEqual(filas["Religión Evangélica"].final, Decimal("6.5"))
        self.client.force_login(self.director)
        for nombre in ("informe_final_pdf", "acta_final_pdf", "informe_notas_pdf"):
            self.assertEqual(self.client.get(reverse(nombre, args=[self.curso.pk])).status_code, 200)
        self.client.force_login(self.profe_mat)
        r = self.client.get(reverse("libro_notas", args=[cat.pk]))
        self.assertNotContains(r, "Ana")

    def test_taller_con_nota_incide(self):
        from .calculos import resumen_curso
        taller = AsignaturaCurso.objects.create(curso=self.curso, profesor=self.profe_mat, asignatura=Asignatura.objects.create(
            nombre="Taller de Robótica", tipo=Asignatura.Tipo.TALLER, incide_en_promedio=True))
        Calificacion.objects.create(evaluacion=Evaluacion.objects.create(asignatura_curso=taller, nombre="T1"),
                                    estudiante=self.est, nota=Decimal("7.0"))
        _, _, resumenes = resumen_curso(self.curso)
        self.assertEqual(resumenes[0].promedio_general, Decimal("6.5"))

    def test_crear_taller_jec_desde_el_curso(self):
        self.client.force_login(self.utp)
        r = self.client.get(reverse("curso_detalle", args=[self.curso.pk]))
        self.assertContains(r, "Agregar asignatura o taller JEC")
        self.client.post(reverse("curso_asignatura_agregar", args=[self.curso.pk]), {
            "nuevo_taller": "Taller de Ajedrez", "profesor": self.profe_mat.pk, "horas_semanales": "2",
            "incide_en_promedio": "on", "todo_el_nivel": "on"})
        talleres = AsignaturaCurso.objects.filter(asignatura__nombre="Taller de Ajedrez")
        self.assertEqual(talleres.count(), 2)  # el curso y el otro curso del mismo nivel
        taller = talleres.get(curso=self.curso)
        self.assertEqual(taller.asignatura.tipo, "TALLER")
        self.assertTrue(taller.asignatura.incide_en_promedio)
        # cambiar profesor y horas desde la carga académica del curso
        self.client.post(reverse("curso_carga_guardar", args=[self.curso.pk]),
                         {f"profesor_{taller.pk}": self.utp.pk, f"horas_{taller.pk}": "3,5"})
        taller.refresh_from_db()
        self.assertEqual((taller.profesor, taller.horas_semanales), (self.utp, Decimal("3.5")))
        # no se puede agregar una asignatura del plan escribiéndola como taller
        self.client.post(reverse("curso_asignatura_agregar", args=[self.curso.pk]), {"nuevo_taller": "matemática"})
        self.assertEqual(Asignatura.objects.filter(nombre__iexact="matemática").count(), 1)
        self.client.force_login(self.profe_len)  # profesora jefe: ve todo el curso, sin editar la carga
        r = self.client.get(reverse("curso_detalle", args=[self.curso.pk]))
        self.assertContains(r, "Talleres JEC")
        self.assertNotContains(r, "Agregar asignatura o taller JEC")
        self.assertEqual(self.client.post(reverse("curso_asignatura_agregar", args=[self.curso.pk]),
                                          {"nuevo_taller": "x"}).status_code, 403)
        otro = talleres.get(curso=self.otro_curso)
        self.client.force_login(self.utp)
        self.client.post(reverse("curso_asignatura_quitar", args=[otro.pk]))
        self.assertFalse(AsignaturaCurso.objects.filter(pk=otro.pk).exists())
        self.client.force_login(self.director)
        self.assertEqual(self.client.get(reverse("informe_final_pdf", args=[self.curso.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("acta_final_pdf", args=[self.curso.pk])).status_code, 200)


class ConvivenciaDerivacionesTests(BaseDatos):
    def _usuario(self, nombre, rol):
        u = User.objects.create_user(nombre, password="x")
        Perfil.objects.create(usuario=u, rol=rol)
        return u

    def test_falta_grave_se_deriva_y_convivencia_activa_protocolo(self):
        from .models import Anotacion
        self.client.force_login(self.profe_mat)
        self.client.post(reverse("anotacion_crear", args=[self.est.pk]), {
            "fecha": "2026-09-01", "tipo": "NEGATIVA", "gravedad": "GRAVE", "descripcion": "Agrede a un compañero."})
        a = Anotacion.objects.get(estudiante=self.est)
        self.assertTrue(a.derivada)
        self.assertEqual(a.estado_derivacion, "PENDIENTE")
        # el profesor de asignatura no gestiona la derivación
        self.assertEqual(self.client.get(reverse("anotacion_derivacion", args=[a.pk])).status_code, 403)
        conv = self._usuario("conv", Perfil.Rol.CONVIVENCIA)
        self.client.force_login(conv)
        self.client.post(reverse("anotacion_derivacion", args=[a.pk]), {
            "derivada": "on", "estado_derivacion": "EN_PROCESO", "protocolo": "MALTRATO_ESTUDIANTES",
            "seguimiento": "Se cita a apoderados."})
        a.refresh_from_db()
        self.assertEqual((a.estado_derivacion, a.protocolo), ("EN_PROCESO", "MALTRATO_ESTUDIANTES"))
        r = self.client.get(reverse("convivencia") + "?derivadas=PROTOCOLO")
        self.assertContains(r, "Maltrato, acoso escolar")

    def test_leve_no_se_deriva_salvo_que_se_marque(self):
        from .models import Anotacion
        self.client.force_login(self.profe_mat)
        self.client.post(reverse("anotacion_crear", args=[self.est.pk]), {
            "fecha": "2026-09-01", "tipo": "NEGATIVA", "gravedad": "LEVE", "descripcion": "Sin materiales."})
        self.client.post(reverse("anotacion_crear", args=[self.est.pk]), {
            "fecha": "2026-09-02", "tipo": "OBSERVACION", "descripcion": "Se ve triste.", "derivada": "on"})
        self.assertEqual(list(Anotacion.objects.order_by("fecha").values_list("derivada", flat=True)), [False, True])

    def test_redes_y_entrevistas_solo_para_quienes_corresponde(self):
        from .models import Entrevista, RedApoyo
        conv = self._usuario("conv", Perfil.Rol.CONVIVENCIA)
        sost = self._usuario("sost", Perfil.Rol.SOSTENEDOR)
        self.client.force_login(conv)
        self.client.post(reverse("red_crear", args=[self.est.pk]), {
            "institucion": "OLN", "programa": "OLN Chillán", "vigente": "on"})
        self.assertEqual(RedApoyo.objects.filter(estudiante=self.est).count(), 1)
        self.client.post(reverse("entrevista_crear", args=[self.est.pk]), {
            "tipo": "APODERADO", "fecha": "2026-09-03", "entrevistado": "María Pérez", "parentesco": "Madre",
            "rut_entrevistado": "22222222-2", "motivo": "Conversar sobre conducta.", "desarrollo": "Relato <b>x</b>"})
        e = Entrevista.objects.get(estudiante=self.est)
        self.assertEqual(e.entrevistador, conv)
        r = self.client.get(reverse("entrevista_pdf", args=[e.pk]))
        self.assertEqual((r.status_code, r["Content-Type"]), (200, "application/pdf"))
        self.assertEqual(self.client.get(reverse("entrevista_formato_pdf", args=[self.est.pk])).status_code, 200)
        # profesor(a) jefe: ve redes y entrevistas de su curso y puede registrar entrevistas
        self.client.force_login(self.profe_len)
        r = self.client.get(reverse("estudiante_detalle", args=[self.est.pk]))
        self.assertContains(r, "OLN Chillán")
        self.assertContains(r, "María Pérez")
        self.assertEqual(self.client.get(reverse("entrevista_pdf", args=[e.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("entrevista_crear", args=[self.est.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("red_crear", args=[self.est.pk])).status_code, 403)
        # profesor(a) de asignatura y sostenedor: no ven datos sensibles
        for u in (self.profe_mat, sost):
            self.client.force_login(u)
            r = self.client.get(reverse("estudiante_detalle", args=[self.est.pk]))
            self.assertEqual(r.status_code, 200)
            self.assertNotContains(r, "OLN Chillán")
            self.assertNotContains(r, "María Pérez")
            self.assertEqual(self.client.get(reverse("entrevista_pdf", args=[e.pk])).status_code, 403)
            self.assertEqual(self.client.get(reverse("entrevista_crear", args=[self.est.pk])).status_code, 403)


class InstalacionLocalTests(TestCase):
    def setUp(self):
        from . import primera_vez
        primera_vez._configurada = False

    def test_asistente_de_primera_configuracion(self):
        from .models import Establecimiento
        r = self.client.get("/cursos/")
        self.assertRedirects(r, reverse("bienvenida"), fetch_redirect_response=False)
        r = self.client.post(reverse("bienvenida"), {
            "nombre": "Escuela Rural Los Aromos", "rbd": "12345", "comuna": "Chillán", "region": "Ñuble",
            "director": "", "jefe_utp": "", "rol": "DIRECTOR", "nombres": "Jorge", "apellidos": "Sandoval Morales",
            "usuario": "jsandoval", "clave1": "Escuela-2026!", "clave2": "Escuela-2026!", "plan_oficial": "on"})
        self.assertRedirects(r, reverse("inicio"), fetch_redirect_response=False)
        est = Establecimiento.objects.get()
        self.assertEqual((est.nombre, est.director), ("Escuela Rural Los Aromos", "Jorge Sandoval Morales"))
        u = User.objects.get(username="jsandoval")
        self.assertTrue(u.is_superuser)
        self.assertEqual(u.perfil.rol, "DIRECTOR")
        self.assertTrue(Asignatura.objects.filter(nombre="Religión Evangélica", religion="EVANGELICA").exists())
        self.assertEqual(self.client.get("/cursos/").status_code, 200)
        self.assertRedirects(self.client.get(reverse("bienvenida")), reverse("inicio"), fetch_redirect_response=False)

    def test_cargar_plan_oficial(self):
        from .models import Perfil
        u = User.objects.create_user("utp", password="x")
        Perfil.objects.create(usuario=u, rol="UTP")
        quinto = Curso.objects.create(nivel=Nivel.objects.create(nombre="5° Básico", orden=7), letra="A", anio=2026)
        kinder = Curso.objects.create(nivel=Nivel.objects.create(nombre="Kínder", orden=2), letra="A", anio=2026)
        self.client.force_login(u)
        from unittest import mock
        with mock.patch("academico.views.anio_actual", return_value=2026):
            self.client.post(reverse("cargar_plan_oficial"))
        self.assertEqual(quinto.asignaturas_curso.count(), 12)
        self.assertEqual(kinder.asignaturas_curso.count(), 8)  # núcleos de las Bases Curriculares
        self.assertEqual(quinto.asignaturas_curso.get(asignatura__nombre="Matemática").horas_semanales, 6)
        self.client.post(reverse("cargar_plan_oficial_curso", args=[quinto.pk]))  # no duplica
        self.assertEqual(quinto.asignaturas_curso.count(), 12)


class ConfiguracionEditableTests(BaseDatos):
    def _logo(self):
        from PIL import Image
        b = BytesIO()
        Image.new("RGB", (300, 150), (200, 30, 30)).save(b, format="PNG")
        return SimpleUploadedFile("logo.png", b.getvalue(), content_type="image/png")

    def test_logo_color_y_listas(self):
        from .models import Establecimiento, OpcionCatalogo
        self.client.force_login(self.director)  # la configuración es técnica: Dirección o administración
        r = self.client.post(reverse("configuracion"), {
            "seccion": "escuela", "nombre": "Escuela Los Aromos", "color_principal": "#7A1F3D",
            "pie_documentos": "Educar con cariño", "logo_archivo": self._logo()})
        self.assertRedirects(r, reverse("configuracion"), fetch_redirect_response=False)
        est = Establecimiento.objects.order_by("pk").first()
        self.assertTrue(est.logo)
        self.assertEqual(est.color_principal, "#7A1F3D")
        self.assertEqual(self.client.get(reverse("logo"))["Content-Type"], "image/png")
        r = self.client.get(reverse("inicio"))
        self.assertContains(r, "--p-azul: #7A1F3D")
        self.assertContains(r, "/logo.png?v=")
        # Excel interno con logo y pie
        xl = self.client.get(reverse("informe_final_excel", args=[self.curso.pk]))
        libro = load_workbook(BytesIO(xl.content))
        self.assertEqual(len(libro.active._images), 1)
        self.assertEqual(libro.active["A4"].value, "Educar con cariño")
        # documentos oficiales sin cambios (se generan igual)
        self.assertEqual(self.client.get(reverse("acta_final_pdf", args=[self.curso.pk])).status_code, 200)
        # listas editables: renombrar un protocolo y agregar uno nuevo
        prot = OpcionCatalogo.objects.filter(tipo="PROTOCOLO")
        datos = {"seccion": "PROTOCOLO", "protocolo-TOTAL_FORMS": prot.count() + 1,
                 "protocolo-INITIAL_FORMS": prot.count(), "protocolo-MIN_NUM_FORMS": 0, "protocolo-MAX_NUM_FORMS": 1000}
        for i, o in enumerate(prot):
            datos[f"protocolo-{i}-id"] = o.pk
            datos[f"protocolo-{i}-nombre"] = "Protocolo de bullying" if o.codigo == "MALTRATO_ESTUDIANTES" else o.nombre
            if o.codigo != "ACCIDENTE":
                datos[f"protocolo-{i}-activo"] = "on"
        datos[f"protocolo-{prot.count()}-nombre"] = "Protocolo de salidas pedagógicas"
        datos[f"protocolo-{prot.count()}-activo"] = "on"
        self.client.post(reverse("configuracion"), datos)
        self.assertTrue(OpcionCatalogo.objects.filter(nombre="Protocolo de salidas pedagógicas", tipo="PROTOCOLO").exists())
        self.assertFalse(OpcionCatalogo.objects.get(codigo="ACCIDENTE").activo)
        from .forms import DerivacionForm
        opciones = dict(DerivacionForm().fields["protocolo"].choices)
        self.assertEqual(opciones["MALTRATO_ESTUDIANTES"], "Protocolo de bullying")
        self.assertNotIn("ACCIDENTE", opciones)
        # profesores no acceden a la configuración
        self.client.force_login(self.profe_mat)
        self.assertEqual(self.client.get(reverse("configuracion")).status_code, 403)


class VariosEstablecimientosTests(TestCase):
    """Cada establecimiento ve solo sus datos; el superadministrador administra la plataforma."""

    @classmethod
    def setUpTestData(cls):
        from .models import Establecimiento
        from .tenencia import en_establecimiento

        cls.a = Establecimiento.objects.order_by("pk").first() or Establecimiento.objects.create(nombre="A")
        cls.b = Establecimiento.objects.create(nombre="Liceo B", oferta="TP")

        def poblar(est, sufijo, rut):
            with en_establecimiento(est):
                u = User.objects.create_user(f"utp.{sufijo}", password="x")
                Perfil.objects.create(usuario=u, rol="UTP", establecimiento=est)
                nivel, _ = Nivel.objects.get_or_create(nombre="I Medio", defaults={"orden": 11, "ensenanza": "MEDIA"})
                curso = Curso.objects.create(nivel=nivel, letra="A", anio=2026)
                ac = AsignaturaCurso.objects.create(curso=curso, asignatura=Asignatura.objects.create(nombre="Matemática"),
                                                    profesor=u)
                e = Estudiante.objects.create(rut=rut, nombres=f"Est {sufijo}", apellido_paterno="X", curso=curso)
                return u, curso, ac, e

        cls.ua, cls.ca, cls.aca, cls.ea = poblar(cls.a, "a", "12.345.678-5")
        cls.ub, cls.cb, cls.acb, cls.eb = poblar(cls.b, "b", "12.345.678-5")  # mismo RUT en otro colegio: permitido
        cls.sa = User.objects.create_user("superadmin", password="x")
        Perfil.objects.create(usuario=cls.sa, rol="SUPERADMIN")

    def test_no_se_ven_datos_de_otro_establecimiento(self):
        self.client.force_login(self.ua)
        r = self.client.get(reverse("estudiantes"))
        self.assertContains(r, "Est a")
        self.assertNotContains(r, "Est b")
        for nombre, pk in (("estudiante_detalle", self.eb.pk), ("curso_detalle", self.cb.pk),
                           ("libro_notas", self.acb.pk), ("acta_final_pdf", self.cb.pk)):
            self.assertEqual(self.client.get(reverse(nombre, args=[pk])).status_code, 404, nombre)
        self.assertEqual(self.client.post(reverse("curso_asignatura_quitar", args=[self.acb.pk])).status_code, 404)
        self.assertTrue(AsignaturaCurso.todos.filter(pk=self.acb.pk).exists())
        # el profesor de otro colegio no aparece para asignar
        r = self.client.get(reverse("curso_detalle", args=[self.ca.pk]))
        self.assertNotContains(r, f'value="{self.ub.pk}"')
        # administración: solo usuarios del propio establecimiento
        r = self.client.get("/admin/auth/user/")
        self.assertContains(r, "utp.a")
        self.assertNotContains(r, "utp.b")
        self.assertEqual(self.client.get(reverse("plataforma")).status_code, 403)

    def test_administrador_del_establecimiento_crea_usuarios_solo_en_el_suyo(self):
        """El administrador(a) de plataforma es un superadministrador de su propio establecimiento."""
        adm = User.objects.create_user("adm.a", password="x")
        Perfil.objects.create(usuario=adm, rol="ADMIN", establecimiento=self.a)
        self.client.force_login(adm)
        self.assertEqual(self.client.get("/admin/").status_code, 200)
        r = self.client.get("/admin/auth/user/")
        self.assertContains(r, "utp.a")
        self.assertNotContains(r, "utp.b")
        self.assertNotContains(r, "superadmin")
        self.assertEqual(self.client.get(f"/admin/auth/user/{self.ub.pk}/change/").status_code, 302)
        r = self.client.post("/admin/auth/user/add/", {"username": "profe.nuevo", "first_name": "Ana",
                                                         "last_name": "Soto", "password1": "clave-segura-123",
                                                         "password2": "clave-segura-123", "usable_password": "true"})
        self.assertEqual(r.status_code, 302)
        nuevo = User.objects.get(username="profe.nuevo")
        self.assertEqual(nuevo.perfil.establecimiento, self.a)
        # asigna el cargo: no puede crear superadministradores ni cargos del sostenedor
        r = self.client.get(f"/admin/auth/user/{nuevo.pk}/change/")
        self.assertContains(r, 'value="DIRECTOR"')
        self.assertNotContains(r, 'value="SUPERADMIN"')
        self.assertNotContains(r, 'value="ADMIN_SOSTENEDOR"')
        self.assertNotContains(r, 'name="perfil-0-establecimiento"')

    def test_manuales_solo_para_el_superadministrador(self):
        self.client.force_login(self.ua)  # UTP de un establecimiento
        self.assertEqual(self.client.get(reverse("manuales")).status_code, 403)
        self.assertEqual(self.client.get(reverse("manual_pdf", args=["04-director"])).status_code, 403)
        self.client.force_login(self.sa)
        r = self.client.get(reverse("manuales"))
        self.assertContains(r, "Superadministrador(a) · Manual completo")
        self.assertContains(r, "Profesor(a) de EPJA")
        self.assertContains(r, reverse("manual_pdf", args=["18-profesor-epja"]))
        self.assertContains(r, reverse("manual_pdf", args=["19-profesor-encargado-rural"]))
        # todos los manuales listados existen como PDF
        from .plataforma import MANUALES, MANUALES_DIR
        for _, lista in MANUALES:
            for clave, _, _ in lista:
                self.assertTrue((MANUALES_DIR / f"{clave}.pdf").exists(), clave)
        r = self.client.get(reverse("manual_pdf", args=["04-director"]))
        self.assertEqual(r["Content-Type"], "application/pdf")
        self.assertTrue(b"".join(r.streaming_content).startswith(b"%PDF"))
        r = self.client.get(reverse("manual_pdf", args=["04-director"]) + "?descargar=1")
        self.assertIn("attachment", r["Content-Disposition"])
        self.assertEqual(self.client.get(reverse("manual_pdf", args=["no-existe"])).status_code, 404)
        # se ve en el menú, también trabajando dentro de un establecimiento
        self.client.post(reverse("plataforma_entrar", args=[self.b.pk]))
        self.assertContains(self.client.get(reverse("estudiantes")), reverse("manuales"))

    def test_superadministrador(self):
        self.client.force_login(self.sa)
        self.assertRedirects(self.client.get("/cursos/"), reverse("plataforma"), fetch_redirect_response=False)
        r = self.client.get(reverse("plataforma"))
        self.assertContains(r, "Liceo B")
        # crear un establecimiento nuevo con su primera cuenta
        r = self.client.post(reverse("plataforma_nuevo"), {
            "nombre": "Liceo Nuevo", "oferta": "HC", "activo": "on", "modulos": ["libro", "notas", "pie", "utp"],
            "rol": "DIRECTOR", "nombres": "Ana", "apellidos": "Soto", "usuario": "dir.nuevo", "clave": "clave-segura-1"})
        self.assertRedirects(r, reverse("plataforma"), fetch_redirect_response=False)
        from .models import Establecimiento, OpcionCatalogo
        nuevo = Establecimiento.objects.get(nombre="Liceo Nuevo")
        self.assertEqual(User.objects.get(username="dir.nuevo").perfil.establecimiento, nuevo)
        self.assertTrue(OpcionCatalogo.todos.filter(establecimiento=nuevo, tipo="PROTOCOLO").exists())
        # entrar a un establecimiento y trabajar en él
        self.client.post(reverse("plataforma_entrar", args=[self.b.pk]))
        r = self.client.get(reverse("estudiantes"))
        self.assertContains(r, "Est b")
        self.assertNotContains(r, "Est a")
        # módulo desactivado: sin convivencia
        self.client.force_login(User.objects.get(username="dir.nuevo"))
        self.assertEqual(self.client.get(reverse("convivencia")).status_code, 403)
        # establecimiento desactivado
        nuevo.activo = False
        nuevo.save()
        self.assertEqual(self.client.get(reverse("inicio")).status_code, 403)

    def test_plan_media_tp_y_hc(self):
        from .plan_oficial import aplicar_plan_media, decreto_media
        from .tenencia import en_establecimiento
        with en_establecimiento(self.b):
            nivel = Nivel.objects.create(nombre="III Medio", orden=13, ensenanza="MEDIA")
            tp = Curso.objects.create(nivel=nivel, letra="B", anio=2026, modalidad="TP", especialidad="Administración")
            aplicar_plan_media(tp)
            tipos = set(tp.asignaturas_curso.values_list("asignatura__tipo", flat=True))
            self.assertEqual(tipos, {"ASIGNATURA", "MODULO_TP"})
            self.assertTrue(tp.asignaturas_curso.filter(asignatura__nombre="Filosofía").exists())
            self.assertIn("954", decreto_media(tp))
            hc = Curso.objects.create(nivel=nivel, letra="C", anio=2026, modalidad="HC")
            aplicar_plan_media(hc, ["Física"])
            self.assertTrue(hc.asignaturas_curso.filter(asignatura__tipo="DIFERENCIADA").exists())
        self.client.force_login(self.ub)
        r = self.client.get(reverse("curso_detalle", args=[tp.pk]))
        self.assertContains(r, "Módulos de la especialidad: Administración")
        for nombre in ("acta_final_pdf", "informe_final_pdf"):
            self.assertEqual(self.client.get(reverse(nombre, args=[tp.pk])).status_code, 200)


class LibroDeClasesTests(BaseDatos):
    def setUp(self):
        import datetime

        from .models import Clase
        self.hoy = datetime.date(2026, 4, 6)  # lunes
        self.clase = Clase.objects.create(asignatura_curso=self.mat, fecha=self.hoy, objetivo="OA 1: Sumar fracciones")
        self.est2 = Estudiante.objects.create(rut="9.876.543-3", nombres="Pía", apellido_paterno="Vera", curso=self.curso)

    def test_profesor_planifica_clase_de_evaluacion_y_alimenta_notas(self):
        self.client.force_login(self.profe_mat)
        r = self.client.post(reverse("clase_crear", args=[self.mat.pk]), {
            "fecha": "2026-09-10", "bloques": 2, "objetivo": "OA 5: Resolver problemas", "es_evaluacion": "on",
            "nombre_evaluacion": "Prueba Unidad 3", "ponderacion": "2"})
        self.assertEqual(r.status_code, 302)
        ev = Evaluacion.objects.get(nombre="Prueba Unidad 3")
        self.assertEqual((ev.asignatura_curso, ev.semestre, ev.ponderacion), (self.mat, 2, Decimal("2")))
        self.assertContains(self.client.get(reverse("libro_notas", args=[self.mat.pk])), "Prueba Unidad 3")
        clase = ev.clase
        self.client.post(reverse("clase_editar", args=[clase.pk]), {"fecha": "2026-09-10", "bloques": 2,
                                                                     "objetivo": "OA 5"})
        self.assertFalse(Evaluacion.objects.filter(nombre="Prueba Unidad 3").exists())

    def test_otro_profesor_no_edita_y_jefe_solo_lee(self):
        self.client.force_login(self.profe_len)  # profesor jefe del curso, no de Matemática
        self.assertEqual(self.client.get(reverse("leccionario", args=[self.mat.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("clase_crear", args=[self.mat.pk])).status_code, 403)
        r = self.client.post(reverse("clase_detalle", args=[self.clase.pk]), {"accion": "guardar"})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.client.get(reverse("libro_curso", args=[self.curso.pk])).status_code, 200)
        self.client.force_login(self.profe_mat)
        self.assertEqual(self.client.get(reverse("libro_curso", args=[self.curso.pk])).status_code, 403)

    def test_asistencia_firma_y_porcentaje_para_informes(self):
        from .models import AsistenciaClase, Clase
        self.client.force_login(self.profe_mat)
        url = reverse("clase_detalle", args=[self.clase.pk])
        r = self.client.post(url, {"accion": "firmar", "clave": "mala", f"a_{self.est.pk}": "A"})
        self.clase.refresh_from_db()
        self.assertFalse(self.clase.firmada)
        self.assertFalse(AsistenciaClase.objects.exists())
        self.client.post(url, {"accion": "firmar", "clave": "clave-segura-123", f"a_{self.est.pk}": "A",
                               f"a_{self.est2.pk}": "T"})
        self.clase.refresh_from_db()
        self.assertTrue(self.clase.firmada)
        self.assertEqual(self.clase.firmada_por, self.profe_mat)
        # segundo día: Ana presente → 50 %; Pía con atraso cuenta como presente → 100 %
        otra = Clase.objects.create(asignatura_curso=self.len, fecha=self.hoy.replace(day=7), objetivo="OA 2")
        self.client.force_login(self.profe_len)
        self.client.post(reverse("clase_detalle", args=[otra.pk]), {"accion": "guardar"})
        self.est.refresh_from_db()
        self.est2.refresh_from_db()
        self.assertEqual((self.est.porcentaje_asistencia, self.est2.porcentaje_asistencia), (Decimal("50.0"), Decimal("100.0")))
        # firmada: ya no se modifica
        self.client.force_login(self.profe_mat)
        self.client.post(url, {"accion": "guardar", f"a_{self.est.pk}": "P"})
        self.assertEqual(AsistenciaClase.objects.get(clase=self.clase, estudiante=self.est).estado, "A")
        self.assertEqual(self.client.get(reverse("clase_editar", args=[self.clase.pk])).status_code, 302)
        # UTP la reabre para corrección
        self.client.force_login(self.utp)
        self.client.post(url, {"accion": "reabrir"})
        self.clase.refresh_from_db()
        self.assertFalse(self.clase.firmada)
        self.assertIn("Reabierta", self.clase.visado_utp)
        # el informe final usa la asistencia del libro
        r = self.client.get(reverse("libro_curso", args=[self.curso.pk]) + "?mes=2026-04")
        self.assertContains(r, "50,0")

    def test_pdfs_y_aislamiento(self):
        from .models import Establecimiento
        from .tenencia import en_establecimiento
        self.client.force_login(self.utp)
        r = self.client.get(reverse("leccionario_pdf", args=[self.mat.pk]))
        self.assertEqual((r.status_code, r["Content-Type"]), (200, "application/pdf"))
        r = self.client.get(reverse("asistencia_mes_pdf", args=[self.curso.pk]) + "?mes=2026-04")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.client.get(reverse("libro")).status_code, 200)
        otro = Establecimiento.objects.create(nombre="Otro liceo")
        with en_establecimiento(otro):
            from .models import Clase
            self.assertFalse(Clase.objects.filter(pk=self.clase.pk).exists())

    def test_clase_futura_no_registra_asistencia(self):
        from .models import Clase
        futura = Clase.objects.create(asignatura_curso=self.mat, fecha="2099-03-01", objetivo="OA 9")
        self.client.force_login(self.profe_mat)
        self.client.post(reverse("clase_detalle", args=[futura.pk]), {"accion": "guardar"})
        futura.refresh_from_db()
        self.assertFalse(futura.asistencia_registrada)


class AsistentePlanificacionTests(BaseDatos):
    def test_oa_precargados_y_mapeo(self):
        from . import curriculo
        from .models import ObjetivoAprendizaje
        self.assertGreater(ObjetivoAprendizaje.objects.filter(establecimiento__isnull=True).count(), 400)
        self.assertEqual(curriculo.clave_asignatura("Lengua y Literatura"), "lenguaje")
        self.assertEqual(curriculo.clave_asignatura("Educación Física y Salud"), "educacion_fisica")
        self.assertEqual(curriculo.grado_desde_texto("II Medio"), 10)
        oas = curriculo.oas_para(self.mat)  # 5° básico Matemática
        self.assertTrue(oas.filter(numero=22, texto__icontains="áreas").exists())
        self.assertEqual(curriculo.nivel_bloom("Resolver problemas con fracciones"), "aplicar")
        self.assertEqual(curriculo.nivel_bloom("Escribir artículos informativos"), "crear")

    def test_asistente_propone_y_planificacion_guarda_oa(self):
        from . import curriculo
        oa = curriculo.oas_para(self.mat).first()
        self.client.force_login(self.profe_mat)
        r = self.client.get(reverse("asistente_clase", args=[self.mat.pk]), {"oa": oa.pk, "bloques": 2})
        datos = r.json()
        self.assertIn("Inicio", datos["actividades"])
        self.assertTrue(datos["formativas"] and datos["sumativa"]["rubrica"])
        r = self.client.get(reverse("clase_crear", args=[self.mat.pk]))
        self.assertContains(r, "Asistente de planificación")
        self.client.post(reverse("clase_crear", args=[self.mat.pk]), {
            "fecha": "2026-05-04", "bloques": 2, "unidad": "Unidad 2", "objetivo": datos["objetivo"],
            "actividades": datos["actividades"], "oas": [oa.pk]})
        from .models import Clase
        clase = Clase.objects.get(unidad="Unidad 2")
        self.assertEqual(list(clase.oas.all()), [oa])
        r = self.client.get(reverse("evaluacion_unidad", args=[self.mat.pk]) + "?unidad=Unidad+2")
        self.assertContains(r, "Tabla de especificaciones")
        self.assertContains(r, "100 %")
        # otro profesor no usa el asistente de esta asignatura
        self.client.force_login(self.profe_len)
        self.client.force_login(User.objects.create_user("otro", password="x"))
        self.assertEqual(self.client.get(reverse("asistente_clase", args=[self.mat.pk]), {"oa": oa.pk}).status_code, 403)

    def test_utp_agrega_e_importa_oa_propios_aislados(self):
        from .models import Establecimiento, ObjetivoAprendizaje
        from .tenencia import en_establecimiento
        self.client.force_login(self.utp)
        self.client.post(reverse("curriculum"), {"asignatura": "otra", "grado": 5, "numero": 1,
                                                 "texto": "Cultivar un huerto escolar"})
        archivo = xlsx([["Asignatura", "Nivel", "OA", "Texto"], ["Inglés", "5° básico", 3, "Leer textos breves"]])
        self.client.post(reverse("curriculum"), {"archivo": archivo})
        propios = ObjetivoAprendizaje.objects.filter(establecimiento__isnull=False)
        self.assertEqual(sorted(propios.values_list("asignatura", flat=True)), ["ingles", "otra"])
        otro = Establecimiento.objects.create(nombre="Otro")
        with en_establecimiento(otro):
            self.assertFalse(ObjetivoAprendizaje.disponibles().filter(texto__icontains="huerto").exists())
        self.client.force_login(self.profe_mat)
        self.assertEqual(self.client.post(reverse("curriculum"), {"asignatura": "otra", "grado": 5, "numero": 2,
                                                                  "texto": "x"}).status_code, 403)


class ConstructorObjetivoTests(BaseDatos):
    """Objetivo de clase desde el OA, revisado con la rúbrica de la Evaluación Docente."""
    OA = ("OA 3: Demostrar que comprenden la adición y la sustracción de números del 0 al 1 000, usando estrategias "
          "personales; creando problemas matemáticos y resolviéndolos.")

    def test_analiza_el_oa_y_arma_el_objetivo(self):
        from . import objetivo_clase as oc
        clausulas, condiciones = oc.analizar_oa(self.OA)
        self.assertEqual(clausulas[0]["verbos"], ["comprender"])
        self.assertEqual(clausulas[0]["contenido"], "la adición y la sustracción de números del 0 al 1 000")
        self.assertIn("usando estrategias personales", condiciones)
        clausulas, _ = oc.analizar_oa("OA 3: Identificar y representar cantidades del 0 al 20 de forma concreta.")
        self.assertEqual(clausulas[0]["verbos"], ["identificar", "representar"])
        _, condiciones = oc.analizar_oa("OA 7: Leer independientemente y comprender textos no literarios (cartas, "
                                        "noticias) para ampliar su conocimiento del mundo")
        self.assertEqual(condiciones, ["para ampliar su conocimiento del mundo"])
        self.assertEqual(oc.construir("Resolver", "Problemas de adición", "usando material concreto",
                                      "mostrando perseverancia"),
                         "Resolver problemas de adición usando material concreto, mostrando perseverancia.")
        self.assertEqual(oc.construir("", "algo"), "")

    def test_revisa_con_los_criterios_de_la_rubrica(self):
        from . import objetivo_clase as oc
        nivel = lambda t: oc.revisar(t, self.OA)["nivel"]
        self.assertEqual(nivel("Resolver problemas de adición con números hasta 1 000."), "competente")
        self.assertEqual(nivel("Resolver problemas de adición con números hasta 1 000, mostrando perseverancia."),
                         "destacado")
        self.assertEqual(nivel("Enseñar la sustracción a los estudiantes."), "insatisfactorio")  # tarea del docente
        self.assertEqual(nivel("Realizar una guía de ejercicios."), "insatisfactorio")  # solo la actividad
        self.assertEqual(nivel("Identificar, explicar, comparar y evaluar la adición y la sustracción."), "basico")
        self.assertEqual(nivel("Que los estudiantes comprendan la sustracción de números hasta 1 000."), "competente")
        r = oc.revisar("Explicar las causas de la Independencia de Chile.", self.OA)
        coherencia = next(c for c in r["criterios"] if c["clave"] == "coherencia_oa")
        self.assertFalse(coherencia["ok"])
        self.assertTrue(coherencia["inferido"])  # criterio propio, marcado como tal
        copia = oc.revisar(self.OA, self.OA)
        self.assertFalse(next(c for c in copia["criterios"] if c["clave"] == "lograble")["ok"])

    def test_todos_los_oa_oficiales_entregan_una_propuesta(self):
        from . import curriculo
        from . import objetivo_clase as oc
        from .models import ObjetivoAprendizaje
        oas = ObjetivoAprendizaje.objects.filter(establecimiento__isnull=True)
        self.assertGreater(oas.count(), 400)
        for oa in oas:
            s = oc.sugerencias(f"OA {oa.numero}: {oa.texto}", oa.asignatura, oa.grado == curriculo.GRADO_PARVULARIA)
            objetivo = oc.construir(s["verbo_oa"] or s["habilidades"][0]["verbo"], s["contenido_sugerido"])
            self.assertTrue(objetivo, oa.texto)
            self.assertNotEqual(oc.revisar(objetivo, oa.texto)["nivel"], "insatisfactorio", (oa.texto, objetivo))

    def test_endpoint_y_permisos(self):
        from . import curriculo
        oa = curriculo.oas_para(self.mat).first()
        url = reverse("constructor_objetivo", args=[self.mat.pk])
        self.client.force_login(self.profe_mat)
        r = self.client.get(reverse("clase_crear", args=[self.mat.pk]))
        self.assertContains(r, "Construir objetivo desde el OA")
        self.assertContains(r, "Rubricas-Educacion-Basica-Generalista_2026.pdf")
        datos = self.client.get(url, {"oa": oa.pk}).json()
        self.assertTrue(datos["sugerencias"]["habilidades"][0]["del_oa"])
        datos = self.client.get(url, {"oa": oa.pk, "habilidad": "resolver", "contenido": "problemas con fracciones",
                                      "actitud": "mostrando perseverancia", "bloques": 2}).json()
        self.assertEqual(datos["objetivo"], "Resolver problemas con fracciones, mostrando perseverancia.")
        self.assertEqual(datos["revision"]["nivel"], "destacado")
        datos = self.client.get(url, {"objetivo": "Ver un video sobre fracciones"}).json()
        self.assertEqual(datos["revision"]["nivel"], "insatisfactorio")
        self.client.force_login(User.objects.create_user("ajeno", password="x"))
        self.assertEqual(self.client.get(url, {"oa": oa.pk}).status_code, 403)


class AlertasTests(BaseDatos):
    def test_alertas_visibles_por_rol_y_contenido(self):
        Perfil.objects.create(usuario=User.objects.create_user("insp", password="x"), rol=Perfil.Rol.INSPECTOR)
        Perfil.objects.create(usuario=User.objects.create_user("conv", password="x"), rol=Perfil.Rol.CONVIVENCIA)
        Calificacion.objects.filter(estudiante=self.est).update(nota=Decimal("3.2"))
        Estudiante.objects.filter(pk=self.est.pk).update(porcentaje_asistencia=Decimal("80"))
        from django.utils import timezone
        self.curso.anio = timezone.localdate().year
        self.curso.save()
        for u in ("director", "utp", "insp", "conv"):
            self.client.force_login(User.objects.get(username=u))
            self.assertContains(self.client.get(reverse("alertas") + "?ver=rendimiento"), "Pérez")
            self.assertContains(self.client.get(reverse("alertas") + "?ver=asistencia"), "Bajo 85")
        self.client.force_login(self.profe_mat)  # profesor de asignatura sin jefatura
        self.assertEqual(self.client.get(reverse("alertas")).status_code, 403)
        self.client.force_login(self.profe_len)  # profesor jefe: ve su curso
        r = self.client.get(reverse("alertas") + "?ver=notas")
        self.assertEqual(r.status_code, 200)

    def test_nivelacion_muestra_oa_de_niveles_anteriores(self):
        from . import curriculo
        self.client.force_login(self.profe_mat)
        r = self.client.get(reverse("clase_crear", args=[self.mat.pk]))
        self.assertContains(r, "Nivelación")
        anterior = curriculo.oas_para(self.mat, anteriores=True).filter(grado=4).first()
        self.assertEqual(self.client.get(reverse("asistente_clase", args=[self.mat.pk]), {"oa": anterior.pk}).status_code, 200)


class ResultadosTests(BaseDatos):
    def test_gestion_registra_simce_y_profesor_no_entra(self):
        from .models import ResultadoSimce
        self.client.force_login(User.objects.get(username="utp"))
        self.assertEqual(self.client.get(reverse("resultados")).status_code, 200)
        datos = {"s-anio": 2024, "s-nivel": "4B", "s-prueba": "LEC", "s-puntaje": 265, "s-puntaje_nacional": 262,
                 "guardar_simce": "1"}
        self.client.post(reverse("resultados") + "?ver=simce", datos)
        datos["s-puntaje"] = 270  # mismo año, nivel y prueba: actualiza
        self.client.post(reverse("resultados") + "?ver=simce", datos)
        self.assertEqual(ResultadoSimce.objects.count(), 1)
        self.assertEqual(ResultadoSimce.objects.get().puntaje, 270)
        self.assertContains(self.client.get(reverse("resultados") + "?ver=simce"), "<svg")
        self.client.force_login(self.profe_mat)
        self.assertEqual(self.client.get(reverse("resultados")).status_code, 403)


class NivelesSostenedorTests(VariosEstablecimientosTests):
    """Superadministrador › sostenedor (con su administrador) › establecimiento; un colegio solo tiene su admin."""

    def setUp(self):
        from .models import Establecimiento, Sostenedor
        self.sost = Sostenedor.objects.create(nombre="Corporación X")
        Establecimiento.objects.filter(pk=self.b.pk).update(sostenedor=self.sost)
        self.c = Establecimiento.objects.create(nombre="Liceo C", sostenedor=self.sost)
        self.adm = User.objects.create_user("adm.red", password="x")
        Perfil.objects.create(usuario=self.adm, rol="ADMIN_SOSTENEDOR", sostenedor=self.sost)

    def test_admin_sostenedor_elige_entre_sus_establecimientos(self):
        self.assertIsNone(Perfil.objects.get(usuario=self.adm).establecimiento)
        self.client.force_login(self.adm)
        self.assertRedirects(self.client.get(reverse("inicio")), reverse("red"))
        r = self.client.get(reverse("red"))
        self.assertContains(r, "Liceo B")
        self.assertContains(r, "Liceo C")
        self.assertNotContains(r, self.a.nombre)
        self.assertEqual(self.client.post(reverse("red_entrar", args=[self.a.pk])).status_code, 404)
        self.client.post(reverse("red_entrar", args=[self.b.pk]))
        r = self.client.get(reverse("estudiantes"))
        self.assertContains(r, "Est b")
        self.assertNotContains(r, "Est a")
        self.assertEqual(self.client.get(reverse("libro_notas", args=[self.acb.pk])).status_code, 200)
        # crea el administrador de plataforma de un establecimiento
        self.client.post(reverse("red"), {"destino": str(self.c.pk), "rol": "ADMIN", "nombres": "A", "apellidos": "B",
                                          "usuario": "adm.c", "clave": "clave12345"})
        p = Perfil.objects.get(usuario__username="adm.c")
        self.assertEqual((p.establecimiento, p.sostenedor, p.es_gestion, p.es_tecnico), (self.c, None, False, True))
        r = self.client.post(reverse("red"), {"destino": "", "rol": "PROFESOR", "nombres": "A", "apellidos": "B",
                                              "usuario": "malo", "clave": "clave12345"})
        self.assertContains(r, "trabajan en todos")

    def test_sostenedor_solo_consulta_y_otros_no_entran(self):
        u = User.objects.create_user("sost.red", password="x")
        Perfil.objects.create(usuario=u, rol="SOSTENEDOR", sostenedor=self.sost)
        self.client.force_login(u)
        self.assertEqual(self.client.get(reverse("red")).status_code, 200)
        self.assertEqual(self.client.post(reverse("red"), {"rol": "ADMIN"}).status_code, 403)
        self.client.force_login(self.ua)
        self.assertEqual(self.client.get(reverse("red")).status_code, 403)

    def test_superadmin_crea_sostenedor_con_su_administrador(self):
        from .models import Establecimiento, Sostenedor
        self.client.force_login(self.sa)
        self.client.post(reverse("sostenedor_nuevo"), {
            "nombre": "Fundación Y", "rut": "", "activo": "on", "establecimientos": [self.a.pk],
            "rol": "ADMIN_SOSTENEDOR", "nombres": "N", "apellidos": "M", "usuario": "adm.y", "clave": "clave12345"})
        y = Sostenedor.objects.get(nombre="Fundación Y")
        self.assertEqual(Establecimiento.objects.get(pk=self.a.pk).sostenedor, y)
        self.assertEqual(Perfil.objects.get(usuario__username="adm.y").sostenedor, y)
        self.assertContains(self.client.get(reverse("plataforma")), "Fundación Y")


class GestionPersonalTests(BaseDatos):
    def test_calculo_de_asignaciones(self):
        from .models import Establecimiento, Funcionario, ParametrosPersonal
        from .personal import asignaciones
        est = Establecimiento.actual()
        p = ParametrosPersonal(brp_titulo=100000, brp_mencion=40000, por_bienio=10000, tramo_avanzado=200000,
                               prioritarios_fijo=40000, prioritarios_80=60000)
        f = Funcionario(cargo="DOCENTE", titulo="Profesor", brp_mencion=True, horas_contrato=Decimal("22"),
                        tramo="AVANZADO", anios_experiencia=9)
        est.pct_prioritarios = Decimal("85")
        m = asignaciones(f, est, p)
        self.assertEqual(m["brp"], 70000)                     # (100.000 + 40.000) × 22/44
        self.assertEqual(m["tramo"], 120000)                  # (200.000 + 4 bienios × 10.000) × 1/2
        self.assertEqual(m["prioritarios"], 24000 + 20000 + 30000)  # 20 % tramo + fijo + adicional 80 %
        est.pct_prioritarios = Decimal("50")
        self.assertEqual(asignaciones(f, est, p)["prioritarios"], 0)
        est.rural = True
        self.assertEqual(asignaciones(f, est, p)["prioritarios"], 12000)  # rural 45-59 %: 10 % del tramo
        f.cargo = "ASISTENTE"
        self.assertEqual(asignaciones(f, est, p)["total"], 0)

    def test_pagina_y_permisos(self):
        from .models import Funcionario, ParametrosPersonal
        Funcionario.objects.create(rut="11.111.111-1", nombres="Ana", apellido_paterno="Soto", horas_contrato=44,
                                   titulo="Profesora", tramo="TEMPRANO", evaluacion_docente="BASICO")
        self.client.force_login(User.objects.get(username="director"))
        r = self.client.get(reverse("personal"))
        self.assertContains(r, "Ana Soto")
        self.assertContains(r, "plan de superación")
        self.client.post(reverse("personal"), {"guardar_parametros": "1", "brp_titulo": 90000, "brp_mencion": 0,
                         "por_bienio": 0, "tramo_inicial": 0, "tramo_temprano": 80000, "tramo_avanzado": 0,
                         "tramo_experto_i": 0, "tramo_experto_ii": 0, "prioritarios_fijo": 0, "prioritarios_80": 0})
        self.assertEqual(ParametrosPersonal.objects.get().brp_titulo, 90000)
        self.assertContains(self.client.get(reverse("personal")), "$170.000")
        self.assertEqual(self.client.get(reverse("personal") + "?exportar=excel").status_code, 200)
        self.client.force_login(self.profe_mat)
        self.assertEqual(self.client.get(reverse("personal")).status_code, 403)


class HorariosTests(BaseDatos):
    def setUp(self):
        from .models import anio_actual
        Curso.objects.filter(pk__in=[self.curso.pk, self.otro_curso.pk]).update(anio=anio_actual())
        AsignaturaCurso.objects.filter(pk=self.mat.pk).update(horas_semanales=Decimal("6"))
        AsignaturaCurso.objects.filter(pk=self.len.pk).update(horas_semanales=Decimal("7.5"))
        # el mismo profesor de matemática dicta en el otro curso
        AsignaturaCurso.objects.create(curso=self.otro_curso, asignatura=self.mat.asignatura, profesor=self.profe_mat,
                                       horas_semanales=Decimal("6"))

    def test_genera_sin_topes_y_respeta_lo_fijado(self):
        from .models import BloqueHorario, HorarioClase
        self.client.force_login(self.utp)
        self.client.get(reverse("horarios"))  # crea la jornada sugerida
        b1 = BloqueHorario.objects.get(numero=1)
        self.client.post(reverse("horarios"), {"accion": "celda", "curso": self.curso.pk, "dia": 1, "bloque": b1.pk,
                                               "ac": self.len.pk})
        self.client.post(reverse("horarios"), {"accion": "generar", "curso": "todos"})
        self.assertEqual(HorarioClase.objects.filter(asignatura_curso=self.mat).count(), 6)
        self.assertEqual(HorarioClase.objects.filter(asignatura_curso=self.len).count(), 8)  # 7,5 h -> 8 bloques
        self.assertTrue(HorarioClase.objects.filter(curso=self.curso, dia=1, bloque=b1, fijo=True,
                                                    asignatura_curso=self.len).exists())
        slots = list(HorarioClase.objects.filter(asignatura_curso__profesor=self.profe_mat).values_list("dia", "bloque"))
        self.assertEqual(len(slots), len(set(slots)))  # sin topes del profesor
        # a mano: no permite poner al profesor en dos cursos a la vez
        h = HorarioClase.objects.filter(asignatura_curso=self.mat).first()
        otro = AsignaturaCurso.objects.get(curso=self.otro_curso)
        HorarioClase.objects.filter(curso=self.otro_curso, dia=h.dia, bloque=h.bloque).delete()
        r = self.client.post(reverse("horarios"), {"accion": "celda", "curso": self.otro_curso.pk, "dia": h.dia,
                                                   "bloque": h.bloque_id, "ac": otro.pk}, follow=True)
        self.assertContains(r, "ya tiene clase")

    def test_profesor_ve_su_horario_y_no_edita(self):
        from .horarios import generar
        generar(Curso.objects.filter(pk__in=[self.curso.pk, self.otro_curso.pk]), semilla=1)
        self.client.force_login(self.profe_mat)
        r = self.client.get(reverse("horarios"))
        self.assertContains(r, "Matemática")
        self.assertNotContains(r, "Generar horario")
        self.assertEqual(self.client.post(reverse("horarios"), {"accion": "generar", "curso": "todos"}).status_code, 403)


    def _preparar(self):
        from .horarios import generar
        from .models import BloqueHorario, HorarioClase
        self.client.force_login(self.utp)
        self.client.get(reverse("horarios"))
        generar(Curso.objects.filter(pk__in=[self.curso.pk, self.otro_curso.pk]), semilla=1)
        return BloqueHorario, HorarioClase

    def test_mover_a_bloque_libre_e_intercambiar(self):
        BloqueHorario, HorarioClase = self._preparar()
        bloques = list(BloqueHorario.objects.order_by("numero"))
        h = HorarioClase.objects.filter(curso=self.curso, asignatura_curso=self.len).first()
        # un bloque libre del curso donde el profesor(a) de lenguaje no tenga clase
        libre = next((d, b) for d in range(1, 6) for b in bloques
                     if not HorarioClase.objects.filter(curso=self.curso, dia=d, bloque=b).exists()
                     and not HorarioClase.objects.filter(asignatura_curso__profesor=self.len.profesor, dia=d, bloque=b).exists())
        r = self.client.post(reverse("horarios"), {"accion": "mover", "origen": h.pk, "dia": libre[0],
                                                   "bloque": libre[1].pk}, follow=True)
        self.assertContains(r, "queda fija")
        h.refresh_from_db()
        self.assertEqual((h.dia, h.bloque_id, h.fijo), (libre[0], libre[1].pk, True))
        # intercambio con una clase de matemática que no produzca topes
        for m in HorarioClase.objects.filter(curso=self.curso, asignatura_curso=self.mat):
            if not HorarioClase.objects.filter(asignatura_curso__profesor=self.profe_mat, dia=h.dia, bloque=h.bloque) \
                    .exclude(curso=self.curso).exists():
                break
        origen_m = (m.dia, m.bloque_id)
        r = self.client.post(reverse("horarios"), {"accion": "mover", "origen": h.pk, "dia": m.dia,
                                                   "bloque": m.bloque_id}, follow=True)
        self.assertContains(r, "Intercambiado")
        h.refresh_from_db(); m.refresh_from_db()
        self.assertEqual((h.dia, h.bloque_id), origen_m)
        self.assertEqual((m.dia, m.bloque_id), libre[0:1] + (libre[1].pk,))
        self.assertTrue(m.fijo)
        # deshacer devuelve las dos clases
        r = self.client.post(reverse("horarios"), {"accion": "deshacer"}, follow=True)
        self.assertContains(r, "Se deshizo")
        h.refresh_from_db(); m.refresh_from_db()
        self.assertEqual((h.dia, h.bloque_id), (libre[0], libre[1].pk))
        self.assertEqual((m.dia, m.bloque_id), origen_m)

    def test_mover_rechaza_tope_de_profesor(self):
        BloqueHorario, HorarioClase = self._preparar()
        otra = HorarioClase.objects.filter(curso=self.otro_curso, asignatura_curso__profesor=self.profe_mat).first()
        m = HorarioClase.objects.filter(curso=self.curso, asignatura_curso=self.mat).exclude(
            dia=otra.dia, bloque=otra.bloque).first()
        antes = (m.dia, m.bloque_id)
        r = self.client.post(reverse("horarios"), {"accion": "mover", "origen": m.pk, "dia": otra.dia,
                                                   "bloque": otra.bloque_id}, follow=True)
        self.assertContains(r, "ya tiene clase en")
        m.refresh_from_db()
        self.assertEqual((m.dia, m.bloque_id), antes)

    def test_regenerar_conserva_lo_movido_salvo_desde_cero(self):
        BloqueHorario, HorarioClase = self._preparar()
        bloques = list(BloqueHorario.objects.order_by("numero"))
        h = HorarioClase.objects.filter(curso=self.curso, asignatura_curso=self.len).first()
        libre = next((d, b) for d in range(1, 6) for b in bloques
                     if not HorarioClase.objects.filter(curso=self.curso, dia=d, bloque=b).exists()
                     and not HorarioClase.objects.filter(asignatura_curso__profesor=self.len.profesor, dia=d, bloque=b).exists())
        self.client.post(reverse("horarios"), {"accion": "mover", "origen": h.pk, "dia": libre[0], "bloque": libre[1].pk})
        r = self.client.post(reverse("horarios"), {"accion": "generar", "curso": "todos"}, follow=True)
        self.assertContains(r, "Se conservaron 1 clase")
        self.assertTrue(HorarioClase.objects.filter(pk=h.pk, dia=libre[0], bloque=libre[1], fijo=True).exists())
        self.client.post(reverse("horarios"), {"accion": "generar", "curso": "todos", "desde_cero": "1"})
        self.assertFalse(HorarioClase.objects.filter(fijo=True).exists())

    def test_profesor_no_mueve_bloques(self):
        BloqueHorario, HorarioClase = self._preparar()
        h = HorarioClase.objects.filter(curso=self.curso).first()
        self.client.force_login(self.profe_mat)
        r = self.client.post(reverse("horarios"), {"accion": "mover", "origen": h.pk, "dia": 5,
                                                   "bloque": BloqueHorario.objects.last().pk})
        self.assertEqual(r.status_code, 403)


    def _espacio_compartido(self):
        """Laboratorio para Lenguaje del curso y para una asignatura del otro curso con otro profesor(a)."""
        from .models import EspacioEspecial
        lab = EspacioEspecial.objects.create(nombre="Laboratorio", tipo="LAB", capacidad=1)
        otra_profe = User.objects.create_user("profe.lab", password="x")
        AsignaturaCurso.objects.filter(pk=self.len.pk).update(espacio=lab)
        ac = AsignaturaCurso.objects.create(curso=self.otro_curso, asignatura=self.len.asignatura, profesor=otra_profe,
                                            horas_semanales=Decimal("6"), espacio=lab)
        return lab, ac

    def test_generador_no_sobrepasa_el_espacio(self):
        from .horarios import generar, topes
        from .models import HorarioClase, anio_actual
        lab, ac = self._espacio_compartido()
        self.client.force_login(self.utp)
        self.client.get(reverse("horarios"))
        generar(Curso.objects.filter(pk__in=[self.curso.pk, self.otro_curso.pk]), semilla=2)
        en_lab = list(HorarioClase.objects.filter(asignatura_curso__espacio=lab).values_list("dia", "bloque"))
        self.assertGreater(len(en_lab), 8)
        self.assertEqual(len(en_lab), len(set(en_lab)))  # nunca dos cursos a la vez en el laboratorio
        self.assertEqual(topes(anio_actual())[0], [])

    def test_mover_rechaza_espacio_ocupado_y_avisa_topes(self):
        from .horarios import generar, topes
        from .models import HorarioClase, anio_actual
        lab, ac = self._espacio_compartido()
        self.client.force_login(self.utp)
        self.client.get(reverse("horarios"))
        generar(Curso.objects.filter(pk__in=[self.curso.pk, self.otro_curso.pk]), semilla=2)
        otra = HorarioClase.objects.filter(asignatura_curso=ac).first()
        h = HorarioClase.objects.filter(asignatura_curso=self.len).exclude(dia=otra.dia, bloque=otra.bloque).first()
        HorarioClase.objects.filter(curso=self.curso, dia=otra.dia, bloque=otra.bloque).delete()
        r = self.client.post(reverse("horarios"), {"accion": "mover", "origen": h.pk, "dia": otra.dia,
                                                   "bloque": otra.bloque_id}, follow=True)
        self.assertContains(r, "Laboratorio ya está ocupado por")
        # si el tope se crea por fuera (ej.: al asignar el espacio después), se avisa
        HorarioClase.objects.filter(pk=h.pk).update(dia=otra.dia, bloque=otra.bloque)
        avisos, ids = topes(anio_actual())
        self.assertEqual([a["tipo"] for a in avisos], ["espacio"])
        self.assertIn(h.pk, ids)
        r = self.client.get(reverse("horarios") + f"?curso={self.curso.pk}")
        self.assertContains(r, "Avisos de topes (1)")
        # un bloque puede hacerse en la sala del curso aunque la asignatura use el laboratorio
        self.client.post(reverse("horarios"), {"accion": "espacio_celda", "clase": h.pk, "espacio": "sala"})
        self.assertEqual(topes(anio_actual())[0], [])

    def test_pagina_de_espacios(self):
        from .models import EspacioEspecial
        self.client.force_login(self.utp)
        url = reverse("horarios_espacios")
        datos = {"accion": "espacios", "form-TOTAL_FORMS": "2", "form-INITIAL_FORMS": "0",
                 "form-0-nombre": "Gimnasio", "form-0-tipo": "GIM", "form-0-capacidad": "2", "form-0-activo": "on",
                 "form-1-nombre": "", "form-1-tipo": "OTRO", "form-1-capacidad": "1", "form-1-activo": "on"}
        self.assertEqual(self.client.post(url, datos).status_code, 302)
        gim = EspacioEspecial.objects.get(nombre="Gimnasio")
        self.client.post(url, {"accion": "por_asignatura", "asignatura": self.mat.asignatura_id, "espacio": gim.pk})
        self.assertEqual(AsignaturaCurso.objects.filter(asignatura=self.mat.asignatura, espacio=gim).count(), 2)
        self.assertContains(self.client.get(url), "Gimnasio")
        self.client.force_login(self.profe_mat)
        self.assertEqual(self.client.get(url).status_code, 403)


class AsistenciaDiariaHoraTests(BaseDatos):
    def test_toma_la_clase_de_las_diez(self):
        import datetime
        from .libro import asistencia_diaria
        from .models import AsistenciaClase, Clase
        dia = datetime.date(2026, 4, 6)
        temprano = Clase.objects.create(asignatura_curso=self.mat, fecha=dia, hora_inicio=datetime.time(8, 0),
                                        bloques=2, objetivo="x", asistencia_registrada=True)
        diez = Clase.objects.create(asignatura_curso=self.len, fecha=dia, hora_inicio=datetime.time(9, 45),
                                    bloques=2, objetivo="y", asistencia_registrada=True)
        AsistenciaClase.objects.create(clase=temprano, estudiante=self.est, estado="A")  # llegó tarde al colegio
        AsistenciaClase.objects.create(clase=diez, estudiante=self.est, estado="P")
        self.assertEqual(asistencia_diaria(self.curso)[(self.est.pk, dia)], "P")


class OATalleresTests(BaseDatos):
    def test_oa_propios_de_un_taller(self):
        from . import curriculo
        from .models import ObjetivoAprendizaje
        taller = Asignatura.objects.create(nombre="Taller de Robótica", tipo="TALLER")
        ac = AsignaturaCurso.objects.create(curso=self.curso, asignatura=taller, profesor=self.profe_mat)
        self.client.force_login(self.utp)
        self.client.post(reverse("curriculum"), {"asignatura_propia": taller.pk, "grado": 0, "numero": 1,
                                                 "texto": "Programar un robot simple con secuencias."})
        oa = ObjetivoAprendizaje.objects.get(asignatura_propia=taller)
        self.assertEqual(oa.asignatura, "otra")
        self.assertIn(oa, curriculo.oas_para(ac))
        self.assertNotIn(oa, curriculo.oas_para(self.mat))
        r = self.client.get(reverse("curriculum") + f"?asignatura=p{taller.pk}")
        self.assertContains(r, "Programar un robot")
        self.client.force_login(self.profe_mat)
        self.assertContains(self.client.get(reverse("clase_crear", args=[ac.pk])), "Programar un robot")


class ConceptosBasicaTests(BaseDatos):
    def test_ingreso_y_vista_con_conceptos(self):
        from .models import Establecimiento
        est = Establecimiento.actual()
        nivel = Nivel.objects.create(nombre="2° Básico", orden=2)
        curso = Curso.objects.create(nivel=nivel, letra="A", anio=2026)
        ac = AsignaturaCurso.objects.create(curso=curso, asignatura=self.mat.asignatura, profesor=self.profe_mat)
        alumno = Estudiante.objects.create(rut="15.555.555-8", nombres="Sofía", apellido_paterno="Rojas", curso=curso)
        ev = Evaluacion.objects.create(asignatura_curso=ac, nombre="Prueba", semestre=1)
        self.client.force_login(self.profe_mat)
        campo = f"n_{alumno.pk}_{ev.pk}"
        r = self.client.post(reverse("libro_notas", args=[ac.pk]), {campo: "MB"}, follow=True)
        self.assertContains(r, "no es una nota")  # sin la opción, «MB» no se acepta
        Establecimiento.objects.filter(pk=est.pk).update(conceptos_basica=True)
        self.client.post(reverse("libro_notas", args=[ac.pk]), {campo: "mb"})
        self.assertEqual(Calificacion.objects.get(evaluacion=ev).nota, Decimal("6.5"))
        r = self.client.get(reverse("libro_notas", args=[ac.pk]))
        self.assertContains(r, 'value="MB"')
        # 5° básico sigue con notas
        self.assertNotContains(self.client.get(reverse("libro_notas", args=[self.mat.pk])), "se evalúa con conceptos")


class ModulosAdministrativosTests(BaseDatos):
    def setUp(self):
        from .models import Funcionario
        self.f = Funcionario.objects.create(rut="11.111.111-1", nombres="Ana", apellido_paterno="Soto",
                                            horas_contrato=44)
        self.insp = User.objects.create_user("insp", password="x")
        Perfil.objects.create(usuario=self.insp, rol=Perfil.Rol.INSPECTOR)

    def test_asistencia_del_personal(self):
        from .models import AsistenciaFuncionario
        self.client.force_login(self.insp)
        url = reverse("asistencia_personal") + "?fecha=2026-05-04"
        self.client.post(url, {f"estado_{self.f.pk}": "T", f"atraso_{self.f.pk}": "15", f"entrada_{self.f.pk}": "08:15"})
        a = AsistenciaFuncionario.objects.get(funcionario=self.f)
        self.assertEqual((a.estado, a.minutos_atraso, a.fecha.isoformat()), ("T", 15, "2026-05-04"))
        r = self.client.get(reverse("asistencia_personal_mes") + "?mes=2026-05")
        self.assertContains(r, "Ana Soto")
        self.assertEqual(self.client.get(reverse("asistencia_personal_mes") + "?mes=2026-05&exportar=excel").status_code, 200)
        self.client.force_login(self.profe_mat)
        self.assertEqual(self.client.get(reverse("asistencia_personal")).status_code, 403)

    def test_pme_acciones_y_gastos(self):
        from .models import AccionPME, GastoSEP
        self.client.force_login(self.utp)
        self.client.get(reverse("pme") + "?anio=2026")
        self.client.post(reverse("pme_accion_nueva") + "?anio=2026", {
            "dimension": "PEDAGOGICA", "nombre": "Reforzamiento", "monto_sep": 1000000, "estado": "EJECUTADA",
            "avance": 20})
        accion = AccionPME.objects.get()
        self.assertEqual(accion.avance, 100)
        self.client.post(reverse("pme_gastos") + "?anio=2026", {"fecha": "2026-05-04", "accion": accion.pk,
                         "categoria": "RECURSOS", "detalle": "Textos", "monto": 250000})
        self.assertEqual(GastoSEP.objects.get().monto, 250000)
        r = self.client.get(reverse("pme") + "?anio=2026")
        self.assertContains(r, "Reforzamiento")
        self.assertContains(r, "$250.000")
        self.assertEqual(self.client.get(reverse("pme_gastos") + "?anio=2026&exportar=excel").status_code, 200)
        self.client.force_login(self.profe_mat)
        self.assertEqual(self.client.get(reverse("pme")).status_code, 403)


class DotacionTests(BaseDatos):
    def test_dotacion_vs_plan(self):
        from .models import Funcionario, anio_actual
        from .personal import dotacion
        Curso.objects.filter(pk=self.curso.pk).update(anio=anio_actual())
        AsignaturaCurso.objects.filter(pk=self.mat.pk).update(horas_semanales=Decimal("40"))
        AsignaturaCurso.objects.filter(pk=self.len.pk).update(horas_semanales=Decimal("6"))
        Funcionario.objects.create(rut="11.111.111-1", nombres="Mate", apellido_paterno="A", horas_contrato=44,
                                   usuario=self.profe_mat)
        Funcionario.objects.create(rut="22.222.222-2", nombres="Sin", apellido_paterno="Carga", horas_contrato=30)
        from .models import Establecimiento
        d = dotacion(Establecimiento.actual(), anio_actual())
        self.assertEqual(d["horas_plan"], Decimal("46"))
        estados = {x["f"].nombres: x["estado"] for x in d["filas"]}
        self.assertEqual(estados, {"Mate": "sobrecarga", "Sin": "sin_carga"})  # 40 h > 38,1 lectivas
        self.assertEqual([u for u, _ in d["sin_ficha"]], [self.profe_len])
        self.client.force_login(self.director)
        r = self.client.get(reverse("dotacion"))
        self.assertContains(r, "Sobrecargado")
        self.client.post(reverse("personal_nuevo"), {"establecimiento_destino": Establecimiento.actual().pk,
                         "rut": "33.333.333-3", "nombres": "Nueva", "apellido_paterno": "Docente", "cargo": "DOCENTE",
                         "tipo_contrato": "TITULAR", "horas_contrato": 30, "activo": "on"})
        self.assertTrue(Funcionario.objects.filter(nombres="Nueva").exists())


class HorarioImprimibleTests(HorariosTests):
    def test_pdf_una_hoja_por_curso(self):
        import re

        from .horarios import generar

        def paginas(contenido):
            return len(re.findall(rb"/Type\s*/Page[^s]", contenido))

        generar(Curso.objects.filter(pk__in=[self.curso.pk, self.otro_curso.pk]), semilla=1)
        self.client.force_login(self.utp)
        r = self.client.get(reverse("horarios_pdf") + f"?curso={self.curso.pk}")
        self.assertEqual(r["Content-Type"], "application/pdf")
        self.assertEqual(paginas(r.content), 1)
        r = self.client.get(reverse("horarios_pdf") + "?todos=cursos")
        self.assertEqual(paginas(r.content), 2)
        self.client.force_login(self.profe_mat)
        self.assertEqual(self.client.get(reverse("horarios_pdf") + f"?profesor={self.profe_mat.pk}").status_code, 200)
        self.assertEqual(self.client.get(reverse("horarios_pdf") + "?todos=cursos").status_code, 403)


class AsistenteCalendarioTests(BaseDatos):
    def setUp(self):
        import datetime
        self.hoy = datetime.date(2026, 5, 6)  # miércoles
        self.manana = datetime.date(2026, 5, 7)

    def test_eventos_por_rol_y_recordatorios_privados(self):
        from .models import EventoCalendario
        self.client.force_login(self.director)
        self.client.post(reverse("calendario"), {"titulo": "Consejo técnico", "tipo": "CONSEJO",
                                                 "fecha": "2026-05-07", "hora": "15:30", "roles": ["PROFESOR"]})
        self.assertEqual(EventoCalendario.todos.get().roles, ["PROFESOR"])
        self.client.force_login(self.profe_mat)
        r = self.client.get(reverse("calendario") + "?mes=2026-05")
        self.assertContains(r, "Consejo técnico")
        self.assertContains(r, "Solo para mí (recordatorio)")
        # un profesor no publica para todo el establecimiento: sin alcance queda como recordatorio propio
        self.client.post(reverse("calendario"), {"titulo": "Llamar apoderado", "tipo": "CONSEJO", "fecha": "2026-05-07",
                                                 "roles": [], "privado": ""}, follow=True)
        rec = EventoCalendario.todos.get(titulo="Llamar apoderado")
        self.assertTrue(rec.privado)
        self.assertEqual(rec.tipo, "RECORDATORIO")
        # evento de curso: lo ven los profesores de ese curso y los cargos directivos, no otros
        self.client.post(reverse("calendario"), {"titulo": "Salida pedagógica", "tipo": "ACTIVIDAD", "fecha": "2026-05-08",
                                                 "alcance": "CURSO", "curso": self.curso.pk})
        self.assertEqual(EventoCalendario.todos.get(titulo="Salida pedagógica").alcance, "CURSO")
        self.client.post(reverse("calendario"), {"titulo": "Para todos", "tipo": "ACTIVIDAD", "fecha": "2026-05-08",
                                                 "alcance": "ESTABLECIMIENTO"})
        self.assertFalse(EventoCalendario.todos.filter(titulo="Para todos").exists())  # no es cargo directivo
        self.client.force_login(self.profe_len)  # jefe del mismo curso
        self.assertContains(self.client.get(reverse("calendario") + "?mes=2026-05"), "Salida pedagógica")
        otro = User.objects.create_user("otro.profe", password="x")
        Perfil.objects.create(usuario=otro, rol=Perfil.Rol.PROFESOR)
        self.client.force_login(otro)
        self.assertNotContains(self.client.get(reverse("calendario") + "?mes=2026-05"), "Salida pedagógica")
        self.client.force_login(self.utp)  # cargos directivos: calendario completo, sin recordatorios ajenos
        r = self.client.get(reverse("calendario") + "?mes=2026-05")
        self.assertContains(r, "Consejo técnico")
        self.assertContains(r, "Salida pedagógica")
        self.assertNotContains(r, "Llamar apoderado")
        self.assertContains(r, "Glorias Navales")  # feriado fijo del 21 de mayo

    def test_destinatarios_y_jerarquia(self):
        """Primero se elige el destinatario; cada cargo convoca a su nivel y a los inferiores, nunca hacia arriba."""
        from .models import Establecimiento, EventoCalendario, Sostenedor
        est = Establecimiento.actual()
        est.sostenedor = Sostenedor.objects.create(nombre="Corporación")
        est.save()
        sost = User.objects.create_user("sost", password="x")
        Perfil.objects.create(usuario=sost, rol=Perfil.Rol.SOSTENEDOR, sostenedor=est.sostenedor)
        # el director no ve ni puede marcar al sostenedor
        self.client.force_login(self.director)
        r = self.client.get(reverse("calendario"))
        self.assertContains(r, 'value="DIRECTOR"')
        self.assertNotContains(r, 'value="SOSTENEDOR"')
        self.client.post(reverse("calendario"), {"titulo": "Reunión con sostenedor", "tipo": "REUNION",
                                                 "fecha": "2026-05-07", "destinatario": "FUNCIONARIOS",
                                                 "roles": ["SOSTENEDOR", "UTP"]})
        self.assertFalse(EventoCalendario.todos.filter(titulo="Reunión con sostenedor").exists())
        # sin marcar = todos los cargos que puede convocar (sin el sostenedor)
        self.client.post(reverse("calendario"), {"titulo": "Consejo general", "tipo": "CONSEJO", "fecha": "2026-05-07",
                                                 "destinatario": "FUNCIONARIOS", "alcance": "CURSO"})
        consejo = EventoCalendario.todos.get(titulo="Consejo general")
        self.assertEqual(consejo.alcance, "ESTABLECIMIENTO")
        self.assertIn("PROFESOR", consejo.roles)
        self.assertIn("DIRECTOR", consejo.roles)
        self.assertNotIn("SOSTENEDOR", consejo.roles)
        # para estudiantes: no lleva cargos aunque vengan marcados
        self.client.post(reverse("calendario"), {"titulo": "Salida al museo", "tipo": "ACTIVIDAD", "fecha": "2026-05-08",
                                                 "destinatario": "ESTUDIANTES", "alcance": "CURSO",
                                                 "curso": self.curso.pk, "roles": ["UTP"]})
        salida = EventoCalendario.todos.get(titulo="Salida al museo")
        self.assertEqual((salida.alcance, salida.roles, salida.curso), ("CURSO", [], self.curso))
        # la UTP no convoca a la dirección
        self.client.force_login(self.utp)
        self.assertNotContains(self.client.get(reverse("calendario")), 'value="DIRECTOR"')
        self.client.post(reverse("calendario"), {"titulo": "Citación", "tipo": "REUNION", "fecha": "2026-05-07",
                                                 "destinatario": "FUNCIONARIOS", "roles": ["DIRECTOR"]})
        self.assertFalse(EventoCalendario.todos.filter(titulo="Citación").exists())
        # ni elimina lo que publicó la dirección
        self.client.post(reverse("evento_eliminar", args=[consejo.pk]))
        self.assertTrue(EventoCalendario.todos.filter(pk=consejo.pk).exists())
        # un profesor no publica para funcionarios
        self.client.force_login(self.profe_mat)
        self.assertNotContains(self.client.get(reverse("calendario")), 'value="FUNCIONARIOS"')
        self.client.post(reverse("calendario"), {"titulo": "Convoco a UTP", "tipo": "REUNION", "fecha": "2026-05-07",
                                                 "destinatario": "FUNCIONARIOS", "roles": ["PROFESOR"]})
        self.assertFalse(EventoCalendario.todos.filter(titulo="Convoco a UTP").exists())
        # el sostenedor sí convoca a la dirección y solo ve lo que lo convoca
        self.client.force_login(sost)
        r = self.client.get(reverse("calendario") + "?mes=2026-05")
        self.assertContains(r, 'value="SOSTENEDOR"')
        self.assertNotContains(r, "Consejo general")
        self.client.post(reverse("calendario"), {"titulo": "Reunión de directores", "tipo": "REUNION",
                                                 "fecha": "2026-05-12", "destinatario": "FUNCIONARIOS",
                                                 "roles": ["DIRECTOR"]})
        self.assertEqual(EventoCalendario.todos.get(titulo="Reunión de directores").roles, ["DIRECTOR"])
        self.client.force_login(self.director)
        r = self.client.get(reverse("calendario") + "?mes=2026-05")
        self.assertContains(r, "Reunión de directores")
        self.assertContains(r, "(para: Dirección)")

    def test_avisos_del_docente(self):
        from .asistente import calcular
        from .models import EventoCalendario
        Evaluacion.objects.create(asignatura_curso=self.mat, nombre="Prueba 2", semestre=1,
                                  fecha=self.hoy.replace(day=8))
        EventoCalendario.objects.create(titulo="Reunión de apoderados", tipo="APODERADOS", fecha=self.manana)
        titulos = [a["titulo"] for a in calcular(self.profe_mat, hoy=self.hoy)]
        self.assertTrue(any("evaluación en los próximos 7 días" in t for t in titulos), titulos)
        self.assertIn("Mañana: Reunión de apoderados", titulos)
        self.assertFalse(any("evaluación" in t for t in (a["titulo"] for a in calcular(self.profe_len, hoy=self.hoy))))

    def test_viernes_avisa_lo_del_lunes(self):
        import datetime
        from .asistente import calcular
        from .models import EventoCalendario
        EventoCalendario.objects.create(titulo="Acto cívico", tipo="ACTIVIDAD", fecha=datetime.date(2026, 5, 11))
        titulos = [a["titulo"] for a in calcular(self.profe_mat, hoy=datetime.date(2026, 5, 8))]
        self.assertIn("El lunes 11: Acto cívico", titulos)

    def test_campana_y_aviso_emergente_una_vez_al_dia(self):
        from django.utils import timezone
        from .models import EventoCalendario
        EventoCalendario.objects.create(titulo="Consejo escolar", tipo="CONSEJO", fecha=timezone.localdate())
        self.client.force_login(self.director)
        r = self.client.get(reverse("inicio"))
        self.assertContains(r, "modalAsistente")
        self.assertContains(r, "Consejo escolar")
        r = self.client.get(reverse("inicio"))
        self.assertNotContains(r, "modalAsistente")
        self.assertContains(r, "Avisos del asistente")
        self.assertContains(self.client.get(reverse("asistente")), "Consejo escolar")

    def test_ia_opcional_no_envia_nombres(self):
        import os
        from unittest import mock
        from django.utils import timezone
        from .models import Establecimiento, EventoCalendario
        self.client.force_login(self.director)
        self.assertNotContains(self.client.get(reverse("asistente")), "Pedir sugerencias a la IA")
        self.assertEqual(self.client.post(reverse("asistente_ia")).status_code, 403)
        est = Establecimiento.actual()
        est.asistente_ia = True
        est.save()
        EventoCalendario.objects.create(titulo="Consejo escolar", tipo="CONSEJO", fecha=timezone.localdate())
        respuesta = mock.Mock(stop_reason="end_turn", content=[mock.Mock(type="text", text="• Prepare el consejo.")])
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-prueba"}), mock.patch("anthropic.Anthropic") as cliente:
            cliente.return_value.beta.messages.create.return_value = respuesta
            self.assertContains(self.client.get(reverse("asistente")), "Pedir sugerencias a la IA")
            self.client.post(reverse("asistente_ia"))
            kwargs = cliente.return_value.beta.messages.create.call_args.kwargs
            self.assertEqual(kwargs["model"], "claude-opus-5-5")
            enviado = kwargs["messages"][0]["content"]
            self.assertNotIn("Consejo escolar", enviado)  # el título es texto libre: solo va el tipo de evento
            self.assertIn("Consejo de profesores", enviado)
            self.assertNotIn("Pérez", enviado)
            self.assertContains(self.client.get(reverse("asistente")), "Prepare el consejo.")


class CurriculumCompletoTests(BaseDatos):
    def test_claves_de_formacion_general_y_electivos(self):
        from . import curriculo
        self.assertEqual(curriculo.clave_asignatura("Física", "DIFERENCIADA"), "e_fisica")
        self.assertEqual(curriculo.clave_asignatura("Física", "ASIGNATURA"), "ciencias")
        self.assertEqual(curriculo.clave_asignatura("Ciencias para la Ciudadanía"), "ciencias_ciudadania")
        self.assertEqual(curriculo.clave_asignatura("Educación Ciudadana"), "ciudadania")
        self.assertEqual(curriculo.clave_asignatura("Límites, Derivadas e Integrales", "DIFERENCIADA"),
                         "e_limites_derivadas_e_integrales")
        self.assertEqual(len(curriculo.electivos()), 27)

    def test_oa_de_otras_asignaturas_y_electivos(self):
        from . import curriculo
        from .models import ObjetivoAprendizaje
        curriculo.cargar_oficiales(ObjetivoAprendizaje)
        musica = AsignaturaCurso.objects.create(curso=self.curso, asignatura=Asignatura.objects.create(nombre="Música"))
        self.assertEqual(curriculo.oas_para(musica).count(), 7)  # 5° básico: OA 1 a 7
        nivel = Nivel.objects.create(nombre="III Medio", orden=13)
        tercero = Curso.objects.create(nivel=nivel, letra="A", anio=2026)
        electivo = AsignaturaCurso.objects.create(curso=tercero, asignatura=Asignatura.objects.create(
            nombre="Biología de los Ecosistemas", tipo=Asignatura.Tipo.DIFERENCIADA))
        self.assertEqual(curriculo.oas_para(electivo).count(), 5)
        for nombre in ("Filosofía", "Inglés", "Educación Física y Salud", "Orientación", "Lengua y Literatura"):
            ac = AsignaturaCurso.objects.create(curso=tercero, asignatura=Asignatura.objects.get_or_create(nombre=nombre)[0])
            self.assertGreater(curriculo.oas_para(ac).count(), 0, nombre)

    def test_cursos_ordenados_por_nivel_y_letra(self):
        cuarto = Nivel.objects.create(nombre="4° Básico", orden=4)
        Curso.objects.create(nivel=cuarto, letra="B", anio=2026)
        Curso.objects.create(nivel=cuarto, letra="A", anio=2026)
        self.client.force_login(self.director)
        html = self.client.get(reverse("cursos") + "?anio=2026").content.decode()
        posiciones = [html.index(t) for t in ("4° Básico A", "4° Básico B", "5° Básico A", "5° Básico B")]
        self.assertEqual(posiciones, sorted(posiciones))


class DocumentosConvivenciaTests(BaseDatos):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.conv = User.objects.create_user("conv", password="x")
        Perfil.objects.create(usuario=cls.conv, rol=Perfil.Rol.CONVIVENCIA)

    def test_todos_los_documentos_generan_word(self):
        from io import BytesIO
        from docx import Document
        from . import convivencia_docs as docs
        from .models import Establecimiento
        self.assertIn("DESREGULACION", docs.POR_PROTOCOLO)
        for clave in docs.TODOS:
            contenido = docs.generar_docx(clave, Establecimiento.actual())
            texto = "\n".join(p.text for p in Document(BytesIO(contenido)).paragraphs)
            self.assertIn(docs.TODOS[clave]["titulo"].split(" (")[0][:30], texto, clave)
        acta = docs.generar_docx("acta-activacion", Establecimiento.actual(), self.est, "Encargada")
        tabla = Document(BytesIO(acta)).tables[0]
        self.assertEqual(tabla.cell(1, 1).text, "12.345.678-5")

    def test_convivencia_no_ve_curriculum_y_tiene_acceso_rapido(self):
        self.client.force_login(self.conv)
        r = self.client.get(reverse("inicio"))
        self.assertNotContains(r, "Currículum (OA)")
        self.assertNotContains(r, "Mis asignaturas")
        self.assertContains(r, "Entrevista rápida")
        self.assertContains(r, "Protocolos y normativa")
        self.client.force_login(self.utp)
        self.assertContains(self.client.get(reverse("inicio")), "Currículum (OA)")

    def test_vistas_de_documentos_y_entrevista_rapida(self):
        self.client.force_login(self.conv)
        r = self.client.get(reverse("convivencia_documentos"))
        self.assertContains(r, "desregulación emocional")
        r = self.client.get(reverse("convivencia_documento", args=["desregulacion"]))
        self.assertContains(r, "PAEC")
        self.assertContains(r, "?protocolo=DESREGULACION")
        r = self.client.get(reverse("convivencia_documento_docx", args=["pgce"]))
        self.assertEqual(r.status_code, 200)
        self.assertIn("wordprocessingml", r["Content-Type"])
        self.assertEqual(self.client.get(reverse("convivencia_documento", args=["no-existe"])).status_code, 404)
        r = self.client.get(reverse("convivencia_entrevista") + "?q=pérez&protocolo=DESREGULACION")
        self.assertContains(r, "Ana")
        self.assertContains(r, reverse("entrevista_crear", args=[self.est.pk]) + "?protocolo=DESREGULACION")
        r = self.client.get(reverse("entrevista_crear", args=[self.est.pk]) + "?protocolo=DESREGULACION")
        self.assertEqual(r.context["form"].initial["tipo"], "PROTOCOLO")
        # un profesor de asignatura lee los protocolos, pero no usa la entrevista rápida ni descarga datos de otros
        self.client.force_login(self.profe_mat)
        self.assertEqual(self.client.get(reverse("convivencia_documentos")).status_code, 200)
        self.assertEqual(self.client.get(reverse("convivencia_entrevista")).status_code, 403)
        url = reverse("convivencia_documento_docx", args=["acta-activacion"]) + f"?estudiante={self.est.pk}"
        self.assertEqual(self.client.get(url).status_code, 403)


class OANivelesDelEstablecimientoTests(TestCase):
    def test_liceo_solo_ve_media_y_el_nivel_anterior(self):
        from .curriculo import grado_minimo_oficial
        from .models import Establecimiento, ObjetivoAprendizaje
        est = Establecimiento.actual()
        est.oferta = Establecimiento.Oferta.HC
        est.save()
        self.assertEqual(grado_minimo_oficial(est), 8)  # sin cursos: según la oferta
        Curso.objects.create(nivel=Nivel.objects.create(nombre="I Medio", orden=9), letra="A", anio=2026)
        grados = set(ObjetivoAprendizaje.disponibles().values_list("grado", flat=True))
        self.assertEqual(min(grados - {0}), 8)
        self.assertIn(12, grados)
        Curso.objects.create(nivel=Nivel.objects.create(nombre="7° Básico", orden=7), letra="A", anio=2026)
        self.assertEqual(grado_minimo_oficial(est), 6)
        est.oferta = Establecimiento.Oferta.BASICA
        est.save()
        Curso.objects.create(nivel=Nivel.objects.create(nombre="1° Básico", orden=1), letra="A", anio=2026)
        self.assertEqual(min(set(ObjetivoAprendizaje.disponibles().values_list("grado", flat=True)) - {0}), 1)


class RevisionPMETests(BaseDatos):
    @staticmethod
    def _docx_pme():
        from io import BytesIO
        from docx import Document
        d = Document()
        d.add_paragraph("Dimensión: Gestión Pedagógica")
        d.add_paragraph("Objetivo Estratégico: Instalar la evaluación formativa en todas las asignaturas.")
        t = d.add_table(rows=0, cols=2)
        for k, v in [("Nombre de la acción", "Talleres de lectura con familias"),
                     ("Descripción", "Talleres mensuales con apoderados para fomentar la lectura en el hogar."),
                     ("Fecha Inicio", "01/04/2026"), ("Fecha Término", "30/10/2026"),
                     ("Responsable", "Jefe(a) de UTP"), ("Monto SEP", "$800.000")]:
            fila = t.add_row().cells
            fila[0].text, fila[1].text = k, v
        salida = BytesIO()
        d.save(salida)
        return salida.getvalue()

    def test_lectura_del_archivo_y_coherencia(self):
        from openpyxl import Workbook
        from io import BytesIO
        from . import revision_pme as rv
        datos = rv.analizar_pme(rv.extraer_texto("pme.docx", self._docx_pme()))
        self.assertEqual(len(datos["objetivos"]), 1)
        accion = datos["acciones"][0]
        self.assertEqual((accion["nombre"], accion["dimension"], accion["inicio"]),
                         ("Talleres de lectura con familias", "PEDAGOGICA", "01/04/2026"))
        wb = Workbook()
        wb.active.append(["Dimensión", "Nombre Acción", "Descripción", "Responsable"])
        wb.active.append(["Liderazgo", "Cuenta pública participativa", "Presentar avances del PME", "Director(a)"])
        salida = BytesIO()
        wb.save(salida)
        datos = rv.analizar_pme(rv.extraer_texto("pme.xlsx", salida.getvalue()))
        self.assertEqual(datos["acciones"][0]["dimension"], "LIDERAZGO")
        with self.assertRaises(ValueError):
            rv.extraer_texto("foto.png", b"x")
        self.assertEqual(rv.leer_pei("VISIÓN\nSer una escuela lectora.\nSellos\n- Lectura\n- Medio ambiente\n")["sellos"],
                         "Lectura\nMedio ambiente")

    def test_revision_comentarios_importacion_e_informe(self):
        from .models import AccionPME, ComentarioPME, DocumentoPME, PlanMejoramiento, ProyectoEducativo
        plan = PlanMejoramiento.objects.create(anio=2026)
        AccionPME.objects.create(plan=plan, dimension="PEDAGOGICA", nombre="Plan lector en todos los cursos",
                                 descripcion="Lectura diaria de 15 minutos")
        ProyectoEducativo.objects.create(mision="Formar lectores", vision="Escuela lectora",
                                         sellos="Lectura y pensamiento crítico\nCuidado del medio ambiente")
        self.client.force_login(self.director)
        r = self.client.get(reverse("pme_revision") + "?anio=2026")
        self.assertEqual(r.context["coherencia"]["sellos_cubiertos"], 1)
        self.assertContains(r, "Cuidado del medio ambiente")
        self.assertContains(r, "Ninguna acción lo aborda")
        self.assertContains(r, "Desarrollando las capacidades profesionales")
        # archivo del PME
        from django.core.files.uploadedfile import SimpleUploadedFile
        self.client.post(reverse("pme_documento_subir"), {"anio": "2026", "archivo": SimpleUploadedFile(
            "pme.docx", self._docx_pme())})
        doc = DocumentoPME.objects.get()
        self.assertEqual(len(doc.datos["acciones"]), 1)
        self.client.post(reverse("pme_documento_importar", args=[doc.pk]))
        nueva = AccionPME.objects.get(nombre="Talleres de lectura con familias")
        self.assertEqual((nueva.monto_sep, nueva.inicio.month), (800000, 4))
        self.client.post(reverse("pme_documento_importar", args=[doc.pk]))  # no duplica
        self.assertEqual(AccionPME.objects.count(), 2)
        # comentarios: cualquier perfil que ve el PME comenta; solo el autor o gestión los cierra
        self.client.post(reverse("pme_revision") + "?anio=2026", {"tipo": "SUGERENCIA", "texto": "Agregar huerto escolar."})
        c = ComentarioPME.objects.get()
        self.client.force_login(self.utp)
        self.client.post(reverse("pme_comentario_accion", args=[c.pk]))
        c.refresh_from_db()
        self.assertTrue(c.resuelto)
        r = self.client.get(reverse("pme_revision_informe") + "?anio=2026")
        self.assertIn("wordprocessingml", r["Content-Type"])
        # un profesor no accede
        self.client.force_login(self.profe_mat)
        self.assertEqual(self.client.get(reverse("pme_revision")).status_code, 403)

    def test_revision_con_ia_opcional(self):
        import os
        from unittest import mock
        from .models import ComentarioPME, Establecimiento, PlanMejoramiento, ProyectoEducativo
        PlanMejoramiento.objects.create(anio=2026, objetivo_general="Mejorar la lectura")
        ProyectoEducativo.objects.create(sellos="Lectura")
        self.client.force_login(self.director)
        self.assertEqual(self.client.post(reverse("pme_revision_ia"), {"anio": "2026"}).status_code, 403)
        est = Establecimiento.actual()
        est.asistente_ia = True
        est.save()
        respuesta = mock.Mock(stop_reason="end_turn", content=[mock.Mock(type="text", text="1) Fortalezas: foco lector.")])
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-prueba"}), mock.patch("anthropic.Anthropic") as cliente:
            cliente.return_value.beta.messages.create.return_value = respuesta
            self.assertContains(self.client.get(reverse("pme_revision") + "?anio=2026"), "Revisión con IA")
            self.client.post(reverse("pme_revision_ia"), {"anio": "2026"})
            enviado = cliente.return_value.beta.messages.create.call_args.kwargs["messages"][0]["content"]
            self.assertIn("Sellos: Lectura", enviado)
            self.assertNotIn("Pérez", enviado)
        self.assertEqual(ComentarioPME.objects.get().tipo, "IA")


# Reporte de Comunidad Escolar: misma estructura que el archivo real, con contenido inventado.
REPORTE_CE = """Reporte
Fase Estratégica
Fecha de Creación: 10/01/2026 10:00 hrs.
Nombre Establecimiento: ESCUELA DE PRUEBA
RBD: 9999
Análisis PEI
Síntesis de los componentes del PEI
Visión Ser una escuela que forma lectores críticos
y ciudadanos responsables.
Misión Entregar una educación de calidad con participación de las familias.
Sello 1 Lectura y pensamiento crítico
Sello 2 Cuidado del medio ambiente
Valores y Competencias
VALORES: respeto, responsabilidad.
Vinculación PEI con el Modelo de la Gestión Escolar
Planificación Estratégica
Objetivos y Metas
Dimensiones Objetivo Estratégico Meta Estratégica
Gestión Pedagógica
Mejorar la comprensión lectora de todos
los estudiantes.
El 80% de los estudiantes mejora su
nivel lector.
Liderazgo
Fortalecer el trabajo colaborativo docente.
El 90% de los docentes participa en comunidades de aprendizaje.
Estrategias
Estrategias de mejoramiento
Reporte
Planificación Anual
Fecha de Creación: 10/01/2026 10:01 hrs.
Planificación Anual
Acciones
Dimension Gestión Pedagógica
Objetivo Estratégico Mejorar la comprensión lectora de todos
los estudiantes.
Estrategia Plan lector institucional.
Subdimensiones * Gestión del currículum
Acción Plan lector diario.
Descripcion
Todos los cursos leen 15 minutos al inicio de la jornada
con textos seleccionados por el CRA.
Fecha Inicio 02/3/2026
Fecha Termino 30/11/2026
Programa Asociado SEP
Responsable Jefe técnico.
Recursos Necesarios Ejecución Libros y material de lectura.
Ate No
Tic CRA
Plan(es)
Plan de Apoyo a la Inclusión-
Medios de Verificación
Registro de lectura por curso.-
-
Monto Subvención General $0
Monto SEP $2.500.000
Monto PIE $0
Monto Total $2.500.000
Dimension Liderazgo
Objetivo Estratégico Fortalecer el trabajo colaborativo docente.
Estrategia Comunidades de aprendizaje.
Subdimensiones * Liderazgo del director
Acción Comunidades de aprendizaje docente
Descripcion
Reuniones quincenales de reflexión pedagógica.
Fecha Inicio 04/3/2026
Fecha Termino 27/11/2026
Programa Asociado SEP
Responsable Director
Medios de Verificación
Actas.-
Monto SEP $0
Monto Total $0
Reporte
Implementación y Monitoreo
Fecha de Creación: 10/01/2026 10:02 hrs.
Acciones
Dimension Gestión Pedagógica
Estrategia Plan lector institucional.
Acción Plan lector diario.
Descripcion
Todos los cursos leen 15 minutos al inicio de la jornada.
Nivel de ejecución Implementado (60%)
Fecha Inicio 02/3/2026
Monto Total $2.500.000
"""


class ReporteComunidadEscolarTests(BaseDatos):
    def test_lee_pei_objetivos_metas_y_acciones(self):
        from . import revision_pme as rv
        d = rv.analizar_pme(REPORTE_CE)
        self.assertEqual(d["formato"], "Comunidad Escolar")
        self.assertEqual(d["pei"]["sellos"], "Lectura y pensamiento crítico\nCuidado del medio ambiente")
        self.assertIn("ciudadanos responsables", d["pei"]["vision"])
        self.assertEqual([o["dimension"] for o in d["objetivos"]], ["PEDAGOGICA", "LIDERAZGO"])
        self.assertTrue(d["metas"][0]["texto"].startswith("El 80%"))
        self.assertEqual(len(d["acciones"]), 2)  # la acción repetida en Implementación se fusiona
        a = d["acciones"][0]
        self.assertEqual((a["nombre"], a["monto"], a["nivel"], a["responsable"]),
                         ("Plan lector diario", "$2.500.000", "Implementado (60%)", "Jefe técnico."))
        self.assertEqual(rv.nivel_ejecucion(a["nivel"]), ("PROCESO", 60))

    def test_subir_importar_y_usar_pei(self):
        from .models import AccionPME, DocumentoPME, PlanMejoramiento, ProyectoEducativo
        PlanMejoramiento.objects.create(anio=2026)
        self.client.force_login(self.director)
        self.client.post(reverse("pme_documento_subir"), {"anio": "2026", "archivo": SimpleUploadedFile(
            "pme.txt", REPORTE_CE.encode())})
        doc = DocumentoPME.objects.get()
        self.assertContains(self.client.get(reverse("pme_revision") + "?anio=2026"), "Reporte de Comunidad Escolar")
        self.client.post(reverse("pme_documento_pei", args=[doc.pk]))
        self.assertEqual(ProyectoEducativo.objects.get().lista_sellos(),
                         ["Lectura y pensamiento crítico", "Cuidado del medio ambiente"])
        self.client.post(reverse("pme_documento_importar", args=[doc.pk]))
        a = AccionPME.objects.get(nombre="Plan lector diario")
        self.assertEqual((a.monto_sep, a.avance, a.estado, a.inicio.day, a.responsable), (2500000, 60, "PROCESO", 2, "Jefe técnico"))
        self.assertEqual(AccionPME.objects.get(nombre="Comunidades de aprendizaje docente").dimension, "LIDERAZGO")


class PlanesTerritorialesTests(BaseDatos):
    def test_pel_pal_y_alineamiento_del_pme(self):
        from .models import (AccionPME, Establecimiento, InstrumentoTerritorial, PlanMejoramiento, Sostenedor)
        sost = Sostenedor.objects.create(nombre="SLEP de prueba", es_slep=True)
        est = Establecimiento.actual()
        est.sostenedor = sost
        est.save()
        admin = User.objects.create_user("admin.slep", password="x")
        Perfil.objects.create(usuario=admin, rol=Perfil.Rol.ADMIN_SOSTENEDOR, sostenedor=sost)
        self.client.force_login(admin)
        self.client.post(reverse("red_planes"), {"tipo": "PEL", "anio_inicio": 2025, "anio_fin": 2030,
                                                 "objetivos": "Asistencia y retención escolar\nInfraestructura de calidad"})
        self.client.post(reverse("red_planes"), {"tipo": "PAL", "anio_inicio": 2026, "anio_fin": 2026, "objetivos": ""})
        self.assertEqual(InstrumentoTerritorial.objects.count(), 1)  # el PAL sin objetivos no se guarda
        plan = PlanMejoramiento.objects.create(anio=2026)
        AccionPME.objects.create(plan=plan, dimension="CONVIVENCIA", nombre="Plan de asistencia escolar",
                                 descripcion="Seguimiento semanal de la asistencia")
        with mock.patch("academico.red.anio_actual", return_value=2026):
            r = self.client.get(reverse("red_planes"))
        fila = r.context["filas"][0]
        self.assertEqual(fila["t"]["planes"][0]["cubiertos"], 1)
        self.assertIsNotNone(fila["t"]["enep"])
        self.client.force_login(self.director)
        r = self.client.get(reverse("pme_revision") + "?anio=2026")
        self.assertContains(r, "Alineamiento con SLEP de prueba")
        self.assertContains(r, "Infraestructura de calidad")
        self.assertTrue(any("Plan Estratégico Local" in t for _, t in r.context["sugerencias"]))
        self.client.force_login(self.profe_mat)
        self.assertEqual(self.client.get(reverse("red_planes")).status_code, 403)


class PermisosPorEstablecimientoTests(BaseDatos):
    def test_superadmin_define_modulos_y_cargos(self):
        from .models import Establecimiento, Sostenedor
        sa = User.objects.create_user("sa", password="x")
        Perfil.objects.create(usuario=sa, rol="SUPERADMIN")
        conv = User.objects.create_user("conv", password="x")
        Perfil.objects.create(usuario=conv, rol=Perfil.Rol.CONVIVENCIA)
        est = Establecimiento.actual()
        self.client.force_login(sa)
        datos = {"nombre": est.nombre, "oferta": est.oferta, "activo": "on",
                 "modulos": ["libro", "notas", "pie", "utp", "convivencia", "protocolos", "asistente", "sep", "revision_pme"]}
        from .tareas import TAREAS
        for codigo, tarea in TAREAS.items():  # casillas tal como vienen por defecto
            for rol in tarea["roles"]:
                datos[f"t__{codigo}__{rol}"] = "on"
        for rol in ("PROFESOR", "EDUCADORA", "SECRETARIA", "ADMIN", "PIE", "CICLO", "UTP", "ORIENTADOR", "DUPLA",
                    "INSPECTOR", "INVENTARIO"):
            datos.pop(f"t__protocolos_ver__{rol}", None)  # el profesor no ve los protocolos
        datos["t__ensayos__DIRECTOR"] = "on"  # y Dirección también usa Ensayos
        r = self.client.post(reverse("plataforma_editar", args=[est.pk]), datos)
        self.assertEqual(r.status_code, 302)
        est.refresh_from_db()
        self.assertEqual(est.permisos_tareas["protocolos_ver"], ["DIRECTOR", "CONVIVENCIA", "SOSTENEDOR", "ADMIN_SOSTENEDOR"])
        self.assertEqual(est.permisos_tareas["ensayos"], ["DIRECTOR", "UTP"])
        self.assertEqual(set(est.permisos_tareas), {"protocolos_ver", "ensayos"})
        self.client.force_login(conv)
        self.assertEqual(self.client.get(reverse("convivencia_documentos")).status_code, 200)
        self.assertEqual(self.client.get(reverse("ensayos")).status_code, 403)
        self.client.force_login(self.profe_mat)
        self.assertEqual(self.client.get(reverse("convivencia_documentos")).status_code, 403)
        self.assertNotContains(self.client.get(reverse("inicio")), 'href="/convivencia/documentos/"')
        self.client.force_login(self.director)
        self.assertEqual(self.client.get(reverse("ensayos")).status_code, 200)
        # la Dirección también ajusta las casillas desde Configuración
        datos_conf = {"seccion": "permisos", **{k: v for k, v in datos.items() if k.startswith("t__")}}
        datos_conf.pop("t__ensayos__DIRECTOR")
        self.client.post(reverse("configuracion"), datos_conf)
        est.refresh_from_db()
        self.assertNotIn("ensayos", est.permisos_tareas)
        self.assertEqual(self.client.get(reverse("ensayos")).status_code, 403)
        # el sostenedor puede quitar un módulo a todos sus establecimientos
        sost = Sostenedor.objects.create(nombre="Red", modulos=["libro", "notas", "pie", "utp", "convivencia"])
        est.sostenedor = sost
        est.save()
        self.client.force_login(self.director)
        self.assertEqual(self.client.get(reverse("pme")).status_code, 403)


class EnsayosTests(BaseDatos):
    def test_crear_ensayo_respuestas_excel_y_analisis(self):
        from openpyxl import load_workbook
        from .models import Ensayo, ResultadoSimce
        self.client.force_login(self.utp)  # Ensayos: solo UTP
        r = self.client.post(reverse("ensayos"), {"tipo": "SIMCE", "prueba": "MAT", "curso": self.curso.pk,
                                                  "nombre": "Ensayo 1", "fecha": "2026-06-01", "n_preguntas": 4,
                                                  "pauta": "a b c d"})
        e = Ensayo.objects.get()
        self.assertEqual([p["clave"] for p in e.preguntas], list("ABCD"))
        url = reverse("ensayo_detalle", args=[e.pk])
        self.client.post(url, {"accion": "pauta", "clave_0": "A", "clave_1": "B", "clave_2": "C", "clave_3": "D",
                               "hab_0": "Conocer", "hab_1": "Conocer", "hab_2": "Razonar", "hab_3": "Razonar",
                               "oa_0": "MA05 OA01", "oa_1": "MA05 OA01", "oa_2": "MA05 OA02", "oa_3": "MA05 OA02"})
        self.client.post(url, {"accion": "respuestas", f"r_{self.est.pk}": "abcx"})  # la x se descarta
        # planilla Excel ida y vuelta
        wb = load_workbook(BytesIO(self.client.get(reverse("ensayo_plantilla", args=[e.pk])).content))
        ws = wb.active
        self.assertEqual(ws.cell(2, 3).value, "A")
        ws.cell(2, 6).value = "D"
        salida = BytesIO()
        wb.save(salida)
        salida.seek(0)
        salida.name = "r.xlsx"
        self.client.post(url, {"accion": "excel", "archivo": salida})
        ResultadoSimce.objects.create(anio=2025, nivel="4B", prueba="MAT", puntaje=250)
        r = self.client.get(url)
        a = r.context["a"]
        self.assertEqual((a["promedio"], a["nivel"]), (100, "Adecuado"))
        self.assertEqual(a["habilidades"][0][1], 100)
        self.assertIsNone(r.context["oficial"])  # 5° básico no tiene SIMCE
        # un profesor sin clases en el curso no lo ve
        self.client.force_login(User.objects.create_user("otro", password="x"))
        self.assertEqual(self.client.get(url).status_code, 403)


class ParvulariaTests(BaseDatos):
    def test_niveles_nucleos_oa_y_planificacion(self):
        from . import curriculo
        from .models import ObjetivoAprendizaje
        from .plan_oficial import aplicar_plan
        for texto in ("Pre-Kínder", "Kínder", "NT1", "Primer Nivel de Transición", "2° Nivel de Transición"):
            self.assertEqual(curriculo.grado_desde_texto(texto), 13, texto)
        self.assertEqual(curriculo.grado_desde_texto("1° Básico"), 1)
        self.assertEqual(curriculo.clave_asignatura("Lenguaje Verbal"), "p_lenguaje_verbal")
        self.assertEqual(curriculo.clave_asignatura("Lenguaje y Comunicación"), "lenguaje")
        self.assertEqual(curriculo.clave_asignatura("Pensamiento Matemático"), "p_pensamiento_matematico")
        curriculo.cargar_oficiales(ObjetivoAprendizaje)
        self.assertEqual(ObjetivoAprendizaje.objects.filter(grado=13).values("asignatura").distinct().count(), 8)
        kinder = Curso.objects.create(nivel=Nivel.objects.create(nombre="Kínder", orden=2), letra="A", anio=2026)
        self.assertEqual(aplicar_plan(kinder), 8)
        ac = AsignaturaCurso.objects.get(curso=kinder, asignatura__nombre="Lenguaje Verbal")
        self.assertFalse(ac.asignatura.incide_en_promedio)
        oas = curriculo.oas_para(ac, anteriores=True)
        self.assertTrue(oas.exists())
        self.assertEqual(set(oas.values_list("grado", flat=True)), {13})
        # 5° básico no ve los OA de parvularia como nivelación
        self.assertFalse(curriculo.oas_para(self.len, anteriores=True).filter(grado=13).exists())
        propuesta = curriculo.proponer_clase(str(oas.first()), "p_lenguaje_verbal")
        self.assertEqual(propuesta["nivel_nombre"], "Experiencia de aprendizaje")
        self.assertNotIn("Prueba", propuesta["sumativa"]["tipo"])
        self.client.force_login(self.utp)
        r = self.client.get(reverse("clase_crear", args=[ac.pk]))
        self.assertContains(r, "núcleo de aprendizaje")
        self.assertContains(r, oas.first().texto[:40])
        r = self.client.get(reverse("asistente_clase", args=[ac.pk]), {"oa": oas.first().pk})
        self.assertEqual(r.json()["nivel_nombre"], "Experiencia de aprendizaje")
        r = self.client.get(reverse("constructor_objetivo", args=[ac.pk]), {"oa": oas.first().pk})
        from .objetivo_clase import ACTITUDES_PARVULARIA
        self.assertEqual(r.json()["sugerencias"]["actitudes"], ACTITUDES_PARVULARIA)

    def test_liceo_no_ve_parvularia(self):
        from . import curriculo
        from .models import Establecimiento, ObjetivoAprendizaje
        curriculo.cargar_oficiales(ObjetivoAprendizaje)
        Curso.objects.all().delete()
        Curso.objects.create(nivel=Nivel.objects.create(nombre="I Medio", orden=11), letra="A", anio=2026)
        self.assertFalse(ObjetivoAprendizaje.disponibles().filter(grado=13).exists())


class EpjaTests(BaseDatos):
    def test_niveles_y_asignaturas_epja(self):
        from . import curriculo
        casos = {"1er Nivel Básico EPJA": 21, "2° Nivel Básico EPJA": 22, "3er nivel básico": 23,
                 "1er Nivel Medio EPJA": 24, "Segundo Nivel Medio": 25, "Educación Media Adultos 2° nivel": 25}
        for texto, grado in casos.items():
            self.assertEqual(curriculo.grado_desde_texto(texto), grado, texto)
        for texto, grado in {"5° Básico": 5, "I Medio": 9, "Kínder": 13}.items():
            self.assertEqual(curriculo.grado_desde_texto(texto), grado, texto)
        self.assertIsNone(curriculo.grado_desde_texto("Nivel Medio Menor"))
        self.assertEqual(curriculo.clave_asignatura("Estudios Sociales"), "historia")
        self.assertEqual(curriculo.clave_asignatura("Inserción Laboral"), "epja_insercion")
        self.assertEqual(curriculo.clave_asignatura("Educación Matemática"), "matematica")
        self.assertEqual(importacion.nivel_canonico("363", "3", "")[0], "2° Nivel Medio EPJA")
        self.assertEqual(importacion.nivel_canonico("165", "2", "")[0], "2° Nivel Básico EPJA")
        self.assertEqual(importacion.nivel_canonico("110", "5", "")[0], "5° Básico")

    def test_admin_activa_y_habilita_libro_y_oa(self):
        from . import curriculo
        from .models import Establecimiento, ObjetivoAprendizaje
        curriculo.cargar_oficiales(ObjetivoAprendizaje)
        est = Establecimiento.actual()
        est.save()
        self.assertFalse(est.epja)
        self.assertFalse(ObjetivoAprendizaje.disponibles().filter(grado__gte=21).exists())
        # el módulo no es visible ni activable para Dirección, UTP ni profesores
        admin = User.objects.create_user("admin.est", password="x")
        Perfil.objects.create(usuario=admin, rol=Perfil.Rol.ADMIN)
        for u in (self.director, self.utp, self.profe_mat):
            self.client.force_login(u)
            self.assertEqual(self.client.get(reverse("epja")).status_code, 403)
            self.assertEqual(self.client.post(reverse("epja"), {"accion": "activar"}).status_code, 403)
            self.assertNotContains(self.client.get(reverse("inicio")), 'href="/epja/"')
        self.client.force_login(self.director)
        self.assertNotContains(self.client.get(reverse("configuracion")), "Activar o revisar EPJA")
        # solo el administrador del establecimiento (o el superadministrador) lo ve y lo activa
        self.client.force_login(admin)
        self.assertContains(self.client.get(reverse("inicio")), 'href="/epja/"')
        self.assertContains(self.client.get(reverse("epja")), "Activar EPJA")
        self.client.post(reverse("epja"), {"accion": "activar"})
        est.refresh_from_db()
        self.assertTrue(est.epja)
        r = self.client.post(reverse("epja"), {"accion": "curso", "grado": "24", "letra": "a"})
        curso = Curso.objects.get(nivel__nombre="1er Nivel Medio EPJA")
        self.assertEqual(r.status_code, 302)
        # con EPJA activo, la Dirección trabaja el curso como cualquier otro, pero sigue sin ver el módulo
        self.client.force_login(self.director)
        self.assertEqual(self.client.get(reverse("epja")).status_code, 403)
        self.assertTrue(curso.es_epja)
        self.assertEqual(curso.letra, "A")
        modulos = set(curso.asignaturas_curso.filter(asignatura__tipo="MODULO_EPJA")
                      .values_list("asignatura__nombre", flat=True))
        # 1er nivel medio HC en 2026: Bases Curriculares (DS 10/2022), instrumentales sugeridas por el Ord. 4369
        self.assertEqual(modulos, {"Pensamiento Computacional", "Responsabilidad Personal y Social"})
        self.assertEqual(curso.asignaturas_curso.get(asignatura__nombre="Lengua y Literatura").horas_semanales, 4)
        self.assertContains(self.client.get(reverse("curso_detalle", args=[curso.pk])), "Formación instrumental EPJA")
        # OA EPJA: disponibles y en la planificación de cada asignatura o módulo
        self.assertTrue(ObjetivoAprendizaje.disponibles().filter(grado=24).exists())
        ac = curso.asignaturas_curso.get(asignatura__nombre="Responsabilidad Personal y Social")
        ac.profesor = self.profe_mat
        ac.save()
        oas = curriculo.oas_para(ac, anteriores=True)
        self.assertTrue(oas.exists())
        self.assertTrue(set(oas.values_list("grado", flat=True)) <= {22, 23, 24})
        mate = curso.asignaturas_curso.get(asignatura__nombre="Matemática")
        self.assertFalse(curriculo.oas_para(mate, anteriores=True).filter(grado__lt=21).exclude(grado=0).exists())
        # 5° básico regular no ve OA EPJA como nivelación
        self.assertFalse(curriculo.oas_para(self.len, anteriores=True).filter(grado__gte=21).exists())
        self.client.force_login(self.profe_mat)
        self.assertEqual(self.client.get(reverse("epja")).status_code, 403)
        self.assertContains(self.client.get(reverse("libro")), "EPJA · instrumental")
        r = self.client.get(reverse("clase_crear", args=[ac.pk]))
        self.assertContains(r, oas.filter(grado=24).first().texto[:40])
        self.assertContains(r, "Construir objetivo desde el OA")
        datos = self.client.get(reverse("constructor_objetivo", args=[ac.pk]), {"oa": oas.filter(grado=24).first().pk}).json()
        self.assertTrue(datos["sugerencias"]["habilidades"] and datos["sugerencias"]["contenido_sugerido"])
        # al desactivar, los cursos EPJA salen del libro y sus OA del currículum (los datos se conservan)
        self.client.force_login(admin)
        self.client.post(reverse("epja"), {"accion": "desactivar"})
        self.client.force_login(self.profe_mat)
        self.assertNotContains(self.client.get(reverse("libro")), "<b>Responsabilidad Personal y Social</b>")
        self.assertEqual(self.client.get(reverse("leccionario", args=[ac.pk])).status_code, 404)
        self.assertTrue(Curso.objects.filter(pk=curso.pk).exists())

    def test_gradualidad_y_formaciones_ord_4369(self):
        from . import curriculo
        from .epja import crear_curso
        from .plan_oficial import decreto_epja, decreto_evaluacion, plan_epja
        self.assertEqual(curriculo.clave_asignatura("Pensamiento Computacional"), "epja_pensamiento")
        self.assertEqual(curriculo.clave_asignatura("Pensamiento Computacional y Programación"),
                         "e_pensamiento_computacional_y_programacion")
        self.assertEqual(curriculo.grado_desde_texto("3er Nivel Medio EPJA"), 26)
        # 3er nivel básico: Decreto 257 en 2026, Bases Curriculares desde 2027
        b26, _ = crear_curso(23, "A", 2026)
        b27, _ = crear_curso(23, "A", 2027)
        self.assertIn("Estudios Sociales", [n for n, _, _ in plan_epja(b26)])
        self.assertEqual({n: h for n, h, _ in plan_epja(b27)},
                         {"Lenguaje y Comunicación": 4, "Matemática": 4, "Ciencias Naturales": 4,
                          "Historia, Geografía y Cs. Sociales": 4})
        self.assertIn("257", decreto_epja(b26))
        self.assertIn("N° 10 de 2022", b27.decreto_plan_estudios)
        self.assertEqual(decreto_evaluacion(b27), "Decreto Exento N° 2169 de 2007")
        self.assertEqual(decreto_evaluacion(self.curso), "Decreto N° 67 de 2018")
        # 1er nivel básico: dos asignaturas de 5 horas
        self.assertEqual(sum(h for _, h, _ in plan_epja(crear_curso(21, "A", 2027)[0])), 10)
        # 2° nivel medio TP con especialidades: 10 h de formación general + 2 h instrumental
        tp, _ = crear_curso(25, "B", 2027, formacion="TP", especialidad="Electricidad")
        self.assertEqual((tp.modalidad, tp.especialidad), ("TP", "Electricidad"))
        self.assertEqual(sum(h for _, h, t in plan_epja(tp) if t == "ASIGNATURA"), 10)
        self.assertEqual(sum(h for _, h, t in plan_epja(tp) if t == "MODULO_EPJA"), 2)
        # 1er nivel medio TP con oficios: 20 h general + 2 h instrumental
        ofi, _ = crear_curso(24, "C", 2027, formacion="OFICIOS", especialidad="Gasfitería")
        self.assertTrue(ofi.especialidad.startswith("Formación en oficios"))
        self.assertEqual(sum(h for _, h, _ in plan_epja(ofi)), 22)
        # 3er nivel medio: solo TP; en 2027 sigue el Decreto 257
        m3, _ = crear_curso(26, "A", 2027)
        self.assertEqual(m3.modalidad, "TP")
        self.assertIn("257", decreto_epja(m3))
        admin = User.objects.create_user("admin.est", password="x")
        Perfil.objects.create(usuario=admin, rol=Perfil.Rol.ADMIN)
        self.client.force_login(admin)
        r = self.client.get(reverse("epja"))
        self.assertContains(r, "Ord. N° 4369")
        self.assertContains(r, "Decreto Exento N° 2169 de 2007")

    def test_epja_no_se_traspasa_en_la_matriz_y_superadmin_lo_ve(self):
        from .models import Establecimiento
        from .tareas import guardar_matriz, matriz, puede
        est = Establecimiento.actual()
        est.save()
        guardar_matriz(est, {"t__epja_activar__DIRECTOR": "on"})
        self.assertFalse(puede(self.director, "epja_activar", est))
        self.assertNotIn("epja_activar", [f["codigo"] for a in matriz(est) for f in a["filas"]])
        sa = User.objects.create_user("sa", password="x")
        Perfil.objects.create(usuario=sa, rol=Perfil.Rol.SUPERADMIN)
        self.assertTrue(puede(sa, "epja_activar", est))

    def test_iv_medio_no_promueve_a_epja(self):
        from .exportacion import _siguiente_nivel
        iv = Nivel.objects.create(nombre="IV Medio", orden=14, ensenanza="MEDIA")
        Nivel.objects.create(nombre="1er Nivel Medio EPJA", orden=33, ensenanza="EPJA_MEDIA")
        n2 = Nivel.objects.create(nombre="2° Nivel Medio EPJA", orden=34, ensenanza="EPJA_MEDIA")
        self.assertIsNone(_siguiente_nivel(iv))
        self.assertEqual(_siguiente_nivel(Nivel.objects.get(orden=33)), n2)


class CuadernilloEnsayoTests(BaseDatos):
    def test_cuadernillo_imprimir_e_ia(self):
        from .models import Ensayo
        e = Ensayo.objects.create(tipo="SIMCE", prueba="LEC", curso=self.curso, nombre="Ensayo lectura",
                                  preguntas=[{"clave": "", "habilidad": "", "oa": ""}] * 2)
        self.client.force_login(self.utp)
        url = reverse("ensayo_detalle", args=[e.pk])
        cuad = ("Lee el texto y responde.\n\nTEXTO 1\nEl zorro y el cuervo.\nUn zorro vio un queso.\n\n"
                "1. ¿Qué vio el zorro?\nA) Un queso\nB) Un cuervo\nC) Un árbol\nD) Un río\n"
                "Clave: A | Habilidad: Localizar | OA: OA 4\n"
                "2. ¿Por qué el zorro\nhabló con el cuervo?\nA) x\nB) y\nC) z\nD) w\nClave: c\n")
        self.client.post(url, {"accion": "cuadernillo", "cuadernillo": cuad})
        e.refresh_from_db()
        self.assertEqual([p["clave"] for p in e.preguntas], ["A", "C"])
        self.assertEqual((e.preguntas[0]["habilidad"], e.preguntas[0]["oa"]), ("Localizar", "OA 4"))
        r = self.client.get(url)
        self.assertEqual(r.context["n_cuadernillo"], 2)
        for parte in ("todo", "cuadernillo", "hojas"):
            r = self.client.get(reverse("ensayo_imprimir", args=[e.pk]), {"parte": parte})
            self.assertEqual(r["Content-Type"], "application/pdf")
            self.assertTrue(r.content.startswith(b"%PDF"))
        est = e.establecimiento
        est.asistente_ia = True
        est.save()
        with mock.patch.dict("os.environ", {"ANTHROPIC_API_KEY": "x"}), \
                mock.patch("academico.asistente.consultar_ia", return_value=("1. P\nA) a\nB) b\nClave: B", "")):
            self.client.post(url, {"accion": "generar_ia"})
        e.refresh_from_db()
        self.assertEqual(e.preguntas[0]["clave"], "B")


class MaterialYPropiedadTests(BaseDatos):
    def test_material_ia_y_pie_de_propiedad(self):
        from openpyxl import load_workbook
        from pypdf import PdfReader
        from .models import Ensayo, MaterialApoyo
        from .propiedad import PIE_POR_DEFECTO
        e = Ensayo.objects.create(tipo="SIMCE", prueba="LEC", curso=self.curso, nombre="Ensayo",
                                  preguntas=[{"clave": "", "habilidad": "", "oa": ""}] * 2, cuadernillo="1. Vieja\nA) a")
        # un profesor no puede subir material
        self.client.force_login(self.profe_len)
        archivo = BytesIO("Texto del estudiante: la fotosíntesis y los cuentos".encode())
        archivo.name = "texto.txt"
        self.client.post(reverse("ensayos_material"), {"nombre": "TE 5°", "tipo": "TEXTO", "prueba": "LEC",
                                                       "archivo_subido": archivo})
        self.assertFalse(MaterialApoyo.objects.exists())
        self.client.force_login(self.utp)
        archivo.seek(0)
        self.client.post(reverse("ensayos_material"), {"nombre": "TE 5°", "tipo": "TEXTO", "prueba": "LEC", "grado": 5,
                                                       "archivo_subido": archivo})
        m = MaterialApoyo.objects.get()
        self.assertIn("fotosíntesis", m.texto)
        self.assertEqual(self.client.get(reverse("ensayos_material_descargar", args=[m.pk])).content, archivo.getvalue())
        url = reverse("ensayo_detalle", args=[e.pk])
        est = e.establecimiento
        est.asistente_ia = True
        est.save()
        with mock.patch.dict("os.environ", {"ANTHROPIC_API_KEY": "x"}), \
                mock.patch("academico.asistente.consultar_ia", return_value=("1. Nueva\nA) a\nB) b\nClave: B", "")) as ia:
            self.assertContains(self.client.get(url), "TE 5°")
            self.client.post(url, {"accion": "generar_ia", "materiales": [m.pk]})
        pedido = ia.call_args[0][1]
        self.assertIn("fotosíntesis", pedido)
        self.assertIn("NO repitas", pedido)  # variante de la versión anterior
        r = self.client.post(url, {"accion": "duplicar"})
        self.assertEqual(Ensayo.objects.count(), 2)
        # pie de propiedad en PDF y Excel
        pdf = self.client.get(reverse("ensayo_imprimir", args=[e.pk])).content
        self.assertIn(PIE_POR_DEFECTO, PdfReader(BytesIO(pdf)).pages[0].extract_text())
        wb = load_workbook(BytesIO(self.client.get(reverse("ensayo_plantilla", args=[e.pk])).content))
        self.assertEqual(wb.active.oddFooter.center.text, PIE_POR_DEFECTO)
        with mock.patch.dict("os.environ", {"PIE_PROPIEDAD": ""}):
            pdf = self.client.get(reverse("ensayo_imprimir", args=[e.pk])).content
            self.assertNotIn(PIE_POR_DEFECTO, PdfReader(BytesIO(pdf)).pages[0].extract_text())


class NuevosCargosTests(BaseDatos):
    def _usuario(self, nombre, rol):
        u = User.objects.create_user(nombre, password="x")
        Perfil.objects.create(usuario=u, rol=rol)
        return u

    def test_herramientas_de_cada_cargo(self):
        pie = self._usuario("pie", Perfil.Rol.PIE)
        orient = self._usuario("orient", Perfil.Rol.ORIENTADOR)
        secre = self._usuario("secre", Perfil.Rol.SECRETARIA)
        sep = self._usuario("sep", Perfil.Rol.SEP)
        admin = self._usuario("adm", Perfil.Rol.ADMIN)
        Anotacion.objects.bulk_create([Anotacion(estudiante=self.est, tipo="NEGATIVA", descripcion="x")] * 3)
        # PIE: marca estudiantes y ve su panel; no ve Seguimiento de convivencia en el menú si no corresponde
        self.client.force_login(pie)
        self.client.post(reverse("pie"), {"estudiante": self.est.pk, "pie": "TRANSITORIA", "pie_diagnostico": "TEL"})
        self.est.refresh_from_db()
        self.assertEqual(self.est.pie, "TRANSITORIA")
        self.assertContains(self.client.get(reverse("pie")), "TEL")
        self.assertEqual(self.client.get(reverse("ensayos")).status_code, 403)
        # Orientación: seguimiento con los factores de riesgo
        self.client.force_login(orient)
        r = self.client.get(reverse("seguimiento"))
        self.assertContains(r, "Conducta")
        self.assertContains(r, "NEE transitoria")
        self.assertEqual(self.client.get(reverse("pie")).status_code, 403)
        # Secretaría: matrícula sí, notas no
        self.client.force_login(secre)
        self.assertEqual(self.client.get(reverse("estudiante_editar", args=[self.est.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("libro_notas", args=[self.mat.pk])).status_code, 403)
        # Encargado SEP: PME/SEP; el inspector ya no
        self.client.force_login(sep)
        self.assertEqual(self.client.get(reverse("pme")).status_code, 200)
        insp = self._usuario("insp", Perfil.Rol.INSPECTOR)
        self.client.force_login(insp)
        self.assertEqual(self.client.get(reverse("pme")).status_code, 403)
        # Administrador técnico: configuración sí, notas de otros no
        self.client.force_login(admin)
        self.assertEqual(self.client.get(reverse("configuracion")).status_code, 200)
        self.assertEqual(self.client.post(reverse("libro_notas", args=[self.mat.pk]),
                                          {f"n_{self.est.pk}_{self.ev.pk}": "2,0"}).status_code, 403)
        # UTP: ya no configura, pero sí Ensayos e Importar
        self.client.force_login(self.utp)
        self.assertEqual(self.client.get(reverse("configuracion")).status_code, 403)
        self.assertEqual(self.client.get(reverse("ensayos")).status_code, 200)
        self.assertEqual(self.client.get(reverse("importar")).status_code, 200)

    def test_prioritarios_y_preferentes(self):
        sep = self._usuario("sep2", Perfil.Rol.SEP)
        self.client.force_login(self.utp)
        self.assertEqual(self.client.get(reverse("estudiantes_sep")).status_code, 403)  # no es tarea de UTP
        self.client.force_login(sep)
        self.assertEqual(self.client.get(reverse("estudiantes_sep") + "?ver=todos").status_code, 200)
        self.client.post(reverse("estudiantes_sep"), {"estudiantes": [self.est.pk], "sep": "PRIORITARIO"})
        self.est.refresh_from_db()
        self.assertEqual(self.est.sep, "PRIORITARIO")
        self.assertContains(self.client.get(reverse("estudiantes_sep")), "Prioritario(a)")


class Recursos3DTests(BaseDatos):
    def test_boton_junto_al_oa_y_escena(self):
        from . import curriculo, recursos3d
        from .models import ObjetivoAprendizaje
        curriculo.cargar_oficiales(ObjetivoAprendizaje)
        # cada recurso apunta a OA oficiales que existen y su escena (si es módulo aparte) está en static
        from django.contrib.staticfiles import finders
        for slug, r in recursos3d.RECURSOS.items():
            for asig, grado, num in r["oas"]:
                oa = ObjetivoAprendizaje.objects.get(establecimiento__isnull=True, asignatura=asig, grado=grado, numero=num)
                self.assertIn(slug, [x["slug"] for x in recursos3d.para(oa)])
            if r.get("modulo"):
                self.assertTrue(finders.find(recursos3d.info(slug)["modulo"]), slug)
        self.client.force_login(self.utp)
        r = self.client.get(reverse("curriculum") + "?asignatura=ciencias&grado=5")
        self.assertContains(r, reverse("recurso_3d", args=["celula"]))
        r = self.client.get(reverse("recurso_3d", args=["celula"]) + "?embebido=1")
        self.assertContains(r, "recursos3d.js")
        self.assertEqual(r.headers["X-Frame-Options"], "SAMEORIGIN")
        r = self.client.get(reverse("recurso_3d", args=["mru-mrua"]))
        self.assertContains(r, "escenas/mru-mrua.js")
        self.assertContains(r, "II medio · OA 9")
        self.assertEqual(self.client.get(reverse("recurso_3d", args=["no-existe"])).status_code, 404)

    def test_sugerida_al_planificar_y_en_la_clase(self):
        from . import curriculo
        from .models import Clase, ObjetivoAprendizaje
        curriculo.cargar_oficiales(ObjetivoAprendizaje)
        oa = ObjetivoAprendizaje.objects.get(establecimiento__isnull=True, asignatura="ciencias", grado=5, numero=1)
        cien = AsignaturaCurso.objects.create(curso=self.curso, asignatura=Asignatura.objects.create(nombre="Ciencias Naturales"),
                                              profesor=self.profe_mat)
        self.client.force_login(self.profe_mat)
        p = self.client.get(reverse("asistente_clase", args=[cien.pk]) + f"?oa={oa.pk}").json()
        self.assertEqual(p["recursos3d"][0]["url"], reverse("recurso_3d", args=["celula"]))
        self.assertIn("Animación 3D", p["recursos"])
        clase = Clase.objects.create(asignatura_curso=cien, objetivo="OA 1")
        clase.oas.add(oa)
        self.assertContains(self.client.get(reverse("clase_detalle", args=[clase.pk])), "Proyectar animación 3D")


RSS_PRUEBA = b"""<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>Mineduc</title>
<item><title>Ministerio lanza plan de lectura &amp;#8220;Leo&amp;#8221;</title><link>https://www.mineduc.cl/plan-lectura/</link>
<pubDate>Mon, 30 Nov 2026 12:00:00 +0000</pubDate></item>
<item><title>Calendario escolar 2027</title><link>https://www.mineduc.cl/calendario-2027/</link>
<pubDate>Fri, 27 Nov 2026 09:00:00 +0000</pubDate></item>
<item><title>Enlace no permitido</title><link>javascript:alert(1)</link></item>
</channel></rss>"""


class InicioPersonalizadoTests(BaseDatos):
    """Portada con colores e imagen del establecimiento, accesos por área y banner de noticias."""

    def setUp(self):
        from django.core.cache import cache
        cache.clear()

    def test_portada_aviso_y_accesos_segun_cargo(self):
        from .models import Establecimiento
        est = Establecimiento.actual()
        est.lema, est.mensaje_inicio, est.color_acento = "Aprender juntos", "Reunión de apoderados el jueves", "#1B7F4C"
        est.save()
        self.client.force_login(self.director)
        r = self.client.get(reverse("inicio"))
        self.assertContains(r, "Aprender juntos")
        self.assertContains(r, "Reunión de apoderados el jueves")
        self.assertContains(r, "--p-acento: #1B7F4C")
        self.assertContains(r, 'class="p-area"', count=4)
        self.assertContains(r, reverse("configuracion"))
        self.client.force_login(self.profe_mat)  # el profesor no ve accesos de administración
        r = self.client.get(reverse("inicio"))
        self.assertContains(r, "Mis clases")
        self.assertNotContains(r, 'class="p-acceso" href="%s"' % reverse("configuracion"))

    def test_configurar_portada_y_colores(self):
        from PIL import Image
        from .models import Establecimiento
        b = BytesIO()
        Image.new("RGB", (1200, 500), (20, 80, 40)).save(b, format="PNG")
        self.client.force_login(self.director)
        r = self.client.post(reverse("configuracion"), {
            "seccion": "escuela", "nombre": "Liceo Los Robles", "color_principal": "#1B4F72", "color_acento": "#F2B544",
            "lema": "Crecer con valores", "noticias": "MINEDUC",
            "portada_archivo": SimpleUploadedFile("foto.png", b.getvalue(), content_type="image/png")})
        self.assertRedirects(r, reverse("configuracion"), fetch_redirect_response=False)
        est = Establecimiento.objects.order_by("pk").first()
        self.assertEqual((est.lema, est.noticias, est.color_acento), ("Crecer con valores", "MINEDUC", ""))
        self.assertTrue(est.portada)
        self.assertEqual(self.client.get(reverse("portada"))["Content-Type"], "image/jpeg")
        self.assertContains(self.client.get(reverse("inicio")), "/portada.jpg?v=")

    def test_banner_noticias_con_cache(self):
        self.client.force_login(self.profe_len)
        with mock.patch("academico.noticias._descargar", return_value=RSS_PRUEBA) as descarga:
            r = self.client.get(reverse("noticias"))
            self.client.get(reverse("noticias"))
        self.assertContains(r, "Ministerio lanza plan de lectura “Leo”")
        self.assertContains(r, 'href="https://www.mineduc.cl/calendario-2027/"')
        self.assertNotContains(r, "javascript:")
        self.assertEqual(descarga.call_count, 2)  # una por fuente (Mineduc y Comunidad Escolar); luego, caché

    def test_banner_noticias_si_la_fuente_cae(self):
        self.client.force_login(self.profe_len)
        with mock.patch("academico.noticias._descargar", side_effect=OSError("sin red")):
            r = self.client.get(reverse("noticias"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "no están disponibles")
        self.assertContains(r, "https://www.mineduc.cl/noticias/")

    def test_sin_noticias(self):
        from .models import Establecimiento
        est = Establecimiento.actual()
        est.noticias = "NINGUNA"
        est.save()
        self.client.force_login(self.director)
        self.assertNotContains(self.client.get(reverse("inicio")), 'id="p-noticias"')
        with mock.patch("academico.noticias._descargar") as descarga:
            self.assertNotContains(self.client.get(reverse("noticias")), "p-noticias-cinta")
        descarga.assert_not_called()


class EvaluacionesAtrasadasTests(BaseDatos):
    """Estudiantes sin nota en evaluaciones ya aplicadas: motivo, asistencia y recuperación."""

    def setUp(self):
        import datetime

        from django.utils import timezone

        from .models import AsistenciaClase, Clase
        self.hoy = timezone.localdate()
        Curso.objects.filter(pk__in=[self.curso.pk, self.otro_curso.pk]).update(anio=self.hoy.year)
        self.est2 = Estudiante.objects.create(rut="9.876.543-3", nombres="Pía", apellido_paterno="Vera", curso=self.curso)
        self.fecha = self.hoy - datetime.timedelta(days=10)
        Evaluacion.objects.filter(pk=self.ev.pk).update(fecha=self.hoy + datetime.timedelta(days=30))
        self.prueba = Evaluacion.objects.create(asignatura_curso=self.mat, nombre="Prueba fracciones", fecha=self.fecha)
        Calificacion.objects.create(evaluacion=self.prueba, estudiante=self.est, nota=Decimal("5.5"))
        clase = Clase.objects.create(asignatura_curso=self.mat, fecha=self.fecha, objetivo="OA 1",
                                     evaluacion=self.prueba, asistencia_registrada=True)
        AsistenciaClase.objects.create(clase=clase, estudiante=self.est, estado="P")
        AsistenciaClase.objects.create(clase=clase, estudiante=self.est2, estado="A")
        # evaluación futura y evaluación aplicada sin ninguna nota: no cuentan
        Evaluacion.objects.create(asignatura_curso=self.mat, nombre="Prueba futura",
                                  fecha=self.hoy + datetime.timedelta(days=5))
        Evaluacion.objects.create(asignatura_curso=self.len, nombre="Control sin notas", fecha=self.fecha)

    def test_utp_ve_atrasadas_con_asistencia_y_filtros(self):
        self.client.force_login(self.utp)
        r = self.client.get(reverse("evaluaciones_pendientes"))
        self.assertContains(r, "Vera, Pía")
        self.assertContains(r, "Prueba fracciones")
        self.assertContains(r, "Ausente")
        self.assertNotContains(r, "Prueba futura")
        self.assertNotContains(r, "Control sin notas")
        filas = r.context["filas"]
        self.assertEqual([(f["est"], f["ev"]) for f in filas], [(self.est2, self.prueba)])
        self.assertEqual(filas[0]["sugerido"], "AUSENCIA")
        r = self.client.get(reverse("evaluaciones_pendientes"), {"curso": self.otro_curso.pk})
        self.assertEqual(r.context["filas"], [])
        r = self.client.get(reverse("evaluaciones_pendientes"), {"asignatura": self.len.asignatura_id})
        self.assertEqual(r.context["filas"], [])

    def test_registrar_licencia_y_recuperacion_y_salir_al_poner_nota(self):
        import datetime

        from .models import EvaluacionPendiente
        self.client.force_login(self.utp)
        url = reverse("evaluacion_pendiente_registrar", args=[self.prueba.pk, self.est2.pk])
        self.assertContains(self.client.get(url), "Motivo sugerido")
        recupera = self.hoy + datetime.timedelta(days=3)
        r = self.client.post(url, {"motivo": "LICENCIA", "detalle": "Licencia 5 días", "estado": "PENDIENTE",
                                   "fecha_recuperacion": recupera.isoformat(),
                                   "volver": reverse("evaluaciones_pendientes")})
        self.assertRedirects(r, reverse("evaluaciones_pendientes"))
        reg = EvaluacionPendiente.objects.get()
        self.assertEqual((reg.motivo, reg.estado, reg.registrado_por), ("LICENCIA", "AGENDADA", self.utp))
        r = self.client.get(reverse("evaluaciones_pendientes"))
        self.assertContains(r, "Licencia médica")
        self.assertEqual(r.context["r"]["agendadas"], 1)
        Calificacion.objects.create(evaluacion=self.prueba, estudiante=self.est2, nota=Decimal("6.0"))
        r = self.client.get(reverse("evaluaciones_pendientes"))
        self.assertEqual(r.context["filas"], [])
        self.assertEqual(r.context["r"]["recuperadas"], 1)
        self.assertContains(self.client.get(reverse("evaluaciones_pendientes"), {"ver": "recuperadas"}), "Nota registrada")

    def test_exportar_pdf_y_excel(self):
        self.client.force_login(self.director)
        r = self.client.get(reverse("evaluaciones_pendientes_exportar", args=["pdf"]))
        self.assertEqual(r["Content-Type"], "application/pdf")
        from pypdf import PdfReader
        texto = PdfReader(BytesIO(r.content)).pages[0].extract_text()
        self.assertIn("Vera", texto)
        self.assertIn("Propiedad de Javier", texto)
        r = self.client.get(reverse("evaluaciones_pendientes_exportar", args=["xlsx"]))
        hoja = load_workbook(BytesIO(r.content)).active
        self.assertIn("Vera, Pía", [c.value for c in hoja["C"]])

    def test_permisos_por_cargo_y_asignatura(self):
        self.client.force_login(self.profe_mat)  # su asignatura: ve y registra
        r = self.client.get(reverse("evaluaciones_pendientes"))
        self.assertEqual(len(r.context["filas"]), 1)
        self.assertTrue(r.context["filas"][0]["editable"])
        Perfil.objects.create(usuario=User.objects.create_user("otro", password="x"), rol=Perfil.Rol.PROFESOR)
        self.client.force_login(User.objects.get(username="otro"))  # sin asignaturas ni tarea
        self.assertEqual(self.client.get(reverse("evaluaciones_pendientes")).status_code, 403)
        self.client.force_login(self.profe_len)  # profesor jefe: ve, pero no registra en Matemática
        r = self.client.get(reverse("evaluaciones_pendientes"))
        self.assertFalse(r.context["filas"][0]["editable"])
        url = reverse("evaluacion_pendiente_registrar", args=[self.prueba.pk, self.est2.pk])
        self.assertEqual(self.client.get(url).status_code, 403)
        # la tarea es configurable en la matriz de permisos
        insp = User.objects.create_user("insp", password="x")
        Perfil.objects.create(usuario=insp, rol=Perfil.Rol.INSPECTOR)
        self.client.force_login(insp)
        self.assertEqual(self.client.get(reverse("evaluaciones_pendientes")).status_code, 403)
        from .models import Establecimiento
        est = Establecimiento.actual()
        est.permisos_tareas = {"evaluaciones_pendientes": ["DIRECTOR", "UTP", "INSPECTOR"]}
        est.save()
        self.assertEqual(self.client.get(reverse("evaluaciones_pendientes")).status_code, 200)

    def test_ficha_del_estudiante_muestra_pendientes(self):
        self.client.force_login(self.utp)
        self.assertContains(self.client.get(reverse("estudiante_detalle", args=[self.est2.pk])), "Evaluaciones atrasadas <span")
        self.assertNotContains(self.client.get(reverse("estudiante_detalle", args=[self.est.pk])), "Evaluaciones atrasadas <span")


class InformeAvancePIETests(BaseDatos):
    """El informe de avance PIE es solo para estudiantes diagnosticados que pertenecen al programa."""

    def setUp(self):
        from .models import Estudiante as E
        self.pie_user = User.objects.create_user("coord-pie", password="x")
        Perfil.objects.create(usuario=self.pie_user, rol=Perfil.Rol.PIE)
        E.objects.filter(pk=self.est.pk).update(pie="TRANSITORIA", pie_diagnostico="Trastorno específico del lenguaje",
                                                en_pie=True)
        # diagnosticado(a) fuera del programa: no debe recibir informe
        self.fuera = E.objects.create(rut="9.876.543-3", nombres="Pía", apellido_paterno="Rojas", curso=self.curso,
                                      pie="PERMANENTE", pie_diagnostico="TEA", en_pie=False)

    def _pdf_texto(self, r):
        from pypdf import PdfReader
        return "".join(p.extract_text() for p in PdfReader(BytesIO(r.content)).pages)

    def test_solo_diagnosticados_en_pie(self):
        self.client.force_login(self.pie_user)
        r = self.client.get(reverse("informe_pie_curso", args=[self.curso.pk]))
        self.assertContains(r, "Pérez")
        self.assertNotContains(r, "Rojas")
        self.assertContains(r, "no pertenece")
        r = self.client.get(reverse("informe_pie_pdf", args=[self.curso.pk]) + "?periodo=S1")
        self.assertEqual(r.status_code, 200)
        texto = self._pdf_texto(r)
        self.assertIn("PÉREZ", texto)
        self.assertNotIn("ROJAS", texto)
        self.assertIn("Propiedad de Javier Álvarez Flores", texto)
        self.assertEqual(self.client.get(reverse("informe_pie_pdf", args=[self.curso.pk])
                                         + f"?estudiante={self.fuera.pk}").status_code, 404)
        r = self.client.get(reverse("informe_pie_editar", args=[self.fuera.pk, "S1"]))
        self.assertRedirects(r, reverse("informe_pie_curso", args=[self.curso.pk]))

    def test_completar_y_descargar(self):
        self.client.force_login(self.pie_user)
        url = reverse("informe_pie_editar", args=[self.est.pk, "S1"])
        self.assertContains(self.client.get(url), "6,0")  # promedio de Matemática del libro de notas
        self.client.post(url, {"fecha": "2026-07-10", "profesional": "Educadora diferencial", "apoyos": "Aula de recursos",
                               f"logro_{self.mat.pk}": "ED", f"fort_{self.mat.pk}": "Resuelve sumas con apoyo concreto",
                               "observaciones": "Buen avance", "proyeccion": "CONTINUA"})
        inf = InformeAvancePIE.objects.get(estudiante=self.est, periodo="S1")
        self.assertEqual(inf.avances[str(self.mat.pk)]["logro"], "ED")
        texto = self._pdf_texto(self.client.get(reverse("informe_pie_pdf", args=[self.curso.pk])
                                                + f"?periodo=S1&estudiante={self.est.pk}"))
        self.assertIn("Resuelve sumas", texto)
        self.assertIn("En desarrollo", texto)

    def test_permisos_por_cargo(self):
        r_curso = reverse("informe_pie_curso", args=[self.curso.pk])
        for u in (self.director, self.utp, self.profe_len):  # profe_len es profesor(a) jefe del curso
            self.client.force_login(u)
            self.assertEqual(self.client.get(r_curso).status_code, 200, u.username)
            self.assertContains(self.client.get(reverse("curso_detalle", args=[self.curso.pk]) + "?ver=informes"), "Informe de avance PIE")
        self.client.force_login(self.profe_mat)  # profesor(a) de asignatura, no jefe
        self.assertEqual(self.client.get(r_curso).status_code, 403)
        self.assertEqual(self.client.get(reverse("informe_pie_pdf", args=[self.curso.pk])).status_code, 403)
        self.assertNotContains(self.client.get(reverse("curso_detalle", args=[self.curso.pk]) + "?ver=informes"), "Informe de avance PIE")

    def test_ficha_distingue_diagnostico_y_pie(self):
        self.client.force_login(self.pie_user)
        self.assertContains(self.client.get(reverse("estudiante_detalle", args=[self.fuera.pk])), "no pertenece al PIE")
        self.assertContains(self.client.get(reverse("estudiante_detalle", args=[self.est.pk])), "pertenece al PIE")
        # no se puede marcar en PIE sin diagnóstico
        self.client.post(reverse("pie"), {"estudiante": self.est_b.pk, "en_pie": "1"})
        self.est_b.refresh_from_db()
        self.assertFalse(self.est_b.en_pie)


class NoticiasRespaldoTests(BaseDatos):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()

    def test_si_el_sitio_rechaza_se_usa_el_respaldo(self):
        google = b"""<?xml version="1.0"?><rss version="2.0"><channel><item>
<title>Abren postulaciones a la Beca Vocacion de Profesor - Ministerio de Educaci\xc3\xb3n</title>
<link>https://news.google.com/rss/articles/abc</link><pubDate>Mon, 30 Nov 2026 10:00:00 GMT</pubDate>
<source url="https://www.mineduc.cl">Ministerio de Educaci\xc3\xb3n</source></item></channel></rss>"""

        def descargar(url):
            if "news.google.com" in url:
                return google
            raise OSError("HTTP Error 403: Forbidden")

        self.client.force_login(self.director)
        with mock.patch("academico.noticias._descargar", side_effect=descargar):
            r = self.client.get(reverse("noticias"))
        self.assertContains(r, "Abren postulaciones a la Beca Vocacion de Profesor</span>")
        self.assertContains(r, "https://news.google.com/rss/articles/abc")

    def test_detalle_tecnico_solo_para_administracion(self):
        with mock.patch("academico.noticias._descargar", side_effect=OSError("HTTP Error 403: Forbidden")):
            self.client.force_login(self.director)
            r = self.client.get(reverse("noticias"))
            self.assertContains(r, "Detalle técnico")
            self.assertContains(r, "403")
            self.client.force_login(self.profe_mat)
            self.assertNotContains(self.client.get(reverse("noticias")), "Detalle técnico")


class ActividadesLectivasTests(BaseDatos):
    """Registro administrativo del año lectivo (con o sin JEC) y evidencias de las jornadas de evaluación."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.inspector = User.objects.create_user("inspector", password="x")
        Perfil.objects.create(usuario=cls.inspector, rol=Perfil.Rol.INSPECTOR)
        cls.sost = User.objects.create_user("sost", password="x")
        Perfil.objects.create(usuario=cls.sost, rol=Perfil.Rol.SOSTENEDOR)
        cls.conv = User.objects.create_user("conv", password="x")
        Perfil.objects.create(usuario=cls.conv, rol=Perfil.Rol.CONVIVENCIA)

    def _crear(self, jec=True, usuario=None):
        from .actividades_lectivas import crear_desde_calendario
        return crear_desde_calendario("nuble-2027", jec=jec, usuario=usuario)

    def test_calendario_nuble_semanas_segun_jec(self):
        from .actividades_lectivas import resumen
        con = self._crear(jec=True)
        r = resumen(con)
        self.assertEqual((r["semanas"], r["requeridas"], r["cumple"]), (38, 38, True))
        self.assertFalse(r["falta_s1"] or r["falta_s2"])
        # feriados hábiles dentro del periodo con JEC (8/12 queda después del 3/12); la jornada S1 (19-20/7)
        # cae antes del inicio del 2° semestre, así que no resta días de clases
        self.assertEqual(r["dias_sin_clases"], 7)
        con.delete()
        sin = self._crear(jec=False)
        r = resumen(sin)
        self.assertEqual((r["semanas"], r["requeridas"], r["cumple"]), (40, 40, True))
        self.assertEqual(r["dias_sin_clases"], 8)

    def test_suspension_y_recuperacion(self):
        import datetime
        from .actividades_lectivas import resumen
        from .models import ActividadLectiva as A
        anio = self._crear()
        susp = A.objects.create(anio_lectivo=anio, tipo=A.Tipo.SUSPENSION, titulo="Corte de agua",
                                fecha=datetime.date(2027, 4, 7), fecha_fin=datetime.date(2027, 4, 8))
        self.assertEqual(resumen(anio)["por_recuperar"], 2)
        A.objects.create(anio_lectivo=anio, tipo=A.Tipo.RECUPERACION, titulo="Recupera (sábado)",
                         fecha=datetime.date(2027, 4, 17), recupera=susp)
        r = resumen(anio)
        self.assertEqual((r["suspendidos"], r["recuperados"], r["por_recuperar"]), (2, 1, 1))

    def test_acceso_solo_gestion_inspectoria_y_sostenedor(self):
        url = reverse("actividades_lectivas")
        for u in (self.director, self.utp, self.inspector, self.sost):
            self.client.force_login(u)
            self.assertEqual(self.client.get(url).status_code, 200, u.username)
        for u in (self.profe_mat, self.profe_len, self.conv):
            self.client.force_login(u)
            self.assertEqual(self.client.get(url).status_code, 403, u.username)
            self.assertNotContains(self.client.get(reverse("inicio")), "Actividades lectivas")
        self.client.force_login(self.director)
        self.assertContains(self.client.get(reverse("inicio")), "Actividades lectivas")

    def test_crear_desde_calendario_y_subir_evidencias(self):
        from .models import ActividadLectiva, AnioLectivo, EvidenciaActividad
        self.client.force_login(self.utp)
        r = self.client.post(reverse("anio_lectivo_nuevo"), {"calendario": "nuble-2027", "jec": "0"})
        anio = AnioLectivo.objects.get(anio=2027)
        self.assertFalse(anio.jec)
        self.assertEqual(str(anio.fin_clases), "2027-12-17")
        jornada = ActividadLectiva.objects.get(anio_lectivo=anio, tipo="EVAL_S1")
        r = self.client.post(reverse("actividad_lectiva", args=[jornada.pk]), {
            "accion": "evidencia", "tipo_evidencia": "ACTA",
            "archivos": [SimpleUploadedFile("acta.pdf", b"%PDF-1.4 acta"), SimpleUploadedFile("foto.jpg", b"jpg")]})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(EvidenciaActividad.objects.filter(actividad=jornada).count(), 2)
        r = self.client.get(reverse("actividades_lectivas") + "?anio=2027")
        self.assertContains(r, "40 / 40")
        self.assertContains(r, "1/5 evidencias")
        ev = EvidenciaActividad.objects.filter(actividad=jornada).first()
        self.assertEqual(bytes(b"".join(self.client.get(reverse("evidencia_actividad", args=[ev.pk])))), bytes(ev.archivo))
        # el sostenedor consulta y descarga, pero no sube ni elimina
        self.client.force_login(self.sost)
        self.assertEqual(self.client.get(reverse("evidencia_actividad", args=[ev.pk])).status_code, 200)
        self.assertEqual(self.client.post(reverse("evidencia_actividad_eliminar", args=[ev.pk])).status_code, 403)
        self.assertEqual(self.client.post(reverse("actividad_lectiva", args=[jornada.pk]), {
            "accion": "evidencia", "archivos": [SimpleUploadedFile("x.pdf", b"x")]}).status_code, 403)
        # el profesor no puede descargar evidencias
        self.client.force_login(self.profe_mat)
        self.assertEqual(self.client.get(reverse("evidencia_actividad", args=[ev.pk])).status_code, 403)

    def test_registrar_actividad_a_mano_y_exportar(self):
        from .models import ActividadLectiva
        anio = self._crear()
        self.client.force_login(self.inspector)
        r = self.client.post(reverse("actividad_lectiva_crear", args=[anio.pk]), {
            "tipo": "CAMBIO", "titulo": "Visita al museo", "fecha": "2027-05-12", "autorizacion": "Autorización director"})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(ActividadLectiva.objects.filter(titulo="Visita al museo").exists())
        r = self.client.get(reverse("actividades_lectivas_exportar", args=[anio.pk]))
        libro = load_workbook(BytesIO(r.content))
        self.assertIn("Visita al museo", [c.value for c in libro["Actividades"]["D"]])
        self.assertIn("Javier Álvarez Flores", libro.active.oddFooter.center.text)

    def test_fechas_desordenadas_se_rechazan(self):
        from .models import AnioLectivo
        self.client.force_login(self.director)
        datos = {"anio": 2028, "jec": "on", "inicio_clases": "2028-03-01", "fin_primer_semestre": "2028-07-01",
                 "inicio_vacaciones": "2028-06-01", "fin_vacaciones": "2028-07-14",
                 "inicio_segundo_semestre": "2028-07-17", "fin_clases": "2028-12-01"}
        r = self.client.post(reverse("anio_lectivo_nuevo"), datos)
        self.assertContains(r, "Las fechas deben ir en orden")
        datos["inicio_vacaciones"] = "2028-07-03"
        self.client.post(reverse("anio_lectivo_nuevo"), datos)
        self.assertTrue(AnioLectivo.objects.filter(anio=2028, jec=True).exists())


class EscuelaRuralMultigradoTests(TestCase):
    """Escuela rural de demostración: cursos combinados, clase multigrado y horario de sala única."""

    @classmethod
    def setUpTestData(cls):
        from .curriculo import cargar_oficiales
        from .demo_rural import crear_escuela_rural
        from .models import ObjetivoAprendizaje

        cargar_oficiales(ObjetivoAprendizaje)
        cls.est = crear_escuela_rural()

    def setUp(self):
        self.client.login(username="rural.encargado", password="demo1234")

    def test_estructura_normativa(self):
        from .models import CursoCombinado, Funcionario
        from .tenencia import en_establecimiento

        self.assertTrue(self.est.rural)
        self.assertIsNone(__import__("academico.demo_rural", fromlist=["x"]).crear_escuela_rural())  # idempotente
        with en_establecimiento(self.est):
            self.assertLessEqual(Funcionario.objects.filter(cargo__in=["DOCENTE", "DIRECTIVO"]).count(), 5)
            combinados = list(CursoCombinado.objects.all())
            self.assertEqual(len(combinados), 3)
            self.assertTrue(any(c.cursos.count() == 3 for c in combinados))  # más de dos niveles por sala
            # El profesor encargado (Director) también hace clases
            encargado = User.objects.get(username="rural.encargado")
            self.assertEqual(encargado.perfil.rol, Perfil.Rol.DIRECTOR)
            self.assertTrue(AsignaturaCurso.objects.filter(profesor=encargado).exists())
            # Cada nivel es su propio curso, con sus estudiantes y notas
            for curso in Curso.objects.filter(combinado__isnull=False):
                self.assertTrue(curso.estudiantes.exists())
            self.assertTrue(Calificacion.objects.exists())

    def test_clase_multigrado_y_firma_unica(self):
        from .models import Asignatura, Clase, CursoCombinado

        comb = CursoCombinado.todos.get(establecimiento=self.est, profesor__username="rural.encargado")
        mat = Asignatura.todos.get(establecimiento=self.est, nombre="Matemática")
        url = reverse("clase_multigrado", args=[comb.pk, mat.pk])
        r = self.client.get(url)
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Construir objetivo (rúbrica Evaluación Docente)", count=3)  # uno por nivel
        self.assertContains(r, "Formulación de objetivos de aprendizaje")
        acs = list(AsignaturaCurso.todos.filter(curso__combinado=comb, asignatura=mat).order_by("curso__nivel__orden"))
        datos = {"fecha": "2026-03-10", "hora_inicio": "08:30", "bloques": 2, "unidad": "Números",
                 "actividades": "Inicio común; trabajo por nivel; cierre común", "recursos": ""}
        for ac in acs:
            datos[f"objetivo_{ac.pk}"] = f"Objetivo de {ac.curso.nivel}"
        r = self.client.post(url, datos)
        self.assertEqual(r.status_code, 302)
        clases = list(Clase.todos.filter(fecha="2026-03-10", asignatura_curso__in=acs))
        self.assertEqual(len(clases), 3)
        self.assertEqual(len({c.grupo_multigrado for c in clases}), 1)
        # Una sola firma registra la asistencia de toda la sala
        clase = clases[0]
        r = self.client.post(reverse("clase_detalle", args=[clase.pk]), {"accion": "firmar", "clave": "demo1234"})
        self.assertEqual(r.status_code, 302)
        for c in Clase.todos.filter(grupo_multigrado=clase.grupo_multigrado):
            self.assertTrue(c.firmada and c.asistencia_registrada)
            self.assertEqual(c.asistencias.count(), c.asignatura_curso.curso.estudiantes.filter(activo=True).count()
                             - sum(1 for e in c.asignatura_curso.curso.estudiantes.filter(activo=True)
                                   if not e.cursa(c.asignatura_curso.asignatura)))

    def test_horario_de_sala_unica(self):
        from .horarios import generar, pendientes
        from .models import HorarioClase
        from .tenencia import en_establecimiento

        with en_establecimiento(self.est):
            cursos = Curso.objects.all()
            generar(cursos, semilla=1)
            self.assertEqual(pendientes(cursos), [])
            for comb_cursos in [list(c.cursos.all()) for c in __import__("academico.models", fromlist=["x"]).CursoCombinado.objects.all()]:
                celdas = [set(HorarioClase.objects.filter(curso=c).values_list("dia", "bloque", "asignatura_curso__asignatura"))
                          for c in comb_cursos]
                self.assertTrue(all(x == celdas[0] for x in celdas))  # todos los niveles, mismo horario

    def test_mover_bloque_en_sala_multigrado(self):
        from .horarios import generar
        from .models import BloqueHorario, CursoCombinado, HorarioClase
        from .tenencia import en_establecimiento

        with en_establecimiento(self.est):
            generar(Curso.objects.all(), semilla=1)
            h = HorarioClase.objects.filter(curso__combinado__isnull=False).select_related("curso").first()
            niveles = list(CursoCombinado.objects.get(pk=h.curso.combinado_id).cursos.all())
            libre = next((d, b) for d in range(1, 6) for b in BloqueHorario.objects.all()
                         if str(d) in b.dias and not HorarioClase.objects.filter(curso=niveles[0], dia=d, bloque=b).exists()
                         and not HorarioClase.objects.filter(asignatura_curso__profesor=h.asignatura_curso.profesor,
                                                             dia=d, bloque=b).exists())
        r = self.client.post(reverse("horarios"), {"accion": "mover", "origen": h.pk, "dia": libre[0],
                                                   "bloque": libre[1].pk}, follow=True)
        self.assertContains(r, "queda fija")
        with en_establecimiento(self.est):
            for c in niveles:  # todos los niveles de la sala se mueven juntos
                self.assertTrue(HorarioClase.objects.filter(curso=c, dia=libre[0], bloque=libre[1], fijo=True,
                                                            asignatura_curso__asignatura=h.asignatura_curso.asignatura).exists())
            r = self.client.get(reverse("horarios") + f"?curso={niveles[0].pk}")
            self.assertContains(r, 'draggable="true"')

    def test_paginas(self):
        for nombre in ("libro", "cursos", "horarios"):
            self.assertEqual(self.client.get(reverse(nombre)).status_code, 200, nombre)
        curso = Curso.todos.filter(establecimiento=self.est, combinado__isnull=False).first()
        r = self.client.get(reverse("curso_detalle", args=[curso.pk]))
        self.assertContains(r, str(curso.combinado))


class EscuelaUnidocenteTests(TestCase):
    """Escuela unidocente: una sola docente (cargo Director) con todos los niveles en una sala combinada."""

    @classmethod
    def setUpTestData(cls):
        from .curriculo import cargar_oficiales
        from .demo_rural import crear_escuela_unidocente
        from .models import ObjetivoAprendizaje

        cargar_oficiales(ObjetivoAprendizaje)
        cls.est = crear_escuela_unidocente()

    def setUp(self):
        self.client.login(username="unidocente.encargada", password="demo1234")

    def test_una_docente_con_todos_los_niveles(self):
        from .models import CursoCombinado
        from .tenencia import en_establecimiento

        encargada = User.objects.get(username="unidocente.encargada")
        with en_establecimiento(self.est):
            self.assertEqual(User.objects.filter(perfil__establecimiento=self.est).count(), 1)
            (comb,) = CursoCombinado.objects.all()
            self.assertEqual(comb.cursos.count(), 6)
            self.assertFalse(Curso.objects.exclude(profesor_jefe=encargada).exists())
            self.assertFalse(AsignaturaCurso.objects.exclude(profesor=encargada).exists())

    def test_hace_clases_y_dirige(self):
        from .models import Asignatura, Clase, CursoCombinado

        comb = CursoCombinado.todos.get(establecimiento=self.est)
        # Ve la clase multigrado de su sala en el libro de clases y la registra para los seis niveles
        self.assertContains(self.client.get(reverse("libro")), reverse("clase_multigrado", args=[
            comb.pk, Asignatura.todos.get(establecimiento=self.est, nombre="Matemática").pk]))
        mat = Asignatura.todos.get(establecimiento=self.est, nombre="Matemática")
        acs = list(AsignaturaCurso.todos.filter(curso__combinado=comb, asignatura=mat))
        datos = {"fecha": "2026-04-07", "hora_inicio": "08:30", "bloques": 2, "unidad": "Números",
                 "actividades": "Inicio común; trabajo por nivel; cierre común", "recursos": ""}
        datos.update({f"objetivo_{ac.pk}": f"Objetivo de {ac.curso.nivel}" for ac in acs})
        self.assertEqual(self.client.post(reverse("clase_multigrado", args=[comb.pk, mat.pk]), datos).status_code, 302)
        clase = Clase.todos.filter(fecha="2026-04-07", asignatura_curso__in=acs).first()
        self.client.post(reverse("clase_detalle", args=[clase.pk]), {"accion": "firmar", "clave": "demo1234"})
        self.assertEqual(Clase.todos.filter(grupo_multigrado=clase.grupo_multigrado, firmada_en__isnull=False).count(), 6)
        # y también tiene las funciones de dirección y UTP
        for nombre in ("cursos", "informes", "estudiantes", "configuracion", "horarios", "actividades_lectivas"):
            self.assertEqual(self.client.get(reverse(nombre)).status_code, 200, nombre)
        curso = Curso.todos.filter(establecimiento=self.est).first()
        self.assertEqual(self.client.get(reverse("acta_final_pdf", args=[curso.pk])).status_code, 200)

    def test_horario_de_la_sala_unica(self):
        from .horarios import generar, pendientes
        from .tenencia import en_establecimiento

        with en_establecimiento(self.est):
            cursos = Curso.objects.all()
            generar(cursos, semilla=1)
            self.assertEqual(pendientes(cursos), [])


class EnlacesDemoTests(TestCase):
    """Enlaces de demostración por tipo de establecimiento: nunca superadmin ni otro establecimiento."""

    @classmethod
    def setUpTestData(cls):
        from django.core.management import call_command
        call_command("datos_demo", stdout=StringIO())

    def entrar(self, slug, usuario):
        return self.client.post(reverse("demo_entrar", args=[slug]), {"usuario": usuario})

    def test_sin_modo_demo_no_existen(self):
        with self.settings(MODO_DEMO=False):
            self.assertEqual(self.client.get(reverse("demo", args=["basica"])).status_code, 404)

    def test_pagina_muestra_solo_cargos_del_establecimiento(self):
        with self.settings(MODO_DEMO=True):
            html = self.client.get(reverse("demo", args=["tecnico-profesional"])).content.decode()
            self.assertIn("Liceo Industrial y Comercial Las Araucarias", html)
            self.assertIn('value="utp.tp"', html)
            self.assertNotIn("superadmin", html)
            self.assertNotIn('value="director"', html)
            self.assertEqual(self.client.get(reverse("demo", args=["inexistente"])).status_code, 404)

    def test_entra_y_cambia_de_cargo(self):
        with self.settings(MODO_DEMO=True):
            r = self.entrar("basica", "director")
            self.assertRedirects(r, reverse("inicio"), fetch_redirect_response=False)
            html = self.client.get(reverse("inicio")).content.decode()
            self.assertIn("Cambiar de cargo", html)
            self.assertNotIn(reverse("plataforma"), html)
            self.entrar("basica", "profe.historia")
            self.assertEqual(int(self.client.session["_auth_user_id"]), User.objects.get(username="profe.historia").pk)

    def test_no_entra_como_superadmin_ni_a_otro_establecimiento(self):
        with self.settings(MODO_DEMO=True):
            for slug, usuario in (("basica", "superadmin"), ("basica", "director.hc"), ("sostenedor", "director"),
                                  ("cientifico-humanista", "admin.red")):
                self.entrar(slug, usuario)
                self.assertNotIn("_auth_user_id", self.client.session, (slug, usuario))
            # aunque alguien agregue a la lista una cuenta de otro establecimiento, se rechaza
            from .demo import DEMOS, usuario_permitido
            self.assertIsNone(usuario_permitido({**DEMOS["basica"], "usuarios": [("director.tp", "x")]}, "director.tp"))

    def test_sesion_demo_no_cambia_clave_ni_entra_al_admin(self):
        with self.settings(MODO_DEMO=True):
            self.entrar("cientifico-humanista", "director.hc")
            self.assertEqual(self.client.get(reverse("password_change")).status_code, 403)
            self.assertEqual(self.client.get("/admin/").status_code, 403)

    def test_ingreso_ya_no_lista_usuarios(self):
        with self.settings(MODO_DEMO=True):
            html = self.client.get(reverse("login")).content.decode()
            self.assertNotIn("superadmin", html)
            self.assertNotIn("demo1234", html)

    def test_enlace_compartido_abre_siempre_el_inicio_de_la_demo(self):
        with self.settings(MODO_DEMO=True):
            # sin sesión, la dirección del sitio lleva a la demostración y no a la pantalla de ingreso
            self.assertRedirects(self.client.get("/"), reverse("demo_vitrina"), fetch_redirect_response=False)
            self.entrar("basica", "director")
            # navegando dentro del sitio, el inicio del cargo sigue funcionando
            r = self.client.get("/", HTTP_SEC_FETCH_SITE="same-origin")
            self.assertEqual(r.status_code, 200)
            self.assertContains(r, "Volver al inicio de la demostración")
            # al volver a abrir el enlace (desde WhatsApp, correo o la barra de direcciones) empieza de nuevo
            r = self.client.get("/", HTTP_SEC_FETCH_SITE="cross-site")
            self.assertRedirects(r, reverse("demo_vitrina"), fetch_redirect_response=False)
            self.assertNotIn("_auth_user_id", self.client.session)
            self.entrar("basica", "utp")
            self.client.get(reverse("demo_vitrina"), HTTP_SEC_FETCH_SITE="none")
            self.assertNotIn("_auth_user_id", self.client.session)

    def test_demo_no_lleva_al_ingreso_por_accidente(self):
        with self.settings(MODO_DEMO=True):
            # página interna sin sesión (por ejemplo, tras 30 minutos sin uso): a la demostración
            self.assertRedirects(self.client.get(reverse("cursos")), reverse("demo_vitrina"),
                                 fetch_redirect_response=False)
            self.entrar("basica", "director")
            r = self.client.post(reverse("logout"))
            self.assertRedirects(r, reverse("demo_vitrina"), fetch_redirect_response=False)
            # quien igual llega al ingreso ve que es restringido y cómo volver a la demostración
            html = self.client.get(reverse("login")).content.decode()
            self.assertIn("Ingreso restringido", html)
            self.assertIn(reverse("demo_vitrina"), html)
            # el superadministrador sigue entrando por /ingresar/ y su inicio no se toca
            su = User.objects.get(username="superadmin")
            self.client.force_login(su)
            self.assertNotEqual(self.client.get("/", HTTP_SEC_FETCH_SITE="none").get("Location"),
                                reverse("demo_vitrina"))

    def test_sin_demo_el_ingreso_no_cambia(self):
        with self.settings(MODO_DEMO=False):
            self.assertRedirects(self.client.get(reverse("cursos")), reverse("login") + "?next=" + reverse("cursos"),
                                 fetch_redirect_response=False)
            self.assertNotContains(self.client.get(reverse("login")), "Ingreso restringido")

    def test_clave_privada_del_superadmin(self):
        from django.core.management import call_command
        with mock.patch.dict("os.environ", {"SUPERADMIN_CLAVE": "otra-clave-segura"}):
            call_command("datos_demo", stdout=StringIO())
        su = User.objects.get(username="superadmin")
        self.assertTrue(su.check_password("otra-clave-segura"))
        self.assertFalse(su.check_password("demo1234"))


class CuentasFuncionariosTests(TestCase):
    """Funcionarios en la plataforma: cuentas (ficha y contraseña) y uso, según cargo y establecimiento."""

    @classmethod
    def setUpTestData(cls):
        from django.core.management import call_command
        call_command("datos_demo", stdout=StringIO())

    def como(self, usuario):
        u = User.objects.get(username=usuario)
        self.client.force_login(u)
        return u

    def test_admin_ve_y_gestiona_solo_su_establecimiento(self):
        self.como("admin.escuela")
        html = self.client.get(reverse("cuentas")).content.decode()
        self.assertIn("profe.lenguaje", html)
        self.assertNotIn("director.hc", html)  # otro establecimiento
        self.assertNotIn("superadmin", html)
        otro = User.objects.get(username="director.hc")
        self.assertEqual(self.client.get(reverse("cuenta_ficha", args=[otro.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("cuenta_clave", args=[otro.pk])).status_code, 404)
        su = User.objects.get(username="superadmin")
        self.assertEqual(self.client.post(reverse("cuenta_clave", args=[su.pk])).status_code, 404)

    def test_restablecer_clave_obliga_a_cambiarla(self):
        self.como("admin.escuela")
        profe = User.objects.get(username="profe.lenguaje")
        r = self.client.post(reverse("cuenta_clave", args=[profe.pk]))
        self.assertEqual(r.status_code, 200)
        temporal = r.context["clave_temporal"]
        profe.refresh_from_db()
        self.assertTrue(profe.check_password(temporal))
        self.assertTrue(profe.perfil.debe_cambiar_clave)
        self.client.logout()
        self.client.force_login(profe)
        self.assertRedirects(self.client.get(reverse("inicio")), reverse("password_change"))
        r = self.client.post(reverse("password_change"), {"old_password": temporal, "new_password1": "Nueva-clave-2026",
                                                          "new_password2": "Nueva-clave-2026"})
        self.assertEqual(r.status_code, 302)
        profe.refresh_from_db()
        self.assertFalse(profe.perfil.debe_cambiar_clave)
        self.assertEqual(self.client.get(reverse("inicio")).status_code, 200)

    def test_admin_edita_ficha_sin_subir_a_cargos_del_sostenedor(self):
        self.como("admin.escuela")
        profe = User.objects.get(username="profe.historia")
        url = reverse("cuenta_ficha", args=[profe.pk])
        datos = {"first_name": "Ana", "last_name": "Rojas", "email": "ana@ejemplo.cl", "rut": "12.345.678-5",
                 "rol": "SOSTENEDOR", "is_active": "on"}
        r = self.client.post(url, datos)
        self.assertEqual(r.status_code, 200)  # cargo no permitido: el formulario rechaza
        profe.refresh_from_db()
        self.assertNotEqual(profe.perfil.rol, "SOSTENEDOR")
        r = self.client.post(url, {**datos, "rol": "CICLO"})
        self.assertRedirects(r, url)
        profe.refresh_from_db()
        self.assertEqual((profe.first_name, profe.perfil.rol, profe.perfil.rut), ("Ana", "CICLO", "12345678-5"))
        r = self.client.post(url, {**datos, "rol": "CICLO", "is_active": ""})
        profe.refresh_from_db()
        self.assertFalse(profe.is_active)

    def test_superadmin_ve_todos_los_establecimientos(self):
        self.como("superadmin")
        html = self.client.get(reverse("cuentas")).content.decode()
        for usuario in ("profe.lenguaje", "director.hc", "admin.red"):
            self.assertIn(usuario, html)
        otro = User.objects.get(username="director.hc")
        r = self.client.post(reverse("cuenta_clave", args=[otro.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertIn("clave_temporal", r.context)

    def test_uso_por_jerarquia_y_sin_gestion_para_utp(self):
        director = User.objects.get(username="director")
        self.como("director")
        self.client.get(reverse("estudiantes"))
        from .models import UsoDiario
        self.assertIn("Estudiantes", UsoDiario.objects.get(usuario=director).secciones)
        self.client.logout()
        self.como("utp")
        r = self.client.get(reverse("cuentas"))
        self.assertEqual(r.status_code, 200)
        usuarios = [f["u"].username for f in r.context["filas"]]
        self.assertIn("profe.lenguaje", usuarios)
        self.assertNotIn("director", usuarios)  # no hacia arriba
        profe = User.objects.get(username="profe.lenguaje")
        self.assertEqual(self.client.post(reverse("cuenta_clave", args=[profe.pk])).status_code, 403)
        self.client.logout()
        self.como("director")
        usuarios = [f["u"].username for f in self.client.get(reverse("cuentas")).context["filas"]]
        self.assertIn("utp", usuarios)

    def test_profesor_no_entra(self):
        self.como("profe.lenguaje")
        self.assertEqual(self.client.get(reverse("cuentas")).status_code, 403)

    def test_demo_no_restablece_ni_edita(self):
        with self.settings(MODO_DEMO=True):
            self.client.post(reverse("demo_entrar", args=["basica"]), {"usuario": "admin.escuela"})
            profe = User.objects.get(username="profe.lenguaje")
            antes = profe.password
            self.assertEqual(self.client.get(reverse("cuenta_ficha", args=[profe.pk])).status_code, 200)
            self.assertEqual(self.client.post(reverse("cuenta_clave", args=[profe.pk])).status_code, 403)
            self.client.post(reverse("cuenta_ficha", args=[profe.pk]), {"first_name": "X", "rol": "PROFESOR"})
            profe.refresh_from_db()
            self.assertEqual((profe.password, profe.is_active), (antes, True))
            self.assertNotEqual(profe.first_name, "X")


class VitrinaDemoTests(TestCase):
    def test_vitrina_lista_tipos_sin_superadmin(self):
        from .demo import DEMOS
        User.objects.create_user("alguien", password="x")  # plataforma ya configurada
        with self.settings(MODO_DEMO=True):
            html = self.client.get(reverse("demo_vitrina")).content.decode()
            for slug, demo in DEMOS.items():
                self.assertIn(demo["titulo"], html)
            self.assertNotIn("superadmin", html.lower())
            self.assertNotIn(reverse("plataforma"), html)
        with self.settings(MODO_DEMO=False):
            self.assertEqual(self.client.get(reverse("demo_vitrina")).status_code, 404)


class HorasPIETests(BaseDatos):
    """Horas de los profesionales PIE por curso según el Decreto 170/2009 (arts. 86 b, 87, 89 y 94)."""

    def setUp(self):
        from .models import ApoyoPIE, Estudiante as E, Funcionario
        self.ApoyoPIE = ApoyoPIE
        self.pie_user = User.objects.create_user("coord-pie", password="x")
        Perfil.objects.create(usuario=self.pie_user, rol=Perfil.Rol.PIE)
        E.objects.filter(pk=self.est.pk).update(pie="TRANSITORIA", pie_diagnostico="TEL mixto", en_pie=True)
        # diagnóstico sin pertenecer al PIE: no suma a las horas exigidas
        E.objects.filter(pk=self.est_b.pk).update(pie="PERMANENTE", pie_diagnostico="TEA", en_pie=False)
        self.dif = Funcionario.objects.create(rut="15.555.555-5", nombres="Vero", apellido_paterno="Díaz",
                                              cargo="DOCENTE", titulo="Profesora de Educación Diferencial",
                                              horas_contrato=44)
        self.jefe = Funcionario.objects.create(rut="16.666.666-6", nombres="Jorge", apellido_paterno="Reyes",
                                               cargo="DOCENTE", horas_contrato=38, usuario=self.profe_len)

    def _fila(self, jec=True):
        from .pie_horas import calcular
        filas = calcular(2026, jec)
        self.assertEqual(len(filas), 1)  # el curso B solo tiene un diagnóstico fuera del PIE
        return filas[0]

    def test_minimos_con_y_sin_jec(self):
        f = self._fila(jec=True)
        self.assertEqual((f["req_total"], f["req_aula"], f["grupos"]), (10, 8, 1))
        self.assertEqual(f["tel"], 1)
        self.assertFalse(f["ok"])
        f = self._fila(jec=False)
        self.assertEqual((f["req_total"], f["req_aula"]), (7, 6))

    def test_cumple_con_horas_suficientes(self):
        A = self.ApoyoPIE
        A.objects.create(curso=self.curso, funcionario=self.dif, funcion="DIFERENCIAL", horas_aula=8,
                         horas_fuera=2, horas_colaborativo=1, horas_otras=1)  # 6 + 2 + 1 + 1 = 10 cronológicas
        A.objects.create(curso=self.curso, funcionario=self.jefe, funcion="REGULAR", horas_colaborativo=3)
        f = self._fila()
        self.assertEqual(f["total"], Decimal("10.0"))
        self.assertTrue(any("TEL" in t for _, t in f["alertas"]))  # falta fonoaudiólogo(a)
        A.objects.create(curso=self.curso, funcionario=self.dif, funcion="FONOAUDIOLOGO", horas_fuera=1)
        self.assertTrue(self._fila()["ok"])

    def test_cupos_y_grupos(self):
        from .models import Estudiante as E
        for i in range(6):
            E.objects.create(rut=f"2{i}.000.000-{i}", nombres="X", apellido_paterno=f"Y{i}", curso=self.curso,
                             pie="PERMANENTE" if i < 3 else "TRANSITORIA", en_pie=True)
        f = self._fila()
        self.assertEqual(f["estudiantes"], 7)
        self.assertEqual((f["grupos"], f["req_total"]), (2, 20))
        self.assertTrue(any("permanentes" in t for _, t in f["alertas"]))

    def test_vista_y_dotacion(self):
        self.client.force_login(self.pie_user)
        r = self.client.post(reverse("pie_horas") + "?anio=2026", {
            "curso": self.curso.pk, "funcionario": self.dif.pk, "funcion": "DIFERENCIAL", "horas_aula": "8",
            "horas_fuera": "2", "horas_colaborativo": "1", "horas_otras": "1"})
        self.assertEqual(r.status_code, 302)
        r = self.client.get(reverse("pie_horas") + "?anio=2026")
        self.assertContains(r, "Díaz")
        self.assertContains(r, "Decreto Supremo 170/2009")
        from .personal import dotacion
        from .models import Establecimiento
        d = dotacion(Establecimiento.actual(), 2026)
        fila = next(x for x in d["filas"] if x["f"].pk == self.dif.pk)
        self.assertEqual(fila["pie"], Decimal("10.7"))  # 8 pedagógicas + 2 cronológicas = 8 + 2,67
        self.assertNotEqual(fila["estado"], "sin_carga")
        # un profesor(a) no puede asignar horas PIE
        self.client.force_login(self.profe_mat)
        self.assertEqual(self.client.get(reverse("pie_horas")).status_code, 403)


class PACITests(BaseDatos):
    """PACI (Decreto 83/2015): lo completan los profesionales del estudiante y lo revisa la coordinación PIE."""

    def setUp(self):
        from .models import ApoyoPIE, Estudiante as E, Funcionario
        self.coord = User.objects.create_user("coord-pie", password="x")
        Perfil.objects.create(usuario=self.coord, rol=Perfil.Rol.PIE)
        self.fono = User.objects.create_user("fono", password="x", first_name="Ignacio", last_name="Fuentes")
        Perfil.objects.create(usuario=self.fono, rol=Perfil.Rol.PROFESOR)
        self.social = User.objects.create_user("social", password="x", first_name="Tere", last_name="Lagos")
        Perfil.objects.create(usuario=self.social, rol=Perfil.Rol.DUPLA)
        f = Funcionario.objects.create(rut="15.555.555-5", nombres="Ignacio", apellido_paterno="Fuentes",
                                       cargo="ASISTENTE", horas_contrato=22, usuario=self.fono)
        ApoyoPIE.objects.create(curso=self.curso, funcionario=f, funcion="FONOAUDIOLOGO", horas_fuera=2)
        E.objects.filter(pk=self.est.pk).update(pie="TRANSITORIA", pie_diagnostico="TEL", en_pie=True)
        E.objects.filter(pk=self.est_b.pk).update(pie="PERMANENTE", pie_diagnostico="TEA", en_pie=False)

    def _url(self, est):
        return reverse("paci_editar", args=[est.pk])

    def test_profesional_completa_y_coordinacion_revisa(self):
        from .models import PACI
        self.client.force_login(self.fono)
        r = self.client.get(reverse("paci_lista"))
        self.assertContains(r, "Pérez")
        r = self.client.post(self._url(self.est), {
            "accion": "enviar", "necesidades": "Dificultad en la expresión oral.", "criterios_oa": ["GRADUACION"],
            "acceso_tiempo": "Más tiempo en las evaluaciones.", "asignaturas": [self.len.pk]})
        self.assertEqual(r.status_code, 302)
        p = PACI.objects.get(estudiante=self.est)
        self.assertEqual(p.estado, PACI.Estado.ENVIADO)
        self.assertEqual(list(p.asignaturas.all()), [self.len])
        self.assertIn(self.fono, p.participantes.all())
        self.client.post(self._url(self.est), {"accion": "aporte", "especialidad": "Fonoaudiología",
                                               "texto": "x", "aporte": "Sesiones de 30 min en grupo de 3."})
        self.assertEqual(p.aportes.count(), 1)
        # el profesional no puede marcarlo revisado
        self.assertEqual(self.client.post(self._url(self.est), {"accion": "revisado"}).status_code, 403)
        self.client.force_login(self.coord)
        self.client.post(self._url(self.est), {"accion": "revisado", "observaciones_revision": "Conforme."})
        p.refresh_from_db()
        self.assertEqual((p.estado, p.revisado_por), (PACI.Estado.REVISADO, self.coord))
        r = self.client.get(reverse("paci_pdf", args=[self.est.pk]))
        self.assertEqual(r.status_code, 200)
        from pypdf import PdfReader
        texto = "".join(pg.extract_text() for pg in PdfReader(BytesIO(r.content)).pages)
        self.assertIn("PLAN DE ADECUACIÓN CURRICULAR INDIVIDUAL", texto.upper())
        self.assertIn("Fonoaudiología", texto)

    def test_participante_agregado_por_coordinacion(self):
        from .models import PACI
        self.client.force_login(self.social)
        self.assertEqual(self.client.get(self._url(self.est)).status_code, 403)
        self.client.force_login(self.coord)
        self.client.post(self._url(self.est), {"accion": "guardar", "participantes": [self.social.pk]})
        self.assertIn(self.social, PACI.objects.get(estudiante=self.est).participantes.all())
        self.client.force_login(self.social)
        self.assertEqual(self.client.get(self._url(self.est)).status_code, 200)
        r = self.client.post(self._url(self.est), {"accion": "guardar", "familia": "Se informó a la madre."})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(PACI.objects.get(estudiante=self.est).familia, "Se informó a la madre.")

    def test_solo_estudiantes_en_pie(self):
        self.client.force_login(self.coord)
        r = self.client.get(self._url(self.est_b))
        self.assertRedirects(r, reverse("paci_lista"))
        self.assertNotContains(self.client.get(reverse("paci_lista")), "Soto")
        # un profesor sin relación con el estudiante no lo ve
        self.client.force_login(self.profe_mat)
        self.assertEqual(self.client.get(self._url(self.est)).status_code, 403)


class HerramientasTests(BaseDatos):
    """Pupitre dividido en seis herramientas que se contratan y presentan por separado."""

    def _solo(self, *modulos):
        from .models import Establecimiento
        est = Establecimiento.actual()
        est.modulos = list(modulos)
        est.save()
        return est

    def test_rutas_de_cada_herramienta(self):
        from .herramientas import HERRAMIENTA_DE_MODULO, HERRAMIENTAS, modulos_de_ruta
        self.assertEqual(len(HERRAMIENTAS), 6)
        casos = {"/libro/": ("libro",), "/notas/3/clases/": ("libro",), "/notas/3/asistente/": ("libro",),
                 "/notas/3/": ("notas",), "/notas/3/objetivo/": ("utp",), "/informes/curso/1/acta.pdf": ("notas",),
                 "/informes/pie/curso/1/": ("pie",), "/paci/": ("pie",), "/curriculum/recurso-3d/x/": ("utp",),
                 "/convivencia/documentos/": ("protocolos",), "/estudiantes/4/entrevistas/nueva/": ("convivencia",),
                 "/pme/revision/": ("revision_pme",), "/calendario/": ("asistente",), "/epja/": ("libro",),
                 "/cursos/": None, "/estudiantes/4/": None, "/importar/estudiantes/": None, "/cuentas/": None}
        for ruta, esperado in casos.items():
            self.assertEqual(modulos_de_ruta(ruta), esperado, ruta)
        from .models import MODULOS_DISPONIBLES
        for codigo, _, _ in MODULOS_DISPONIBLES:  # todo módulo pertenece a una herramienta
            self.assertIn(codigo, HERRAMIENTA_DE_MODULO)

    def test_establecimiento_con_solo_notas_e_informes(self):
        self._solo("notas")
        self.client.force_login(self.director)
        self.assertEqual(self.client.get(reverse("cursos")).status_code, 200)  # base común
        self.assertEqual(self.client.get(reverse("libro_notas", args=[self.mat.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("informes")).status_code, 200)
        r = self.client.get(reverse("libro"))
        self.assertEqual(r.status_code, 403)
        self.assertContains(r, "Libro de clases digital", status_code=403)
        self.assertEqual(self.client.get(reverse("leccionario", args=[self.mat.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("convivencia")).status_code, 403)
        self.assertEqual(self.client.get(reverse("curriculum")).status_code, 403)
        inicio = self.client.get(reverse("inicio"))
        self.assertNotContains(inicio, 'href="/libro/"')
        self.assertNotContains(inicio, 'href="/convivencia/"')
        self.assertContains(inicio, 'href="/informes/"')
        # el docente tampoco ve el libro de clases
        self.client.force_login(self.profe_mat)
        self.assertEqual(self.client.get(reverse("libro")).status_code, 403)
        self.assertEqual(self.client.get(reverse("libro_notas", args=[self.mat.pk])).status_code, 200)

    def test_establecimiento_con_solo_libro_de_clases(self):
        self._solo("libro")
        self.client.force_login(self.director)
        self.assertEqual(self.client.get(reverse("libro")).status_code, 200)
        self.assertEqual(self.client.get(reverse("leccionario", args=[self.mat.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("libro_notas", args=[self.mat.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("informes")).status_code, 403)
        curso = self.client.get(reverse("curso_detalle", args=[self.curso.pk]))
        self.assertNotContains(curso, "Acta final")
        self.assertContains(curso, "Leccionario")

    def test_instalacion_de_una_sola_herramienta(self):
        from django.test import override_settings
        with override_settings(PUPITRE_HERRAMIENTAS=["notas"]):
            self.assertContains(self.client.get(reverse("login")), "Notas e informes")
            self.client.force_login(self.director)
            self.assertEqual(self.client.get(reverse("libro")).status_code, 403)
            self.assertEqual(self.client.get(reverse("informes")).status_code, 200)
            self.assertContains(self.client.get(reverse("inicio")), "· Notas e informes")
        self.assertEqual(self.client.get(reverse("libro")).status_code, 200)  # Pupitre completo

    def test_demo_de_una_herramienta(self):
        from django.test import override_settings
        with override_settings(MODO_DEMO=True):
            s = self.client.session
            self.client.force_login(self.director)
            s = self.client.session
            s["demo_herramienta"] = "convivencia"
            s.save()
            self.assertEqual(self.client.get(reverse("convivencia")).status_code, 200)
            self.assertEqual(self.client.get(reverse("libro")).status_code, 403)
            self.assertEqual(self.client.get(reverse("informes")).status_code, 403)
        # sin modo demo la marca de sesión no limita nada
        self.assertEqual(self.client.get(reverse("libro")).status_code, 200)

    def test_superadmin_activa_herramientas(self):
        from .models import Establecimiento
        sa = User.objects.create_user("sa2", password="x")
        Perfil.objects.create(usuario=sa, rol="SUPERADMIN")
        est = Establecimiento.actual()
        self.client.force_login(sa)
        r = self.client.get(reverse("plataforma_editar", args=[est.pk]))
        for nombre in ("Libro de clases digital", "Notas e informes", "Convivencia escolar", "PIE e inclusión",
                       "Gestión UTP y curricular", "Gestión directiva"):
            self.assertContains(r, nombre)
        self.assertContains(self.client.get(reverse("plataforma")), "Gestión directiva")

    def test_migracion_divide_el_modulo_curricular(self):
        import importlib
        mig = importlib.import_module("academico.migrations.0049_seis_herramientas")
        self.assertEqual(mig._dividir(["curricular", "convivencia"]),
                         (["libro", "notas", "pie", "utp", "convivencia"], True))
        self.assertEqual(mig._dividir(["convivencia"]), (["convivencia"], False))
