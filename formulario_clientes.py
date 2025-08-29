import tkinter as tk
from tkinter import messagebox, font
import sqlite3
from common_paths import get_db_path
import re

def obtener_siguiente_codigo():
    conexion = sqlite3.connect(get_db_path())
    cursor = conexion.cursor()
    cursor.execute("SELECT MAX(CAST(codigo AS INTEGER)) FROM clientes")
    resultado = cursor.fetchone()
    conexion.close()
    if resultado and resultado[0]:
        return str(int(resultado[0]) + 1).zfill(3)  # Ejemplo: 001, 002, 003 ...
    else:
        return "001"

def validar_nombre(event=None):
    valor = entry_nombre.get()
    # Solo letras y espacios
    if not re.fullmatch(r"[A-Za-zÁÉÍÓÚáéíóúÑñ\s]*", valor):
        messagebox.showwarning("Validación", "El nombre solo puede contener letras y espacios.")
        entry_nombre.delete(len(valor)-1, tk.END)

def validar_entero(event=None, widget=None):
    valor = widget.get()
    if valor and not valor.isdigit():
        messagebox.showwarning("Validación", "Solo se permiten números enteros.")
        widget.delete(len(valor)-1, tk.END)

def guardar_cliente():
    codigo = codigo_var.get()
    nombre = entry_nombre.get().strip()
    identificacion = entry_identificacion.get().strip()
    direccion = entry_direccion.get().strip()
    telefono = entry_telefono.get().strip()

    if not nombre:
        messagebox.showwarning("Datos incompletos", "Debe ingresar el nombre.")
        return
    if not identificacion:
        messagebox.showwarning("Datos incompletos", "Debe ingresar la identificación.")
        return
    if not telefono:
        messagebox.showwarning("Datos incompletos", "Debe ingresar el teléfono.")
        return

    conexion = sqlite3.connect(get_db_path())
    cursor = conexion.cursor()
    try:
        cursor.execute("""
            INSERT INTO clientes (codigo, nombre, identificacion, direccion, telefono)
            VALUES (?, ?, ?, ?, ?)
        """, (codigo, nombre, identificacion, direccion, telefono))
        conexion.commit()
        messagebox.showinfo("Éxito", f"Cliente {nombre} agregado con código {codigo}.")
        limpiar_campos()
    except sqlite3.IntegrityError:
        messagebox.showerror("Error", "El código ya existe. Intenta con otro.")
    finally:
        conexion.close()

def limpiar_campos():
    codigo_var.set(obtener_siguiente_codigo())
    entry_nombre.delete(0, tk.END)
    entry_identificacion.delete(0, tk.END)
    entry_direccion.delete(0, tk.END)
    entry_telefono.delete(0, tk.END)

# Configuración ventana
ventana = tk.Tk()
ventana.title("Registro de Clientes")
ventana.geometry("370x250")
ventana.config(bg="#f0f4f7")

# Fuente y estilos
fuente_label = font.Font(family="Helvetica", size=10, weight="bold")
fuente_entry = font.Font(family="Helvetica", size=10)

# Etiquetas y entradas
tk.Label(ventana, text="Código (3 dígitos):", bg="#f0f4f7", font=fuente_label).grid(row=0, column=0, padx=15, pady=10, sticky="e")
codigo_var = tk.StringVar(value=obtener_siguiente_codigo())
entry_codigo = tk.Entry(ventana, textvariable=codigo_var, font=fuente_entry, state="readonly", justify="center", disabledbackground="#d9d9d9")
entry_codigo.grid(row=0, column=1, padx=15, pady=10, sticky="w")

tk.Label(ventana, text="Nombre:", bg="#f0f4f7", font=fuente_label).grid(row=1, column=0, padx=15, pady=5, sticky="e")
entry_nombre = tk.Entry(ventana, font=fuente_entry)
entry_nombre.grid(row=1, column=1, padx=15, pady=5, sticky="w")
entry_nombre.bind("<KeyRelease>", validar_nombre)

tk.Label(ventana, text="Identificación:", bg="#f0f4f7", font=fuente_label).grid(row=2, column=0, padx=15, pady=5, sticky="e")
entry_identificacion = tk.Entry(ventana, font=fuente_entry)
entry_identificacion.grid(row=2, column=1, padx=15, pady=5, sticky="w")
entry_identificacion.bind("<KeyRelease>", lambda e: validar_entero(widget=entry_identificacion))

tk.Label(ventana, text="Dirección:", bg="#f0f4f7", font=fuente_label).grid(row=3, column=0, padx=15, pady=5, sticky="e")
entry_direccion = tk.Entry(ventana, font=fuente_entry)
entry_direccion.grid(row=3, column=1, padx=15, pady=5, sticky="w")

tk.Label(ventana, text="Teléfono:", bg="#f0f4f7", font=fuente_label).grid(row=4, column=0, padx=15, pady=5, sticky="e")
entry_telefono = tk.Entry(ventana, font=fuente_entry)
entry_telefono.grid(row=4, column=1, padx=15, pady=5, sticky="w")
entry_telefono.bind("<KeyRelease>", lambda e: validar_entero(widget=entry_telefono))

# Botón guardar
btn_guardar = tk.Button(ventana, text="Guardar Cliente", font=fuente_label, bg="#4a90e2", fg="white", relief="raised", bd=2, command=guardar_cliente)
btn_guardar.grid(row=5, column=0, columnspan=2, pady=20, ipadx=10)

ventana.mainloop()
