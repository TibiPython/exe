import sqlite3
from common_paths import get_db_path

# Conexión o creación de la base de datos
conexion = sqlite3.connect(get_db_path())
cursor = conexion.cursor()

# Crear tabla de clientes
cursor.execute('''
    CREATE TABLE IF NOT EXISTS clientes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        codigo TEXT NOT NULL,
        nombre TEXT NOT NULL,
        identificacion TEXT,
        direccion TEXT,
        telefono TEXT
    )
''')

# Guardar y cerrar
conexion.commit()
conexion.close()

print("✅ Base de datos y tabla 'clientes' creadas correctamente.")
