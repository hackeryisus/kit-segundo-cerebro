"""Revisa un .xlsx sin instalar nada: filas, fórmulas, errores y números escritos a mano.

Solo lee. No modifica el archivo ni escribe otros. Usa la biblioteca estándar de
Python 3.9+, así funciona en cualquier compu con Python o en la consola de la app.

    python3 revisar_excel.py archivo.xlsx
    python3 revisar_excel.py archivo.xlsx --resultados "Resumen,Totales"
"""
import argparse
import posixpath
import re
import sys
import zipfile
import xml.etree.ElementTree as ET

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
# Funciones que solo abren bien en Excel 365 (o fallan en LibreOffice y versiones viejas).
NUEVAS = ("XLOOKUP", "XMATCH", "FILTER", "UNIQUE", "SORT", "SORTBY", "SEQUENCE",
          "LET", "LAMBDA", "TEXTSPLIT", "VSTACK", "HSTACK")
PATRON_NUEVAS = re.compile(r"\b(?:_xlfn\.|_xlws\.)?(%s)\s*\(" % "|".join(NUEVAS), re.I)
MUESTRA = 20


def hojas(z):
    """Devuelve [(nombre, ruta_xml)] en el orden del libro."""
    libro = ET.fromstring(z.read("xl/workbook.xml"))
    rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
    destino = {r.get("Id"): r.get("Target") for r in rels}
    salida = []
    for h in libro.find("m:sheets", NS):
        objetivo = destino.get(h.get(REL), "")
        ruta = objetivo.lstrip("/") if objetivo.startswith("/") else posixpath.normpath(
            posixpath.join("xl", objetivo))
        salida.append((h.get("name"), ruta))
    return salida


def revisar_hoja(z, ruta, buscar_constantes):
    r = {"filas": 0, "formulas": 0, "sin_valor": 0, "errores": [], "nuevas": set(),
         "constantes": []}
    fila_con_dato = False
    with z.open(ruta) as f:
        for _, el in ET.iterparse(f, events=("end",)):
            tag = el.tag.rsplit("}", 1)[-1]
            if tag == "c":
                ref = el.get("r", "?")
                formula = el.find("m:f", NS)
                valor = el.find("m:v", NS)
                if valor is not None and not (valor.text or "").strip():
                    valor = None  # openpyxl deja <v></v> vacío: no hay valor calculado
                texto_inline = el.find("m:is", NS)
                if valor is not None or texto_inline is not None or formula is not None:
                    fila_con_dato = True
                if formula is not None:
                    r["formulas"] += 1
                    if valor is None:
                        r["sin_valor"] += 1
                    for m in PATRON_NUEVAS.finditer(formula.text or ""):
                        r["nuevas"].add(m.group(1).upper())
                if el.get("t") == "e" and valor is not None:
                    r["errores"].append((ref, valor.text))
                elif (buscar_constantes and formula is None and valor is not None
                      and el.get("t") in (None, "n")):
                    r["constantes"].append((ref, valor.text))
                el.clear()
            elif tag == "row":
                if fila_con_dato:
                    r["filas"] += 1
                fila_con_dato = False
                el.clear()
    return r


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("archivo")
    ap.add_argument("--resultados", default="",
                    help="Hojas cuyas cifras deberían ser fórmulas, separadas por coma")
    a = ap.parse_args()
    resultados = {h.strip() for h in a.resultados.split(",") if h.strip()}
    try:
        z = zipfile.ZipFile(a.archivo)
        lista = hojas(z)
    except (OSError, KeyError, zipfile.BadZipFile, ET.ParseError) as e:
        print(f"No pude leer {a.archivo} como .xlsx: {e}")
        return 2
    faltan = resultados - {n for n, _ in lista}
    if faltan:
        print(f"[aviso] No existen estas hojas: {', '.join(sorted(faltan))}")
    externos = [n for n in z.namelist() if n.startswith("xl/externalLinks/")]
    total_err = total_sinv = total_const = 0
    nuevas = set()
    print(f"Archivo: {a.archivo} · {len(lista)} hojas")
    for nombre, ruta in lista:
        if ruta not in z.namelist():
            print(f"- {nombre}: no es una hoja de datos (gráfico u otro); se salta")
            continue
        r = revisar_hoja(z, ruta, nombre in resultados)
        total_err += len(r["errores"])
        total_sinv += r["sin_valor"]
        nuevas |= r["nuevas"]
        print(f"- {nombre}: {r['filas']} filas con datos · {r['formulas']} fórmulas"
              f" · {len(r['errores'])} errores · {r['sin_valor']} fórmulas sin valor calculado")
        for ref, v in r["errores"][:MUESTRA]:
            print(f"    error {v} en {ref}")
        if nombre in resultados:
            total_const += len(r["constantes"])
            print(f"    {len(r['constantes'])} números escritos a mano (deberían ser fórmulas"
                  " si salen de otros datos)")
            for ref, v in r["constantes"][:MUESTRA]:
                print(f"    {ref} = {v}")
    print("Resumen:")
    print(f"- Errores en celdas: {total_err}")
    print(f"- Fórmulas sin valor calculado: {total_sinv}"
          + (" (ábrelo en Excel o recalcúlalo antes de juzgar sus resultados)" if total_sinv else ""))
    if resultados:
        print(f"- Números escritos a mano en hojas de resultados: {total_const}")
    print(f"- Funciones que solo abren bien en Excel 365: {', '.join(sorted(nuevas)) or 'ninguna'}")
    print(f"- Vínculos a otros libros: {len(externos)}")
    return 1 if total_err else 0


if __name__ == "__main__":
    sys.exit(main())
