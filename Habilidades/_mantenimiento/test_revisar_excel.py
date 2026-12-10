"""Prueba de revisar_excel.py con un .xlsx armado a mano (solo biblioteca estándar)."""
import io
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "verificar-datos" / "revisar_excel.py"
M = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
R = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'


def libro(ruta, sin_hoja2=False, manual=False, matriz=False):
    hoja1 = (f'<worksheet {M}><sheetData>'
             '<row r="1"><c r="A1"><v>100</v></c></row>'
             '<row r="2"><c r="A2"><v>200</v></c></row></sheetData></worksheet>')
    hoja2 = (f'<worksheet {M}><sheetData>'
             '<row r="1"><c r="B1"><f>SUM(Datos!A1:A2)</f><v>300</v></c></row>'
             '<row r="2"><c r="B2"><v>300</v></c></row>'
             '<row r="3"><c r="B3" t="e"><f>1/0</f><v>#DIV/0!</v></c></row>'
             '<row r="4"><c r="B4"><f>_xlfn.XLOOKUP(1,A1:A2,A1:A2)</f><v></v></c></row>'
             + ('<row r="5"><c r="C5"><f t="array" ref="C5:C6">A1:A2*2</f><v>200</v></c></row>'
                '<row r="6"><c r="C6"><v>400</v></c></row>' if matriz else '')
             + '</sheetData></worksheet>')
    with zipfile.ZipFile(ruta, "w") as z:
        z.writestr("xl/workbook.xml", f'<workbook {M} {R}><sheets>'
                   '<sheet name="Datos" sheetId="1" r:id="rId1"/>'
                   '<sheet name="Resumen" sheetId="2" r:id="rId2"/></sheets>'
                   + ('<calcPr calcMode="manual"/>' if manual else '') + '</workbook>')
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
                   '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="/xl/worksheets/sheet2.xml"/></Relationships>')
        z.writestr("xl/worksheets/sheet1.xml", hoja1)
        if not sin_hoja2:
            z.writestr("xl/worksheets/sheet2.xml", hoja2)


class RevisarExcel(unittest.TestCase):
    def correr(self, *extra, **opciones):
        with tempfile.TemporaryDirectory() as d:
            ruta = Path(d) / "prueba.xlsx"
            libro(ruta, **opciones)
            p = subprocess.run([sys.executable, "-I", str(SCRIPT), str(ruta), *extra],
                               capture_output=True, text=True)
            return p.returncode, p.stdout

    def test_cuenta_y_detecta(self):
        codigo, out = self.correr("--resultados", "Resumen")
        self.assertEqual(codigo, 1)  # hay un error en celda
        self.assertIn("- Datos: 2 filas con datos · 0 fórmulas", out)
        self.assertIn("- Resumen: 4 filas con datos · 3 fórmulas · 1 errores · 1 fórmulas sin valor", out)
        self.assertIn("error #DIV/0! en B3", out)
        self.assertIn("B2 = 300", out)
        self.assertIn("XLOOKUP", out)

    def test_sin_resultados_no_lista_constantes(self):
        _, out = self.correr()
        self.assertNotIn("escritos a mano", out)

    def test_hoja_faltante_es_incompleta(self):
        codigo, out = self.correr(sin_hoja2=True)
        self.assertEqual(codigo, 2)
        self.assertIn("REVISIÓN INCOMPLETA", out)

    def test_hoja_de_resultados_inexistente(self):
        codigo, out = self.correr("--resultados", "NoExiste")
        self.assertEqual(codigo, 2)
        self.assertIn("a mano en hojas de resultados: no revisado", out)

    def test_calculo_manual_y_matriz(self):
        _, out = self.correr("--resultados", "Resumen", manual=True, matriz=True)
        self.assertIn("Cálculo manual activado", out)
        self.assertNotIn("C6 = 400", out)
        self.assertIn("1 números escritos a mano", out)

    def test_archivo_roto(self):
        with tempfile.TemporaryDirectory() as d:
            ruta = Path(d) / "roto.xlsx"
            ruta.write_text("no")
            p = subprocess.run([sys.executable, "-I", str(SCRIPT), str(ruta)],
                               capture_output=True, text=True)
            self.assertEqual(p.returncode, 2)
            self.assertIn("No pude leer", p.stdout)


if __name__ == "__main__":
    unittest.main()
