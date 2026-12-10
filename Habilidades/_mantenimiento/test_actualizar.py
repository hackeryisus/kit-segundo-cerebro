"""Pruebas de la actualización: lista de fábrica al día y actualizar.py en copias ficticias."""
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
SCRIPT = RAIZ / "Habilidades" / "actualizar" / "actualizar.py"
sys.path.insert(0, str(Path(__file__).resolve().parent))
from preparar import MANIFEST, manifest_text  # noqa: E402
sys.path.insert(0, str(SCRIPT.parent))
import actualizar  # noqa: E402


def h(texto):
    return hashlib.sha256(texto.encode()).hexdigest()[:16]


def escribir(raiz, ruta, texto):
    p = raiz / ruta
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(texto, encoding="utf-8")


def foto(raiz):
    """Contenido de todo menos .trabajo/, para comprobar qué cambió."""
    return {str(p.relative_to(raiz)): p.read_bytes() for p in sorted(raiz.rglob("*"))
            if p.is_file() and ".trabajo" not in p.relative_to(raiz).parts}


def armar(d, archivos_extra=None):
    nueva, kit = d / "nueva", d / "kit"
    fabrica = {
        "AGENTS.md": ("reglas v2", ["reglas v1"]),
        "Habilidades/vieja/SKILL.md": ("vieja v1", []),
        "Habilidades/nueva/SKILL.md": ("nueva v1", []),
        "Plantillas/formato.md": ("formato v2", ["formato v1"]),
        "Entrada/README.md": ("entrada v1", []),
    }
    lista = {}
    for ruta, (actual, antes) in fabrica.items():
        escribir(nueva, ruta, actual)
        lista[ruta] = {"huella": h(actual), "anteriores": [h(t) for t in antes]}
    lista.update(archivos_extra or {})
    escribir(nueva, MANIFEST, json.dumps({"formato": 1, "archivos": lista}))
    escribir(kit, "AGENTS.md", "reglas v1")                    # de fábrica, viejo
    escribir(kit, "Habilidades/vieja/SKILL.md", "vieja v1")    # al día
    escribir(kit, "Plantillas/formato.md", "formato mío")       # editado por el dueño
    escribir(kit, "PERFIL.md", "soy el dueño")                 # del dueño
    escribir(kit, "Habilidades/mia/SKILL.md", "mi habilidad")  # creada por el dueño
    return nueva, kit


def correr(kit, nueva, *extra):
    p = subprocess.run([sys.executable, "-I", str(SCRIPT), "--kit", str(kit),
                        "--nueva", str(nueva), *extra], capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


class Actualizar(unittest.TestCase):
    def test_lista_de_fabrica_al_dia(self):
        guardada = (RAIZ / MANIFEST).read_text(encoding="utf-8")
        self.assertEqual(guardada, manifest_text(RAIZ),
                         "Corre: python3 Habilidades/_mantenimiento/preparar.py manifiesto")

    def test_plan_no_cambia_nada(self):
        with tempfile.TemporaryDirectory() as d:
            nueva, kit = armar(Path(d))
            antes = foto(kit)
            codigo, out = correr(kit, nueva)
            self.assertEqual(codigo, 0, out)
            self.assertEqual(foto(kit), antes)
            self.assertIn("Se actualizarían 1 archivos y se agregarían 1 nuevos", out)
            self.assertIn("Plantillas/formato.md", out)
            self.assertIn("Habilidades nuevas, por instalar según Habilidades/arranque.md: nueva", out)
            self.assertIn("Entrada/README.md", out)  # carpeta renombrada: no se recrea
            self.assertIn(f'--nueva "{nueva.resolve()}" --aplicar', out)

    def test_aplicar_respalda_y_respeta_al_dueno(self):
        with tempfile.TemporaryDirectory() as d:
            nueva, kit = armar(Path(d))
            codigo, out = correr(kit, nueva, "--aplicar")
            self.assertEqual(codigo, 0, out)
            leer = lambda r: (kit / r).read_text(encoding="utf-8")
            self.assertEqual(leer("AGENTS.md"), "reglas v2")
            self.assertEqual(leer("Habilidades/nueva/SKILL.md"), "nueva v1")
            self.assertEqual(leer("Plantillas/formato.md"), "formato mío")
            self.assertEqual(leer("PERFIL.md"), "soy el dueño")
            self.assertEqual(leer("Habilidades/mia/SKILL.md"), "mi habilidad")
            self.assertTrue((kit / MANIFEST).is_file())
            self.assertFalse((kit / "Entrada").exists())
            trabajo = next((kit / ".trabajo").iterdir())
            self.assertEqual((trabajo / "respaldo/AGENTS.md").read_text(), "reglas v1")
            self.assertEqual((trabajo / "propuestos/Plantillas/formato.md").read_text(), "formato v2")
            self.assertEqual((trabajo / "hechos.txt").read_text().splitlines(),
                             ["reemplazado\tAGENTS.md", "nuevo\tHabilidades/nueva/SKILL.md"])
            codigo, out = correr(kit, nueva)
            self.assertIn("Se actualizarían 0 archivos y se agregarían 0 nuevos", out)

    def test_ruta_maliciosa_no_toca_nada(self):
        with tempfile.TemporaryDirectory() as d:
            extra = {"../fuera.md": {"huella": h("x"), "anteriores": []}}
            nueva, kit = armar(Path(d), extra)
            antes = foto(kit)
            codigo, out = correr(kit, nueva, "--aplicar")
            self.assertEqual(codigo, 2)
            self.assertIn("ruta inválida", out)
            self.assertEqual(foto(kit), antes)
            self.assertFalse((Path(d) / "fuera.md").exists())

    def test_lista_que_apunta_a_archivos_del_dueno(self):
        with tempfile.TemporaryDirectory() as d:
            extra = {"PERFIL.md": {"huella": h("otro"), "anteriores": [h("soy el dueño")]}}
            nueva, kit = armar(Path(d), extra)
            escribir(nueva, "PERFIL.md", "otro")
            antes = foto(kit)
            codigo, out = correr(kit, nueva, "--aplicar")
            self.assertEqual(codigo, 2)
            self.assertIn("no es de fábrica", out)
            self.assertEqual(foto(kit), antes)

    def test_version_incompleta_no_toca_nada(self):
        with tempfile.TemporaryDirectory() as d:
            nueva, kit = armar(Path(d))
            (nueva / "Habilidades/nueva/SKILL.md").unlink()
            antes = foto(kit)
            codigo, out = correr(kit, nueva, "--aplicar")
            self.assertEqual(codigo, 2)
            self.assertIn("incompleta o alterada", out)
            self.assertEqual(foto(kit), antes)

    def test_lista_danada(self):
        with tempfile.TemporaryDirectory() as d:
            nueva, kit = armar(Path(d), {"Plantillas/x.md": {"huella": 3}})
            codigo, out = correr(kit, nueva)
            self.assertEqual(codigo, 2)
            self.assertIn("dañada", out)

    def test_carpeta_enlazada_fuera_del_kit(self):
        with tempfile.TemporaryDirectory() as d:
            nueva, kit = armar(Path(d))
            fuera = Path(d) / "fuera"
            fuera.mkdir()
            (fuera / "formato.md").write_text("formato v1")
            for p in (kit / "Plantillas").iterdir():
                p.unlink()
            (kit / "Plantillas").rmdir()
            (kit / "Plantillas").symlink_to(fuera)
            codigo, out = correr(kit, nueva, "--aplicar")
            self.assertEqual(codigo, 2)
            self.assertIn("pasa por un enlace", out)
            self.assertEqual((fuera / "formato.md").read_text(), "formato v1")

    def test_archivo_editado_despues_del_plan_no_se_pisa(self):
        with tempfile.TemporaryDirectory() as d:
            nueva, kit = armar(Path(d))
            plan = actualizar.planear(kit, nueva, actualizar.cargar_lista(nueva))
            (kit / "AGENTS.md").write_text("editado justo ahora")
            actualizar.aplicar(kit, nueva, plan, Path(d) / "trabajo")
            self.assertEqual((kit / "AGENTS.md").read_text(), "editado justo ahora")
            self.assertEqual(plan["cambio_durante"], ["AGENTS.md"])

    def test_aplicar_no_acepta_descargar(self):
        with tempfile.TemporaryDirectory() as d:
            _, kit = armar(Path(d))
            p = subprocess.run([sys.executable, "-I", str(SCRIPT), "--kit", str(kit),
                                "--descargar", "--aplicar"], capture_output=True, text=True)
            self.assertNotEqual(p.returncode, 0)
            self.assertIn("--aplicar va con --nueva", p.stderr)

    def test_reglas_con_mapa_del_dueno_se_fusionan(self):
        cab = "# Reglas\n{}\n## Mapa de carpetas\n\n| Papel | Carpeta | Contenido |\n|---|---|---|\n"
        v1 = cab.format("regla vieja") + "| Captura | `Entrada/` | Notas |\n\n## Otra\nfin\n"
        v2 = (cab.format("regla nueva") + "| Captura | `Entrada/` | Notas |\n"
              "| Herramientas | `Herramientas/` | Scripts |\n\n## Otra\nfin\n")
        mio = v1.replace("`Entrada/`", "`Bandeja/`").replace(
            "| Notas |\n", "| Notas |\n| Clientes | `Clientes/` | Fichas |\n")
        with tempfile.TemporaryDirectory() as d:
            nueva, kit = armar(Path(d))
            escribir(nueva, "AGENTS.md", v2)
            lista = json.loads((nueva / MANIFEST).read_text())
            lista["archivos"]["AGENTS.md"] = {
                "huella": h(v2), "anteriores": [h(v1)],
                "anteriores_sin_mapa": sorted({hashlib.sha256(actualizar.sin_mapa(x.encode())).hexdigest()[:16]
                                               for x in (v1, v2)})}
            escribir(nueva, MANIFEST, json.dumps(lista))
            escribir(kit, "AGENTS.md", mio)
            codigo, out = correr(kit, nueva, "--aplicar")
            self.assertEqual(codigo, 0, out)
            self.assertIn("conservando tu mapa", out)
            final = (kit / "AGENTS.md").read_text()
            self.assertIn("regla nueva", final)
            self.assertIn("`Bandeja/`", final)
            self.assertIn("| Clientes | `Clientes/` | Fichas |", final)
            self.assertIn("| Herramientas |", final)
            self.assertNotIn("ATENCIÓN", out)
            codigo, out = correr(kit, nueva)
            self.assertIn("Se actualizarían 0 archivos y se agregarían 0 nuevos", out)
            escribir(kit, "AGENTS.md", final + "regla mía\n")
            codigo, out = correr(kit, nueva)
            self.assertIn("ATENCIÓN: las reglas (AGENTS.md)", out)

    def test_zip_con_carpeta_arriba(self):
        with tempfile.TemporaryDirectory() as d:
            nueva, kit = armar(Path(d))
            zip_path = Path(d) / "kit-main.zip"
            with zipfile.ZipFile(zip_path, "w") as z:
                for p in nueva.rglob("*"):
                    if p.is_file():
                        z.write(p, "kit-segundo-cerebro-main/" + str(p.relative_to(nueva)))
            codigo, out = correr(kit, zip_path, "--aplicar")
            self.assertEqual(codigo, 0, out)
            self.assertEqual((kit / "AGENTS.md").read_text(), "reglas v2")

    def test_carpeta_que_no_es_kit(self):
        with tempfile.TemporaryDirectory() as d:
            nueva, _ = armar(Path(d))
            otra = Path(d) / "otra"
            otra.mkdir()
            codigo, out = correr(otra, nueva)
            self.assertEqual(codigo, 2)
            self.assertIn("no parece una carpeta de Mi Asistente", out)


if __name__ == "__main__":
    unittest.main()
