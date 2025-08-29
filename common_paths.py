
import os, sys

APP_NAME = "AppPrestamos"

def appdata_dir():
    if sys.platform.startswith("win"):
        base = os.environ.get("APPDATA", os.path.expanduser("~"))
    else:
        base = os.path.join(os.path.expanduser("~"), ".local", "share")
    path = os.path.join(base, APP_NAME)
    os.makedirs(path, exist_ok=True)
    return path

def get_db_path():
    exe_dir = os.path.dirname(sys.executable if getattr(sys, "frozen", False) else os.path.abspath(__file__))
    legacy = os.path.join(exe_dir, "basedatos.db")
    if os.path.exists(legacy):
        return legacy
    return os.path.join(appdata_dir(), "basedatos.db")
