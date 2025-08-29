import tkinter as tk
from tkinter import ttk, messagebox
import sqlite3
from common_paths import get_db_path
from datetime import datetime
from dateutil.relativedelta import relativedelta  # para sumar meses/quincenas

# Función para obtener clientes (código y nombre)
def obtener_clientes():
    with sqlite3.connect(get_db_path()) as conexion:
        cursor = conexion.cursor()
        cursor.execute("SELECT codigo, nombre FROM clientes")
        datos = cursor.fetchall()
    return datos

# Actualiza el estado del botón "Ver Info Cliente"
def actualizar_estado_boton_info(*args):
    valor = cliente_var.get()
    if valor.strip():
        btn_info_cliente.config(state="normal")
    else:
        btn_info_cliente.config(state="disabled")

# Función para mostrar info completa del cliente seleccionado
def mostrar_info_cliente():
    cod_cli = cliente_var.get().split(" - ")[0]
    if not cod_cli:
        messagebox.showwarning("Error", "Seleccione un cliente primero.")
        return
    with sqlite3.connect(get_db_path()) as conexion:
        cursor = conexion.cursor()
        cursor.execute("SELECT codigo, nombre, identificacion, direccion, telefono FROM clientes WHERE codigo = ?", (cod_cli,))
        cliente = cursor.fetchone()

    if cliente:
        ventana_info = tk.Toplevel()
        ventana_info.title("Información del Cliente")
        ventana_info.geometry("360x180")
        ventana_info.resizable(False, False)
        ventana_info.grab_set()  # Modal

        etiquetas = ["Código:", "Nombre:", "Identificación:", "Dirección:", "Teléfono:"]
        for i, texto in enumerate(etiquetas):
            tk.Label(ventana_info, text=texto, font=("Arial", 10, "bold")).grid(row=i, column=0, sticky="e", padx=10, pady=5)
            tk.Label(ventana_info, text=cliente[i], font=("Arial", 10), wraplength=200, justify="left").grid(row=i, column=1, sticky="w", padx=10, pady=5)
    else:
        messagebox.showerror("Error", "No se encontró información del cliente.")

# Formatear valor a peso colombiano con $ y separador de miles (puntos)
def formato_pesos(valor):
    try:
        valor_float = float(valor.replace("$", "").replace(".", "").replace(",", "."))
        return "$ {:,.0f}".format(valor_float).replace(",", ".")
    except:
        return valor

# Limpiar formato al editar capital
def limpiar_formato_capital(event):
    texto = entry_capital.get()
    texto_sin_formato = texto.replace("$", "").replace(".", "").replace(" ", "")
    entry_capital.delete(0, tk.END)
    entry_capital.insert(0, texto_sin_formato)

# Al salir de edición, aplicar formato
def aplicar_formato_capital(event):
    texto = entry_capital.get()
    if texto.strip() == "":
        return
    texto_formateado = formato_pesos(texto)
    entry_capital.delete(0, tk.END)
    entry_capital.insert(0, texto_formateado)

# Guardar préstamo y generar cuotas
def guardar_prestamo():
    cod_cli = cliente_var.get()
    if not cod_cli:
        messagebox.showwarning("Error", "Seleccione un cliente.")
        return
    cod_cli = cod_cli.split(" - ")[0]

    capital = entry_capital.get().replace("$", "").replace(".", "").replace(" ", "")
    modalidad = modalidad_var.get()
    tasa = tasa_var.get()
    num_cuotas = cuotas_var.get()
    fecha_prestamo = entry_fecha.get()

    # Validar campos
    try:
        capital = float(capital)
        if capital <= 0:
            raise ValueError
    except:
        messagebox.showwarning("Error", "Capital inválido.")
        return
    try:
        tasa = float(tasa)
        if tasa <= 0:
            raise ValueError
    except:
        messagebox.showwarning("Error", "Tasa inválida.")
        return
    try:
        num_cuotas = int(num_cuotas)
        if num_cuotas <= 0:
            raise ValueError
    except:
        messagebox.showwarning("Error", "Número de cuotas inválido.")
        return
    try:
        fecha_dt = datetime.strptime(fecha_prestamo, "%Y-%m-%d")
    except:
        messagebox.showwarning("Error", "Fecha inválida. Use formato YYYY-MM-DD.")
        return

    try:
        with sqlite3.connect(get_db_path()) as conexion:
            cursor = conexion.cursor()
            cursor.execute('''
                INSERT INTO prestamos (cod_cli, fecha_credito, importe_credito, modalidad, tasa_interes, num_cuotas)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', (cod_cli, fecha_prestamo, capital, modalidad, tasa, num_cuotas))
            id_prestamo = cursor.lastrowid

            cursor.execute("SELECT nombre FROM clientes WHERE codigo = ?", (cod_cli,))
            resultado = cursor.fetchone()
            nombre_cliente = resultado[0] if resultado else "Desconocido"

            interes_mensual = tasa / 100  # Tasa mensual
            monto_cuota_capital = capital / num_cuotas

            for i in range(1, num_cuotas + 1):
                if modalidad == "Mensual":
                    fecha_venc = fecha_dt + relativedelta(months=i)
                else:
                    fecha_venc = fecha_dt + relativedelta(days=15*i)

                interes_cuota = monto_cuota_capital * interes_mensual
                estado = "PENDIENTE"
                dias_mora = 0
                abono_capital = 0.0

                cursor.execute('''
                    INSERT INTO cuotas (id_prestamo, cod_cli, nombre_cliente, modalidad, cuota_numero, fecha_vencimiento, interes_a_pagar, fecha_pago, estado, dias_mora, abono_capital, interes_pagado)
                    VALUES (?, ?, ?, ?, ?, ?, ?, NULL, ?, ?, ?, 0)
                ''', (id_prestamo, cod_cli, nombre_cliente, modalidad, i, fecha_venc.strftime("%Y-%m-%d"), interes_cuota, estado, dias_mora, abono_capital))

            conexion.commit()

        messagebox.showinfo("Éxito", f"Préstamo guardado con {num_cuotas} cuotas.")
        limpiar_campos()

    except Exception as e:
        messagebox.showerror("Error", f"No se pudo guardar el préstamo: {e}")

def limpiar_campos():
    cliente_combo.set('')
    entry_capital.delete(0, tk.END)
    modalidad_var.set('Mensual')
    tasa_var.set('8')
    cuotas_var.set('1')
    entry_fecha.delete(0, tk.END)
    entry_fecha.insert(0, datetime.today().strftime("%Y-%m-%d"))
    btn_info_cliente.config(state="disabled")

# Crear ventana principal
ventana = tk.Tk()
ventana.title("Formulario de Préstamos")
ventana.geometry("480x370")
ventana.configure(bg="#ffffff")
ventana.resizable(False, False)

# Frame para cliente + botón a la izquierda con padding
frame_cliente = tk.Frame(ventana, bg="#f0f4f7")
frame_cliente.grid(row=0, column=0, columnspan=3, sticky="w", padx=10, pady=12)

tk.Label(frame_cliente, text="Cliente:", font=("Arial", 11, "bold"), bg="#f0f4f7").grid(row=0, column=0, sticky="w")

cliente_var = tk.StringVar()
clientes = obtener_clientes()
clientes_str = [f"{c[0]} - {c[1]}" for c in clientes]
cliente_combo = ttk.Combobox(frame_cliente, textvariable=cliente_var, values=clientes_str, font=("Arial", 10), state="readonly", width=25)
cliente_combo.grid(row=0, column=1, padx=(5, 10), sticky="w")
cliente_combo.set('')

btn_info_cliente = tk.Button(frame_cliente, text="Ver Info Cliente", font=("Arial", 10, "bold"),
                            bg="#0052cc", fg="white", activebackground="#003d99",
                            relief="raised", bd=2, command=mostrar_info_cliente, state="disabled")
btn_info_cliente.grid(row=0, column=2, sticky="w")

cliente_var.trace_add("write", actualizar_estado_boton_info)

# Capital prestado
tk.Label(ventana, text="Capital prestado:", font=("Arial", 11, "bold"), bg="#f0f4f7").grid(row=1, column=0, padx=10, pady=10, sticky="e")
entry_capital = tk.Entry(ventana, font=("Arial", 11), justify="right")
entry_capital.grid(row=1, column=1, padx=10, pady=10, sticky="w")
entry_capital.bind("<FocusIn>", limpiar_formato_capital)
entry_capital.bind("<FocusOut>", aplicar_formato_capital)

# Modalidad pago
tk.Label(ventana, text="Modalidad de pago:", font=("Arial", 11, "bold"), bg="#f0f4f7").grid(row=2, column=0, padx=10, pady=10, sticky="e")
modalidad_var = tk.StringVar(value="Mensual")
modalidad_combo = ttk.Combobox(ventana, textvariable=modalidad_var, values=["Mensual", "Quincenal"], font=("Arial", 10), state="readonly", width=13)
modalidad_combo.grid(row=2, column=1, padx=10, pady=10, sticky="w")

# Tasa de interés
tk.Label(ventana, text="Tasa de interés (%):", font=("Arial", 11, "bold"), bg="#f0f4f7").grid(row=3, column=0, padx=10, pady=10, sticky="e")
tasa_var = tk.StringVar(value="8")
tasa_combo = ttk.Combobox(ventana, textvariable=tasa_var, values=["8", "9", "10"], font=("Arial", 10), state="readonly", width=13)
tasa_combo.grid(row=3, column=1, padx=10, pady=10, sticky="w")

# Número de cuotas
tk.Label(ventana, text="Número de cuotas:", font=("Arial", 11, "bold"), bg="#f0f4f7").grid(row=4, column=0, padx=10, pady=10, sticky="e")
cuotas_var = tk.StringVar(value="1")
cuotas_combo = ttk.Combobox(ventana, textvariable=cuotas_var, values=[str(i) for i in range(1, 25)], font=("Arial", 10), state="readonly", width=13)
cuotas_combo.grid(row=4, column=1, padx=10, pady=10, sticky="w")

# Fecha del préstamo
tk.Label(ventana, text="Fecha del préstamo (YYYY-MM-DD):", font=("Arial", 11, "bold"), bg="#f0f4f7").grid(row=5, column=0, padx=10, pady=10, sticky="e")
entry_fecha = tk.Entry(ventana, font=("Arial", 11))
entry_fecha.grid(row=5, column=1, padx=10, pady=10, sticky="w")
entry_fecha.insert(0, datetime.today().strftime("%Y-%m-%d"))

# Botón guardar préstamo
btn_guardar = tk.Button(ventana, text="Guardar Préstamo", font=("Arial", 12, "bold"),
                        bg="#007acc", fg="white", activebackground="#005f99",
                        relief="raised", bd=3, command=guardar_prestamo)
btn_guardar.grid(row=6, column=0, columnspan=3, pady=25, ipadx=10, ipady=5)

ventana.mainloop()
