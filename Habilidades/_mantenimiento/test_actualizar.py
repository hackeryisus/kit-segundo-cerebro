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
            trabajo = next((kit / ".trabajo").iterdir())
            self.assertEqual((trabajo / "respaldo/AGENTS.md").read_text(), "reglas v1")
            self.assertEqual((trabajo / "propuestos/Plantillas/formato.md").read_text(), "formato v2")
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
