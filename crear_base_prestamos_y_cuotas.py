import sqlite3
from common_paths import get_db_path

# Conexión a la misma base de datos
conexion = sqlite3.connect(get_db_path())
cursor = conexion.cursor()

# Tabla de préstamos (resumen general)
cursor.execute('''
    CREATE TABLE IF NOT EXISTS prestamos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        cod_cli TEXT NOT NULL,
        fecha_credito TEXT,
        importe_credito REAL,
        modalidad TEXT,
        tasa_interes REAL,
        num_cuotas INTEGER
    )
''')

# Tabla de cuotas (cada cuota a pagar)
cursor.execute('''
    CREATE TABLE IF NOT EXISTS cuotas (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        id_prestamo INTEGER,
        cod_cli TEXT,
        nombre_cliente TEXT,
        modalidad TEXT,
        cuota_numero INTEGER,
        fecha_vencimiento TEXT,
        interes_a_pagar REAL,
        fecha_pago TEXT,
        estado TEXT,
        dias_mora INTEGER,
        abono_capital REAL,
        FOREIGN KEY (id_prestamo) REFERENCES prestamos(id)
    )
''')

conexion.commit()
conexion.close()

print("✅ Tablas 'prestamos' y 'cuotas' creadas correctamente.")
