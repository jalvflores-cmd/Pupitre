"""Documentos oficiales de Secretaría con numeración correlativa."""
from io import BytesIO

from django.contrib.auth.models import User
from django.urls import reverse

from .models import DocumentoOficial, Establecimiento, Perfil
from .tenencia import en_establecimiento
from .tests import BaseDatos


def _pdf_texto(r):
    from pypdf import PdfReader
    return "".join(p.extract_text() for p in PdfReader(BytesIO(r.content)).pages)


class DocumentosOficialesTests(BaseDatos):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.secre = User.objects.create_user("secre", password="x", first_name="Rosa", last_name="Muñoz")
        Perfil.objects.create(usuario=cls.secre, rol=Perfil.Rol.SECRETARIA)

    def _oficio(self, **extra):
        datos = {"fecha": "2026-03-10", "materia": "Solicita información", "remitente_nombre": "Jorge Sandoval",
                 "remitente_cargo": "Director", "destinatario_nombre": "Jefe Deprov", "cuerpo": "Texto del oficio.",
                 **extra}
        return self.client.post(reverse("documento_nuevo", args=["OFICIO"]), datos)

    def test_secretaria_emite_con_correlativo_por_tipo_y_anio(self):
        self.client.force_login(self.secre)
        self.assertContains(self.client.get(reverse("inicio")), "Documentos oficiales")
        self._oficio()
        self._oficio(materia="Segundo oficio")
        self._oficio(fecha="2027-01-05", materia="Oficio del año siguiente")
        self.client.post(reverse("documento_nuevo", args=["MEMO"]), {
            "fecha": "2026-03-11", "materia": "Memo", "destinatario_nombre": "Docentes", "cuerpo": "Texto"})
        numeros = list(DocumentoOficial.objects.order_by("anio", "tipo", "numero")
                       .values_list("tipo", "anio", "numero"))
        self.assertEqual(numeros, [("MEMO", 2026, 1), ("OFICIO", 2026, 1), ("OFICIO", 2026, 2), ("OFICIO", 2027, 1)])
        self.assertEqual(str(DocumentoOficial.objects.get(materia="Segundo oficio")), "Oficio N° 002/2026")
        self.assertTrue(all(d.creado_por == self.secre for d in DocumentoOficial.objects.all()))

    def test_numero_inicial_solo_para_el_primero(self):
        self.client.force_login(self.secre)
        self._oficio(numero_inicial="15")
        self._oficio(numero_inicial="40")  # ya hay uno: se ignora
        self.assertEqual(sorted(DocumentoOficial.objects.values_list("numero", flat=True)), [15, 16])

    def test_editar_no_cambia_numero_ni_anio_y_anular_no_reutiliza(self):
        self.client.force_login(self.secre)
        self._oficio()
        doc = DocumentoOficial.objects.get()
        url = reverse("documento_editar", args=[doc.pk])
        r = self.client.post(url, {"fecha": "2027-02-01", "materia": "x", "destinatario_nombre": "y", "cuerpo": "z"})
        self.assertContains(r, "debe quedar en ese año")
        self.client.post(url, {"fecha": "2026-04-01", "materia": "Corregido", "destinatario_nombre": "y", "cuerpo": "z"})
        doc.refresh_from_db()
        self.assertEqual((doc.materia, doc.numero), ("Corregido", 1))
        self.client.post(reverse("documento_anular", args=[doc.pk]), {"motivo": "Destinatario equivocado"})
        doc.refresh_from_db()
        self.assertTrue(doc.anulado)
        self.assertIn("ANULADO", _pdf_texto(self.client.get(reverse("documento_pdf", args=[doc.pk]))))
        self._oficio()
        self.assertEqual(DocumentoOficial.objects.filter(anulado=False).get().numero, 2)
        r = self.client.post(url, {"fecha": "2026-04-01", "materia": "Otra vez", "destinatario_nombre": "y", "cuerpo": "z"})
        self.assertEqual(r.status_code, 403)  # un anulado ya no se edita

    def test_pdf_con_membrete_y_pie_de_propiedad(self):
        est = Establecimiento.actual()
        est.nombre, est.comuna = "Escuela Gabriela Mistral", "Chillán"
        est.save()
        self.client.force_login(self.secre)
        self._oficio(antecedentes="Ord. 245 Deprov", destinatario_institucion="Deprov Ñuble")
        doc = DocumentoOficial.objects.get()
        texto = _pdf_texto(self.client.get(reverse("documento_pdf", args=[doc.pk])))
        for esperado in ("OFICIO N° 001/2026", "ESCUELA GABRIELA MISTRAL", "MAT.:", "Solicita información",
                         "ANT.:", "Ord. 245 Deprov", "Deprov Ñuble", "Chillán", "Propiedad de Javier Álvarez Flores"):
            self.assertIn(esperado, texto)
        for tipo in DocumentoOficial.Tipo.values:  # formatos en blanco
            r = self.client.get(reverse("documento_formato", args=[tipo]))
            self.assertEqual(r.status_code, 200, tipo)
            self.assertIn("Propiedad de Javier Álvarez Flores", _pdf_texto(r))

    def test_actas_reuniones_y_entrevistas(self):
        self.client.force_login(self.secre)
        self.client.post(reverse("documento_nuevo", args=["REUNION"]), {
            "fecha": "2026-05-04", "materia": "Consejo de profesores", "lugar": "Sala de profesores",
            "hora_inicio": "15:30", "asistentes": "Ana Rojas, docente\nLuis Paz, UTP", "tabla": "Notas\nAsistencia",
            "cuerpo": "Se revisa el cierre.", "acuerdos": "Enviar calendario."})
        self.client.post(reverse("documento_nuevo", args=["ENTREVISTA"]), {
            "fecha": "2026-05-05", "materia": "Certificado", "entrevistado": "María Fuentes",
            "rut_entrevistado": "11.111.111-1", "estudiante_rut": "12.345.678-5", "cuerpo": "Pide certificado.",
            "confidencial": "on"})
        reunion = DocumentoOficial.objects.get(tipo="REUNION")
        texto = _pdf_texto(self.client.get(reverse("documento_pdf", args=[reunion.pk])))
        for esperado in ("ACTA DE REUNIÓN N° 001/2026", "1. Notas", "Luis Paz, UTP", "Registro de firmas"):
            self.assertIn(esperado, texto)
        entrevista = DocumentoOficial.objects.get(tipo="ENTREVISTA")
        self.assertEqual(entrevista.estudiante, self.est)
        texto = _pdf_texto(self.client.get(reverse("documento_pdf", args=[entrevista.pk])))
        self.assertIn("REGISTRO DE ENTREVISTA N° 001/2026", texto)
        self.assertIn("Pérez, Ana", texto)
        self.assertIn("11.111.111-1", texto)
        r = self.client.post(reverse("documento_nuevo", args=["ENTREVISTA"]), {
            "fecha": "2026-05-05", "materia": "x", "entrevistado": "y", "estudiante_rut": "22.222.222-2"})
        self.assertContains(r, "No hay un estudiante con ese RUT")

    def test_busqueda_confidencialidad_y_excel(self):
        self.client.force_login(self.secre)
        self._oficio(materia="Solicita textos escolares", destinatario_institucion="Mineduc")
        self._oficio(materia="Pide visita CESFAM")
        self.client.post(reverse("documento_nuevo", args=["ENTREVISTA"]), {
            "fecha": "2026-05-05", "materia": "Situación familiar delicada", "entrevistado": "Pedro Soto",
            "confidencial": "on"})
        lista = reverse("documentos") + "?anio=2026"
        r = self.client.get(lista + "&q=mineduc")
        self.assertContains(r, "Solicita textos escolares")
        self.assertNotContains(r, "Pide visita CESFAM")
        self.assertContains(self.client.get(lista + "&q=002/2026"), "Pide visita CESFAM")
        self.assertEqual(self.client.get(reverse("documentos_excel") + "?anio=2026").status_code, 200)
        entrevista = DocumentoOficial.objects.get(tipo="ENTREVISTA")
        # UTP tiene la tarea, pero la entrevista confidencial solo la abren quien la registró y la Dirección
        self.client.force_login(self.utp)
        r = self.client.get(lista)
        self.assertNotContains(r, "Situación familiar delicada")
        self.assertNotContains(self.client.get(lista + "&q=delicada"), "Entrevista</b>")
        self.assertEqual(self.client.get(reverse("documento_pdf", args=[entrevista.pk])).status_code, 403)
        self.client.force_login(self.director)
        self.assertEqual(self.client.get(reverse("documento_pdf", args=[entrevista.pk])).status_code, 200)

    def test_permisos_y_establecimientos_separados(self):
        self.client.force_login(self.profe_mat)
        self.assertEqual(self.client.get(reverse("documentos")).status_code, 403)
        self.assertEqual(self.client.get(reverse("documento_nuevo", args=["OFICIO"])).status_code, 403)
        self.client.force_login(self.secre)
        self.assertEqual(self.client.get(reverse("documento_nuevo", args=["OTRO"])).status_code, 404)
        self._oficio()
        otro = Establecimiento.objects.create(nombre="Liceo B")
        with en_establecimiento(otro):
            from .documentos import emitir
            from datetime import date
            d = emitir(DocumentoOficial(tipo="OFICIO", fecha=date(2026, 3, 1), materia="x"))
        self.assertEqual(d.numero, 1)  # la numeración es de cada establecimiento
        self.assertEqual(d.establecimiento, otro)
