"""Documentos Word de protección de datos, con los datos del establecimiento ya completados.

Son plantillas: el establecimiento las revisa con su asesor jurídico antes de firmarlas o publicarlas.
"""
from io import BytesIO

from django.conf import settings
from django.utils import timezone

AVISO = ("Plantilla generada por Pupitre como orientación. Revísela con su asesor jurídico antes de firmarla o "
         "publicarla. Referencias: Ley 19.628 sobre protección de datos personales, modificada por la Ley 21.719 "
         "(vigente desde el 15 de octubre de 2027, según la Ley 21.855).")

MEDIDAS = [
    "Acceso por cargo y asignatura: cada funcionario ve solo lo que su función requiere; los datos sensibles de "
    "convivencia y PIE se restringen a los equipos que los necesitan.",
    "Contraseñas almacenadas con cifrado irreversible; contraseña temporal y cambio obligatorio al restablecerla.",
    "Bloqueo temporal tras 5 intentos fallidos de ingreso y verificación en dos pasos para los cargos directivos y "
    "de administración.",
    "Cierre automático de la sesión tras 30 minutos sin actividad.",
    "Bitácora de ingresos, consultas de datos sensibles, modificaciones y descargas, con alertas de accesos inusuales, "
    "conservada por 24 meses.",
    "Separación de la información de cada establecimiento.",
    "Conexión cifrada (HTTPS) en la versión en internet; respaldos cifrados en la instalación local.",
    "Respaldos periódicos y procedimiento de restauración verificado.",
    "Registro de incidentes y protocolo de comunicación a la Agencia y a los titulares.",
    "Anonimización de los datos no obligatorios de los estudiantes retirados al cumplirse el plazo de conservación.",
    "La inteligencia artificial opcional solo recibe cargos, fechas y conteos; nunca nombres ni RUT de estudiantes.",
]


def _doc(titulo, est):
    from docx import Document
    from docx.shared import Pt

    doc = Document()
    estilo = doc.styles["Normal"]
    estilo.font.name = "Calibri"
    estilo.font.size = Pt(11)
    doc.add_heading(titulo, 0)
    p = doc.add_paragraph()
    p.add_run(f"{est.nombre}" + (f" · RBD {est.rbd}" if est.rbd else "") + f" · {timezone.localdate():%d-%m-%Y}").italic = True
    aviso = doc.add_paragraph()
    aviso.add_run(AVISO).font.size = Pt(9)
    return doc


def _tabla(doc, encabezado, filas):
    t = doc.add_table(rows=1, cols=len(encabezado))
    t.style = "Light Grid Accent 1"
    for i, texto in enumerate(encabezado):
        t.rows[0].cells[i].text = texto
    for fila in filas:
        celdas = t.add_row().cells
        for i, texto in enumerate(fila):
            celdas[i].text = str(texto)
    return t


def _bytes(doc):
    salida = BytesIO()
    doc.save(salida)
    return salida.getvalue()


def _responsable(est):
    return est.sostenedor.nombre if est.sostenedor_id else f"Sostenedor de {est.nombre}"


def contrato(est, catalogo):
    operador = settings.PUPITRE_OPERADOR or "[nombre del proveedor de la plataforma]"
    doc = _doc("Contrato de encargo de tratamiento de datos personales", est)
    doc.add_paragraph(
        f"En ________, a ___ de ________ de 20__, entre {_responsable(est)}, RUT ________, representado por "
        f"________, en adelante «el Responsable», sostenedor de {est.nombre}, y {operador}, RUT ________, en "
        "adelante «el Encargado», se acuerda lo siguiente (artículo 15 bis de la Ley 19.628 modificada):")
    clausulas = [
        ("Primera. Objeto", "El Encargado presta al Responsable el servicio de la plataforma de gestión curricular "
         "Pupitre y, para ello, trata por cuenta del Responsable los datos personales que este registra. El Encargado "
         "no es responsable de los datos ni decide sobre sus fines."),
        ("Segunda. Finalidad e instrucciones", "El Encargado tratará los datos solo para prestar el servicio, según "
         "las instrucciones documentadas del Responsable. No los usará para fines propios, no los comunicará a "
         "terceros y no los comercializará. Si una instrucción le parece contraria a la ley, lo informará de inmediato."),
        ("Tercera. Datos y titulares", "Estudiantes, sus apoderados y funcionarios del establecimiento. Las categorías "
         "de datos se detallan en el Anexo 1, e incluyen datos sensibles y datos de niños, niñas y adolescentes, que se "
         "tratarán atendiendo a su interés superior."),
        ("Cuarta. Confidencialidad", "Las personas autorizadas por el Encargado para tratar los datos se obligan a "
         "guardar secreto, aun después de terminado este contrato."),
        ("Quinta. Seguridad", "El Encargado mantendrá las medidas técnicas y organizativas del Anexo 2 y las "
         "actualizará según el estado de la técnica y el riesgo (art. 14 quinquies)."),
        ("Sexta. Subencargados", "El Encargado podrá contratar el alojamiento de la plataforma con: ________ "
         "(país: ________). Informará al Responsable cualquier cambio con 30 días de anticipación, y el Responsable "
         "podrá oponerse. El subencargado quedará sujeto a las mismas obligaciones. Si el servicio de inteligencia "
         "artificial opcional está activado, solo se le envían datos agregados sin identificar a estudiantes."),
        ("Séptima. Transferencia internacional", "Si los datos se alojan fuera de Chile, se hará en un país con nivel "
         "adecuado de protección o con las cláusulas contractuales tipo aprobadas por la autoridad (arts. 27 y 28)."),
        ("Octava. Vulneraciones de seguridad", "El Encargado comunicará al Responsable toda vulneración que afecte los "
         "datos dentro de las 24 horas siguientes a conocerla, con la información disponible (qué ocurrió, datos y "
         "personas afectadas, medidas adoptadas), y colaborará en la comunicación a la Agencia y a los titulares."),
        ("Novena. Derechos de los titulares", "El Encargado asistirá al Responsable para responder dentro de plazo las "
         "solicitudes de acceso, rectificación, supresión, oposición, portabilidad y bloqueo. La plataforma permite "
         "recibirlas, registrarlas y descargar todos los datos de un estudiante."),
        ("Décima. Auditoría", "El Encargado pondrá a disposición del Responsable la información necesaria para "
         "demostrar el cumplimiento de este contrato, incluida la bitácora de accesos."),
        ("Undécima. Término", "Al terminar el servicio, el Encargado entregará al Responsable una copia completa de "
         "los datos en formato de uso común dentro de 30 días y luego los eliminará, incluidas las copias de "
         "respaldo, salvo obligación legal de conservarlos. Certificará la eliminación por escrito."),
        ("Duodécima. Vigencia y legislación", "Este contrato rige mientras se preste el servicio y se interpreta "
         "conforme a la ley chilena."),
    ]
    for titulo, texto in clausulas:
        doc.add_heading(titulo, 2)
        doc.add_paragraph(texto)
    doc.add_paragraph("\n\n______________________________                ______________________________\n"
                      "Responsable                                                       Encargado")
    doc.add_page_break()
    doc.add_heading("Anexo 1. Categorías de datos", 1)
    _tabla(doc, ["Categoría", "Datos", "Sensible", "Base legal"],
           [(c["categoria"], c["datos"], "Sí" if c["sensible"] else "No", c["base"]) for c in catalogo])
    doc.add_heading("Anexo 2. Medidas de seguridad", 1)
    for m in MEDIDAS:
        doc.add_paragraph(m, style="List Bullet")
    return _bytes(doc)


RIESGOS = [
    ("Acceso no autorizado a una cuenta directiva (contraseña adivinada o robada)", "Media", "Alto",
     "Bloqueo por intentos, verificación en dos pasos, cierre por inactividad, bitácora y alertas", "Bajo"),
    ("Un funcionario consulta datos que no necesita para su función", "Media", "Alto",
     "Permisos por cargo y asignatura, datos sensibles restringidos, bitácora de consultas", "Bajo"),
    ("Descarga masiva y divulgación de planillas con datos sensibles", "Media", "Alto",
     "Registro de cada descarga, alertas por volumen, capacitación, protocolo de incidentes", "Medio"),
    ("Robo o pérdida del computador servidor (instalación local)", "Baja", "Alto",
     "Respaldos cifrados; recomendar cifrado del disco (BitLocker) y sala con llave", "Medio"),
    ("Pérdida de datos por falla del equipo o del alojamiento", "Media", "Medio",
     "Respaldos diarios con copia externa y prueba de restauración", "Bajo"),
    ("Conservación excesiva de datos de estudiantes retirados", "Alta", "Medio",
     "Política de conservación con anonimización al cumplirse el plazo", "Bajo"),
    ("Transferencia internacional por el alojamiento o servicios externos", "Media", "Medio",
     "Contrato con el proveedor, cláusulas tipo, IA sin datos identificables", "Bajo"),
    ("Falta de respuesta a los derechos de los titulares", "Media", "Medio",
     "Formulario público, bandeja con plazos y avisos de vencimiento", "Bajo"),
]


def eipd(est, catalogo):
    doc = _doc("Evaluación de impacto en protección de datos personales", est)
    doc.add_heading("1. Descripción del tratamiento", 1)
    doc.add_paragraph(f"{est.nombre} usa la plataforma Pupitre para la gestión curricular, el libro de clases, la "
                      "convivencia escolar y los programas de apoyo. Se tratan datos de niños, niñas y adolescentes, "
                      "incluidos datos sensibles (salud y NEE, convivencia, etnia, religión, condición "
                      "socioeconómica), por lo que corresponde evaluar su impacto (art. 15 ter).")
    _tabla(doc, ["Categoría", "Finalidad", "Base legal", "Quién accede", "Conservación"],
           [(c["categoria"], c["finalidad"], c["base"], c["acceso"], c["conservacion"]) for c in catalogo])
    doc.add_heading("2. Necesidad y proporcionalidad", 1)
    for texto in ["Cada categoría responde a una obligación legal o a una finalidad educativa concreta (ver tabla).",
                  "Se registra solo lo necesario: la plataforma no pide datos que la normativa no exige, salvo "
                  "autorizaciones voluntarias registradas como consentimientos.",
                  "El acceso se limita por cargo y asignatura.",
                  "Los datos no obligatorios se anonimizan al cumplirse el plazo de conservación."]:
        doc.add_paragraph(texto, style="List Bullet")
    doc.add_heading("3. Riesgos y medidas", 1)
    _tabla(doc, ["Riesgo", "Probabilidad", "Impacto", "Medidas", "Riesgo residual"], RIESGOS)
    doc.add_heading("4. Medidas de seguridad vigentes", 1)
    for m in MEDIDAS:
        doc.add_paragraph(m, style="List Bullet")
    doc.add_heading("5. Conclusión y revisión", 1)
    doc.add_paragraph("Con las medidas descritas, el riesgo residual se considera aceptable. Esta evaluación se "
                      "revisará cada año o cuando cambie la forma de tratar los datos.\n\nResponsable de la "
                      "evaluación: ________________   Fecha: ___/___/______   Firma: ________________")
    return _bytes(doc)


def protocolo(est, catalogo):
    from .privacidad import PASOS_INCIDENTE

    doc = _doc("Protocolo de respuesta ante vulneraciones de seguridad", est)
    doc.add_paragraph("Una vulneración es cualquier pérdida, acceso, divulgación o alteración no autorizada de datos "
                      "personales: una cuenta usada por otra persona, una planilla enviada al destinatario "
                      "equivocado, un computador robado o un virus que cifra la información.")
    doc.add_heading("Responsables", 1)
    _tabla(doc, ["Función", "Cargo", "Nombre"], [
        ("Recibe el aviso y coordina", "Director(a)", est.director or ""),
        ("Contención técnica", "Administrador(a) de la plataforma", ""),
        ("Comunicación con apoderados", "Encargado(a) de convivencia", ""),
        ("Aviso al sostenedor y al proveedor", "Director(a)", est.director or "")])
    doc.add_heading("Pasos", 1)
    for i, (titulo, texto) in enumerate(PASOS_INCIDENTE, start=1):
        doc.add_heading(f"{i}. {titulo}", 2)
        doc.add_paragraph(texto)
    doc.add_paragraph("Todo funcionario que sospeche una vulneración debe avisar de inmediato a Dirección. Pupitre "
                      "registra cada incidente en Protección de datos › Incidentes.")
    doc.add_heading("Modelo de comunicación a apoderados", 1)
    doc.add_paragraph(
        "Estimado(a) apoderado(a): le informamos que el ___/___/______ detectamos [descripción breve] que afectó los "
        "siguientes datos de su pupilo(a): [datos]. Adoptamos estas medidas: [medidas]. Le recomendamos [acciones, por "
        f"ejemplo, desconfiar de llamadas que pidan datos]. Para consultas: {est.privacidad_contacto or est.telefono or '[contacto]'}. "
        "Atentamente, Dirección.")
    return _bytes(doc)


def politica(est, catalogo):
    from .modelos_privacidad import SolicitudDerecho

    doc = _doc("Política de privacidad y protección de datos personales", est)
    doc.add_paragraph(f"Responsable del tratamiento: {_responsable(est)}, sostenedor de {est.nombre}."
                      + (f" La plataforma Pupitre es operada por {settings.PUPITRE_OPERADOR} como encargado del "
                         "tratamiento, por cuenta del sostenedor." if settings.PUPITRE_OPERADOR else ""))
    doc.add_heading("Qué datos tratamos y para qué", 1)
    _tabla(doc, ["Categoría", "Datos", "Finalidad", "Base legal", "Conservación"],
           [(c["categoria"] + (" (sensible)" if c["sensible"] else ""), c["datos"], c["finalidad"], c["base"],
             c["conservacion"]) for c in catalogo])
    doc.add_heading("Niños, niñas y adolescentes", 1)
    doc.add_paragraph("Tratamos los datos de los estudiantes atendiendo a su interés superior y a su autonomía "
                      "progresiva. Lo que ninguna ley exige (por ejemplo, publicar su imagen) solo se hace con la "
                      "autorización del apoderado(a), que puede revocarse en cualquier momento.")
    doc.add_heading("Sus derechos", 1)
    doc.add_paragraph("Usted puede pedir acceso a sus datos o los de su pupilo(a), su rectificación, supresión, "
                      "oposición, portabilidad o bloqueo. Responderemos dentro de "
                      f"{SolicitudDerecho.PLAZO_DIAS} días corridos. Puede hacerlo en el formulario de la página de "
                      "privacidad de la plataforma o en el establecimiento"
                      + (f" ({est.privacidad_contacto})." if est.privacidad_contacto else "."))
    doc.add_heading("Seguridad", 1)
    for m in MEDIDAS:
        doc.add_paragraph(m, style="List Bullet")
    return _bytes(doc)


GENERADORES = {"contrato-encargo": contrato, "evaluacion-impacto": eipd, "protocolo-incidentes": protocolo,
               "politica-privacidad": politica}


def generar(clave, est, catalogo):
    return GENERADORES[clave](est, catalogo)
