"""Documentos oficiales de Secretaría con numeración correlativa por tipo, establecimiento y año.

Oficios, memorándums, actas, actas de reunión y registros de entrevista. Cada documento recibe su número al
guardarse por primera vez (Oficio N° 015/2026); el número no cambia ni se reutiliza. Un documento emitido por
error se anula con su motivo y queda en el archivo. El archivo se busca por número, materia, destinatario o texto,
se descarga como libro de registro en Excel y cada documento se imprime en PDF con el membrete del establecimiento.

Propiedad de Javier Álvarez Flores.
"""
import re

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.db.models import Max, Q
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.html import escape

from .forms import BootstrapMixin
from .models import DocumentoOficial, Establecimiento, Estudiante, Perfil
from .permisos import es_solo_lectura, exigir, rol_de
from .rut import formatear_rut, normalizar_rut, validar_rut
from .tareas import puede
from .tenencia import establecimiento_por_defecto

T = DocumentoOficial.Tipo

# Lo que se pide en cada tipo de documento (en este orden) y cómo se llama cada campo en ese tipo.
CAMPOS = {
    T.OFICIO: ["fecha", "materia", "antecedentes", "remitente_nombre", "remitente_cargo", "destinatario_nombre",
               "destinatario_cargo", "destinatario_institucion", "cuerpo", "distribucion", "confidencial"],
    T.MEMO: ["fecha", "materia", "antecedentes", "remitente_nombre", "remitente_cargo", "destinatario_nombre",
             "destinatario_cargo", "cuerpo", "distribucion", "confidencial"],
    T.ACTA: ["fecha", "materia", "lugar", "hora_inicio", "hora_termino", "remitente_nombre", "remitente_cargo",
             "asistentes", "cuerpo", "acuerdos", "confidencial"],
    T.REUNION: ["fecha", "materia", "lugar", "hora_inicio", "hora_termino", "remitente_nombre", "remitente_cargo",
                "asistentes", "tabla", "cuerpo", "acuerdos", "confidencial"],
    T.ENTREVISTA: ["fecha", "hora_inicio", "lugar", "materia", "entrevistado", "rut_entrevistado", "calidad",
                   "remitente_nombre", "remitente_cargo", "cuerpo", "acuerdos", "confidencial"],
}
_DE = {"remitente_nombre": "De: nombre", "remitente_cargo": "De: cargo"}
_PRESIDE = {"remitente_nombre": "Preside: nombre", "remitente_cargo": "Preside: cargo"}
ETIQUETAS = {
    T.OFICIO: {**_DE, "materia": "Materia (MAT.)", "destinatario_nombre": "A: nombre", "destinatario_cargo": "A: cargo",
               "destinatario_institucion": "A: institución", "cuerpo": "Texto del oficio"},
    T.MEMO: {**_DE, "materia": "Materia (MAT.)", "destinatario_nombre": "A: nombre", "destinatario_cargo": "A: cargo",
             "cuerpo": "Texto del memorándum"},
    T.ACTA: {**_PRESIDE, "materia": "Asunto del acta", "cuerpo": "Desarrollo", "asistentes": "Participantes"},
    T.REUNION: {**_PRESIDE, "materia": "Reunión (tipo o motivo)", "cuerpo": "Desarrollo de la reunión",
                "acuerdos": "Acuerdos y responsables"},
    T.ENTREVISTA: {"remitente_nombre": "Entrevistador(a): nombre", "remitente_cargo": "Entrevistador(a): cargo",
                   "materia": "Motivo de la entrevista", "cuerpo": "Desarrollo de la entrevista",
                   "acuerdos": "Acuerdos y compromisos", "hora_inicio": "Hora"},
}
AYUDA = {
    T.OFICIO: "Comunicación formal hacia fuera del establecimiento (Deprov, SEREMI, Superintendencia, municipio, "
              "otras instituciones). Lo firma normalmente el director(a).",
    T.MEMO: "Comunicación interna entre funcionarios o unidades del establecimiento.",
    T.ACTA: "Constancia de un hecho o procedimiento: entrega de documentos, inventario, ceremonia, visita, otro.",
    T.REUNION: "Consejo de profesores, equipo directivo, consejo escolar, reunión con apoderados u otra reunión.",
    T.ENTREVISTA: "Entrevista con apoderados, funcionarios, postulantes u otras personas. Las entrevistas de "
                  "convivencia de un estudiante se siguen registrando en su ficha.",
}
ICONOS = {T.OFICIO: "bi-envelope-paper", T.MEMO: "bi-sticky", T.ACTA: "bi-file-earmark-text",
          T.REUNION: "bi-people", T.ENTREVISTA: "bi-chat-square-text"}
TEXTOS = ["materia", "antecedentes", "cuerpo", "acuerdos", "asistentes", "tabla", "destinatario_nombre",
          "destinatario_cargo", "destinatario_institucion", "remitente_nombre", "entrevistado", "lugar"]


# --------------------------------------------------------------------------- permisos

def puede_usar(user):
    return puede(user, "documentos_oficiales")


def puede_editar(user):
    return puede_usar(user) and not es_solo_lectura(user)


def _privilegiado(user):
    return user.is_superuser or rol_de(user) in (Perfil.Rol.SUPERADMIN, Perfil.Rol.DIRECTOR)


def ve_contenido(user, doc):
    """Un documento confidencial solo lo abren quien lo registró y la Dirección."""
    return not doc.confidencial or doc.creado_por_id == user.id or _privilegiado(user)


def _tipo(codigo):
    if codigo not in T.values:
        raise Http404
    return T(codigo)


# --------------------------------------------------------------------------- correlativo

def proximo_numero(tipo, anio, est=None):
    est = est or Establecimiento.actual()
    ultimo = (DocumentoOficial.todos.filter(establecimiento=est, tipo=tipo, anio=anio)
              .aggregate(m=Max("numero"))["m"])
    return (ultimo or 0) + 1, ultimo is None


def emitir(doc, inicial=None):
    """Guarda un documento nuevo con el siguiente número de su tipo y año (o `inicial` si es el primero)."""
    doc.establecimiento = doc.establecimiento or establecimiento_por_defecto()
    doc.anio = doc.fecha.year
    for _ in range(5):
        try:
            with transaction.atomic():
                # bloquea la fila del establecimiento: dos secretarías no reciben el mismo número
                Establecimiento.objects.select_for_update().filter(pk=doc.establecimiento_id).exists()
                numero, primero = proximo_numero(doc.tipo, doc.anio, doc.establecimiento)
                doc.numero = max(1, inicial) if primero and inicial else numero
                doc.save()
                return doc
        except IntegrityError:
            doc.pk = None
    raise IntegrityError("No se pudo asignar el número correlativo.")


# --------------------------------------------------------------------------- formulario

class DocumentoForm(BootstrapMixin, forms.ModelForm):
    estudiante_rut = forms.CharField(label="RUT del estudiante relacionado", required=False, max_length=15,
                                     help_text="Opcional. Si la entrevista trata sobre un estudiante.")
    numero_inicial = forms.IntegerField(
        label="Número con que parte este año", required=False, min_value=1, max_value=99999,
        help_text="Solo si este año ya emitió documentos de este tipo fuera de Pupitre. Vacío = N° 001.")

    class Meta:
        model = DocumentoOficial
        fields = sorted({c for campos in CAMPOS.values() for c in campos})
        widgets = {
            "fecha": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "hora_inicio": forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
            "hora_termino": forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
            "antecedentes": forms.Textarea(attrs={"rows": 2}),
            "cuerpo": forms.Textarea(attrs={"rows": 10}),
            **{c: forms.Textarea(attrs={"rows": 4}) for c in ("acuerdos", "asistentes", "tabla")},
            "distribucion": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, tipo, primero=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.tipo = tipo
        orden = list(CAMPOS[tipo])
        if tipo == T.ENTREVISTA:
            orden.insert(orden.index("calidad") + 1, "estudiante_rut")
            if self.instance.estudiante_id and not self.is_bound:
                self.initial["estudiante_rut"] = self.instance.estudiante.rut_formateado
        if primero and not self.instance.pk:
            orden.insert(1, "numero_inicial")
        for nombre in list(self.fields):
            if nombre not in orden:
                del self.fields[nombre]
        self.order_fields(orden)
        for nombre, etiqueta in ETIQUETAS[tipo].items():
            if nombre in self.fields:
                self.fields[nombre].label = etiqueta
        if "cuerpo" in self.fields:
            self.fields["cuerpo"].required = tipo in (T.OFICIO, T.MEMO)
            self.fields["cuerpo"].help_text = "Deje una línea en blanco entre párrafos."
        if tipo in (T.OFICIO, T.MEMO):
            self.fields["destinatario_nombre"].required = True
        if tipo == T.ENTREVISTA:
            self.fields["entrevistado"].required = True

    def clean_fecha(self):
        fecha = self.cleaned_data["fecha"]
        if self.instance.pk and fecha.year != self.instance.anio:
            raise forms.ValidationError(f"El documento ya tiene número del año {self.instance.anio}: la fecha debe "
                                        "quedar en ese año. Si corresponde a otro año, anúlelo y emita uno nuevo.")
        return fecha

    def clean_rut_entrevistado(self):
        rut = (self.cleaned_data.get("rut_entrevistado") or "").strip()
        if rut:
            validar_rut(rut)
            rut = normalizar_rut(rut)
        return rut

    def clean_estudiante_rut(self):
        rut = (self.cleaned_data.get("estudiante_rut") or "").strip()
        if not rut:
            return None
        validar_rut(rut)
        est = Estudiante.objects.filter(rut=normalizar_rut(rut)).first()
        if est is None:
            raise forms.ValidationError("No hay un estudiante con ese RUT en el establecimiento.")
        return est

    def save(self, commit=True):
        doc = super().save(commit=False)
        if "estudiante_rut" in self.fields:
            doc.estudiante = self.cleaned_data.get("estudiante_rut")
        return doc


def _iniciales(tipo, user):
    est = Establecimiento.actual()
    hoy = timezone.localdate()
    director = est.director or ""
    if not director:
        d = Perfil.objects.filter(rol=Perfil.Rol.DIRECTOR, establecimiento=est, usuario__is_active=True).first() \
            if est.pk else None
        director = d.usuario.get_full_name() if d else ""
    yo = (user.get_full_name() or user.username, Perfil.Rol(rol_de(user)).label if rol_de(user) else "")
    datos = {"fecha": hoy, "lugar": est.nombre if tipo != T.ENTREVISTA else "Oficina de Secretaría"}
    if tipo in (T.OFICIO, T.MEMO, T.ACTA, T.REUNION):
        datos.update({"remitente_nombre": director, "remitente_cargo": "Director(a)"})
    else:
        datos.update({"remitente_nombre": yo[0], "remitente_cargo": yo[1], "confidencial": True,
                      "calidad": "Apoderado(a)"})
    if tipo == T.OFICIO:
        datos["distribucion"] = "Destinatario\nArchivo"
    elif tipo == T.MEMO:
        datos["distribucion"] = "Destinatario\nArchivo"
    return datos


# --------------------------------------------------------------------------- vistas

def _anios():
    anios = set(DocumentoOficial.objects.values_list("anio", flat=True).distinct())
    anios.add(timezone.localdate().year)
    return sorted(anios, reverse=True)


def _filtrar(request):
    hoy = timezone.localdate()
    f = {"anio": request.GET.get("anio") or str(hoy.year), "tipo": request.GET.get("tipo") or "",
         "estado": request.GET.get("estado") or "", "q": (request.GET.get("q") or "").strip()[:100]}
    qs = DocumentoOficial.objects.select_related("creado_por", "estudiante")
    if f["anio"].isdigit():
        qs = qs.filter(anio=int(f["anio"]))
    if f["tipo"] in T.values:
        qs = qs.filter(tipo=f["tipo"])
    if f["estado"] == "vigentes":
        qs = qs.filter(anulado=False)
    elif f["estado"] == "anulados":
        qs = qs.filter(anulado=True)
    if f["q"]:
        q = f["q"]
        texto = Q()
        for palabra in q.split():
            parte = Q()
            for c in TEXTOS:
                parte |= Q(**{f"{c}__icontains": palabra})
            texto &= parte
        if not _privilegiado(request.user):  # en los confidenciales ajenos no se busca por contenido
            texto &= Q(confidencial=False) | Q(creado_por=request.user)
        numero = re.match(r"^(?:n[°º]?\s*)?0*(\d{1,5})(?:\s*/\s*(\d{4}))?$", q, re.I)
        if numero:
            por_numero = Q(numero=int(numero.group(1)))
            if numero.group(2):
                por_numero &= Q(anio=int(numero.group(2)))
            texto |= por_numero
        qs = qs.filter(texto)
    return f, qs.order_by("-fecha", "-creado_en")


@login_required
def lista(request):
    exigir(puede_usar(request.user))
    f, qs = _filtrar(request)
    anio = int(f["anio"]) if f["anio"].isdigit() else timezone.localdate().year
    docs = list(qs[:300])
    for d in docs:
        d.visible = ve_contenido(request.user, d)
    resumen = []
    del_anio = DocumentoOficial.objects.filter(anio=anio)
    for codigo, nombre in T.choices:
        emitidos = del_anio.filter(tipo=codigo)
        resumen.append({"codigo": codigo, "nombre": nombre, "icono": ICONOS[codigo],
                        "total": emitidos.count(), "anulados": emitidos.filter(anulado=True).count(),
                        "proximo": proximo_numero(codigo, anio)[0]})
    consulta = request.GET.urlencode()
    return render(request, "academico/documentos.html", {
        "docs": docs, "total": qs.count(), "f": f, "anio": anio, "anios": _anios(), "tipos": T.choices,
        "resumen": resumen, "editable": puede_editar(request.user), "consulta": consulta,
    })


@login_required
def formulario(request, tipo=None, pk=None):
    exigir(puede_usar(request.user))
    doc = get_object_or_404(DocumentoOficial.objects.select_related("estudiante"), pk=pk) if pk else None
    if doc:
        exigir(ve_contenido(request.user, doc))
        tipo = doc.tipo
    else:
        tipo = _tipo(tipo)
        exigir(puede_editar(request.user))
    editable = puede_editar(request.user) and not (doc and doc.anulado)
    anio = doc.anio if doc else timezone.localdate().year
    numero, primero = (doc.numero, False) if doc else proximo_numero(tipo, anio)
    form = DocumentoForm(request.POST or None, instance=doc, tipo=tipo, primero=primero,
                         initial=None if doc else _iniciales(tipo, request.user))
    if request.method == "POST":
        exigir(editable)
        if form.is_valid():
            nuevo = form.save(commit=False)
            nuevo.tipo = tipo
            if doc:
                nuevo.save()
                messages.success(request, f"{nuevo.codigo} actualizado.")
            else:
                nuevo.creado_por = request.user
                emitir(nuevo, form.cleaned_data.get("numero_inicial"))
                messages.success(request, f"{nuevo.codigo} emitido. Descárguelo en PDF para firmarlo y archivarlo.")
            return redirect("documento_editar", pk=nuevo.pk)
    return render(request, "academico/documento_form.html", {
        "form": form, "doc": doc, "tipo": tipo, "nombre_tipo": T(tipo).label, "icono": ICONOS[tipo],
        "ayuda": AYUDA[tipo], "editable": editable, "proximo": numero, "anio": anio,
        "campos_ancho": {"materia", "antecedentes", "cuerpo", "acuerdos", "asistentes", "tabla", "distribucion",
                         "destinatario_institucion"},
    })


@login_required
def anular(request, pk):
    exigir(puede_editar(request.user) and request.method == "POST")
    doc = get_object_or_404(DocumentoOficial, pk=pk)
    exigir(ve_contenido(request.user, doc))
    motivo = (request.POST.get("motivo") or "").strip()[:250]
    if doc.anulado:
        messages.info(request, f"{doc.codigo} ya estaba anulado.")
    elif not motivo:
        messages.error(request, "Indique el motivo de la anulación.")
    else:
        doc.anulado, doc.motivo_anulacion = True, motivo
        doc.anulado_por, doc.anulado_en = request.user, timezone.now()
        doc.save(update_fields=["anulado", "motivo_anulacion", "anulado_por", "anulado_en", "modificado_en"])
        messages.success(request, f"{doc.codigo} anulado. El número no se vuelve a usar y queda en el archivo.")
    return redirect("documento_editar", pk=doc.pk)


def _pdf_respuesta(contenido, nombre, descargar=False):
    r = HttpResponse(contenido, content_type="application/pdf")
    r["Content-Disposition"] = f'{"attachment" if descargar else "inline"}; filename="{nombre}"'
    return r


@login_required
def pdf(request, pk):
    exigir(puede_usar(request.user))
    doc = get_object_or_404(DocumentoOficial.objects.select_related("estudiante__curso__nivel"), pk=pk)
    exigir(ve_contenido(request.user, doc))
    nombre = f"{doc.get_tipo_display()}-{doc.numero:03d}-{doc.anio}.pdf".replace(" ", "-")
    return _pdf_respuesta(pdf_documento(doc), nombre)


@login_required
def formato_pdf(request, tipo):
    exigir(puede_usar(request.user))
    tipo = _tipo(tipo)
    return _pdf_respuesta(pdf_documento(None, tipo), f"formato-{tipo.lower()}.pdf")


@login_required
def registro_excel(request):
    exigir(puede_usar(request.user))
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font

    from .exportacion import _bytes, _xl_encabezado, _xl_titulo

    f, qs = _filtrar(request)
    libro = Workbook()
    hoja = libro.active
    hoja.title = "Registro"
    sub = f"Año {f['anio']}" + (f" · {T(f['tipo']).label}" if f["tipo"] in T.values else " · Todos los tipos")
    _xl_titulo(hoja, "Libro de registro de documentos oficiales", sub)
    titulos = ["Tipo", "N°", "Fecha", "Materia", "De", "A / entrevistado(a)", "Estado", "Registrado por", "Registrado el"]
    _xl_encabezado(hoja, 6, titulos)
    fila = 7
    for d in qs.order_by("tipo", "numero"):
        visible = ve_contenido(request.user, d)
        destino = d.entrevistado if d.tipo == T.ENTREVISTA else ", ".join(
            x for x in (d.destinatario_nombre, d.destinatario_cargo, d.destinatario_institucion) if x)
        valores = [d.get_tipo_display(), f"{d.numero:03d}/{d.anio}", d.fecha,
                   d.materia if visible else "(confidencial)", d.remitente_nombre,
                   destino if visible else "(confidencial)",
                   f"Anulado: {d.motivo_anulacion}" if d.anulado else "Vigente",
                   d.creado_por.get_full_name() if d.creado_por else "",
                   timezone.localtime(d.creado_en).strftime("%d-%m-%Y %H:%M")]
        for col, v in enumerate(valores, start=1):
            c = hoja.cell(fila, col, v)
            c.alignment = Alignment(vertical="top", wrap_text=col in (4, 6, 7))
            if col == 3:
                c.number_format = "DD-MM-YYYY"
            if d.anulado:
                c.font = Font(color="999999", strike=col == 4)
        fila += 1
    for col, ancho in zip("ABCDEFGHI", (20, 10, 12, 50, 28, 34, 22, 26, 17)):
        hoja.column_dimensions[col].width = ancho
    hoja.freeze_panes = "A7"
    r = HttpResponse(_bytes(libro),
                     content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    r["Content-Disposition"] = f'attachment; filename="registro-documentos-{f["anio"]}.xlsx"'
    return r


# --------------------------------------------------------------------------- PDF

def _parrafos(texto, estilo):
    from reportlab.platypus import Paragraph, Spacer

    salida = []
    for bloque in re.split(r"\n\s*\n", (texto or "").strip()):
        if bloque.strip():
            salida += [Paragraph(escape(bloque.strip()).replace("\n", "<br/>"), estilo), Spacer(1, 6)]
    return salida


def _lineas(texto):
    return [x.strip(" -•\t") for x in (texto or "").splitlines() if x.strip(" -•\t")]


def pdf_documento(doc, tipo=None):
    """PDF con membrete del establecimiento. Sin `doc` genera el formato en blanco del tipo para completar a mano."""
    from reportlab.lib import colors
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.platypus import KeepTogether, Paragraph, Spacer, Table, TableStyle

    from .exportacion import (E_CELDA, E_FIRMA, E_JUSTO, E_MINI, E_NORMAL, GRIS_FONDO, GRIS_LINEA, _construir_pdf,
                              _fecha_larga, _membrete, _seccion, _tabla_datos)

    blanco = doc is None
    tipo = T(doc.tipo if doc else tipo)
    est = Establecimiento.actual()
    anio = doc.anio if doc else timezone.localdate().year
    raya = "_" * 30
    corto = "_" * 18

    def v(campo, vacio=raya):
        if blanco:
            return vacio
        valor = getattr(doc, campo)
        return escape(valor) if valor else "—"

    def hora(campo):
        if blanco:
            return "____ : ____"
        valor = getattr(doc, campo)
        return valor.strftime("%H:%M") if valor else "—"

    numero = f"N° ______/{anio}" if blanco else f"N° {doc.numero:03d}/{anio}"
    nombre = tipo.label.upper()
    fecha_txt = "____ de ______________ de ________" if blanco else _fecha_larga(doc.fecha)
    lugar_fecha = f"{escape(est.comuna) + ', ' if est.comuna else ''}{fecha_txt}"
    subtitulo = "" if blanco or tipo in (T.OFICIO, T.MEMO) else escape(doc.materia)
    if tipo == T.ENTREVISTA or (doc and doc.confidencial):
        subtitulo = (subtitulo + " · " if subtitulo else "") + "Documento confidencial"
    historia = _membrete(f"{nombre} {numero}", subtitulo, decreto=False)

    if doc and doc.anulado:
        anulado = Table([[Paragraph(
            f"<b>DOCUMENTO ANULADO</b> el {timezone.localtime(doc.anulado_en):%d-%m-%Y}"
            f"{' por ' + escape(doc.anulado_por.get_full_name()) if doc.anulado_por else ''}. "
            f"Motivo: {escape(doc.motivo_anulacion)}", ParagraphStyle("an", parent=E_NORMAL, textColor=colors.white))]],
            colWidths=[17 * cm])
        anulado.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#C00000")),
                                     ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
        historia += [anulado, Spacer(1, 10)]

    derecha = ParagraphStyle("derecha", parent=E_NORMAL, alignment=2)

    def de_a(filas):
        t = Table([[Paragraph(f"<b>{a}</b>", E_NORMAL), Paragraph(b, E_NORMAL)] for a, b in filas],
                  colWidths=[2.6 * cm, 14.4 * cm])
        t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
        return t

    def persona(nombre_c, cargo_c, inst_c=None):
        if blanco:
            return raya + "<br/>" + raya
        partes = [f"<b>{escape(getattr(doc, nombre_c)).upper()}</b>" if getattr(doc, nombre_c) else "—"]
        partes += [escape(getattr(doc, c)) for c in (cargo_c, inst_c) if c and getattr(doc, c)]
        return "<br/>".join(partes)

    def firma(nombre_c, cargo_c, rotulo="Nombre, firma y timbre"):
        if blanco:
            return [rotulo]
        partes = [escape(getattr(doc, c)) for c in (nombre_c, cargo_c) if getattr(doc, c)]
        return ["<br/>".join(partes) or rotulo]

    def firmas(textos, espacio=50):
        celdas = [[Paragraph("_______________________________<br/>" + n, E_FIRMA) for n in textos]]
        t = Table(celdas, colWidths=[17 * cm / len(textos)] * len(textos),
                  style=[("VALIGN", (0, 0), (-1, -1), "TOP")])
        return [Spacer(1, espacio), KeepTogether([t])]

    def distribucion():
        if blanco:
            return [Spacer(1, 18), Paragraph("<b>Distribución:</b><br/>" + "<br/>".join([corto] * 3), E_MINI)]
        lineas = _lineas(doc.distribucion)
        if not lineas:
            return []
        return [Spacer(1, 18), Paragraph("<b>Distribución:</b><br/>" + "<br/>".join(
            f"- {escape(x)}" for x in lineas), E_MINI)]

    def texto(campo, lineas_vacias):
        if blanco:
            return [Table([[""]] * lineas_vacias, colWidths=[17 * cm], rowHeights=[0.75 * cm] * lineas_vacias,
                          style=[("LINEBELOW", (0, 0), (-1, -1), 0.3, GRIS_LINEA)]), Spacer(1, 8)]
        return _parrafos(getattr(doc, campo), E_JUSTO) or [Paragraph("—", E_NORMAL)]

    if tipo == T.OFICIO:
        bloque = [f"<b>ANT.:</b> {v('antecedentes') if blanco or doc.antecedentes else 'No hay.'}",
                  f"<b>MAT.:</b> {v('materia')}", "", lugar_fecha]
        caja = Table([[Paragraph("<br/>".join(bloque), E_NORMAL)]], colWidths=[8.5 * cm], hAlign="RIGHT")
        caja.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0)]))
        historia += [caja, Spacer(1, 14),
                     de_a([("DE:", persona("remitente_nombre", "remitente_cargo")),
                           ("A:", persona("destinatario_nombre", "destinatario_cargo", "destinatario_institucion"))]),
                     Spacer(1, 14)]
        historia += texto("cuerpo", 14)
        historia.append(Paragraph("Saluda atentamente a usted,", E_NORMAL))
        historia += firmas(firma("remitente_nombre", "remitente_cargo"), 55)
        historia += distribucion()
    elif tipo == T.MEMO:
        historia += [de_a([("DE:", persona("remitente_nombre", "remitente_cargo")),
                           ("A:", persona("destinatario_nombre", "destinatario_cargo")),
                           ("FECHA:", fecha_txt), ("MATERIA:", v("materia")),
                           ("ANT.:", v("antecedentes") if blanco or doc.antecedentes else "No hay.")])]
        linea = Table([[""]], colWidths=[17 * cm], style=[("LINEBELOW", (0, 0), (-1, -1), 1, colors.black)])
        historia += [Spacer(1, 4), linea, Spacer(1, 12)]
        historia += texto("cuerpo", 14)
        historia += firmas(firma("remitente_nombre", "remitente_cargo"), 50)
        historia += distribucion()
    elif tipo in (T.ACTA, T.REUNION):
        historia.append(_tabla_datos([
            ("Fecha", fecha_txt if blanco else f"{doc.fecha:%d-%m-%Y}", "Lugar", v("lugar")),
            ("Hora de inicio", hora("hora_inicio"), "Hora de término", hora("hora_termino")),
            ("Preside", v("remitente_nombre"), "Cargo", v("remitente_cargo")),
        ] + ([("Asunto", raya, "", "")] if blanco else []), [3 * cm, 5.5 * cm, 3 * cm, 5.5 * cm]))
        historia.append(Spacer(1, 8))
        asistentes = [] if blanco else _lineas(doc.asistentes)
        if blanco or asistentes:
            historia += _seccion("Participantes", None if blanco else "\n".join(asistentes), 4)
        if tipo == T.REUNION:
            temas = None if blanco else "\n".join(f"{i}. {t}" for i, t in enumerate(_lineas(doc.tabla), 1))
            historia += _seccion("Tabla", temas or ("—" if not blanco else None), 3)
        historia += _seccion("Desarrollo" + (" de la reunión" if tipo == T.REUNION else ""),
                             None if blanco else (doc.cuerpo or "—"), 10)
        historia += _seccion("Acuerdos y responsables" if tipo == T.REUNION else "Acuerdos",
                             None if blanco else (doc.acuerdos or "Sin acuerdos."), 4)
        historia.append(Paragraph(f"Para constancia firman, en {lugar_fecha}.", E_NORMAL))
        historia += firmas(firma("remitente_nombre", "remitente_cargo") + ["Ministro(a) de fe / secretario(a) de actas"], 45)
        filas = asistentes or ([""] * 8 if blanco else [])
        if filas:
            t = Table([[Paragraph("<b>Nombre y cargo</b>", E_CELDA), Paragraph("<b>Firma</b>", E_CELDA)]]
                      + [[Paragraph(escape(n), E_CELDA), ""] for n in filas],
                      colWidths=[11 * cm, 6 * cm], rowHeights=[None] + [0.8 * cm] * len(filas))
            t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, GRIS_LINEA),
                                   ("BACKGROUND", (0, 0), (-1, 0), GRIS_FONDO), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
            historia += [Spacer(1, 18), Paragraph("<b>Registro de firmas de los participantes</b>", E_NORMAL),
                         Spacer(1, 4), t]
    else:  # entrevista
        est_rel = "" if blanco else (doc.estudiante.nombre_completo + (f" · {doc.estudiante.curso.nombre_corto}"
                                     if doc.estudiante.curso else "") if doc.estudiante else "No aplica")
        historia.append(_tabla_datos([
            ("Persona entrevistada", v("entrevistado"), "RUT",
             corto if blanco else (formatear_rut(doc.rut_entrevistado) if doc.rut_entrevistado else "—")),
            ("En calidad de", v("calidad"), "Estudiante relacionado", raya if blanco else escape(est_rel)),
            ("Fecha", fecha_txt if blanco else f"{doc.fecha:%d-%m-%Y}", "Hora", hora("hora_inicio")),
            ("Entrevistador(a)", v("remitente_nombre"), "Cargo", v("remitente_cargo")),
            ("Lugar", v("lugar"), "", ""),
        ], [3.4 * cm, 5.4 * cm, 3.2 * cm, 5 * cm]))
        historia.append(Spacer(1, 8))
        historia += _seccion("1. Motivo de la entrevista", None if blanco else doc.materia, 3)
        historia += _seccion("2. Desarrollo", None if blanco else (doc.cuerpo or "—"), 10)
        historia += _seccion("3. Acuerdos y compromisos", None if blanco else (doc.acuerdos or "Sin acuerdos."), 4)
        historia.append(Paragraph(
            "Documento confidencial de uso exclusivo del establecimiento. Puede contener datos personales protegidos "
            "por la Ley N° 19.628. Los participantes declaran haber leído el presente registro.", E_MINI))
        entrevistado = "Persona entrevistada" if blanco else (escape(doc.entrevistado) + "<br/>Persona entrevistada")
        historia += firmas([entrevistado] + firma("remitente_nombre", "remitente_cargo", "Entrevistador(a)"), 45)
        historia += [Spacer(1, 6), Paragraph(lugar_fecha + ".", derecha)]

    titulo = f"{tipo.label} {numero}"
    return _construir_pdf(historia, titulo=titulo, interno=True)


def url_pdf(doc):
    return reverse("documento_pdf", args=[doc.pk])
