"""Actualiza los archivos de fábrica de Mi Asistente sin tocar lo del dueño.

Sin --aplicar solo muestra el plan: no toca la carpeta del dueño (solo deja la
versión nueva descomprimida en .trabajo/). Con --aplicar, respalda cada
archivo que reemplaza y deja aparte la versión nueva de lo que el dueño editó.
Solo usa la biblioteca estándar de Python 3.9+.

    python3 actualizar.py --kit "<carpeta de Mi Asistente>" --descargar
    python3 actualizar.py --kit "<carpeta>" --nueva "<ZIP o carpeta de la versión nueva>"
    python3 actualizar.py --kit "<carpeta>" --nueva "<la ruta que dio el plan>" --aplicar

--aplicar solo acepta --nueva: se aplica la misma copia que el dueño vio en el plan.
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
DESCOMPRIMIDO_MAX = 300 * 1024 * 1024
ENTRADAS_MAX = 5000
# Lo que una actualización puede tocar, decidido aquí y no por el paquete recibido.
DEL_DUENO = {"PERFIL.md", "MEMORIA.md"}
CARPETAS_DE_FABRICA = {"Habilidades", "Plantillas"}
RUTAS_DE_FABRICA = {"Entrada/README.md"}
PREFIJOS_DE_FABRICA = (".obsidian/snippets/",)
REGLAS = ("AGENTS.md", "CLAUDE.md")
SECCION_MAPA = "## Mapa de carpetas"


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


def _filas_del_mapa(lineas):
    """Índices de las filas de la tabla del mapa (sin encabezado ni separador)."""
    dentro_mapa, filas = False, []
    for i, linea in enumerate(lineas):
        if linea.startswith("## "):
            dentro_mapa = linea.strip() == SECCION_MAPA
        elif dentro_mapa and linea.startswith("|"):
            filas.append(i)
    return filas[2:]


def _papel(fila):
    return fila.strip().strip("|").split("|")[0].strip()


def sin_mapa(datos):
    """AGENTS.md sin las filas del mapa, que la sesión 0 personaliza con los nombres reales."""
    try:
        lineas = datos.decode("utf-8").splitlines(keepends=True)
    except UnicodeDecodeError:
        return datos
    quitar = set(_filas_del_mapa(lineas))
    return "".join(l for i, l in enumerate(lineas) if i not in quitar).encode("utf-8")


def fusionar_mapa(local, nuevo):
    """Las reglas nuevas con las filas del mapa del dueño; los papeles nuevos se agregan."""
    loc = local.decode("utf-8").splitlines(keepends=True)
    nue = nuevo.decode("utf-8").splitlines(keepends=True)
    del_dueno = {_papel(loc[i]): loc[i] for i in _filas_del_mapa(loc)}
    filas = _filas_del_mapa(nue)
    if not filas:
        return nuevo
    papeles_nuevos = {_papel(nue[i]) for i in filas}
    for i in filas:
        nue[i] = del_dueno.get(_papel(nue[i]), nue[i])
    extra = [f for p, f in del_dueno.items() if p not in papeles_nuevos]
    nue[filas[-1] + 1:filas[-1] + 1] = extra
    return "".join(nue).encode("utf-8")


def de_fabrica(texto):
    partes = PurePosixPath(texto).parts
    if len(partes) == 1:
        return texto not in DEL_DUENO
    return (partes[0] in CARPETAS_DE_FABRICA or texto in RUTAS_DE_FABRICA
            or texto.startswith(PREFIJOS_DE_FABRICA))


def dentro(kit, ruta):
    """La ruta en el kit, si ni ella ni sus carpetas son enlaces que salgan de él."""
    actual = kit
    for parte in PurePosixPath(ruta).parts:
        actual = actual / parte
        if actual.is_symlink():
            raise Falla(f"{ruta} pasa por un enlace ({actual.relative_to(kit)}); no se toca")
    return actual


def es_kit(raiz):
    reglas = [raiz / n for n in ("AGENTS.md", "CLAUDE.md") if (raiz / n).is_file()]
    return (raiz / "Habilidades").is_dir() and bool(reglas)


def carpeta_de_trabajo(kit):
    base = kit / ".trabajo"
    if base.is_symlink():
        raise Falla(".trabajo/ es un enlace a otra carpeta; no se usa")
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
            entradas = z.infolist()
            if len(entradas) > ENTRADAS_MAX or sum(i.file_size for i in entradas) > DESCOMPRIMIDO_MAX:
                raise Falla("el ZIP es demasiado grande para ser el kit; no se usó")
            for info in entradas:
                if info.filename.strip("/"):
                    ruta_segura(info.filename.rstrip("/"))
                # Los enlaces simbólicos guardados en el ZIP se saltan.
                if (info.external_attr >> 16) & 0o170000 == 0o120000:
                    continue
                z.extract(info, destino)
    except (zipfile.BadZipFile, OSError) as e:
        raise Falla(f"el ZIP no se pudo abrir ({e})")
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
    except (OSError, ValueError):
        datos = None
    archivos = datos.get("archivos") if isinstance(datos, dict) else None
    if not isinstance(archivos, dict) or datos.get("formato") != 1:
        raise Falla("la lista de fábrica de la versión nueva está dañada")
    for ruta, info in archivos.items():
        ruta_segura(ruta)
        if not de_fabrica(ruta):
            raise Falla(f"la lista de fábrica incluye {ruta}, que no es de fábrica; no se usó")
        if not (isinstance(info, dict) and isinstance(info.get("huella"), str)
                and isinstance(info.get("anteriores"), list)
                and all(isinstance(x, str) for x in info["anteriores"])
                and all(isinstance(x, str) for x in info.get("anteriores_sin_mapa", []))):
            raise Falla(f"la lista de fábrica está dañada en {ruta}")
    return archivos


def leer(ruta):
    if ruta.is_symlink() or not ruta.is_file():
        return None
    return ruta.read_bytes()


def estado(destino):
    """Huella del archivo, None si no existe, o 'otro' si es carpeta o enlace."""
    if destino.is_symlink() or destino.is_dir():
        return "otro"
    if not destino.exists():
        return None
    return huella(destino.read_bytes())


def planear(kit, nueva, archivos):
    plan = {"nuevo": [], "igual": [], "reemplazar": [], "fusionar": [], "editado": [],
            "falta_en_nueva": [], "carpeta_ausente": []}
    visto = {}
    for ruta, info in sorted(archivos.items()):
        datos_nuevos = leer(nueva / ruta)
        if datos_nuevos is None or huella(datos_nuevos) != info["huella"]:
            plan["falta_en_nueva"].append(ruta)
            continue
        destino = dentro(kit, ruta)
        actual = visto[ruta] = estado(destino)
        if actual == "otro":
            plan["editado"].append(ruta)
            continue
        if actual is None:
            partes = PurePosixPath(ruta).parts
            # Si el dueño renombró la carpeta, no se recrea la de fábrica a sus espaldas.
            if len(partes) > 1 and partes[0] != "Habilidades" and not (kit / partes[0]).is_dir():
                plan["carpeta_ausente"].append(ruta)
            else:
                plan["nuevo"].append(ruta)
            continue
        if actual == info["huella"]:
            plan["igual"].append(ruta)
        elif actual in info["anteriores"]:
            plan["reemplazar"].append(ruta)
        elif huella(sin_mapa(destino.read_bytes())) in info.get("anteriores_sin_mapa", []):
            # Solo cambió el mapa: se actualizan las reglas y se conservan sus filas.
            local = destino.read_bytes()
            if fusionar_mapa(local, datos_nuevos) == local:
                plan["igual"].append(ruta)
            else:
                plan["fusionar"].append(ruta)
        else:
            plan["editado"].append(ruta)
    plan["_visto"] = visto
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
    """Respalda y escribe archivo por archivo; anota cada cambio en hechos.txt al momento."""
    respaldo, propuestos = trabajo / "respaldo", trabajo / "propuestos"
    trabajo.mkdir(parents=True, exist_ok=True)
    bitacora = trabajo / "hechos.txt"
    plan["cambio_durante"] = []
    for tipo, rutas in (("reemplazado", plan["reemplazar"]), ("fusionado", plan["fusionar"]),
                        ("nuevo", plan["nuevo"])):
        for ruta in rutas:
            destino = dentro(kit, ruta)
            if estado(destino) != plan["_visto"][ruta]:
                plan["cambio_durante"].append(ruta)  # alguien lo editó tras el plan
                continue
            datos = (nueva / ruta).read_bytes()
            if tipo != "nuevo":
                copia = respaldo / ruta
                copia.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(destino, copia)
            if tipo == "fusionado":
                datos = fusionar_mapa(destino.read_bytes(), datos)
            escribir(destino, datos)
            with open(bitacora, "a", encoding="utf-8") as f:
                f.write(f"{tipo}\t{ruta}\n")
    for ruta in plan["editado"]:
        escribir(propuestos / ruta, (nueva / ruta).read_bytes())
    lista = dentro(kit, MANIFEST)
    if lista.is_file():
        copia = respaldo / MANIFEST
        copia.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(lista, copia)
    escribir(lista, (nueva / MANIFEST).read_bytes())


def reportar(plan, nuevas_hab, aplicado, trabajo, nueva, version):
    n = {k: len(v) for k, v in plan.items() if not k.startswith("_")}
    print(f"Versión nueva: {version}")
    reglas_sin = [r for r in REGLAS if r in plan["editado"]]
    if reglas_sin:
        print(f"ATENCIÓN: las reglas ({', '.join(reglas_sin)}) tienen cambios del dueño y "
              "NO se actualizan solas. Compáralas con la versión nueva y fusiona con su sí.")
    if aplicado:
        hechos_r = (n["reemplazar"] + n["fusionar"]
                    - sum(r not in plan["nuevo"] for r in plan["cambio_durante"]))
        hechos_n = n["nuevo"] - sum(r in plan["nuevo"] for r in plan["cambio_durante"])
        print(f"Se actualizaron {hechos_r} archivos y se agregaron {hechos_n} nuevos.")
    else:
        print(f"Se actualizarían {n['reemplazar'] + n['fusionar']} archivos y se agregarían "
              f"{n['nuevo']} nuevos.")
    print(f"Ya estaban al día: {n['igual']}.")
    for titulo, clave in (("Reemplazar (de fábrica, sin cambios del dueño)", "reemplazar"),
                          ("Reglas nuevas conservando tu mapa de carpetas", "fusionar"),
                          ("Nuevos", "nuevo"),
                          ("Editados por el dueño: NO se tocan", "editado"),
                          ("Su carpeta no existe (¿la renombró el dueño?): NO se crean", "carpeta_ausente"),
                          ("Cambiaron mientras se actualizaba: NO se tocaron", "cambio_durante")):
        if plan.get(clave):
            print(f"{titulo}:")
            for ruta in plan[clave]:
                print(f"  - {ruta}")
    if nuevas_hab:
        print("Habilidades nuevas, por instalar según Habilidades/arranque.md: " + ", ".join(nuevas_hab))
    if aplicado:
        print(f"Respaldo de lo reemplazado: {trabajo / 'respaldo'}")
        print(f"Lista de lo que se cambió: {trabajo / 'hechos.txt'}")
        if plan["editado"]:
            print(f"Versión nueva de lo editado, para comparar: {trabajo / 'propuestos'}")
    else:
        print("No se cambió nada en Mi Asistente.")
        print(f'Para aplicar esta misma versión: --nueva "{nueva}" --aplicar')


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--kit", required=True, type=Path, help="Carpeta de Mi Asistente")
    origen = ap.add_mutually_exclusive_group(required=True)
    origen.add_argument("--nueva", type=Path, help="ZIP o carpeta con la versión nueva")
    origen.add_argument("--descargar", action="store_true", help="Bajarla de GitHub")
    ap.add_argument("--aplicar", action="store_true", help="Hacer los cambios (sin esto, solo plan)")
    a = ap.parse_args()
    if a.aplicar and a.descargar:
        ap.error("--aplicar va con --nueva y la ruta que dio el plan, para aplicar lo que el dueño vio")
    kit = a.kit.expanduser().resolve()
    trabajo = None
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
        version = huella((nueva / MANIFEST).read_bytes())
        plan = planear(kit, nueva, archivos)
        if plan["falta_en_nueva"]:
            raise Falla("la versión nueva está incompleta o alterada ("
                        + ", ".join(plan["falta_en_nueva"][:5]) + "); no se usó")
        nuevas_hab = habilidades_nuevas(kit, plan)
        if a.aplicar:
            aplicar(kit, nueva, plan, trabajo)
        reportar(plan, nuevas_hab, a.aplicar, trabajo, nueva, version)
    except Falla as e:
        if trabajo is not None and (trabajo / "hechos.txt").exists():
            print(f"Se detuvo a medias: {e}. Lo que sí se cambió está en {trabajo / 'hechos.txt'}.")
        else:
            print(f"No se pudo actualizar: {e}. No se cambió nada.")
        return 2
    except OSError as e:
        print(f"Se detuvo a medias por un error de archivos ({e}).")
        if trabajo is not None:
            print(f"Lo que sí se cambió está en {trabajo / 'hechos.txt'}; "
                  f"el respaldo, en {trabajo / 'respaldo'}.")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
