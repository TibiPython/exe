import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, filedialog
import sqlite3
import csv, os
from datetime import datetime
from reportes_pdf import generar_reporte_por_cliente_pdf, generar_reporte_por_prestamo_pdf
import sys, os

def _BASE_DIR():
    if getattr(sys, "frozen", False):   # cuando corre como .exe
        return os.path.dirname(sys.executable)
    return os.path.dirname(__file__)

DB_PATH = os.path.join(_BASE_DIR(), "basedatos.db")



# ============================================================
#  Configuración del archivo CSV para abonos a capital
#  (Historial con: id_prestamo, nombre_cliente, fecha, monto)
# ============================================================
RUTA_LOG_ABONOS = os.path.join(_BASE_DIR(), "abonos_capital_log.csv")

def on_reporte_pdf_cliente():
    try:
        modo_id = messagebox.askyesno(
            "Modo del reporte",
            "¿Generar por ID de préstamo?\n\nSí = por ID de préstamo (también acepta ID de CUOTA)\nNo = por Nombre de cliente"
        )

        db_path = globals().get("DB_PATH")

        if modo_id:
            pid_txt = simpledialog.askstring("Reporte por ID", "ID de préstamo (o ID de cuota):")
            if not pid_txt or not pid_txt.strip():
                return
            pid_any = pid_txt.strip()

            ruta_salida = filedialog.asksaveasfilename(
                defaultextension=".pdf",
                filetypes=[("PDF", "*.pdf")],
                initialfile=f"reporte_prestamo_{pid_any}.pdf",
                title="Guardar reporte PDF"
            )
            if not ruta_salida:
                return

            ruta_final = generar_reporte_por_prestamo_pdf(
                db_path=db_path,
                prestamo_id=pid_any,
                ruta_pdf=ruta_salida
            )
        else:
            nombre = simpledialog.askstring("Reporte por Cliente", "Nombre del Cliente:")
            if not nombre or not nombre.strip():
                return
            nombre = nombre.strip()

            ruta_salida = filedialog.asksaveasfilename(
                defaultextension=".pdf",
                filetypes=[("PDF", "*.pdf")],
                initialfile=f"reporte_cliente_{nombre.replace(' ', '_')}.pdf",
                title="Guardar reporte PDF"
            )
            if not ruta_salida:
                return

            ruta_final = generar_reporte_por_cliente_pdf(
                db_path=db_path,
                cliente_nombre=nombre,
                ruta_pdf=ruta_salida
            )

        messagebox.showinfo("Reporte generado", f"Se creó el PDF:\n{ruta_final}")
    except Exception as e:
        messagebox.showerror("Error al generar", str(e))




# ==================
#  Utilidades SQLite
# ==================
def conectar():
    return sqlite3.connect(os.path.join(_BASE_DIR(), "basedatos.db"))


def asegurar_tabla_abonos_capital():
    con = conectar()
    cur = con.cursor()
    try:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS abonos_capital (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                id_prestamo INTEGER NOT NULL,
                nombre_cliente TEXT,
                fecha TEXT NOT NULL,
                monto REAL NOT NULL,
                FOREIGN KEY (id_prestamo) REFERENCES prestamos(id)
            )
        """)
        cur.execute("CREATE INDEX IF NOT EXISTS ix_abonos_capital_prestamo ON abonos_capital(id_prestamo)")
        con.commit()
    finally:
        con.close()

def formatear_miles(valor):
    return f"${valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

def parse_monto(txt: str) -> float:
    if txt is None:
        raise ValueError("monto vacío")
    t = str(txt).strip().replace(" ", "")
    if not t:
        raise ValueError("monto vacío")
    if "," in t and "." in t:
        if t.rfind(",") > t.rfind("."):
            t = t.replace(".", "").replace(",", ".")
        else:
            t = t.replace(",", "")
    elif "," in t:
        parts = t.split(",")
        if len(parts[-1]) == 3 and len(parts) >= 2 and all(len(p)==3 for p in parts[1:]):
            t = "".join(parts)
        else:
            t = t.replace(",", ".")
    elif "." in t:
        parts = t.split(".")
        if len(parts[-1]) == 3 and len(parts) >= 2 and all(len(p)==3 for p in parts[1:]):
            t = "".join(parts)
    return float(t)

# ============================================================
#  Historial de abonos: ahora DB + CSV (compatibilidad)
# ============================================================
def log_abono_capital(id_prestamo, nombre_cliente, monto, fecha_iso):
    # 1) Guardar en tabla abonos_capital
    con = conectar()
    cur = con.cursor()
    try:
        cur.execute(
            "INSERT INTO abonos_capital (id_prestamo, nombre_cliente, fecha, monto) VALUES (?,?,?,?)",
            (id_prestamo, nombre_cliente, fecha_iso, float(monto))
        )
        con.commit()
    finally:
        con.close()

    # 2) Seguir guardando en CSV (compatibilidad / auditoría liviana)
    existe = os.path.exists(RUTA_LOG_ABONOS)
    with open(RUTA_LOG_ABONOS, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if not existe:
            w.writerow(["id_prestamo", "nombre_cliente", "fecha", "monto"])
        w.writerow([id_prestamo, nombre_cliente, fecha_iso, monto])

def obtener_ultima_fecha_y_total_abonos(id_prestamo):
    # Fuente de verdad: tabla abonos_capital
    con = conectar()
    cur = con.cursor()
    try:
        cur.execute("""
            SELECT MAX(fecha), COALESCE(SUM(monto), 0.0)
            FROM abonos_capital
            WHERE id_prestamo = ?
        """, (id_prestamo,))
        row = cur.fetchone()
    finally:
        con.close()

    ultima_fecha = row[0] if row and row[0] else None
    total = float(row[1]) if row and row[1] is not None else 0.0
    return ultima_fecha, total


# ======================================
#  Carga y construcción de la tabla UI
# ======================================
def cargar_cuotas(filtro_cliente="Todos", filtro_estado="Todos", fecha_desde=None, fecha_hasta=None):
    cuotas_tree.delete(*cuotas_tree.get_children())
    con = conectar()
    cur = con.cursor()

    # Traemos todo por préstamo y sus cuotas
    consulta = '''
        SELECT 
            p.id,
            p.cod_cli,
            c.nombre_cliente,
            p.importe_credito,
            c.id,
            c.modalidad,
            c.cuota_numero,
            c.fecha_vencimiento,
            c.interes_a_pagar,
            c.fecha_pago,
            c.estado,
            c.dias_mora,
            c.abono_capital,
            c.interes_pagado
        FROM prestamos p
        JOIN cuotas c ON c.id_prestamo = p.id
        WHERE 1=1
    '''
    params = []

    # Filtro por nombre del cliente (no por código)
    if filtro_cliente and filtro_cliente != "Todos":
        consulta += " AND c.nombre_cliente = ?"
        params.append(filtro_cliente)

    # (Importante) NO filtrar por estado aquí; se hará después de calcular estado_mostrar

    if fecha_desde:
        consulta += " AND c.fecha_vencimiento >= ?"
        params.append(fecha_desde)
    if fecha_hasta:
        consulta += " AND c.fecha_vencimiento <= ?"
        params.append(fecha_hasta)

    consulta += " ORDER BY p.id, c.cuota_numero"
    cur.execute(consulta, params)
    filas = cur.fetchall()
    con.close()

    ultimo_id_prestamo = None
    datos_prestamo = []
    for fila in filas:
        (id_prestamo, cod_cli, nombre_cliente, importe_credito, cuota_id,
         modalidad, cuota_numero, fecha_vencimiento, interes_a_pagar, fecha_pago,
         estado, dias_mora, abono_capital, interes_pagado) = fila

        if ultimo_id_prestamo is not None and id_prestamo != ultimo_id_prestamo:
            procesar_prestamo(datos_prestamo, filtro_estado=filtro_estado)
            datos_prestamo = []

        datos_prestamo.append({
            "id_prestamo": id_prestamo,
            "nombre_cliente": nombre_cliente,
            "importe_credito": importe_credito,
            "cuota_id": cuota_id,
            "modalidad": modalidad,
            "cuota_numero": cuota_numero,
            "fecha_vencimiento": fecha_vencimiento,
            "interes_a_pagar": interes_a_pagar,
            "fecha_pago": fecha_pago,
            "estado": estado,
            "dias_mora": dias_mora,
            "abono_capital": abono_capital,
            "interes_pagado": interes_pagado
        })

        ultimo_id_prestamo = id_prestamo

    if datos_prestamo:
        procesar_prestamo(datos_prestamo, filtro_estado=filtro_estado)


def procesar_prestamo(cuotas, filtro_estado="Todos"):
    # Datos base del préstamo
    id_prestamo = cuotas[0]["id_prestamo"]
    nombre_cliente = cuotas[0]["nombre_cliente"]
    importe_credito = cuotas[0]["importe_credito"]

    # Totales (robustos a NULL)
    total_interes = sum((c["interes_a_pagar"] or 0) for c in cuotas)
    total_abonos_bd = sum((c["abono_capital"] or 0) for c in cuotas)
    total_interes_pagado = sum((c["interes_pagado"] or 0) for c in cuotas)

    # --- Prefiltro por Estado para ocultar préstamos sin coincidencias (no mostrar RESUMEN/ABONO si no hay cuotas del estado) ---
    if filtro_estado != "Todos":
        marcar_todo_pagado_sim = (total_abonos_bd >= (importe_credito or 0) and total_interes_pagado >= total_interes)
        def _match_estado(cuota):
            estado_tmp = "PAGADO" if marcar_todo_pagado_sim else (cuota.get("estado") or "PENDIENTE").upper()
            if filtro_estado == "ATRASADO":
                return (estado_tmp == "PENDIENTE") and ((cuota.get("dias_mora") or 0) > 0)
            else:
                return estado_tmp == filtro_estado
        if not any(_match_estado(c) for c in cuotas):
            return


    # === Fila RESUMEN (única que muestra ID y Cliente) ===
    capital_completo = (total_abonos_bd >= (importe_credito or 0))
    tags_resumen = ("resumen", "capital_completo") if capital_completo else ("resumen",)

    # Si el capital se completó, guardamos en la BD estado_capital = 'PAGADO'
    if capital_completo:
        con = conectar()
        cur = con.cursor()
        try:
            cur.execute("UPDATE prestamos SET estado_capital = 'PAGADO' WHERE id = ?", (id_prestamo,))
            con.commit()
        finally:
            con.close()

    cuotas_tree.insert("", "end", values=(
        f"Préstamo #{id_prestamo}",
        nombre_cliente,
        "", "", "",
        formatear_miles(importe_credito or 0),
        formatear_miles(total_interes),
        "",
        "", "", "", "",
        f"RESUMEN-{id_prestamo}"
    ), tags=tags_resumen)

    cuotas_tree.tag_configure("resumen", background="#f5f5f5", font=("Arial", 10, "bold"))
    cuotas_tree.tag_configure("capital_completo", background="#c6efce")

    # === Fila ABONOS A CAPITAL ===
    ultima_fecha_abono, _total_abonos_db = obtener_ultima_fecha_y_total_abonos(id_prestamo)
    texto_abonos = formatear_miles(total_abonos_bd)
    ultima_fecha_abono = ultima_fecha_abono or "Pendiente"

    # Estado del capital según lo abonado (PENDIENTE hasta completar)
    estado_capital_mostrar = "PAGADO" if (total_abonos_bd >= (importe_credito or 0)) else "PENDIENTE"

    # Tags: solo PAGADO en verde, PENDIENTE sin color
    tags_abono = ("abono_pagado",) if estado_capital_mostrar == "PAGADO" else ()

    # Respetar filtro de estado para esta fila especial
    if filtro_estado == "Todos" or estado_capital_mostrar == filtro_estado:
        cuotas_tree.insert("", "end", values=(
            "",                 # ID Prestamo
            "",                 # Cliente
            "",                 # Cuota
            "",                 # Modalidad
            "",                 # Fecha Venc.
            "",                 # Cantidad Prestada
            "",                 # Interés a Pagar
            ultima_fecha_abono, # Fecha Pago (último abono registrado)
            estado_capital_mostrar,  # Estado: PENDIENTE / PAGADO
            "",                 # Días Mora
            texto_abonos,       # Abono a Capital (total abonado)
            "",                 # Interés Pagado
            f"CAPITAL-{id_prestamo}"
        ), tags=tags_abono)

    # Color verde para abono a capital PAGADO
    cuotas_tree.tag_configure("abono_pagado", background="#c6efce")

    # === Regla global: marcar todo PAGADO si capital e intereses completos ===
    marcar_todo_pagado = (total_abonos_bd >= (importe_credito or 0) and total_interes_pagado >= total_interes)
    if marcar_todo_pagado:
        con = conectar()
        cur = con.cursor()
        try:
            cur.execute("UPDATE cuotas SET estado = 'PAGADO' WHERE id_prestamo = ?", (id_prestamo,))
            con.commit()
        finally:
            con.close()

    # === Filas de CUOTAS ===
    for c in cuotas:
        if marcar_todo_pagado:
            estado_mostrar = "PAGADO"
        else:
            estado_mostrar = (c.get("estado") or "PENDIENTE").upper()

        # --- Filtro por Estado (sin tocar cálculos) ---
        if filtro_estado == "ATRASADO":
            # ATRASADO = solo cuotas PENDIENTE con días de mora > 0
            if not (estado_mostrar == "PENDIENTE" and (c.get("dias_mora") or 0) > 0):
                continue
        elif filtro_estado != "Todos":
            # PENDIENTE / PAGADO: coincidencia exacta
            if estado_mostrar != filtro_estado:
                continue

        interes_a_pagar_fmt = formatear_miles(c["interes_a_pagar"] or 0)
        interes_pagado_fmt = formatear_miles(c["interes_pagado"] or 0)
        fecha_pago_mostrar = c["fecha_pago"] if c["fecha_pago"] else ""
        tasa = obtener_tasa_interes(id_prestamo) or 0
        modalidad_con_tasa = f"{c['modalidad']} {tasa}%"

        # Tags: cuotas PAGADAS en verde; PENDIENTE sin color
        row_tags = ("cuota_pagada",) if estado_mostrar == "PAGADO" else ()

        cuotas_tree.insert("", "end", values=(
            "", "", f"#{c['cuota_numero']}",
            modalidad_con_tasa,
            c["fecha_vencimiento"],
            "",
            interes_a_pagar_fmt,
            fecha_pago_mostrar,
            estado_mostrar,
            c["dias_mora"],
            "",
            interes_pagado_fmt,
            c["cuota_id"]
        ), tags=row_tags)

    # Color verde para cuotas PAGADAS
    cuotas_tree.tag_configure("cuota_pagada", background="#c6efce")


def obtener_tasa_interes(id_prestamo):
    con = conectar()
    cur = con.cursor()
    cur.execute("SELECT tasa_interes FROM prestamos WHERE id = ?", (id_prestamo,))
    res = cur.fetchone()
    con.close()
    return res[0] if res else 0


def validar_editable(cuota_id):
    con = conectar()
    cur = con.cursor()
    cur.execute("SELECT estado FROM cuotas WHERE id = ?", (cuota_id,))
    row = cur.fetchone()
    con.close()
    if not row:
        return False
    return row[0] != "PAGADO"


# ============================
#  Acciones de la barra inferior
# ============================
def registrar_abono():
    item = cuotas_tree.focus()
    if not item:
        messagebox.showwarning("Selecciona una fila", "Selecciona la fila de Abono a Capital para registrar un abono.")
        return
    valores = cuotas_tree.item(item, "values")
    id_token = valores[-1]
    if not isinstance(id_token, str) or not id_token.startswith("CAPITAL-"):
        messagebox.showwarning("Fila inválida", "Registra abonos SOLO en la fila dedicada a Abono a Capital.")
        return

    monto_txt = entry_monto.get().strip()
    if not monto_txt or monto_txt == PLACEHOLDER_TXT:
        messagebox.showwarning("Monto vacío", "Ingresa el monto en el campo 'Monto en pesos'.")
        return
    try:
        monto = parse_monto(monto_txt)
    except:
        messagebox.showwarning("Valor inválido", "El abono debe ser un número.")
        return
    if monto <= 0:
        messagebox.showwarning("Valor inválido", "El abono debe ser positivo.")
        return

    id_prestamo = int(id_token.split("-", 1)[1])

    con = conectar()
    cur = con.cursor()
    cur.execute("""
        SELECT p.importe_credito,
               MAX(c.nombre_cliente),
               COALESCE(SUM(c.abono_capital), 0)
        FROM cuotas c
        JOIN prestamos p ON c.id_prestamo = p.id
        WHERE c.id_prestamo = ?
    """, (id_prestamo,))
    row = cur.fetchone()
    if not row:
        con.close()
        messagebox.showerror("Error", "No se encontró información del préstamo.")
        return
    importe_prestado, nombre_cliente, total_abonos = row

    if total_abonos + monto > (importe_prestado or 0):
        con.close()
        messagebox.showwarning("Error", "La suma de abonos no puede superar la cantidad prestada.")
        return

    cur.execute("SELECT id FROM cuotas WHERE id_prestamo = ? ORDER BY cuota_numero LIMIT 1", (id_prestamo,))
    fila_primera = cur.fetchone()
    if not fila_primera:
        con.close()
        messagebox.showerror("Error", "No se encontraron cuotas para este préstamo.")
        return
    cuota_id = fila_primera[0]

    cur.execute("SELECT COALESCE(abono_capital, 0) FROM cuotas WHERE id = ?", (cuota_id,))
    abono_actual = cur.fetchone()[0]
    cur.execute("UPDATE cuotas SET abono_capital = ? WHERE id = ?", (abono_actual + monto, cuota_id))
    con.commit()
    con.close()

    fecha_hoy = datetime.today().strftime("%Y-%m-%d")
    log_abono_capital(id_prestamo, nombre_cliente, monto, fecha_hoy)

    entry_monto.delete(0, tk.END)
    entry_monto.insert(0, PLACEHOLDER_TXT)
    entry_monto.config(fg="gray")
    messagebox.showinfo("Abono registrado", f"Se registró un abono de {formatear_miles(monto)}.")
    cargar_cuotas(
        combo_cliente.get() if combo_cliente.get() else "Todos",
        combo_estado.get() if combo_estado.get() else "Todos",
        entry_fecha_desde.get() or None,
        entry_fecha_hasta.get() or None
    )


def registrar_interes_pagado():
    item = cuotas_tree.focus()
    if not item:
        messagebox.showwarning("Selecciona una cuota", "Selecciona una cuota para registrar el pago de interés.")
        return
    valores = cuotas_tree.item(item, "values")
    cuota_id = valores[-1]

    # Solo filas de cuota y no pagadas
    if not str(cuota_id).isdigit():
        messagebox.showwarning("Fila inválida", "El pago de interés se registra en una fila de cuota.")
        return
    if not validar_editable(cuota_id):
        messagebox.showwarning("No editable", "Esta cuota ya está pagada.")
        return

    monto_txt = entry_monto.get().strip()
    if _monto_target_text is not None and monto_txt not in ('', PLACEHOLDER_TXT) and monto_txt.strip() != _monto_target_text:
        messagebox.showwarning('Formato requerido', f"Debes digitar exactamente: {_monto_target_text}"); return
    try:
        monto = parse_monto(monto_txt)
    except:
        messagebox.showwarning("Valor inválido", "El pago de interés debe ser un número.")
        return
    if monto <= 0:
        messagebox.showwarning("Valor inválido", "El pago debe ser positivo.")
        return

    con = conectar()
    cur = con.cursor()
    # Traemos también fecha_vencimiento para calcular mora si queda pagada
    cur.execute("SELECT interes_a_pagar, COALESCE(interes_pagado, 0), fecha_vencimiento FROM cuotas WHERE id = ?", (cuota_id,))
    row = cur.fetchone()
    if not row:
        con.close()
        messagebox.showerror("Error", "No se encontró la cuota.")
        return
    interes_a_pagar, interes_pagado_actual, fecha_venc = row

    restante = round((interes_a_pagar or 0) - (interes_pagado_actual or 0), 2)
    if restante < 0:
        restante = 0.0
    monto = min(monto, restante)
    nuevo_total = round((interes_pagado_actual or 0) + (monto or 0), 2)
    if nuevo_total > round((interes_a_pagar or 0), 2):
        con.close()
        messagebox.showwarning("Error", "El interés pagado no puede superar el interés a pagar.")
        return

    fecha_hoy = datetime.today().strftime("%Y-%m-%d")

    if nuevo_total >= round((interes_a_pagar or 0), 2):
        # Marcar automáticamente como PAGADO
        dias_mora = 0
        try:
            from datetime import datetime as _dt
            dt_venc = _dt.strptime(fecha_venc, "%Y-%m-%d") if fecha_venc else None
            if dt_venc:
                dias_mora = max(0, (_dt.today() - dt_venc).days)
        except:
            pass

        cur.execute("""
            UPDATE cuotas
               SET interes_pagado = ?,
                   fecha_pago = ?,
                   estado = 'PAGADO',
                   dias_mora = ?
             WHERE id = ?
        """, (nuevo_total, fecha_hoy, dias_mora, cuota_id))
    else:
        # Solo actualizar el acumulado y la fecha del último pago
        cur.execute("UPDATE cuotas SET interes_pagado = ?, fecha_pago = ? WHERE id = ?",
                    (nuevo_total, fecha_hoy, cuota_id))

    # Forzar estado a PAGADO en BD con redondeo (evita flotantes)
    try:
        cur.execute("""            UPDATE cuotas
               SET estado='PAGADO',
                   fecha_pago = COALESCE(fecha_pago, ?)
             WHERE id = ?
               AND ROUND(COALESCE(interes_pagado,0),2) >= ROUND(COALESCE(interes_a_pagar,0),2)
        """, (fecha_hoy, cuota_id))
    except Exception:
        pass
    con.commit()
    con.close()

    entry_monto.delete(0, tk.END)
    entry_monto.insert(0, PLACEHOLDER_TXT)
    entry_monto.config(fg="gray")
    messagebox.showinfo("Interés registrado", f"Se registró un pago de interés de {formatear_miles(monto)}.")
    cargar_cuotas(
        combo_cliente.get() if combo_cliente.get() else "Todos",
        combo_estado.get() if combo_estado.get() else "Todos",
        entry_fecha_desde.get() or None,
        entry_fecha_hasta.get() or None
    )


def eliminar_cuota():
    item = cuotas_tree.focus()
    if not item:
        messagebox.showwarning("Selecciona una cuota", "Debes seleccionar una cuota para eliminar.")
        return
    valores = cuotas_tree.item(item, "values")
    cuota_id = valores[-1]

    # Solo filas de cuota
    if not str(cuota_id).isdigit():
        messagebox.showwarning("Fila inválida", "No puedes eliminar la fila resumen ni la fila de Abono a Capital.")
        return
    # No permitir eliminar cuotas ya pagadas
    if not validar_editable(cuota_id):
        messagebox.showwarning("No editable", "Esta cuota ya está pagada y no puede eliminarse.")
        return

    if messagebox.askyesno("Confirmar", "¿Seguro que deseas eliminar la cuota seleccionada?"):
        con = conectar()
        cur = con.cursor()
        cur.execute("DELETE FROM cuotas WHERE id = ?", (cuota_id,))
        con.commit()
        con.close()
        cargar_cuotas(
            combo_cliente.get() if combo_cliente.get() else "Todos",
            combo_estado.get() if combo_estado.get() else "Todos",
            entry_fecha_desde.get() or None,
            entry_fecha_hasta.get() or None
        )

# ---------------------------
#  NUEVO: Borrar UN préstamo seleccionado (no cliente)
# ---------------------------
def limpiar_base_sin_clientes():
    """
    Renombrado en UI como 'Borrar Linea/No cliente'.
    Borra SOLO el préstamo seleccionado por ID (fila RESUMEN o CAPITAL).
    No permite borrar por cuota ni todos los préstamos.
    Requiere contraseña.
    """
    pwd = simpledialog.askstring("Contraseña requerida",
                                 "Ingrese la contraseña para borrar el préstamo seleccionado:",
                                 show='*')
    if pwd != "islandia":
        messagebox.showerror("Error", "Contraseña incorrecta. No se realizó ninguna acción.")
        return

    item = cuotas_tree.focus()
    if not item:
        messagebox.showwarning("Selecciona un préstamo", "Seleccione la fila RESUMEN o ABONO A CAPITAL del préstamo a borrar.")
        return

    valores = cuotas_tree.item(item, "values")
    id_token = valores[-1]

    if isinstance(id_token, str) and (id_token.startswith("RESUMEN-") or id_token.startswith("CAPITAL-")):
        id_prestamo = int(id_token.split("-", 1)[1])
    else:
        messagebox.showwarning("Selección inválida",
                               "No se puede borrar por cuota. Seleccione la fila RESUMEN o ABONO A CAPITAL del préstamo.")
        return

    if not messagebox.askyesno("Confirmar",
                               f"Se eliminará el préstamo #{id_prestamo} y su información relacionada "
                               f"(cuotas y abonos). El cliente se conservará.\n\n¿Desea continuar?"):
        return

    try:
        con = conectar()
        cur = con.cursor()
        cur.execute("DELETE FROM abonos_capital WHERE id_prestamo = ?", (id_prestamo,))
        cur.execute("DELETE FROM cuotas WHERE id_prestamo = ?", (id_prestamo,))
        cur.execute("DELETE FROM prestamos WHERE id = ?", (id_prestamo,))
        con.commit()
        con.close()

        # --- Sincronizar CSV de abonos: quitar filas del préstamo borrado ---
        try:
            if os.path.exists(RUTA_LOG_ABONOS):
                with open(RUTA_LOG_ABONOS, newline="", encoding="utf-8") as f:
                    r = csv.DictReader(f)
                    campos = r.fieldnames or ["id_prestamo", "nombre_cliente", "fecha", "monto"]
                    filas = [row for row in r if str(row.get("id_prestamo")) != str(id_prestamo)]

                if filas:
                    with open(RUTA_LOG_ABONOS, "w", newline="", encoding="utf-8") as f:
                        w = csv.DictWriter(f, fieldnames=campos)
                        w.writeheader()
                        w.writerows(filas)
                else:
                    os.remove(RUTA_LOG_ABONOS)
        except Exception:
            pass

        messagebox.showinfo("Éxito", f"Préstamo #{id_prestamo} eliminado correctamente.")
        cargar_clientes_filtro_en_combo()
        cargar_cuotas()
    except Exception as e:
        messagebox.showerror("Error", f"No se pudo eliminar el préstamo: {e}")

# ---------------------------
#  NUEVO: Selector de préstamo por ID
# ---------------------------
def _selector_prestamo_modal():
    """
    Devuelve el ID de préstamo seleccionado (int) o None si se cancela.
    """
    con = conectar()
    cur = con.cursor()
    cur.execute("""
        SELECT p.id, COALESCE(c.nombre, ''), p.cod_cli
          FROM prestamos p
          LEFT JOIN clientes c ON c.codigo = p.cod_cli
         ORDER BY p.id
    """)
    lista = cur.fetchall()
    con.close()

    if not lista:
        messagebox.showinfo("Sin préstamos", "No hay préstamos para eliminar.")
        return None

    top = tk.Toplevel(root)
    top.title("Seleccionar ID Préstamo")
    top.geometry("420x150")
    top.transient(root)
    top.grab_set()

    tk.Label(top, text="Seleccione el ID de préstamo:", font=("Arial", 10, "bold")).pack(pady=(12, 6))

    opciones = [f"{pid} - {nombre} (cod {cod})".strip() for pid, nombre, cod in lista]
    var_sel = tk.StringVar(value=opciones[0])

    combo = ttk.Combobox(top, textvariable=var_sel, values=opciones, state="readonly", width=46)
    combo.pack(pady=4)
    combo.focus_set()

    resultado = {"id_prestamo": None}

    def aceptar():
        val = var_sel.get()
        if not val:
            return
        pid = val.split(" - ", 1)[0].strip()
        if pid.isdigit():
            resultado["id_prestamo"] = int(pid)
        top.destroy()

    def cancelar():
        top.destroy()

    btn_frame = tk.Frame(top)
    btn_frame.pack(pady=10)
    tk.Button(btn_frame, text="Aceptar", command=aceptar).grid(row=0, column=0, padx=6)
    tk.Button(btn_frame, text="Cancelar", command=cancelar).grid(row=0, column=1, padx=6)

    top.wait_window()
    return resultado["id_prestamo"]

# ---------------------------
#  NUEVO: Eliminar por ID de préstamo (no todos)
# ---------------------------
def eliminar_cliente_con_todo():
    """
    Ahora solicita seleccionar UN ID de préstamo y borra solo ese préstamo
    (cuotas y abonos). No elimina al cliente ni permite eliminar todos.
    Requiere contraseña.
    """
    pwd = simpledialog.askstring("Contraseña requerida",
                                 "Ingrese la contraseña para eliminar por ID Préstamo:",
                                 show='*')
    if pwd != "islandia":
        messagebox.showerror("Error", "Contraseña incorrecta. No se realizó ninguna acción.")
        return

    id_prestamo = _selector_prestamo_modal()
    if not id_prestamo:
        return

    if not messagebox.askyesno("Confirmar",
                               f"Se eliminará el préstamo #{id_prestamo} y TODA su información relacionada "
                               f"(cuotas, abonos). El cliente se conservará.\n\n¿Desea continuar?"):
        return

    try:
        con = conectar()
        cur = con.cursor()

        # Verificar existencia
        cur.execute("SELECT cod_cli FROM prestamos WHERE id = ?", (id_prestamo,))
        row = cur.fetchone()
        if not row:
            con.close()
            messagebox.showerror("No encontrado", f"No existe un préstamo con ID {id_prestamo}.")
            return

        # Borrar datos asociados al préstamo
        cur.execute("DELETE FROM abonos_capital WHERE id_prestamo = ?", (id_prestamo,))
        cur.execute("DELETE FROM cuotas WHERE id_prestamo = ?", (id_prestamo,))
        cur.execute("DELETE FROM prestamos WHERE id = ?", (id_prestamo,))

        con.commit()
        con.close()

        messagebox.showinfo("Éxito", f"Préstamo #{id_prestamo} eliminado con toda su información.")
        cargar_clientes_filtro_en_combo()
        cargar_cuotas()

    except Exception as e:
        messagebox.showerror("Error", f"No se pudo eliminar el préstamo: {e}")


def _selector_cliente_modal():
    """
    Devuelve (codigo_cliente, id_cliente) o (None, None) si se cancela.
    """
    con = conectar()
    cur = con.cursor()
    cur.execute("SELECT id, codigo, COALESCE(nombre,'') FROM clientes ORDER BY nombre, codigo")
    lista = cur.fetchall()
    con.close()

    if not lista:
        messagebox.showinfo("Sin clientes", "No hay clientes registrados.")
        return None, None

    top = tk.Toplevel(root)
    top.title("Seleccionar Cliente")
    top.geometry("420x160")
    top.transient(root)
    top.grab_set()

    tk.Label(top, text="Seleccione el cliente:", font=("Arial", 10, "bold")).pack(pady=(12, 6))

    opciones = []
    mapping = {}
    for cid, codigo, nombre in lista:
        txt = f"{nombre} (cod {codigo}) [id {cid}]"
        opciones.append(txt)
        mapping[txt] = (codigo, cid)

    var_sel = tk.StringVar(value=opciones[0])
    combo = ttk.Combobox(top, textvariable=var_sel, values=opciones, state="readonly", width=46)
    combo.pack(pady=4)
    combo.focus_set()

    resultado = {"codigo": None, "id": None}
    def aceptar():
        val = var_sel.get()
        if val in mapping:
            resultado["codigo"], resultado["id"] = mapping[val]
        top.destroy()
    def cancelar():
        top.destroy()

    btn_frame = tk.Frame(top); btn_frame.pack(pady=10)
    tk.Button(btn_frame, text="Aceptar", command=aceptar).grid(row=0, column=0, padx=6)
    tk.Button(btn_frame, text="Cancelar", command=cancelar).grid(row=0, column=1, padx=6)

    top.wait_window()
    return resultado["codigo"], resultado["id"]


def borrar_un_cliente_y_transacciones():
    """
    Elimina UN cliente y TODO lo asociado:
    - préstamos del cliente
    - cuotas de esos préstamos
    - abonos_capital de esos préstamos
    Además limpia el CSV de abonos para esos préstamos.
    """
    pwd = simpledialog.askstring("Contraseña requerida",
                                 "Ingrese la contraseña para borrar un CLIENTE y TODAS sus transacciones:",
                                 show='*')
    if pwd != "islandia":
        messagebox.showerror("Error", "Contraseña incorrecta.")
        return

    codigo_cli, id_cli = _selector_cliente_modal()
    if not codigo_cli:
        return

    if not messagebox.askyesno("Confirmar",
                               "Se eliminará el cliente seleccionado y TODAS sus transacciones "
                               "(préstamos, cuotas, abonos).\n\n¿Desea continuar?"):
        return

    try:
        con = conectar()
        cur = con.cursor()
        # IDs de préstamos del cliente
        cur.execute("SELECT id FROM prestamos WHERE cod_cli = ?", (codigo_cli,))
        pids = [row[0] for row in cur.fetchall()]

        if pids:
            cur.executemany("DELETE FROM abonos_capital WHERE id_prestamo = ?", [(pid,) for pid in pids])
            cur.executemany("DELETE FROM cuotas          WHERE id_prestamo = ?", [(pid,) for pid in pids])
            cur.executemany("DELETE FROM prestamos       WHERE id = ?", [(pid,) for pid in pids])

        # Borra el cliente
        cur.execute("DELETE FROM clientes WHERE codigo = ?", (codigo_cli,))
        con.commit()
        con.close()

        # Sincroniza CSV de abonos
        try:
            if os.path.exists(RUTA_LOG_ABONOS) and pids:
                pidset = {str(pid) for pid in pids}
                with open(RUTA_LOG_ABONOS, newline="", encoding="utf-8") as f:
                    r = csv.DictReader(f)
                    campos = r.fieldnames or ["id_prestamo", "nombre_cliente", "fecha", "monto"]
                    filas = [row for row in r if str(row.get("id_prestamo")) not in pidset]
                with open(RUTA_LOG_ABONOS, "w", newline="", encoding="utf-8") as f:
                    w = csv.DictWriter(f, fieldnames=campos)
                    w.writeheader(); w.writerows(filas)
        except Exception:
            pass

        messagebox.showinfo("Éxito", "Se eliminó el cliente y todas sus transacciones.")
    except Exception as e:
        messagebox.showerror("Error", f"No se pudo eliminar: {e}")

    cargar_clientes_filtro_en_combo()
    cargar_cuotas()


def borrar_todos_clientes_y_transacciones():
    """
    Elimina TODOS los clientes y TODAS las transacciones (préstamos, cuotas, abonos),
    conservando la estructura (tablas).
    """
    pwd = simpledialog.askstring("Contraseña requerida",
                                 "Ingrese la contraseña para borrar TODOS los CLIENTES y TODAS las TRANSACCIONES:",
                                 show='*')
    if pwd != "islandia":
        messagebox.showerror("Error", "Contraseña incorrecta.")
        return

    if not messagebox.askyesno("Confirmar",
                               "Se eliminarán TODOS los clientes y TODAS las transacciones "
                               "(préstamos, cuotas y abonos).\n\n¿Desea continuar?"):
        return

    try:
        con = conectar()
        cur = con.cursor()
        cur.execute("DELETE FROM abonos_capital")
        cur.execute("DELETE FROM cuotas")
        cur.execute("DELETE FROM prestamos")
        cur.execute("DELETE FROM clientes")
        try:
            cur.execute("DELETE FROM sqlite_sequence")  # reset AUTOINCREMENT
        except Exception:
            pass
        con.commit()
        con.close()

        # Eliminar CSV de log si existe
        try:
            if os.path.exists(RUTA_LOG_ABONOS):
                os.remove(RUTA_LOG_ABONOS)
        except Exception:
            pass

        messagebox.showinfo("Éxito", "Se eliminaron TODOS los clientes y TODAS las transacciones.")
    except Exception as e:
        messagebox.showerror("Error", f"No se pudo completar la limpieza: {e}")

    cargar_clientes_filtro_en_combo()
    cargar_cuotas()



def borrar_registros_bd():
    pwd = simpledialog.askstring("Contraseña requerida",
                                 "Ingrese la contraseña para borrar TODOS los registros (préstamos, cuotas y abonos):",
                                 show='*')
    if pwd != "islandia":
        messagebox.showerror("Error", "Contraseña incorrecta.")
        return
    if not messagebox.askyesno("Confirmar",
                               "Se borrarán TODOS los préstamos, cuotas y abonos.\n"
                               "También se eliminará el archivo de log si existe.\n\n"
                               "Esta acción es IRREVERSIBLE. ¿Desea continuar?"):
        return
    try:
        con = conectar()
        cur = con.cursor()
        cur.execute("DELETE FROM abonos_capital")
        cur.execute("DELETE FROM cuotas")
        cur.execute("DELETE FROM prestamos")
        con.commit()
        con.close()

        # Eliminar CSV de log si existe
        try:
            if os.path.exists(RUTA_LOG_ABONOS):
                os.remove(RUTA_LOG_ABONOS)
        except Exception:
            pass

        messagebox.showinfo("Éxito", "Se borraron todos los registros (préstamos, cuotas y abonos).")
    except Exception as e:
        messagebox.showerror("Error", f"No se pudieron borrar los registros: {e}")
    cargar_clientes_filtro_en_combo()
    cargar_cuotas()

def limpiar_bd_completa():
    # Contraseña y confirmación
    pwd = simpledialog.askstring(
        "Contraseña requerida",
        "Escribe la contraseña para LIMPIAR COMPLETAMENTE la base de datos:",
        show='*'
    )
    if pwd != "islandia":
        messagebox.showerror("Error", "Contraseña incorrecta.")
        return

    if not messagebox.askyesno(
        "Confirmar limpieza total",
        "Se eliminarán TODOS los datos de TODAS las tablas (clientes, préstamos, cuotas, abonos, etc.).\n"
        "También se borrará el log CSV si existe.\n\n¿Desea continuar?"
    ):
        return

    try:
        con = conectar()
        cur = con.cursor()

        # Desactivar FKs por si existen restricciones
        try:
            cur.execute("PRAGMA foreign_keys = OFF;")
        except Exception:
            pass

        # Borrar todas las tablas de usuario
        tablas = [r[0] for r in cur.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%';"
        ).fetchall()]

        for t in tablas:
            cur.execute(f"DELETE FROM {t};")

        # Reset autoincrementos (si existe)
        try:
            cur.execute("DELETE FROM sqlite_sequence;")
        except Exception:
            pass

        con.commit()
        con.close()

        # Eliminar CSV de log si existe
        try:
            if os.path.exists(RUTA_LOG_ABONOS):
                os.remove(RUTA_LOG_ABONOS)
        except Exception:
            pass

        messagebox.showinfo("Éxito", "La base de datos fue limpiada completamente.")
    except Exception as e:
        messagebox.showerror("Error", f"No se pudo limpiar la base de datos: {e}")

    # Refrescar UI
    cargar_clientes_filtro_en_combo()
    cargar_cuotas()



# ============================
#  Carga de combos de filtros
# ============================
def cargar_clientes_filtro_en_combo():
    con = conectar()
    cur = con.cursor()
    cur.execute("SELECT DISTINCT nombre FROM clientes ORDER BY nombre")
    clientes = [row[0] for row in cur.fetchall()]
    con.close()
    combo_cliente['values'] = ["Todos"] + clientes
    combo_cliente.current(0)

def cargar_estados_filtro_en_combo():
    combo_estado['values'] = ["Todos", "PENDIENTE", "PAGADO", "ATRASADO"]
    combo_estado.current(0)


# ============================
#  Interfaz Tkinter
# ============================
root = tk.Tk()
root.title("Gestor de Cuotas")
root.geometry("1200x640")

# --- Filtros ---
frame_filtros = tk.Frame(root)
frame_filtros.pack(fill="x", padx=8, pady=8)

tk.Label(frame_filtros, text="Cliente:").grid(row=0, column=0, sticky="w")
combo_cliente = ttk.Combobox(frame_filtros, width=22, state="readonly")
combo_cliente.grid(row=0, column=1, padx=6)

tk.Label(frame_filtros, text="Estado:").grid(row=0, column=2, sticky="w")
combo_estado = ttk.Combobox(frame_filtros, width=18, state="readonly")
combo_estado.grid(row=0, column=3, padx=6)

tk.Label(frame_filtros, text="Fecha desde (YYYY-MM-DD):").grid(row=0, column=4, sticky="w")
entry_fecha_desde = tk.Entry(frame_filtros, width=14)
entry_fecha_desde.grid(row=0, column=5, padx=6)

tk.Label(frame_filtros, text="Fecha hasta (YYYY-MM-DD):").grid(row=0, column=6, sticky="w")
entry_fecha_hasta = tk.Entry(frame_filtros, width=14)
entry_fecha_hasta.grid(row=0, column=7, padx=6)

btn_aplicar_filtros = tk.Button(
    frame_filtros,
    text="Aplicar filtros",
    command=lambda: cargar_cuotas(
        combo_cliente.get() if combo_cliente.get() else "Todos",
        combo_estado.get() if combo_estado.get() else "Todos",
        entry_fecha_desde.get() or None,
        entry_fecha_hasta.get() or None
    )
)
btn_aplicar_filtros.grid(row=0, column=8, padx=8)

# --- Tabla ---
frame_tabla = tk.Frame(root)
frame_tabla.pack(fill="both", expand=True, padx=8, pady=4)

style = ttk.Style(root)
try:
    style.theme_use("clam")
except Exception:
    pass
style.configure("Treeview.Heading", background="#CAD5E2", foreground="black", font=("Arial", 10, "bold"))
style.configure("Treeview", highlightthickness=1, bd=1, relief="solid", background="white", fieldbackground="white", foreground="black")

columnas = (
    "ID Prestamo", "Cliente", "Cuota", "Modalidad", "Fecha Venc.",
    "Cantidad Prestada", "Interés a Pagar", "Fecha Pago", "Estado",
    "Días Mora", "Abono a Capital", "Interés Pagado", "ID Interno"
)


# ======= Validación / Autorrelleno del Monto =======
_monto_target_text = None  # None = libre (resumen/abono). En cuota = texto exacto p.ej. '33.333,33'.

def _set_monto_target_from_row(valores):
    global _monto_target_text
    try:
        # columnas: 6 Interés a Pagar, 11 Interés Pagado, 12 ID Interno
        interes_a_pagar_txt = str(valores[6] or "")
        interes_pagado_txt = str(valores[11] or "")
        ia = interes_a_pagar_txt.replace("$", "").replace(" ", "").strip()
        ip = interes_pagado_txt.replace("$", "").replace(" ", "").strip()
        def _to_float(s):
            if not s: return 0.0
            return float(s.replace(".","").replace(",", "."))
        restante = max(0.0, round(_to_float(ia) - _to_float(ip), 2))
        _monto_target_text = formatear_miles(restante).replace("$","").strip()
    except Exception:
        _monto_target_text = None

def _aplicar_validador_entry_igual():
    # Solo permitir vacío/placeholder o exactamente igual al objetivo (si existe objetivo)
    try:
        vcmd = (root.register(lambda P: True if (_monto_target_text is None) else (P in ('', PLACEHOLDER_TXT) or P.strip()==_monto_target_text)), '%P')
        entry_monto.configure(validate='key', validatecommand=vcmd)
    except Exception:
        pass

def _on_select_row():
    global _monto_target_text
    item = cuotas_tree.focus()
    if not item:
        return
    valores = cuotas_tree.item(item, "values")
    # Si es CUOTA (ID Interno numérico) → objetivo + autorrelleno. Si no → libre.
    try:
        int(valores[-1])  # id cuota
        _set_monto_target_from_row(valores)
        entry_monto.delete(0, tk.END)
        entry_monto.insert(0, _monto_target_text or "")
        entry_monto.config(fg="black")
    except Exception:
        _monto_target_text = None
        entry_monto.delete(0, tk.END)
        entry_monto.insert(0, PLACEHOLDER_TXT)
        entry_monto.config(fg="gray")
    _aplicar_validador_entry_igual()
cuotas_tree = ttk.Treeview(frame_tabla, columns=columnas, show="headings", height=20)
cuotas_tree.bind('<<TreeviewSelect>>', lambda e: _on_select_row())

anchos = [100, 180, 120, 140, 110, 150, 130, 110, 90, 90, 150, 130, 0]
for col, w in zip(columnas, anchos):
    cuotas_tree.heading(col, text=col)
    cuotas_tree.column(col, width=w, anchor=tk.CENTER)
cuotas_tree.column("ID Interno", width=0, stretch=False)

cuotas_tree.pack(fill="both", expand=True)

# --- Acciones ---
frame_acciones = tk.Frame(root)
frame_acciones.pack(fill="x", padx=8, pady=10)

PLACEHOLDER_TXT = "Monto en pesos"
def _on_focus_in(e):
    if entry_monto.get() == PLACEHOLDER_TXT:
        entry_monto.delete(0, tk.END)
        entry_monto.config(fg="black")
def _on_focus_out(e):
    if not entry_monto.get().strip():
        entry_monto.insert(0, PLACEHOLDER_TXT)
        entry_monto.config(fg="gray")

tk.Label(frame_acciones, text="Monto:").grid(row=0, column=1, sticky="e")
entry_monto = tk.Entry(frame_acciones, width=20, fg="gray")
_aplicar_validador_entry_igual()
entry_monto.grid(row=0, column=2, padx=6)
entry_monto.insert(0, PLACEHOLDER_TXT)
entry_monto.bind("<FocusIn>", _on_focus_in)
entry_monto.bind("<FocusOut>", _on_focus_out)

# Botones principales (acercar un poco Abono e Interés)
tk.Button(frame_acciones, text="Registrar Abono", command=registrar_abono).grid(row=0, column=3, padx=4)
tk.Button(frame_acciones, text="Registrar Interés", command=registrar_interes_pagado).grid(row=0, column=4, padx=4)

# Columna expansible para dejar un espacio después de "Registrar Interés"
frame_acciones.grid_columnconfigure(5, weight=1)

# Acciones destructivas (alineadas a la derecha)
tk.Button(frame_acciones, text="Borrar Préstamo (por ID)", command=eliminar_cliente_con_todo)\
  .grid(row=0, column=9, padx=8, sticky="e")

tk.Button(frame_acciones, text="Borrar Registros BD", command=borrar_registros_bd)\
  .grid(row=0, column=10, padx=8, sticky="e")

tk.Button(frame_acciones, text="Limpiar BD (TOTAL)", command=limpiar_bd_completa)\
  .grid(row=0, column=11, padx=8, sticky="e")

tk.Button(frame_acciones, text="Borrar Cliente + Transacciones", command=borrar_un_cliente_y_transacciones)\
  .grid(row=0, column=12, padx=8, sticky="e")

tk.Button(frame_acciones, text="Borrar TODOS Clientes + Transacciones", command=borrar_todos_clientes_y_transacciones)\
  .grid(row=0, column=13, padx=8, sticky="e")


tk.Button(frame_acciones, text="Reporte PDF por Cliente", command=on_reporte_pdf_cliente).grid(row=0, column=8, padx=8)


# ============
#  Arranque
# ============
asegurar_tabla_abonos_capital()
cargar_clientes_filtro_en_combo()
cargar_estados_filtro_en_combo()
cargar_cuotas()

root.mainloop()
