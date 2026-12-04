"""Matrícula por año, cierre del año escolar y ficha familiar."""
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .calculos import resumen_curso
from .models import (Asignatura, AsignaturaCurso, Calificacion, CierreAnio, Curso, Establecimiento, Estudiante,
                     Evaluacion, Familiar, Matricula, Nivel, Perfil)
from .permisos import puede_editar_notas


def usuario(nombre, rol, est):
    u = User.objects.create_user(nombre, password="Clave-larga-123", first_name=nombre)
    Perfil.objects.create(usuario=u, rol=rol, establecimiento=est)
    return u


class Base(TestCase):
    def setUp(self):
        self.est = Establecimiento.objects.create(nombre="Escuela M")
        self.jefe = usuario("jefe", "PROFESOR", self.est)
        self.profe = usuario("profe", "PROFESOR", self.est)
        self.otro = usuario("otro", "PROFESOR", self.est)
        self.utp = usuario("utp", "UTP", self.est)
        self.sost = usuario("sost", "SOSTENEDOR", self.est)
        n5 = Nivel.objects.create(nombre="5° Básico M", orden=50)
        n6 = Nivel.objects.create(nombre="6° Básico M", orden=60)
        self.c26 = Curso.objects.create(nivel=n5, letra="A", anio=2026, profesor_jefe=self.jefe, establecimiento=self.est)
        self.c26b = Curso.objects.create(nivel=n5, letra="B", anio=2026, establecimiento=self.est)
        self.c27 = Curso.objects.create(nivel=n6, letra="A", anio=2027, establecimiento=self.est)
        self.otro_curso = Curso.objects.create(nivel=n6, letra="C", anio=2026, establecimiento=self.est)
        asig = Asignatura.objects.create(nombre="Matemática M", establecimiento=self.est)
        self.ac = AsignaturaCurso.objects.create(curso=self.c26, asignatura=asig, profesor=self.profe)
        AsignaturaCurso.objects.create(curso=self.otro_curso, asignatura=asig, profesor=self.otro)
        ev = Evaluacion.objects.create(asignatura_curso=self.ac, nombre="P1", semestre=1, ponderacion=1)
        self.ana = Estudiante.objects.create(rut="11111111-1", nombres="Ana", apellido_paterno="Paz", curso=self.c26,
                                             establecimiento=self.est)
        Calificacion.objects.create(evaluacion=ev, estudiante=self.ana, nota=Decimal("6.0"))


class MatriculaTests(Base):
    def _nombres(self, curso):
        return [r.estudiante.nombres for r in resumen_curso(curso)[2]]

    def test_pasar_de_anio_conserva_el_acta_anterior(self):
        self.ana.curso = self.c27
        self.ana.save()
        self.assertEqual(self._nombres(self.c26), ["Ana"])
        self.assertEqual(self._nombres(self.c27), ["Ana"])
        fila = resumen_curso(self.c26)[2][0]
        self.assertEqual(fila.promedio_general, Decimal("6.0"))
        self.assertEqual(fila.situacion, "Promovido(a)")

    def test_cambio_de_curso_en_el_mismo_anio(self):
        self.ana.curso = self.c26b
        self.ana.save()
        self.assertEqual(Matricula.objects.get(estudiante=self.ana, curso=self.c26).estado, "CAMBIO_CURSO")
        self.assertEqual(self._nombres(self.c26), [])
        self.assertEqual(self._nombres(self.c26b), ["Ana"])

    def test_retirado_aparece_en_el_acta(self):
        self.ana.activo = False
        self.ana.save()
        self.assertEqual(self._nombres(self.c26), [])
        self.client.force_login(self.utp)
        r = self.client.get(reverse("acta_final_pdf", args=[self.c26.pk]))
        self.assertEqual(r.status_code, 200)
        from .models import estudiantes_del_curso
        self.assertEqual(list(estudiantes_del_curso(self.c26, retirados=True)), [self.ana])
        self.assertEqual(Matricula.objects.get(estudiante=self.ana, curso=self.c26).estado, "RETIRADA")

    def test_cierre_del_anio_bloquea_las_notas(self):
        self.assertTrue(puede_editar_notas(self.profe, self.ac))
        self.client.force_login(self.utp)
        self.client.post(reverse("cierre_anio"), {"anio": 2026, "accion": "cerrar"})
        self.assertTrue(CierreAnio.objects.filter(anio=2026).exists())
        self.assertFalse(puede_editar_notas(self.profe, self.ac))
        self.assertFalse(puede_editar_notas(self.utp, self.ac))
        self.client.force_login(self.profe)
        self.assertEqual(self.client.post(reverse("libro_notas", args=[self.ac.pk]), {}).status_code, 403)
        self.client.force_login(self.utp)
        self.client.post(reverse("cierre_anio"), {"anio": 2026, "accion": "reabrir"})
        self.assertTrue(puede_editar_notas(self.profe, self.ac))

    def test_pagina_de_cierre(self):
        self.ana.curso = self.c27
        self.ana.save()
        self.client.force_login(self.utp)
        r = self.client.get(reverse("cierre_anio"))
        self.assertContains(r, "Año 2026")
        self.assertContains(r, "Cerrar año 2026")
        r = self.client.get(reverse("estudiante_detalle", args=[self.ana.pk]))
        self.assertContains(r, "Años anteriores")

    def test_cierre_solo_direccion_y_utp(self):
        self.client.force_login(self.profe)
        self.assertEqual(self.client.get(reverse("cierre_anio")).status_code, 403)


class FichaFamiliarTests(Base):
    def setUp(self):
        super().setUp()
        self.madre = Familiar.objects.create(estudiante=self.ana, nombre="Rosa Paz", parentesco="MADRE",
                                             apoderado="TITULAR", telefono="+56911111111")
        self.padre = Familiar.objects.create(estudiante=self.ana, nombre="Luis Soto", parentesco="PADRE",
                                             restriccion=True, restriccion_detalle="Orden de alejamiento RIT 123")

    def test_titular_queda_como_apoderado_del_estudiante(self):
        self.ana.refresh_from_db()
        self.assertEqual(self.ana.apoderado_nombre, "Rosa Paz")
        self.assertFalse(self.padre.autorizado_retirar)

    def test_profesor_jefe_ingresa(self):
        self.client.force_login(self.jefe)
        r = self.client.post(reverse("familiar_crear", args=[self.ana.pk]),
                             {"nombre": "Marta Paz", "parentesco": "ABUELO", "autorizado_retirar": "on"})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(Familiar.objects.filter(nombre="Marta Paz").exists())

    def test_profesor_de_asignatura_ve_contactos_sin_el_motivo(self):
        self.client.force_login(self.profe)
        r = self.client.get(reverse("estudiante_detalle", args=[self.ana.pk]))
        self.assertContains(r, "Rosa Paz")
        self.assertContains(r, "No autorizado(a) a retirar")
        self.assertNotContains(r, "Orden de alejamiento")
        self.assertEqual(self.client.get(reverse("familiar_crear", args=[self.ana.pk])).status_code, 403)

    def test_utp_ve_el_detalle_confidencial(self):
        self.client.force_login(self.utp)
        r = self.client.get(reverse("estudiante_detalle", args=[self.ana.pk]))
        self.assertContains(r, "Orden de alejamiento")

    def test_sostenedor_no_ve_la_ficha_familiar(self):
        self.client.force_login(self.sost)
        r = self.client.get(reverse("estudiante_detalle", args=[self.ana.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertNotContains(r, "Familia y contactos")
        self.assertNotContains(r, "No autorizado(a) a retirar")

    def test_entrevista_desde_la_ficha_familiar(self):
        self.client.force_login(self.utp)
        r = self.client.get(reverse("entrevista_crear", args=[self.ana.pk]) + f"?familiar={self.madre.pk}")
        self.assertEqual(r.context["form"].initial["entrevistado"], "Rosa Paz")


class MesesLectivosYFlujoMatriculaTests(Base):
    def test_asistencia_solo_de_marzo_a_diciembre(self):
        self.client.force_login(self.utp)
        r = self.client.get(reverse("libro_curso", args=[self.c26.pk]) + "?mes=2026-01")
        self.assertEqual(r.context["mes_param"], "2026-03")
        self.assertEqual(r.context["previo"], "")
        r = self.client.get(reverse("libro_curso", args=[self.c26.pk]) + "?mes=2027-02")
        self.assertEqual(r.context["mes_param"], "2026-03")  # siempre el año del curso
        r = self.client.get(reverse("libro_curso", args=[self.c26.pk]) + "?mes=2026-12")
        self.assertEqual(r.context["proximo"], "")

    def test_matricular_lleva_a_la_ficha_familiar(self):
        self.client.force_login(self.utp)
        r = self.client.get(reverse("estudiante_crear"))
        self.assertContains(r, "Matricular estudiante")
        r = self.client.post(reverse("estudiante_crear"), {"rut": "22222222-2", "nombres": "Beto",
                                                            "apellido_paterno": "Rojas", "curso": self.c26.pk,
                                                            "activo": "on"})
        nuevo = Estudiante.objects.get(rut="22222222-2")
        self.assertRedirects(r, reverse("familiar_crear", args=[nuevo.pk]), fetch_redirect_response=False)
        self.assertTrue(Matricula.objects.filter(estudiante=nuevo, curso=self.c26).exists())
