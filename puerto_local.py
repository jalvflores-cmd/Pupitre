"""Elige el puerto de la instalación local de Pupitre y lo deja anotado.

Pupitre usa el puerto 8080. Si otro programa del computador ya lo ocupa (por ejemplo un servicio de Windows),
busca uno libre (8081, 8082, …) y guarda el elegido en datos/puerto.txt, para que se mantenga en los reinicios y
para que los scripts de windows/ sepan qué dirección abrir. En Windows también actualiza el acceso directo del
escritorio y la regla del firewall cuando el puerto cambia.

Con la variable PUPITRE_PUERTO se fuerza un puerto fijo (no se busca otro).

Uso desde los scripts:  python puerto_local.py   (escribe el número del puerto elegido)
"""
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent
PUERTO_PREFERIDO = 8080
CANDIDATOS = [*range(8080, 8100), *range(8800, 8900)]


def datos_dir():
    return Path(os.environ.get("PUPITRE_DATOS", BASE / "datos"))


def archivo_puerto():
    return datos_dir() / "puerto.txt"


def puerto_guardado():
    try:
        return int(archivo_puerto().read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return None


def esta_libre(puerto):
    """True si ningún programa atiende en el puerto y Pupitre podría ocuparlo."""
    # Algo ya responde ahí (incluye servicios de Windows que usan http.sys, como los de WCF).
    for host in ("127.0.0.1", "::1"):
        try:
            with socket.create_connection((host, puerto), timeout=0.5):
                return False
        except OSError:
            pass
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):  # Windows: no compartir el puerto con otro programa
            s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        s.bind(("0.0.0.0", puerto))
        return True
    except OSError:  # ocupado o reservado por Windows (rangos excluidos de Hyper-V, etc.)
        return False
    finally:
        s.close()


def puerto_del_sistema():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(("0.0.0.0", 0))
        return s.getsockname()[1]
    finally:
        s.close()


def elegir_puerto(espera_guardado=0):
    """Devuelve el puerto a usar. Prefiere el ya guardado; si está ocupado, espera hasta `espera_guardado`
    segundos (por si es Pupitre mismo que se está cerrando) y luego busca otro libre."""
    forzado = os.environ.get("PUPITRE_PUERTO", "").strip()
    if forzado:
        return int(forzado)
    guardado = puerto_guardado()
    if guardado:
        limite = time.monotonic() + espera_guardado
        while True:
            if esta_libre(guardado):
                return guardado
            if time.monotonic() >= limite:
                break
            time.sleep(2)
    for puerto in CANDIDATOS:
        if puerto != guardado and esta_libre(puerto):
            return puerto
    return puerto_del_sistema()


def anotar_puerto(puerto):
    """Guarda el puerto y, en Windows, actualiza el acceso directo y el firewall si cambió."""
    anterior = puerto_guardado()
    datos_dir().mkdir(parents=True, exist_ok=True)
    archivo_puerto().write_text(f"{puerto}\n", encoding="utf-8")
    if sys.platform == "win32":
        _acceso_directo(puerto)
        if anterior != puerto:
            _firewall(puerto)
    return anterior


def _acceso_directo(puerto):
    escritorio = Path(os.environ.get("PUBLIC", r"C:\Users\Public")) / "Desktop"
    contenido = f"[InternetShortcut]\r\nURL=http://localhost:{puerto}/\r\n"
    destino = escritorio / "Pupitre.url"
    try:
        if not destino.exists() or destino.read_text(encoding="ascii", errors="ignore") != contenido:
            destino.write_text(contenido, encoding="ascii", newline="")
    except OSError:
        pass


def _firewall(puerto):
    try:
        subprocess.run(["netsh", "advfirewall", "firewall", "delete", "rule", "name=Pupitre"],
                       capture_output=True, check=False)
        subprocess.run(["netsh", "advfirewall", "firewall", "add", "rule", "name=Pupitre", "dir=in",
                        "action=allow", "protocol=TCP", f"localport={puerto}", "profile=any"],
                       capture_output=True, check=False)
    except OSError:
        pass


if __name__ == "__main__":
    elegido = elegir_puerto()
    anotar_puerto(elegido)
    print(elegido)
