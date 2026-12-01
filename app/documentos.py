"""
Generación de documentos con ReportLab y openpyxl.

- comprobante_orden_pdf: comprobante de la orden de trabajo (RF15).
- reporte_pdf / reporte_excel / reporte_csv: exportación del reporte (RF11).
- notificar_orden_finalizada: correo automático al cliente con el comprobante
  adjunto cuando la orden pasa a FINALIZADA (RF15). En desarrollo el correo se
  imprime en la consola (EMAIL_BACKEND de consola).
- Código QR de seguimiento (RF15): cada orden tiene un enlace público firmado
  que el cliente abre al escanear el QR del comprobante, sin iniciar sesión.

Las funciones reciben objetos ya consultados, por lo que lo exportado es
exactamente lo que se muestra en pantalla.
"""
import base64
import csv
import io
import logging

from django.conf import settings
from django.core import signing
from django.core.mail import EmailMessage
from django.urls import reverse
from django.utils import timezone

logger = logging.getLogger(__name__)


def formato_clp(valor):
    return "$" + f"{int(valor or 0):,}".replace(",", ".")


def _fecha(valor, con_hora=True):
    if not valor:
        return "-"
    if hasattr(valor, "hour"):
        valor = timezone.localtime(valor) if timezone.is_aware(valor) else valor
        return valor.strftime("%d-%m-%Y %H:%M" if con_hora else "%d-%m-%Y")
    return valor.strftime("%d-%m-%Y")


def _nombre_usuario(usuario):
    if not usuario:
        return "Sin asignar"
    return usuario.get_full_name() or usuario.get_username()


# ---------------------------------------------------------------------------
# Seguimiento con código QR (funcionalidad adicional RF15)
# ---------------------------------------------------------------------------
_SAL_SEGUIMIENTO = "app.seguimiento-orden"


def token_seguimiento(orden):
    """Token firmado con la SECRET_KEY: '36:Xk3...'. No se puede adivinar ni modificar."""
    return signing.Signer(salt=_SAL_SEGUIMIENTO).sign(str(orden.pk))


def pk_desde_token(token):
    """Devuelve el id de la orden si el token es válido, o None si fue alterado."""
    try:
        return int(signing.Signer(salt=_SAL_SEGUIMIENTO).unsign(token))
    except (signing.BadSignature, ValueError):
        return None


def url_seguimiento(orden, request=None):
    """URL absoluta de la página pública de seguimiento de la orden."""
    ruta = reverse("seguimiento", args=[token_seguimiento(orden)])
    if request is not None:
        return request.build_absolute_uri(ruta)
    return settings.SITIO_URL.rstrip("/") + ruta


def qr_dibujo(texto, tam):
    """Código QR como dibujo de ReportLab (sirve para el PDF y para generar SVG)."""
    from reportlab.graphics.barcode.qr import QrCodeWidget
    from reportlab.graphics.shapes import Drawing

    widget = QrCodeWidget(texto)
    widget.barLevel = "M"
    x1, y1, x2, y2 = widget.getBounds()
    dibujo = Drawing(tam, tam, transform=[tam / (x2 - x1), 0, 0, tam / (y2 - y1), 0, 0])
    dibujo.add(widget)
    return dibujo


def qr_data_uri(texto):
    """Código QR como imagen SVG liviana (un solo trazado) para usar en <img src="...">."""
    from reportlab.graphics.barcode import qrencoder

    codigo = qrencoder.QRCode(None, qrencoder.QRErrorCorrectLevel.M)
    codigo.addData(texto)
    codigo.make()
    n = codigo.getModuleCount()
    borde = 4  # margen blanco que exige el estándar QR
    trazos = "".join(
        f"M{c + borde} {f + borde}h1v1h-1z"
        for f in range(n) for c in range(n) if codigo.isDark(f, c)
    )
    lado = n + 2 * borde
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {lado} {lado}" shape-rendering="crispEdges">'
        f'<rect width="{lado}" height="{lado}" fill="#fff"/><path d="{trazos}" fill="#000"/></svg>'
    )
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode("utf-8")).decode("ascii")


# ---------------------------------------------------------------------------
# Comprobante PDF de la orden (funcionalidad adicional RF15)
# ---------------------------------------------------------------------------
def comprobante_orden_pdf(orden, enlace_seguimiento=None):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter, topMargin=1.5 * cm, bottomMargin=1.5 * cm,
                            title=f"Comprobante {orden.numero}")
    estilos = getSampleStyleSheet()
    pequeno = ParagraphStyle("pequeno", parent=estilos["Normal"], fontSize=9, leading=11)
    elementos = []

    encabezado = [
        Paragraph(settings.TALLER_NOMBRE, ParagraphStyle("titulo", parent=estilos["Title"], alignment=0)),
        Paragraph(f"{settings.TALLER_DIRECCION} · {settings.TALLER_TELEFONO}", pequeno),
        Spacer(1, 0.3 * cm),
        Paragraph(f"Comprobante de orden de trabajo {orden.numero}", estilos["Heading2"]),
    ]
    if enlace_seguimiento:
        # Código QR para que el cliente consulte el estado de su orden
        celda_qr = [
            qr_dibujo(enlace_seguimiento, 3.2 * cm),
            Paragraph("Escanee para ver<br/>su orden en línea",
                      ParagraphStyle("qr", parent=pequeno, fontSize=7.5, leading=9, alignment=1)),
        ]
        cabecera = Table([[encabezado, celda_qr]], colWidths=[13.3 * cm, 3.7 * cm])
        cabecera.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("ALIGN", (1, 0), (1, 0), "CENTER"),
            ("LEFTPADDING", (0, 0), (0, 0), 0),
        ]))
        elementos.append(cabecera)
    else:
        elementos.extend(encabezado)

    vehiculo = orden.vehiculo
    cliente = vehiculo.cliente
    datos = [
        ["Cliente", cliente.nombre, "RUT", cliente.rut],
        ["Vehículo", f"{vehiculo.marca} {vehiculo.modelo} ({vehiculo.anio})", "Patente", vehiculo.patente],
        ["Ingreso", _fecha(orden.fecha_ingreso), "Kilometraje", f"{orden.kilometraje_ingreso:,} km".replace(",", ".")],
        ["Estado", orden.get_estado_display(), "Mecánico", _nombre_usuario(orden.mecanico)],
        ["Finalización", _fecha(orden.fecha_finalizacion), "Entrega", _fecha(orden.fecha_entrega)],
    ]
    tabla_datos = Table(datos, colWidths=[2.8 * cm, 6.4 * cm, 2.6 * cm, 5.2 * cm])
    tabla_datos.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#eef2f7")),
        ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#eef2f7")),
    ]))
    elementos.append(tabla_datos)
    elementos.append(Spacer(1, 0.4 * cm))

    elementos.append(Paragraph("<b>Problema informado:</b> " + _escapar(orden.descripcion_problema), pequeno))
    elementos.append(Spacer(1, 0.15 * cm))
    elementos.append(Paragraph("<b>Diagnóstico:</b> " + _escapar(orden.diagnostico or "Pendiente"), pequeno))
    elementos.append(Spacer(1, 0.4 * cm))

    filas = [["Tipo", "Descripción", "Cant.", "Precio unit.", "Subtotal"]]
    for d in orden.servicios.select_related("servicio"):
        filas.append(["Servicio", d.servicio.nombre, "1", formato_clp(d.precio), formato_clp(d.precio)])
    for d in orden.repuestos.select_related("repuesto"):
        filas.append(["Repuesto", d.repuesto.nombre, str(d.cantidad), formato_clp(d.precio_unitario),
                      formato_clp(d.subtotal)])
    if len(filas) == 1:
        filas.append(["-", "Sin servicios ni repuestos registrados", "", "", ""])
    filas.append(["", "", "", "TOTAL", formato_clp(orden.total)])

    tabla = Table(filas, colWidths=[2.3 * cm, 7.7 * cm, 1.5 * cm, 2.7 * cm, 2.8 * cm], repeatRows=1)
    tabla.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f3b57")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ALIGN", (2, 0), (-1, -1), "RIGHT"),
        ("GRID", (0, 0), (-1, -2), 0.4, colors.grey),
        ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
        ("LINEABOVE", (3, -1), (-1, -1), 1, colors.black),
    ]))
    elementos.append(tabla)
    elementos.append(Spacer(1, 0.8 * cm))
    if enlace_seguimiento:
        elementos.append(Paragraph(f"Seguimiento en línea: {_escapar(enlace_seguimiento)}", pequeno))
        elementos.append(Spacer(1, 0.15 * cm))
    elementos.append(Paragraph(
        f"Documento generado automáticamente el {_fecha(timezone.now())}. "
        "Este comprobante no reemplaza a la boleta o factura.", pequeno))

    doc.build(elementos)
    return buffer.getvalue()


def _escapar(texto):
    return (str(texto).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace("\n", "<br/>"))


# ---------------------------------------------------------------------------
# Reporte de órdenes (RF11)
# ---------------------------------------------------------------------------
ENCABEZADOS_REPORTE = ["N° orden", "Fecha ingreso", "Cliente", "Patente", "Vehículo",
                       "Mecánico", "Prioridad", "Estado", "Total (CLP)"]


def filas_reporte(ordenes):
    for o in ordenes:
        v = o.vehiculo
        yield [
            o.numero,
            _fecha(o.fecha_ingreso),
            v.cliente.nombre,
            v.patente,
            f"{v.marca} {v.modelo}",
            _nombre_usuario(o.mecanico),
            o.get_prioridad_display(),
            o.get_estado_display(),
            _total_orden(o),
        ]


def _total_orden(orden):
    """Usa el total anotado en la consulta si existe; si no, lo calcula."""
    total = getattr(orden, "total_calc", None)
    return int(total if total is not None else orden.total)


def reporte_csv(ordenes, resumen):
    salida = io.StringIO()
    salida.write("﻿")  # BOM para que Excel reconozca los acentos
    escritor = csv.writer(salida, delimiter=";")
    escritor.writerow(ENCABEZADOS_REPORTE)
    for fila in filas_reporte(ordenes):
        escritor.writerow(fila)
    escritor.writerow([])
    escritor.writerow(["Total órdenes", resumen["cantidad"]])
    escritor.writerow(["Monto total", resumen["monto"]])
    return salida.getvalue().encode("utf-8")


def reporte_excel(ordenes, resumen, filtros_texto):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    libro = Workbook()
    hoja = libro.active
    hoja.title = "Órdenes"
    hoja.append([f"{settings.TALLER_NOMBRE} - Reporte de órdenes de trabajo"])
    hoja["A1"].font = Font(bold=True, size=14)
    hoja.append([f"Filtros: {filtros_texto}"])
    hoja.append([f"Generado: {_fecha(timezone.now())}"])
    hoja.append([])
    hoja.append(ENCABEZADOS_REPORTE)
    fila_encabezado = hoja.max_row
    relleno = PatternFill("solid", fgColor="1F3B57")
    for celda in hoja[fila_encabezado]:
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = relleno
        celda.alignment = Alignment(horizontal="center")
    for fila in filas_reporte(ordenes):
        hoja.append(fila)
        hoja.cell(row=hoja.max_row, column=len(ENCABEZADOS_REPORTE)).number_format = '"$"#,##0'
    hoja.append([])
    hoja.append(["Total órdenes", resumen["cantidad"]])
    hoja.append(["Monto total", resumen["monto"]])
    hoja.cell(row=hoja.max_row, column=2).number_format = '"$"#,##0'
    for fila in hoja.iter_rows(min_row=hoja.max_row - 1, max_row=hoja.max_row):
        fila[0].font = Font(bold=True)
    anchos = [11, 17, 26, 10, 22, 20, 10, 12, 14]
    for i, ancho in enumerate(anchos, start=1):
        hoja.column_dimensions[get_column_letter(i)].width = ancho

    buffer = io.BytesIO()
    libro.save(buffer)
    return buffer.getvalue()


def reporte_pdf(ordenes, resumen, filtros_texto):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import landscape, letter
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=landscape(letter), topMargin=1.2 * cm, bottomMargin=1.2 * cm,
                            leftMargin=1.2 * cm, rightMargin=1.2 * cm, title="Reporte de órdenes")
    estilos = getSampleStyleSheet()
    elementos = [
        Paragraph(f"{settings.TALLER_NOMBRE} - Reporte de órdenes de trabajo", estilos["Title"]),
        Paragraph(f"<b>Filtros:</b> {_escapar(filtros_texto)}", estilos["Normal"]),
        Paragraph(f"<b>Generado:</b> {_fecha(timezone.now())}", estilos["Normal"]),
        Spacer(1, 0.4 * cm),
    ]
    filas = [ENCABEZADOS_REPORTE]
    for fila in filas_reporte(ordenes):
        fila[-1] = formato_clp(fila[-1])
        filas.append(fila)
    if len(filas) == 1:
        filas.append(["Sin resultados para los filtros seleccionados"] + [""] * (len(ENCABEZADOS_REPORTE) - 1))
    filas.append(["", "", "", "", "", "", "", "TOTAL", formato_clp(resumen["monto"])])

    tabla = Table(filas, repeatRows=1,
                  colWidths=[2.2 * cm, 3.0 * cm, 4.6 * cm, 2.0 * cm, 4.0 * cm, 3.6 * cm, 1.9 * cm, 2.3 * cm, 2.4 * cm])
    tabla.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f3b57")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("ROWBACKGROUNDS", (0, 1), (-1, -2), [colors.white, colors.HexColor("#f3f6f9")]),
        ("GRID", (0, 0), (-1, -2), 0.3, colors.grey),
        ("ALIGN", (-1, 0), (-1, -1), "RIGHT"),
        ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
    ]))
    elementos.append(tabla)
    elementos.append(Spacer(1, 0.3 * cm))
    elementos.append(Paragraph(f"Cantidad de órdenes: <b>{resumen['cantidad']}</b>", estilos["Normal"]))
    doc.build(elementos)
    return buffer.getvalue()


# ---------------------------------------------------------------------------
# Correo automático al finalizar una orden (RF15)
# ---------------------------------------------------------------------------
def notificar_orden_finalizada(orden, usuario=None, enlace_seguimiento=None):
    """Devuelve True si el correo se envió, False si no se pudo o el cliente no tiene correo."""
    cliente = orden.vehiculo.cliente
    if not cliente.email:
        return False
    asunto = f"Su vehículo {orden.vehiculo.patente} está listo - {settings.TALLER_NOMBRE}"
    enlace = (
        f"También puede ver su orden en línea, o escaneando el código QR del comprobante:\n{enlace_seguimiento}\n\n"
        if enlace_seguimiento else "\n"
    )
    cuerpo = (
        f"Estimado/a {cliente.nombre}:\n\n"
        f"Le informamos que la orden de trabajo {orden.numero} de su vehículo "
        f"{orden.vehiculo.marca} {orden.vehiculo.modelo} (patente {orden.vehiculo.patente}) "
        f"ha sido finalizada y está lista para ser retirada.\n\n"
        f"Diagnóstico: {orden.diagnostico}\n"
        f"Total a pagar: {formato_clp(orden.total)}\n\n"
        f"Adjuntamos el comprobante con el detalle de servicios y repuestos.\n"
        f"{enlace}"
        f"Atentamente,\n{settings.TALLER_NOMBRE}\n{settings.TALLER_DIRECCION} · {settings.TALLER_TELEFONO}"
    )
    try:
        correo = EmailMessage(asunto, cuerpo, settings.DEFAULT_FROM_EMAIL, [cliente.email])
        correo.attach(f"comprobante_{orden.numero}.pdf", comprobante_orden_pdf(orden, enlace_seguimiento),
                      "application/pdf")
        correo.send(fail_silently=False)
    except Exception:
        logger.exception("No se pudo enviar el correo de la orden %s", orden.numero)
        return False
    from .logica import registrar_historial

    registrar_historial(usuario, "EDITAR", "Orden de trabajo",
                        f"{orden.numero}: correo de aviso enviado a {cliente.email}", orden.pk)
    return True
