"""Navegación unificada: página única del curso con pestañas, menú por grupos y secciones con pestañas, «Mi día»."""
from django.urls import reverse

from .models import Anotacion, Establecimiento
from .tests import BaseDatos


class NavegacionTests(BaseDatos):
    def _solo(self, *modulos):
        est = Establecimiento.actual()
        est.modulos = list(modulos)
        est.save()

    def test_curso_reune_libro_notas_estudiantes_convivencia_e_informes(self):
        Anotacion.objects.create(estudiante=self.est, descripcion="Ayudó a un compañero", tipo="POSITIVA")
        self.client.force_login(self.director)
        base = reverse("curso_detalle", args=[self.curso.pk])
        r = self.client.get(base)
        for pestana in ("Resumen", "Asistencia y clases", "Notas y promedios", "Estudiantes", "Convivencia",
                        "Informes y actas"):
            self.assertContains(r, pestana)
        self.assertContains(r, reverse("libro_curso", args=[self.curso.pk]))
        self.assertContains(self.client.get(base + "?ver=notas"), "Promedios finales")
        self.assertContains(self.client.get(base + "?ver=estudiantes"), "Pérez")
        self.assertContains(self.client.get(base + "?ver=convivencia"), "Ayudó a un compañero")
        self.assertContains(self.client.get(base + "?ver=informes"), "Acta final")
        # la pestaña del libro muestra la misma cabecera del curso
        libro = self.client.get(reverse("libro_curso", args=[self.curso.pk]))
        self.assertContains(libro, "Notas y promedios")
        self.assertContains(libro, 'aria-current="page"><i class="bi bi-journal-bookmark"></i> Asistencia y clases')

    def test_pestanas_ocultas_sin_la_herramienta(self):
        self._solo("libro")
        self.client.force_login(self.director)
        base = reverse("curso_detalle", args=[self.curso.pk])
        r = self.client.get(base)
        self.assertContains(r, "Asistencia y clases")
        self.assertNotContains(r, "Notas y promedios")
        self.assertNotContains(r, "Informes y actas")
        # una pestaña no contratada pedida a mano vuelve al resumen
        self.assertNotContains(self.client.get(base + "?ver=notas"), "Promedios finales")
        self._solo("notas")
        r = self.client.get(base)
        self.assertNotContains(r, "Asistencia y clases")
        self.assertContains(r, "Notas y promedios")

    def test_libro_de_clases_es_la_pagina_de_cursos(self):
        self.client.force_login(self.profe_mat)
        r = self.client.get(reverse("libro"))
        self.assertContains(r, "Mis asignaturas")
        self.assertContains(r, reverse("leccionario", args=[self.mat.pk]))
        self.assertContains(r, reverse("libro_notas", args=[self.mat.pk]))
        self.assertNotContains(r, 'href="/libro/"')  # el menú ya no repite «Libro de clases»

    def test_mis_cursos_destaca_jefatura_y_agrupa_por_asignatura(self):
        from datetime import date

        from .models import Clase
        Clase.objects.create(asignatura_curso=self.len, fecha=date(2026, 3, 10))
        Clase.objects.create(asignatura_curso=self.len, fecha=date(2026, 3, 12))
        self.client.force_login(self.profe_len)
        r = self.client.get(reverse("cursos"))
        self.assertContains(r, "Mi jefatura")
        self.assertContains(r, "Profesor(a) jefe de")
        self.assertContains(r, reverse("libro_curso", args=[self.curso.pk]))
        self.assertContains(r, "2 clases por firmar")
        self.assertContains(r, "la más antigua es del 10/03")
        self.assertContains(r, "2 por firmar")  # en la fila de la asignatura
        self.assertContains(r, "Todos mis cursos")
        self.assertContains(r, "p-asig-grupo")
        # el profesor sin jefatura no ve la sección
        self.client.force_login(self.profe_mat)
        self.assertNotContains(self.client.get(reverse("cursos")), "Mi jefatura")
        # la gestión mantiene las tarjetas de todos los cursos por nivel
        self.client.force_login(self.director)
        r = self.client.get(reverse("cursos"))
        self.assertContains(r, "p-curso")
        self.assertNotContains(r, "Todos mis cursos")

    def test_menu_agrupa_secciones_con_pestanas(self):
        self.client.force_login(self.director)
        r = self.client.get(reverse("funcionarios"))
        self.assertContains(r, "> Equipo</a>")
        for pestana in ("Fichas y horas", "Carrera y asignaciones", "Asistencia del personal", "Cuentas y uso"):
            self.assertContains(r, pestana)
        self.assertNotContains(r, "> Gestión de personal</a>")
        r = self.client.get(reverse("convivencia"))
        self.assertContains(r, "Protocolos y normativa")
        self.assertContains(r, "Seguimiento de estudiantes")

    def test_profesor_ve_mi_dia_y_un_menu_corto(self):
        self.client.force_login(self.profe_len)
        r = self.client.get(reverse("inicio"))
        self.assertContains(r, "Mi día")
        self.assertContains(r, "Mis clases de hoy")
        self.assertContains(r, "> Mis cursos</a>")
        self.assertNotContains(r, "> Equipo</a>")
        self.assertNotContains(r, "Configuración y permisos")
