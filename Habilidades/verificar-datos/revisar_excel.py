"""Revisa un .xlsx sin instalar nada: filas, fórmulas, errores y números escritos a mano.

Solo lee. No modifica el archivo ni escribe otros. Usa la biblioteca estándar de
Python 3.9+, así funciona en cualquier compu con Python o en la consola de la app.
Lee los valores que el libro tiene guardados: no recalcula las fórmulas.

    python3 revisar_excel.py archivo.xlsx
    python3 revisar_excel.py archivo.xlsx --resultados "Resumen,Totales"

Código de salida: 0 sin errores · 1 hay errores en celdas · 2 algo no se pudo revisar.
"""
import argparse
import posixpath
import re
import sys
import zipfile
import xml.etree.ElementTree as ET

MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
ESTRICTO = "http://purl.oclc.org/ooxml/spreadsheetml/main"
NS = {"m": MAIN}
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
HOJA = "relationships/worksheet"
# Funciones nuevas: Excel 2019 o anterior no las tiene, y LibreOffice falla con varias.
NUEVAS = ("XLOOKUP", "XMATCH", "FILTER", "UNIQUE", "SORT", "SORTBY", "SEQUENCE",
          "LET", "LAMBDA", "TEXTSPLIT", "VSTACK", "HSTACK")
PATRON_NUEVAS = re.compile(r"\b(?:_xlfn\.|_xlws\.)?(%s)\s*\(" % "|".join(NUEVAS), re.I)
EXTERNO = re.compile(r"^xl/externalLinks/externalLink\d+\.xml$")
MUESTRA = 20


class NoRevisable(Exception):
    pass


def col_num(letras):
    n = 0
    for ch in letras:
        n = n * 26 + ord(ch) - 64
    return n


def partir(ref):
    m = re.match(r"([A-Z]+)(\d+)$", ref or "")
    return (col_num(m.group(1)), int(m.group(2))) if m else None


def hojas(z):
    """Devuelve ([(nombre, ruta_xml o None si no es hoja de datos)], calculo_manual)."""
    crudo = z.read("xl/workbook.xml")
    if ESTRICTO.encode() in crudo and MAIN.encode() not in crudo:
        raise NoRevisable("está guardado como «Open XML estricto»; guárdalo como libro de Excel normal")
    libro = ET.fromstring(crudo)
    rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
    destino = {r.get("Id"): (r.get("Target", ""), r.get("Type", "")) for r in rels}
    salida = []
    for h in libro.find("m:sheets", NS):
        objetivo, tipo = destino.get(h.get(REL), ("", ""))
        if not tipo.endswith(HOJA):
            salida.append((h.get("name"), None))
            continue
        ruta = objetivo.lstrip("/") if objetivo.startswith("/") else posixpath.normpath(
            posixpath.join("xl", objetivo))
        salida.append((h.get("name"), ruta))
    calc = libro.find("m:calcPr", NS)
    manual = calc is not None and calc.get("calcMode") == "manual"
    return salida, manual


def revisar_hoja(z, ruta, buscar_constantes):
    r = {"filas": 0, "formulas": 0, "sin_valor": 0, "n_err": 0, "errores": [],
         "nuevas": set(), "n_const": 0, "constantes": []}
    matrices = []  # rangos de fórmulas matriciales: sus celdas no son números a mano
    fila_con_dato = False
    with z.open(ruta) as f:
        for _, el in ET.iterparse(f, events=("end",)):
            tag = el.tag.rsplit("}", 1)[-1]
            if tag == "c":
                ref = el.get("r", "?")
                tipo = el.get("t")
                formula = el.find("m:f", NS)
                valor = el.find("m:v", NS)
                if valor is not None and not (valor.text or "").strip() and tipo != "str":
                    valor = None  # openpyxl deja <v></v> vacío: no hay valor calculado
                if valor is not None or el.find("m:is", NS) is not None or formula is not None:
                    fila_con_dato = True
                if formula is not None:
                    r["formulas"] += 1
                    if valor is None:
                        r["sin_valor"] += 1
                    if formula.get("t") == "array" and formula.get("ref"):
                        a, _, b = formula.get("ref").partition(":")
                        pa, pb = partir(a), partir(b or a)
                        if pa and pb:
                            matrices.append((pa, pb))
                    for m in PATRON_NUEVAS.finditer(formula.text or ""):
                        r["nuevas"].add(m.group(1).upper())
                if tipo == "e" and valor is not None:
                    r["n_err"] += 1
                    if len(r["errores"]) < MUESTRA:
                        r["errores"].append((ref, valor.text))
                elif (buscar_constantes and formula is None and valor is not None
                      and tipo in (None, "n")):
                    p = partir(ref)
                    en_matriz = p and any(a[0] <= p[0] <= b[0] and a[1] <= p[1] <= b[1]
                                          for a, b in matrices)
                    if not en_matriz:
                        r["n_const"] += 1
                        if len(r["constantes"]) < MUESTRA:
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
        lista, manual = hojas(z)
    except NoRevisable as e:
        print(f"No pude revisar {a.archivo}: {e}.")
        return 2
    except (OSError, KeyError, TypeError, zipfile.BadZipFile, ET.ParseError) as e:
        print(f"No pude leer {a.archivo} como .xlsx: {e}")
        return 2
    incompleto = []
    faltan = resultados - {n for n, _ in lista}
    if faltan:
        incompleto.append(f"no existen las hojas de resultados: {', '.join(sorted(faltan))}")
    externos = sum(1 for n in z.namelist() if EXTERNO.match(n))
    total_err = total_sinv = total_const = 0
    nuevas = set()
    print(f"Archivo: {a.archivo} · {len(lista)} hojas")
    for nombre, ruta in lista:
        if ruta is None:
            print(f"- {nombre}: no es una hoja de datos (gráfico u otro); se salta")
            continue
        try:
            r = revisar_hoja(z, ruta, nombre in resultados)
        except (KeyError, OSError, zipfile.BadZipFile, ET.ParseError) as e:
            print(f"- {nombre}: NO SE PUDO LEER ({e})")
            incompleto.append(f"hoja «{nombre}» ilegible")
            continue
        total_err += r["n_err"]
        total_sinv += r["sin_valor"]
        nuevas |= r["nuevas"]
        print(f"- {nombre}: {r['filas']} filas con datos · {r['formulas']} fórmulas"
              f" · {r['n_err']} errores · {r['sin_valor']} fórmulas sin valor calculado")
        for ref, v in r["errores"]:
            print(f"    error {v} en {ref}")
        if nombre in resultados:
            total_const += r["n_const"]
            print(f"    {r['n_const']} números escritos a mano (deberían ser fórmulas"
                  " si salen de otros datos)")
            for ref, v in r["constantes"]:
                print(f"    {ref} = {v}")
    print("Resumen:")
    print(f"- Errores guardados en celdas: {total_err}")
    print(f"- Fórmulas sin valor calculado: {total_sinv}"
          + (" (ábrelo en Excel o recalcúlalo antes de juzgar sus resultados)" if total_sinv else ""))
    if manual:
        print("- Cálculo manual activado: los valores guardados pueden ser viejos."
              " Recalcula antes de confiar en ellos.")
    if resultados:
        cifra = "no revisado" if faltan else total_const
        print(f"- Números escritos a mano en hojas de resultados: {cifra}")
    print("- Funciones nuevas (no abren en Excel 2019 o anterior ni bien en LibreOffice): "
          f"{', '.join(sorted(nuevas)) or 'ninguna'}")
    print(f"- Vínculos a otros libros: {externos}")
    print("Esto revisa lo guardado; no prueba que las fórmulas calculen lo correcto.")
    if incompleto:
        print("REVISIÓN INCOMPLETA: " + "; ".join(incompleto))
        return 2
    return 1 if total_err else 0


if __name__ == "__main__":
    sys.exit(main())
