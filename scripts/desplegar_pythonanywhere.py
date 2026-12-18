"""Despliega Mesero Digital en PythonAnywhere usando su API.

Compila Angular en este PC (PythonAnywhere no tiene Node), sube el resultado, deja configurada
la web app y la recarga. El backend se actualiza aparte con git pull desde una consola de
PythonAnywhere (ver README, sección "Demo en vivo").

Uso, desde la raíz del repositorio:
    python scripts/desplegar_pythonanywhere.py                 # todo: frontend + configuración + recarga
    python scripts/desplegar_pythonanywhere.py --solo-frontend # solo cambió Angular

Variables de entorno necesarias:
    PA_USERNAME   usuario de PythonAnywhere
    PA_HOST       www.pythonanywhere.com (o eu.pythonanywhere.com)
    PA_API_TOKEN  token de la API (Account > API Token). Nunca se imprime.

Solo usa la librería estándar de Python.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import uuid
from collections import deque
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

RAIZ = Path(__file__).resolve().parent.parent
FRONTEND = RAIZ / "frontend"
DIST_LOCAL = FRONTEND / "dist" / "frontend" / "browser"
PYTHON_VERSION = "python313"

# La API permite 40 peticiones por minuto en cada endpoint; se deja un pequeño margen.
LIMITE_POR_MINUTO = 38


class ErrorDespliegue(Exception):
    """Error con un mensaje pensado para leerlo, sin traceback."""


# ---------------------------------------------------------------------------
# Mensajes
# ---------------------------------------------------------------------------

def paso(texto):
    print(f"\n==> {texto}", flush=True)


def info(texto):
    print(f"    {texto}", flush=True)


# ---------------------------------------------------------------------------
# Cliente de la API
# ---------------------------------------------------------------------------

class PythonAnywhere:
    def __init__(self, usuario, host, token):
        self.usuario = usuario
        self.base = f"https://{host}/api/v0/user/{quote(usuario)}/"
        self._token = token  # solo va en la cabecera Authorization, nunca a la consola
        self._llamadas = {}  # endpoint -> horas de las últimas peticiones

    def _esperar_turno(self, endpoint):
        """Respeta el límite de peticiones por minuto de cada endpoint."""
        historial = self._llamadas.setdefault(endpoint, deque())
        ahora = time.monotonic()
        while historial and ahora - historial[0] > 60:
            historial.popleft()
        if len(historial) >= LIMITE_POR_MINUTO:
            espera = 60 - (ahora - historial[0]) + 0.5
            info(f"(límite de la API: esperando {espera:.0f} s)")
            time.sleep(espera)
        historial.append(time.monotonic())

    def pedir(self, metodo, ruta, *, datos=None, archivo=None, endpoint=None, aceptar=()):
        """Hace una petición y devuelve (código, cuerpo). Lanza ErrorDespliegue si falla.

        datos: dict que se manda como formulario. archivo: bytes que se suben como multipart "content".
        aceptar: códigos de error que no se consideran fallo (por ejemplo 404 al buscar algo).
        """
        url = self.base + ruta
        cabeceras = {"Authorization": f"Token {self._token}", "User-Agent": "mesero-digital-deploy"}
        cuerpo = None
        if archivo is not None:
            limite = uuid.uuid4().hex
            cuerpo = (
                f"--{limite}\r\n"
                'Content-Disposition: form-data; name="content"; filename="archivo"\r\n'
                "Content-Type: application/octet-stream\r\n\r\n"
            ).encode() + archivo + f"\r\n--{limite}--\r\n".encode()
            cabeceras["Content-Type"] = f"multipart/form-data; boundary={limite}"
        elif datos is not None:
            cuerpo = urlencode(datos).encode()
            cabeceras["Content-Type"] = "application/x-www-form-urlencoded"

        for intento in range(4):
            self._esperar_turno(endpoint or ruta.split("/")[0])
            try:
                with urlopen(Request(url, data=cuerpo, headers=cabeceras, method=metodo), timeout=60) as r:
                    return r.status, r.read()
            except HTTPError as e:
                texto = e.read()
                if e.code in aceptar:
                    return e.code, texto
                if e.code == 429 and intento < 3:
                    espera = int(e.headers.get("Retry-After") or 30)
                    info(f"(la API pidió esperar: {espera} s)")
                    time.sleep(espera)
                    continue
                raise ErrorDespliegue(self._explicar(e.code, metodo, ruta, texto)) from None
            except URLError as e:
                if intento < 3:
                    time.sleep(3)
                    continue
                raise ErrorDespliegue(f"No pude conectar con {url.split('/api/')[0]}: {e.reason}") from None
        raise ErrorDespliegue(f"La API siguió rechazando {metodo} {ruta} por exceso de peticiones.")

    @staticmethod
    def _explicar(codigo, metodo, ruta, texto):
        detalle = texto.decode("utf-8", "replace").strip()[:400]
        pistas = {
            401: "El token no es válido. Revisa PA_API_TOKEN (Account > API Token).",
            403: "El token no tiene permiso para esto, o PA_USERNAME no es el dueño del token.",
            404: "No existe. Revisa PA_USERNAME y PA_HOST (www. o eu.).",
        }
        mensaje = f"La API respondió {codigo} a {metodo} {ruta}."
        if codigo in pistas:
            mensaje += f"\n    {pistas[codigo]}"
        if detalle:
            mensaje += f"\n    Respuesta: {detalle}"
        return mensaje

    def json(self, metodo, ruta, **kwargs):
        _, cuerpo = self.pedir(metodo, ruta, **kwargs)
        return json.loads(cuerpo) if cuerpo else None

    # ---- Archivos ----
    def existe(self, ruta_absoluta):
        codigo, _ = self.pedir("GET", "files/path" + quote(ruta_absoluta), endpoint="files", aceptar=(404,))
        return codigo != 404

    def subir(self, ruta_absoluta, contenido):
        self.pedir("POST", "files/path" + quote(ruta_absoluta), archivo=contenido, endpoint="files")

    def borrar(self, ruta_absoluta):
        self.pedir("DELETE", "files/path" + quote(ruta_absoluta), endpoint="files", aceptar=(404,))

    def arbol(self, carpeta):
        """Lista de rutas de archivos bajo la carpeta (las carpetas terminan en / y se omiten)."""
        codigo, cuerpo = self.pedir(
            "GET", "files/tree/?" + urlencode({"path": carpeta.rstrip("/") + "/"}),
            endpoint="tree", aceptar=(400, 404),
        )
        if codigo in (400, 404):
            return []  # la carpeta todavía no existe
        return [r for r in json.loads(cuerpo) if not r.endswith("/")]


# ---------------------------------------------------------------------------
# Pasos
# ---------------------------------------------------------------------------

def leer_variables():
    faltan = [v for v in ("PA_USERNAME", "PA_HOST", "PA_API_TOKEN") if not os.environ.get(v)]
    if faltan:
        raise ErrorDespliegue(
            "Faltan variables de entorno: " + ", ".join(faltan) + ".\n"
            "    Defínelas en Windows (Configuración > Variables de entorno) y abre una terminal nueva."
        )
    host = os.environ["PA_HOST"].strip().removeprefix("https://").rstrip("/")
    return os.environ["PA_USERNAME"].strip(), host, os.environ["PA_API_TOKEN"].strip()


def compilar_frontend():
    paso("1. Compilando el frontend de Angular (npm run build)")
    npm = shutil.which("npm")
    if not npm:
        raise ErrorDespliegue("No encuentro npm. Instala Node 22 o superior.")
    resultado = subprocess.run([npm, "run", "build"], cwd=FRONTEND)
    if resultado.returncode != 0:
        raise ErrorDespliegue("El build de Angular falló. Revisa el error de arriba.")
    if not (DIST_LOCAL / "index.html").exists():
        raise ErrorDespliegue(f"El build terminó pero no encuentro {DIST_LOCAL / 'index.html'}.")


def revisar_proyecto(pa, carpeta_proyecto):
    paso("2. Revisando que el proyecto ya esté clonado en PythonAnywhere")
    if not pa.existe(f"{carpeta_proyecto}/backend/manage.py"):
        raise ErrorDespliegue(
            f"No encuentro {carpeta_proyecto}/backend/manage.py en PythonAnywhere.\n"
            "    Haz primero la configuración inicial en una consola Bash (README, sección \"Demo en vivo\")."
        )
    info("Proyecto encontrado.")


def subir_frontend(pa, carpeta_remota):
    paso(f"3. Subiendo el frontend a {carpeta_remota}")
    locales = sorted(p for p in DIST_LOCAL.rglob("*") if p.is_file())
    relativas = {p.relative_to(DIST_LOCAL).as_posix(): p for p in locales}
    # index.html va al final: así nunca apunta a bundles que todavía no se han subido
    orden = sorted(relativas, key=lambda r: r == "index.html")
    for i, rel in enumerate(orden, 1):
        info(f"[{i}/{len(orden)}] {rel}")
        pa.subir(f"{carpeta_remota}/{rel}", relativas[rel].read_bytes())

    # El árbol remoto se pasa a rutas relativas a la carpeta del build, sea que la API las
    # devuelva absolutas o relativas. Solo se borra lo que quedó dentro y ya no existe en local.
    prefijo = carpeta_remota + "/"
    remotas = set()
    for ruta in pa.arbol(carpeta_remota):
        if ruta.startswith(prefijo):
            remotas.add(ruta[len(prefijo):])
        elif not ruta.startswith("/"):
            remotas.add(ruta)
    viejos = sorted(r for r in remotas if r and r not in relativas)
    if viejos:
        info(f"Borrando {len(viejos)} archivo(s) de compilaciones anteriores:")
        for rel in viejos:
            info(f"  - {rel}")
            pa.borrar(prefijo + rel)
    else:
        info("No hay archivos viejos que borrar.")


def configurar_webapp(pa, dominio, carpeta_proyecto):
    backend = f"{carpeta_proyecto}/backend"
    ruta_webapp = f"webapps/{dominio}/"

    paso(f"4. Configurando la web app {dominio}")
    existentes = [w.get("domain_name") for w in pa.json("GET", "webapps/") or []]
    if dominio not in existentes:
        if existentes:
            raise ErrorDespliegue(
                f"Ya tienes otra web app ({', '.join(existentes)}) y el plan gratis permite solo una.\n"
                "    Bórrala desde la pestaña Web de PythonAnywhere o despliega en ese dominio."
            )
        info("Creando la web app (Python 3.13, configuración manual)...")
        pa.json("POST", "webapps/", datos={"domain_name": dominio, "python_version": PYTHON_VERSION})
    else:
        info("La web app ya existe.")

    info("Virtualenv y carpeta del código...")
    pa.json("PATCH", ruta_webapp, datos={"source_directory": backend, "virtualenv_path": f"{backend}/venv"})

    try:
        pa.json("PATCH", ruta_webapp, datos={"force_https": "true"})
        info("HTTPS forzado activado.")
    except ErrorDespliegue as e:
        info(f"No se pudo forzar HTTPS por la API (actívalo en la pestaña Web si quieres): {e}")

    info("Archivos estáticos /static/ ...")
    estaticos = f"{backend}/staticfiles"
    mapeos = pa.json("GET", f"{ruta_webapp}static_files/") or []
    actual = next((m for m in mapeos if m.get("url") in ("/static/", "/static")), None)
    if actual is None:
        pa.json("POST", f"{ruta_webapp}static_files/", datos={"url": "/static/", "path": estaticos})
    elif actual.get("path") != estaticos:
        pa.json("PATCH", f"{ruta_webapp}static_files/{actual['id']}/", datos={"url": "/static/", "path": estaticos})

    paso("5. Escribiendo el archivo WSGI")
    wsgi = f"/var/www/{dominio.replace('.', '_')}_wsgi.py"
    contenido = f'''# Generado por scripts/desplegar_pythonanywhere.py
import os
import sys

ruta = "{backend}"
if ruta not in sys.path:
    sys.path.insert(0, ruta)

# Los demás ajustes (SECRET_KEY, DEBUG, ALLOWED_HOSTS...) salen de {backend}/.env
os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"

from django.core.wsgi import get_wsgi_application  # noqa: E402

application = get_wsgi_application()
'''
    try:
        pa.subir(wsgi, contenido.encode())
        info(f"Listo: {wsgi}")
    except ErrorDespliegue as e:
        raise ErrorDespliegue(
            f"No pude escribir {wsgi} con la API.\n    {e}\n"
            "    Ábrelo desde la pestaña Web (enlace 'WSGI configuration file'), reemplaza todo por esto y guarda:\n\n"
            + contenido
        ) from None


def recargar(pa, dominio, numero):
    paso(f"{numero}. Recargando la web app")
    pa.pedir("POST", f"webapps/{dominio}/reload/", endpoint="reload")
    info("Recargada.")


def main():
    parser = argparse.ArgumentParser(description="Despliega Mesero Digital en PythonAnywhere.")
    parser.add_argument(
        "--solo-frontend", action="store_true",
        help="Solo compila y sube Angular y recarga (sin tocar la configuración de la web app).",
    )
    args = parser.parse_args()

    usuario, host, token = leer_variables()
    dominio = f"{usuario.lower()}.pythonanywhere.com"
    carpeta_proyecto = f"/home/{usuario}/mesero-digital"
    pa = PythonAnywhere(usuario, host, token)
    print(f"Desplegando en https://{dominio}" + (" (solo frontend)" if args.solo_frontend else ""))

    compilar_frontend()
    revisar_proyecto(pa, carpeta_proyecto)
    subir_frontend(pa, f"{carpeta_proyecto}/frontend/dist/frontend/browser")
    if args.solo_frontend:
        recargar(pa, dominio, 4)
    else:
        configurar_webapp(pa, dominio, carpeta_proyecto)
        recargar(pa, dominio, 6)

    print(f"\nListo. Abre https://{dominio}")


if __name__ == "__main__":
    # Para que las tildes se vean bien también en terminales de Windows que no usan UTF-8
    for flujo in (sys.stdout, sys.stderr):
        flujo.reconfigure(encoding="utf-8", errors="replace")
    try:
        main()
    except ErrorDespliegue as e:
        print(f"\nERROR: {e}", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        print("\nCancelado.", file=sys.stderr)
        sys.exit(130)
