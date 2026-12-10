"""Banco de preguntas para ensayos SIMCE, DIA y PAES."""
from io import BytesIO
from unittest import mock

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from . import banco
from .ensayos import leer_cuadernillo
from .models import Ensayo, Establecimiento, Perfil, PreguntaBanco, RespuestaEnsayo, TextoBanco
from .tenencia import en_establecimiento
from .tests import BaseDatos

CUADERNILLO = """Instrucciones: lea cada texto y marque una alternativa.

TEXTO 1: El huemul
El huemul vive en el sur de Chile.

1. ¿Dónde vive el huemul?
A) En el norte
B) En el sur
C) En el mar
D) En la ciudad
Clave: B | Habilidad: Localizar | OA: OA 4 | Eje: Texto no literario | Dificultad: fácil

2. ¿Qué es el huemul?
A) Un ave
B) Un pez
C) Un ciervo
D) Un árbol
Clave: C | Habilidad: Interpretar y relacionar | OA: OA 6

3. ¿Cuánto es 2 + 2?
A) 3
B) 4
C) 5
D) 6
Clave: -
"""
DATOS = {"tipo": "SIMCE", "prueba": "LEC", "grado": "4", "fuente": "LIBERADA", "referencia": "", "derechos": "on"}


class BancoTests(BaseDatos):
    def _pegar(self, usuario=None, **extra):
        self.client.force_login(usuario or self.utp)
        return self.client.post(reverse("banco_importar"), {**DATOS, "accion": "pegar", "texto": CUADERNILLO, **extra})

    def test_pegar_texto_crea_preguntas_con_texto_compartido(self):
        self._pegar()
        ps = list(PreguntaBanco.objects.order_by("pk"))
        self.assertEqual(len(ps), 3)
        self.assertEqual(ps[0].texto, ps[1].texto)
        self.assertEqual(ps[0].texto.titulo, "TEXTO 1: El huemul")
        self.assertNotIn("Instrucciones", ps[0].texto.texto)
        self.assertEqual((ps[0].clave, ps[0].eje, ps[0].dificultad, ps[0].oa), ("B", "Texto no literario", "F", "OA 4"))
        self.assertEqual(ps[2].clave, "")
        self.assertTrue(all(p.estado == "BORRADOR" and p.fuente == "LIBERADA" and p.grado == 4 for p in ps))
        self.assertTrue(all(p.establecimiento_id for p in ps))  # UTP no puede cargar al banco común

    def test_sin_confirmar_derechos_no_carga(self):
        self._pegar(derechos="")
        self.assertFalse(PreguntaBanco.objects.exists())

    def test_profesor_no_carga(self):
        self.client.force_login(self.profe_len)
        self.assertEqual(self.client.get(reverse("banco_importar")).status_code, 403)

    def test_armar_ensayo_dos_formas_y_resultados(self):
        self._pegar()
        PreguntaBanco.objects.update(estado="APROBADA")
        PreguntaBanco.objects.filter(clave="").update(clave="B")
        r = self.client.post(reverse("banco") + "?prueba=LEC", {
            "accion": "armar", "modo": "auto", "n": 10, "curso": self.curso.pk, "nombre": "Ensayo banco",
            "tipo": "SIMCE", "prueba": "LEC", "fecha": "2026-12-10", "formas": 2, "barajar": "on"})
        self.assertEqual(r.status_code, 302)
        a, b = Ensayo.objects.order_by("pk")
        self.assertEqual(a.nombre, "Ensayo banco · Forma A")
        self.assertEqual(len(a.preguntas), 3)
        self.assertTrue(all(p.get("banco") for p in a.preguntas))
        bloques, pauta = leer_cuadernillo(a.cuadernillo)
        self.assertEqual(sum(1 for x in bloques if x["tipo"] == "pregunta"), 3)
        # las dos preguntas del texto quedan juntas y después del texto
        primero = [x["tipo"] for x in bloques]
        self.assertEqual(primero.count("texto"), 1)
        # resultados: un estudiante responde bien la primera pregunta de la forma A
        p0 = PreguntaBanco.objects.get(pk=a.preguntas[0]["banco"])
        RespuestaEnsayo.objects.create(ensayo=a, estudiante=self.est, respuestas=a.preguntas[0]["clave"] + "--")
        banco.registrar_resultados(a)
        p0.refresh_from_db()
        self.assertEqual(p0.resultados[str(a.pk)], [1, 1])
        self.assertEqual(p0.logro, 100)
        self.client.post(reverse("ensayo_eliminar", args=[a.pk]))
        p0.refresh_from_db()
        self.assertEqual(p0.resultados, {})
        # en la forma B cada clave apunta a la misma alternativa correcta, aunque cambie su letra
        preguntas_b = [x for x in leer_cuadernillo(b.cuadernillo)[0] if x["tipo"] == "pregunta"]
        for item, bloque in zip(b.preguntas, preguntas_b):
            p = PreguntaBanco.objects.get(pk=item["banco"])
            correcta = dict(bloque["alternativas"])[item["clave"]]
            self.assertEqual(correcta, p.alternativas["ABCDE".index(p.clave)])

    def test_armar_marcadas(self):
        self._pegar()
        ids = list(PreguntaBanco.objects.order_by("-pk").values_list("pk", flat=True))
        self.client.post(reverse("banco"), {"accion": "armar", "modo": "seleccion", "sel": ids, "n": 30,
                                            "curso": self.curso.pk, "nombre": "Marcadas", "tipo": "DIA",
                                            "prueba": "LEC", "fecha": "2026-12-10", "formas": 1})
        e = Ensayo.objects.get()
        self.assertEqual([p["banco"] for p in e.preguntas], ids)

    def test_enviar_ensayo_al_banco(self):
        e = Ensayo.objects.create(tipo="PAES", prueba="LEC", curso=self.curso, nombre="E1", cuadernillo=CUADERNILLO,
                                  preguntas=[{"clave": "B", "habilidad": "Localizar", "oa": "OA 4"},
                                             {"clave": "C", "habilidad": "", "oa": ""},
                                             {"clave": "A", "habilidad": "", "oa": ""}])
        RespuestaEnsayo.objects.create(ensayo=e, estudiante=self.est, respuestas="BAA")
        self.client.force_login(self.utp)
        self.client.post(reverse("ensayo_detalle", args=[e.pk]), {"accion": "al_banco"})
        self.assertEqual(PreguntaBanco.objects.count(), 3)
        e.refresh_from_db()
        p = PreguntaBanco.objects.get(pk=e.preguntas[2]["banco"])
        self.assertEqual((p.clave, p.tipo, p.logro), ("A", "PAES", 100))
        self.client.post(reverse("ensayo_detalle", args=[e.pk]), {"accion": "al_banco"})
        self.assertEqual(PreguntaBanco.objects.count(), 3)  # no se duplican

    def test_planilla_excel(self):
        self.client.force_login(self.utp)
        contenido = self.client.get(reverse("banco_plantilla")).content
        self.assertTrue(banco.es_planilla_banco(contenido))
        archivo = SimpleUploadedFile("banco.xlsx", contenido)
        self.client.post(reverse("banco_importar"), {**DATOS, "prueba": "MAT", "accion": "archivo", "archivo": archivo})
        ps = list(PreguntaBanco.objects.order_by("pk"))
        self.assertEqual(len(ps), 3)
        self.assertEqual(ps[0].texto_id, ps[1].texto_id)
        self.assertIsNone(ps[2].texto_id)
        self.assertEqual(ps[1].dificultad, "M")

    def test_extraer_con_ia_desde_material(self):
        from .models import MaterialApoyo
        m = MaterialApoyo.objects.create(nombre="Liberada 2024", tipo="LIBERADA", prueba="LEC",
                                         archivo_nombre="x.pdf", texto="Pregunta uno… respuestas al final: 1 B")
        est = Establecimiento.actual()
        est.asistente_ia = True
        est.save()
        self.client.force_login(self.utp)
        with mock.patch("academico.asistente.ia_disponible", return_value=True), \
                mock.patch("academico.asistente.consultar_ia", return_value=(CUADERNILLO, "")) as ia:
            self.client.post(reverse("banco_importar"), {**DATOS, "accion": "material", "material": m.pk, "parte": 1,
                                                         "usar_ia_material": "1"})
        self.assertIn("Pregunta uno", ia.call_args[0][1])
        self.assertEqual(PreguntaBanco.objects.count(), 3)
        self.assertEqual(PreguntaBanco.objects.first().referencia, "Liberada 2024")

    def test_pregunta_a_mano_con_imagen_e_impresion(self):
        from PIL import Image
        buf = BytesIO()
        Image.new("RGB", (40, 20), "red").save(buf, "PNG")
        self.client.force_login(self.utp)
        self.client.post(reverse("banco_nueva"), {
            "tipo": "", "prueba": "MAT", "grado": "8", "eje": "Geometría", "oa": "OA 11", "habilidad": "Aplicar",
            "dificultad": "M", "enunciado": "¿Cuál es el área?", "clave": "C", "fuente": "PROPIA", "estado": "APROBADA",
            "alt_a": "1", "alt_b": "2", "alt_c": "3", "alt_d": "", "alt_e": "",
            "imagen_subida": SimpleUploadedFile("f.png", buf.getvalue(), content_type="image/png")})
        p = PreguntaBanco.objects.get()
        self.assertEqual(p.alternativas, ["1", "2", "3"])
        self.assertTrue(p.imagen)
        self.assertEqual(self.client.get(reverse("banco_imagen", args=[p.pk])).status_code, 200)
        e = banco.armar([p], self.curso, "Con imagen", "SIMCE", "MAT", "2026-12-10", self.utp)[0]
        self.assertIn(f"[[imagen:{p.pk}]]", e.cuadernillo)
        r = self.client.get(reverse("ensayo_imprimir", args=[e.pk]), {"parte": "cuadernillo"})
        self.assertTrue(r.content.startswith(b"%PDF"))
        # clave fuera de las alternativas
        r = self.client.post(reverse("banco_pregunta", args=[p.pk]), {
            "prueba": "MAT", "dificultad": "M", "enunciado": "x", "clave": "E", "fuente": "PROPIA",
            "estado": "APROBADA", "alt_a": "1", "alt_b": "2"})
        self.assertEqual(r.status_code, 200)
        p.refresh_from_db()
        self.assertEqual(p.enunciado, "¿Cuál es el área?")

    def test_banco_comun_lo_ven_todos_y_solo_lo_edita_el_superadmin(self):
        sa = User.objects.create_user("sa", password="x")
        Perfil.objects.create(usuario=sa, rol="SUPERADMIN")
        self.client.force_login(sa)
        sesion = self.client.session
        sesion["establecimiento_id"] = Establecimiento.actual().pk  # el superadmin entra a un establecimiento
        sesion.save()
        self.client.post(reverse("banco_importar"), {**DATOS, "accion": "pegar", "texto": CUADERNILLO, "comun": "on"})
        comun = list(PreguntaBanco.objects.all())
        self.assertEqual(len(comun), 3)
        self.assertTrue(all(p.establecimiento_id is None for p in comun))
        self.assertTrue(TextoBanco.objects.filter(establecimiento__isnull=True).exists())
        otro = Establecimiento.objects.create(nombre="Otro colegio")
        with en_establecimiento(otro):
            self.assertEqual(PreguntaBanco.objects.count(), 3)
            PreguntaBanco.objects.create(establecimiento=otro, prueba="LEC", enunciado="privada", alternativas=["a", "b"])
        with en_establecimiento(Establecimiento.actual()):
            self.assertFalse(PreguntaBanco.objects.filter(enunciado="privada").exists())
        self.client.force_login(self.utp)
        r = self.client.get(reverse("banco") + "?origen=comun")
        self.assertEqual(r.status_code, 200)
        self.assertNotContains(r, "privada")
        self.assertContains(r, "Común")
        self.client.post(reverse("banco"), {"accion": "eliminar", "sel": [p.pk for p in comun]})
        self.assertEqual(PreguntaBanco.objects.filter(establecimiento__isnull=True).count(), 3)
        self.client.post(reverse("banco_pregunta", args=[comun[0].pk]), {"accion": "eliminar"})
        self.assertEqual(PreguntaBanco.objects.filter(establecimiento__isnull=True).count(), 3)
        self.client.force_login(self.profe_len)
        self.assertEqual(self.client.get(reverse("banco")).status_code, 403)

    def test_pantallas(self):
        self._pegar()
        p = PreguntaBanco.objects.first()
        for url in (reverse("banco"), reverse("banco_importar"), reverse("banco_nueva"),
                    reverse("banco_pregunta", args=[p.pk]), reverse("banco") + "?prueba=LEC&dificultad=F&q=huemul"):
            self.assertEqual(self.client.get(url).status_code, 200, url)
        self.assertContains(self.client.get(reverse("ensayos")), "Banco de preguntas")
