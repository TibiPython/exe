# reportes_pdf.py
import os
import re
import sqlite3
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
import sys
def _BASE_DIR():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(__file__)

DB_DEFAULT_PATH = os.path.join(_BASE_DIR(), "basedatos.db")

# Colores de alternancia por préstamo (más notorios)
ROW_SHADE_A = colors.HexColor("#D0D0D0")  # gris más oscuro
ROW_SHADE_B = colors.white                # blanco

DB_DEFAULT_PATH = os.path.join(os.path.dirname(__file__), "basedatos.db")

def _money(v):
    try:
        return f"${float(v):,.2f}"
    except Exception:
        return f"{v}"

# --------------------- FETCHERS ---------------------

def _resolver_prestamo_id(conn, entrada):
    """
    Acepta: ID de préstamo (prestamos.id) o ID de cuota (cuotas.id).
    Extrae dígitos si viene 'Préstamo #123' o similar.
    Devuelve el prestamos.id o None si no existe.
    """
    s = str(entrada).strip()
    # intenta int directo
    try:
        pid = int(s)
    except:
        # extrae el primer número que aparezca
        m = re.search(r"\d+", s)
        if not m:
            return None
        pid = int(m.group())

    # ¿Existe como préstamo?
    row = conn.execute("SELECT id FROM prestamos WHERE id = ?", (pid,)).fetchone()
    if row:
        return pid
    # ¿Existe como cuota? -> resolver a su préstamo
    row = conn.execute("SELECT id_prestamo FROM cuotas WHERE id = ?", (pid,)).fetchone()
    if row:
        return int(row[0])
    return None

def _fetch_por_prestamo(conn, prestamo_id: int):
    conn.row_factory = sqlite3.Row
    sql = """
    SELECT
        COALESCE(cl.nombre, cu.nombre_cliente) AS nombre,
        p.id                                   AS prestamo_id,
        cu.modalidad                           AS modalidad,
        p.importe_credito                      AS cantidad_prestada,
        cu.cuota_numero                        AS cuota,
        cu.fecha_vencimiento                   AS fecha_vencimiento,
        cu.interes_a_pagar                     AS interes_a_pagar,
        cu.fecha_pago                          AS fecha_pago,
        cu.estado                              AS estado,
        cu.dias_mora                           AS dias_mora,
        cu.abono_capital                       AS abono_capital,
        cu.interes_pagado                      AS interes_pagado
    FROM prestamos p
    JOIN cuotas cu        ON cu.id_prestamo = p.id
    LEFT JOIN clientes cl ON cl.codigo = p.cod_cli
    WHERE p.id = :pid
    ORDER BY cu.cuota_numero;
    """
    return conn.execute(sql, {"pid": int(prestamo_id)}).fetchall()

def _fetch_por_nombre(conn, cliente_nombre: str):
    conn.row_factory = sqlite3.Row
    params = {"nombre": (cliente_nombre or "").strip().lower()}
    sql = """
    SELECT
        COALESCE(cl.nombre, cu.nombre_cliente) AS nombre,
        p.id                                   AS prestamo_id,
        cu.modalidad                           AS modalidad,
        p.importe_credito                      AS cantidad_prestada,
        cu.cuota_numero                        AS cuota,
        cu.fecha_vencimiento                   AS fecha_vencimiento,
        cu.interes_a_pagar                     AS interes_a_pagar,
        cu.fecha_pago                          AS fecha_pago,
        cu.estado                              AS estado,
        cu.dias_mora                           AS dias_mora,
        cu.abono_capital                       AS abono_capital,
        cu.interes_pagado                      AS interes_pagado
    FROM prestamos p
    JOIN cuotas cu        ON cu.id_prestamo = p.id
    LEFT JOIN clientes cl ON cl.codigo = p.cod_cli
    WHERE TRIM(LOWER(COALESCE(cl.nombre, cu.nombre_cliente))) = :nombre
    ORDER BY p.id, cu.cuota_numero;
    """
    return conn.execute(sql, params).fetchall()

# --------------------- RENDER PDF ---------------------

def _armar_pdf(ruta_pdf, filas, titulo, subtitulo):
    # Totales por préstamo y globales (sin tocar tu lógica)
    intereses_por_prestamo = {}
    capital_por_prestamo = {}
    for r in filas:
        pid = r["prestamo_id"]
        intereses_por_prestamo[pid] = intereses_por_prestamo.get(pid, 0.0) + float(r["interes_pagado"] or 0)
        if pid not in capital_por_prestamo:
            capital_por_prestamo[pid] = float(r["cantidad_prestada"] or 0)

    total_capital = sum(capital_por_prestamo.values())
    total_intereses = sum(intereses_por_prestamo.values())
    total_general = total_capital + total_intereses

    doc = SimpleDocTemplate(
        ruta_pdf, pagesize=landscape(A4),
        leftMargin=18, rightMargin=18, topMargin=18, bottomMargin=18
    )
    styles = getSampleStyleSheet()
    elems = []

    elems.append(Paragraph(titulo, styles["Title"]))
    elems.append(Paragraph(subtitulo, styles["Normal"]))
    elems.append(Spacer(1, 8))

    # Detalle: ID Préstamo y Cantidad Prestada solo en la 1ª fila de cada préstamo
    headers = [
        "ID Préstamo", "Nombre", "Cuota", "Modalidad", "Fecha Vencimiento",
        "Cantidad Prestada", "Interés a Pagar", "Fecha Pago",
        "Estado", "Días Mora", "Abono a Capital", "Interés Pagado"
    ]
    data = [headers]

    group_styles = []
    last_pid = None
    group_row_start = None
    use_gray = False
    row_idx = 1  # 0 = header

    nombre_mostrar = filas[0]["nombre"] if filas and filas[0]["nombre"] else ""

    for r in filas:
        pid = r["prestamo_id"]
        new_group = (pid != last_pid)

        # Cerrar grupo anterior y pintar fondo alternado
        if new_group and last_pid is not None:
            color = ROW_SHADE_A if use_gray else ROW_SHADE_B
            group_styles.append(("BACKGROUND", (0, group_row_start), (-1, row_idx - 1), color))
            use_gray = not use_gray
            group_row_start = row_idx
        elif new_group:
            group_row_start = row_idx

        # Solo en la primera fila del préstamo
        id_prestamo_cell = str(pid) if new_group else ""
        cantidad_cell = _money(r["cantidad_prestada"]) if new_group else ""

        data.append([
            id_prestamo_cell,
            r["nombre"] or nombre_mostrar,
            r["cuota"],
            r["modalidad"] or "",
            r["fecha_vencimiento"] or "",
            cantidad_cell,
            _money(r["interes_a_pagar"]),
            r["fecha_pago"] or "",
            r["estado"] or "",
            r["dias_mora"] if r["dias_mora"] is not None else "",
            _money(r["abono_capital"]),
            _money(r["interes_pagado"]),
        ])

        row_idx += 1
        last_pid = pid

    # Cerrar último grupo
    if group_row_start is not None:
        color = ROW_SHADE_A if use_gray else ROW_SHADE_B
        group_styles.append(("BACKGROUND", (0, group_row_start), (-1, row_idx - 1), color))

    tbl = Table(data, repeatRows=1)
    base_style = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EEEEEE")),  # header
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#999999")),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 9),
        ("FONTSIZE", (0, 1), (-1, -1), 8),

        # Alineaciones (ojo: cambian índices por la nueva primera columna)
        ("ALIGN", (0, 1), (0, -1), "CENTER"),   # ID Préstamo
        ("ALIGN", (2, 1), (2, -1), "CENTER"),   # Cuota
        ("ALIGN", (5, 1), (5, -1), "RIGHT"),    # Cantidad Prestada
        ("ALIGN", (6, 1), (6, -1), "RIGHT"),    # Interés a Pagar
        ("ALIGN", (9, 1), (9, -1), "CENTER"),   # Días Mora
        ("ALIGN", (10, 1), (11, -1), "RIGHT"),  # Abono / Interés Pagado
    ]
    tbl.setStyle(TableStyle(base_style + group_styles))
    elems.append(tbl)
    elems.append(Spacer(1, 10))

    # Subtotales por préstamo
    subtot = [["Préstamo ID", "Intereses Pagados"]]
    for pid in sorted(intereses_por_prestamo):
        subtot.append([str(pid), _money(intereses_por_prestamo[pid])])
    tbl_sub = Table(subtot, repeatRows=1)
    tbl_sub.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F5F5F5")),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#BBBBBB")),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 9),
        ("FONTSIZE", (0, 1), (-1, -1), 8),
        ("ALIGN", (1, 1), (1, -1), "RIGHT"),
    ]))
    elems.append(Paragraph("Sumatoria de Interés Pagado por Préstamo", styles["Heading4"]))
    elems.append(tbl_sub)
    elems.append(Spacer(1, 8))

    # Totales generales
    tot_headers = ["Total Capital Prestado", "Total Intereses Pagados", "TOTAL (Capital + Intereses)"]
    tot_data = [[_money(total_capital), _money(total_intereses), _money(total_general)]]
    tbl_tot = Table([tot_headers] + tot_data, repeatRows=1)
    tbl_tot.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E0F7FA")),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#80DEEA")),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 1), (-1, -1), 9),
        ("ALIGN", (0, 1), (-1, -1), "RIGHT"),
    ]))
    elems.append(tbl_tot)

    doc.build(elems)
    return ruta_pdf


# --------------------- API PÚBLICA ---------------------

def generar_reporte_por_prestamo_pdf(db_path=None, prestamo_id=None, ruta_pdf=None):
    if db_path is None:
        db_path = DB_DEFAULT_PATH
    if prestamo_id is None:
        raise ValueError("Debe indicar el ID del préstamo (o el ID de una cuota asociada).")
    with sqlite3.connect(db_path) as conn:
        pid = _resolver_prestamo_id(conn, prestamo_id)
        if pid is None:
            raise ValueError("No se encontró el préstamo indicado.")
        rows = _fetch_por_prestamo(conn, pid)
    if not rows:
        raise ValueError("No hay datos para el préstamo indicado.")
    nombre = rows[0]["nombre"] or ""
    if ruta_pdf is None:
        base = f"reporte_prestamo_{pid}"
        ruta_pdf = os.path.join(os.path.dirname(__file__), base + ".pdf")
    titulo = "Reporte por Préstamo"
    subtitulo = f"Cliente: {nombre} | Préstamo ID: {pid}"
    return _armar_pdf(ruta_pdf, rows, titulo, subtitulo)

def generar_reporte_por_cliente_pdf(db_path=None, cliente_nombre=None, ruta_pdf=None):
    if db_path is None:
        db_path = DB_DEFAULT_PATH
    if not cliente_nombre:
        raise ValueError("Debe indicar el nombre del cliente.")
    with sqlite3.connect(db_path) as conn:
        rows = _fetch_por_nombre(conn, cliente_nombre)
    if not rows:
        raise ValueError("No hay datos para el cliente indicado.")
    nombre = rows[0]["nombre"] or cliente_nombre
    if ruta_pdf is None:
        base = f"reporte_cliente_{(nombre or 'cliente').replace(' ', '_')}"
        ruta_pdf = os.path.join(os.path.dirname(__file__), base + ".pdf")
    titulo = "Reporte por Cliente"
    subtitulo = f"Cliente: {nombre}"
    return _armar_pdf(ruta_pdf, rows, titulo, subtitulo)
