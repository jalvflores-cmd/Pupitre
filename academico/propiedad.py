"""Pie de propiedad en todos los archivos que genera la plataforma (PDF, Word y Excel).

Se configura con la variable de entorno PIE_PROPIEDAD (vacía = sin pie). Mientras la plataforma no se publique,
el valor por defecto identifica al autor.
"""
import os
from io import BytesIO

PIE_POR_DEFECTO = "Propiedad de Javier Álvarez Flores"


def pie():
    return os.environ.get("PIE_PROPIEDAD", PIE_POR_DEFECTO).strip()


def marcar_xlsx(libro):
    texto = pie()
    if not texto:
        return libro
    for hoja in libro.worksheets:
        for f in (hoja.oddFooter, hoja.evenFooter, hoja.firstFooter):
            f.center.text = texto
            f.center.size = 8
    libro.properties.creator = texto
    libro.properties.description = texto
    return libro


def marcar_pdf(contenido):
    """Agrega el pie (centrado, abajo) a cada página del PDF."""
    from pypdf import PdfReader, PdfWriter
    from reportlab.pdfgen import canvas

    texto = pie()
    lector = PdfReader(BytesIO(contenido))
    escritor = PdfWriter()
    sellos = {}
    for pagina in lector.pages:
        ancho, alto = float(pagina.mediabox.width), float(pagina.mediabox.height)
        if (ancho, alto) not in sellos:
            buf = BytesIO()
            c = canvas.Canvas(buf, pagesize=(ancho, alto))
            c.setFont("Helvetica-Oblique", 7)
            c.setFillGray(0.45)
            c.drawCentredString(ancho / 2, 12, texto)
            c.save()
            sellos[(ancho, alto)] = PdfReader(BytesIO(buf.getvalue())).pages[0]
        pagina.merge_page(sellos[(ancho, alto)])
        escritor.add_page(pagina)
    escritor.add_metadata({**(lector.metadata or {}), "/Author": texto})
    salida = BytesIO()
    escritor.write(salida)
    return salida.getvalue()


def marcar_docx(contenido):
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Pt

    texto = pie()
    doc = Document(BytesIO(contenido))
    for seccion in doc.sections:
        p = seccion.footer.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(texto)
        r.italic = True
        r.font.size = Pt(8)
    doc.core_properties.author = texto
    salida = BytesIO()
    doc.save(salida)
    return salida.getvalue()


TIPOS = {"application/pdf": marcar_pdf,
         "application/vnd.openxmlformats-officedocument.wordprocessingml.document": marcar_docx}


class PropiedadMiddleware:
    """Marca los PDF y Word que devuelve la plataforma (los Excel se marcan al crearlos con marcar_xlsx)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        respuesta = self.get_response(request)
        tipo = (respuesta.get("Content-Type") or "").split(";")[0].strip()
        if tipo in TIPOS and pie() and not getattr(respuesta, "streaming", False) and respuesta.status_code == 200:
            try:
                respuesta.content = TIPOS[tipo](respuesta.content)
                if respuesta.has_header("Content-Length"):
                    respuesta["Content-Length"] = str(len(respuesta.content))
            except Exception:  # un archivo que no se puede marcar se entrega igual
                import logging
                logging.getLogger(__name__).warning("No se pudo agregar el pie de propiedad", exc_info=True)
        return respuesta
