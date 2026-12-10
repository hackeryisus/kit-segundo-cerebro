"""Actualiza los archivos de fábrica de Mi Asistente sin tocar lo del dueño.

Sin --aplicar solo muestra el plan: no toca la carpeta del dueño (solo deja la
versión nueva descomprimida en .trabajo/). Con --aplicar, respalda cada
archivo que reemplaza y deja aparte la versión nueva de lo que el dueño editó.
Solo usa la biblioteca estándar de Python 3.9+.

    python3 actualizar.py --kit "<carpeta de Mi Asistente>" --descargar
    python3 actualizar.py --kit "<carpeta>" --nueva "<ZIP o carpeta de la versión nueva>"
    python3 actualizar.py --kit "<carpeta>" --nueva "<...>" --aplicar

Código de salida: 0 bien · 2 no se pudo (nada se cambió, o se dice qué sí).
"""
import argparse
import datetime
import hashlib
import json
import os
import shutil
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath

URL = "https://github.com/hackeryisus/kit-segundo-cerebro/archive/refs/heads/main.zip"
MANIFEST = "Habilidades/actualizar/fabrica.json"
DESCARGA_MAX = 200 * 1024 * 1024


class Falla(Exception):
    pass


def huella(data):
    return hashlib.sha256(data).hexdigest()[:16]


def ruta_segura(texto):
    p = PurePosixPath(texto)
    if p.is_absolute() or not p.parts or any(x in ("..", "", ".") for x in p.parts) \
            or "\\" in texto or ":" in texto:
        raise Falla(f"la lista de fábrica trae una ruta inválida: {texto!r}")
    return p


def es_kit(raiz):
    reglas = [raiz / n for n in ("AGENTS.md", "CLAUDE.md") if (raiz / n).is_file()]
    return (raiz / "Habilidades").is_dir() and bool(reglas)


def carpeta_de_trabajo(kit):
    base = kit / ".trabajo"
    hoy = datetime.date.today().isoformat()
    n = 1
    while True:
        d = base / (f"actualizacion-{hoy}" + (f"-{n}" if n > 1 else ""))
        if not d.exists():
            return d
        n += 1


def descargar(destino):
    destino.parent.mkdir(parents=True, exist_ok=True)
    try:
        with urllib.request.urlopen(URL, timeout=60) as r, open(destino, "wb") as f:
            total = 0
            while True:
                bloque = r.read(1 << 16)
                if not bloque:
                    break
                total += len(bloque)
                if total > DESCARGA_MAX:
                    raise Falla("la descarga es demasiado grande; se canceló")
                f.write(bloque)
    except OSError as e:
        raise Falla(f"no pude descargar la versión nueva ({e}). Pídele al dueño el ZIP "
                    "y córrelo con --nueva")
    return destino


def extraer(zip_path, destino):
    try:
        with zipfile.ZipFile(zip_path) as z:
            for info in z.infolist():
                if info.filename.strip("/"):
                    ruta_segura(info.filename.rstrip("/"))
                # Los enlaces simbólicos guardados en el ZIP se saltan.
                if (info.external_attr >> 16) & 0o170000 == 0o120000:
                    continue
                z.extract(info, destino)
    except (zipfile.BadZipFile, OSError) as e:
        raise Falla(f"el ZIP no se pudo abrir ({e})")
    except Falla:
        raise Falla("el ZIP trae rutas inválidas; no se usó")
    return destino


def raiz_nueva(origen):
    """La carpeta que contiene la lista de fábrica (el ZIP de GitHub trae una carpeta arriba)."""
    candidatos = [origen] + [d for d in sorted(origen.iterdir()) if d.is_dir()]
    for c in candidatos:
        if (c / MANIFEST).is_file():
            return c
    raise Falla("la versión nueva no trae Habilidades/actualizar/fabrica.json; "
                "no es una versión del kit que se pueda instalar así")


def cargar_lista(nueva):
    try:
        datos = json.loads((nueva / MANIFEST).read_text(encoding="utf-8"))
        archivos = datos["archivos"]
        assert datos.get("formato") == 1 and isinstance(archivos, dict)
    except (OSError, ValueError, KeyError, AssertionError):
        raise Falla("la lista de fábrica de la versión nueva está dañada")
    for ruta in archivos:
        ruta_segura(ruta)
    return archivos


def leer(ruta):
    if ruta.is_symlink() or not ruta.is_file():
        return None
    return ruta.read_bytes()


def planear(kit, nueva, archivos):
    plan = {"nuevo": [], "igual": [], "reemplazar": [], "editado": [], "falta_en_nueva": []}
    for ruta, info in sorted(archivos.items()):
        fuente = nueva / ruta
        datos_nuevos = leer(fuente)
        if datos_nuevos is None or huella(datos_nuevos) != info["huella"]:
            plan["falta_en_nueva"].append(ruta)
            continue
        destino = kit / ruta
        if destino.is_symlink() or destino.is_dir():
            plan["editado"].append(ruta)
            continue
        if not destino.exists():
            plan["nuevo"].append(ruta)
            continue
        actual = huella(destino.read_bytes())
        if actual == info["huella"]:
            plan["igual"].append(ruta)
        elif actual in info["anteriores"]:
            plan["reemplazar"].append(ruta)
        else:
            plan["editado"].append(ruta)
    return plan


def habilidades_nuevas(kit, plan):
    nuevas = set()
    for ruta in plan["nuevo"]:
        partes = PurePosixPath(ruta).parts
        if len(partes) >= 3 and partes[0] == "Habilidades" and not (kit / partes[0] / partes[1]).exists():
            nuevas.add(partes[1])
    return sorted(nuevas)


def escribir(destino, datos):
    destino.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=destino.parent, prefix=".actualizar-")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(datos)
        os.replace(tmp, destino)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def aplicar(kit, nueva, plan, trabajo):
    hechos = []
    respaldo, propuestos = trabajo / "respaldo", trabajo / "propuestos"
    for ruta in plan["reemplazar"]:
        destino = kit / ruta
        copia = respaldo / ruta
        copia.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(destino, copia)
    for ruta in plan["reemplazar"] + plan["nuevo"]:
        escribir(kit / ruta, (nueva / ruta).read_bytes())
        hechos.append(ruta)
    for ruta in plan["editado"]:
        escribir(propuestos / ruta, (nueva / ruta).read_bytes())
    lista = kit / MANIFEST
    if lista.exists() and not lista.is_symlink():
        copia = respaldo / MANIFEST
        copia.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(lista, copia)
    escribir(lista, (nueva / MANIFEST).read_bytes())
    return hechos


def reportar(plan, nuevas_hab, aplicado, trabajo):
    n = {k: len(v) for k, v in plan.items()}
    if aplicado:
        print(f"Se actualizaron {n['reemplazar']} archivos y se agregaron {n['nuevo']} nuevos.")
    else:
        print(f"Se actualizarían {n['reemplazar']} archivos y se agregarían {n['nuevo']} nuevos.")
    print(f"Ya estaban al día: {n['igual']}.")
    for titulo, clave in (("Reemplazar (de fábrica, sin cambios del dueño)", "reemplazar"),
                          ("Nuevos", "nuevo"),
                          ("Editados por el dueño: NO se tocan", "editado"),
                          ("La versión nueva no los trae completos: no se tocan", "falta_en_nueva")):
        if plan[clave]:
            print(f"{titulo}:")
            for ruta in plan[clave]:
                print(f"  - {ruta}")
    if nuevas_hab:
        print("Habilidades nuevas, por instalar según Habilidades/arranque.md: " + ", ".join(nuevas_hab))
    if aplicado:
        print(f"Respaldo de lo reemplazado: {trabajo / 'respaldo'}")
        if plan["editado"]:
            print(f"Versión nueva de lo editado, para comparar: {trabajo / 'propuestos'}")
    else:
        print("No se cambió nada. Para aplicar, vuelve a correr con --aplicar.")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--kit", required=True, type=Path, help="Carpeta de Mi Asistente")
    origen = ap.add_mutually_exclusive_group(required=True)
    origen.add_argument("--nueva", type=Path, help="ZIP o carpeta con la versión nueva")
    origen.add_argument("--descargar", action="store_true", help="Bajarla de GitHub")
    ap.add_argument("--aplicar", action="store_true", help="Hacer los cambios (sin esto, solo plan)")
    a = ap.parse_args()
    kit = a.kit.expanduser().resolve()
    try:
        if not es_kit(kit):
            raise Falla(f"{kit} no parece una carpeta de Mi Asistente (falta AGENTS.md o Habilidades/)")
        trabajo = carpeta_de_trabajo(kit)
        if a.descargar:
            fuente = extraer(descargar(trabajo / "kit.zip"), trabajo / "nueva")
        else:
            fuente = a.nueva.expanduser().resolve()
            if fuente.is_file():
                fuente = extraer(fuente, trabajo / "nueva")
            elif not fuente.is_dir():
                raise Falla(f"no encuentro la versión nueva en {fuente}")
        nueva = raiz_nueva(fuente)
        if nueva == kit:
            raise Falla("la versión nueva es la misma carpeta que Mi Asistente")
        archivos = cargar_lista(nueva)
        plan = planear(kit, nueva, archivos)
        nuevas_hab = habilidades_nuevas(kit, plan)
        if a.aplicar:
            aplicar(kit, nueva, plan, trabajo)
        reportar(plan, nuevas_hab, a.aplicar, trabajo)
    except Falla as e:
        print(f"No se pudo actualizar: {e}. No se cambió nada.")
        return 2
    except OSError as e:
        print(f"Se detuvo por un error de archivos ({e}). Revisa el respaldo en .trabajo/ "
              "antes de seguir.")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
