
import tkinter as tk
from tkinter import messagebox, simpledialog
import subprocess
import sys
import os

PASSWORD = "admin"

# Scripts .py (solo para modo desarrollo)
SCRIPT_CLIENTES = "formulario_clientes.py"
SCRIPT_PRESTAMOS = "formulario_prestamos.py"
SCRIPT_GESTOR = "gestor_cuotas.py"

# --------------------------------------------------
#   Despacho por línea de comandos (1 solo .exe)
#   Cuando se ejecuta con --run-xxx levanta ese módulo
# --------------------------------------------------
def _dispatch_cli():
    if "--run-clientes" in sys.argv:
        import formulario_clientes  # abre su ventana
        return True
    if "--run-prestamos" in sys.argv:
        import formulario_prestamos  # abre su ventana
        return True
    if "--run-gestor" in sys.argv:
        import gestor_cuotas  # abre su ventana
        return True
    return False

def pedir_contrasena():
    pwd = simpledialog.askstring("Acceso", "Ingresa la contraseña:", show="*")
    return pwd == PASSWORD

def ruta_base():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))

def lanzar_form(flag_cli, script_py):
    base = ruta_base()

    # Si está congelado (PyInstaller): relanza el mismo exe con la bandera
    if getattr(sys, "frozen", False):
        try:
            subprocess.Popen([sys.executable, flag_cli], cwd=base, shell=False)
            return
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo abrir el formulario.\n\n{e}")
            return

    # Modo desarrollo: abrir el .py
    script_path = os.path.join(base, script_py)
    if not os.path.exists(script_path):
        messagebox.showerror("No encontrado", f"No se encontró:\n{script_path}")
        return
    try:
        subprocess.Popen([sys.executable, script_path], cwd=base, shell=False)
    except Exception as e:
        messagebox.showerror("Error", f"No se pudo abrir {script_py}.\n\n{e}")

def abrir_clientes():
    if not pedir_contrasena():
        messagebox.showerror("Acceso denegado", "Contraseña incorrecta.")
        return
    lanzar_form("--run-clientes", SCRIPT_CLIENTES)

def abrir_prestamos():
    if not pedir_contrasena():
        messagebox.showerror("Acceso denegado", "Contraseña incorrecta.")
        return
    lanzar_form("--run-prestamos", SCRIPT_PRESTAMOS)

def abrir_gestor():
    if not pedir_contrasena():
        messagebox.showerror("Acceso denegado", "Contraseña incorrecta.")
        return
    lanzar_form("--run-gestor", SCRIPT_GESTOR)

def centrar(ventana, w=420, h=220):
    ventana.update_idletasks()
    sw = ventana.winfo_screenwidth()
    sh = ventana.winfo_screenheight()
    x = (sw // 2) - (w // 2)
    y = (sh // 2) - (h // 2) - 40
    ventana.geometry(f"{w}x{h}+{x}+{y}")

if _dispatch_cli():
    # Si venimos con bandera --run-xxx, ya se importó el módulo y se queda allí.
    # Evitamos crear el panel principal.
    sys.exit(0)

# -----------------------------
# UI Panel Principal
# -----------------------------
root = tk.Tk()
root.title("App de Préstamos")
root.resizable(False, False)
centrar(root, 420, 220)

frame = tk.Frame(root, padx=20, pady=8)
frame.pack(fill="both", expand=True)

titulo = tk.Label(frame, text="Préstamos", font=("Arial", 16, "bold"))
titulo.pack(pady=(0, 16))

btn_clientes = tk.Button(frame, text="CLIENTES", width=20, height=2, bg="yellow" ,command=abrir_clientes)
btn_clientes.pack(pady=6)

btn_prestamos = tk.Button(frame, text="CREAR PRÉSTAMO", width=20, height=2, bg="blue", command=abrir_prestamos)
btn_prestamos.pack(pady=6)

btn_gestor = tk.Button(frame, text="GESTOR DE CUOTAS", width=20, height=2, bg="red", command=abrir_gestor)
btn_gestor.pack(pady=6)

root.mainloop()
