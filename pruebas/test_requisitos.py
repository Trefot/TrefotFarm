"""requirements.txt con versiones fijas: sin ellas una version nueva rompia Lumen al instalar (OpenCV 5, 2026-12-01)."""
import re
import unittest
from pathlib import Path

REQUISITOS = Path(__file__).resolve().parent.parent / "requirements.txt"


class VersionesFijas(unittest.TestCase):
    def lineas(self):
        return [l.strip() for l in REQUISITOS.read_text(encoding="utf-8").splitlines()
                if l.strip() and not l.strip().startswith("#")]

    def test_cada_paquete_tiene_su_version_exacta(self):
        for linea in self.lineas():
            self.assertRegex(linea, r"^[A-Za-z0-9_.\-]+==[0-9!][0-9A-Za-z.!]*$", f"sin version fija: {linea}")

    def test_opencv_4_con_numpy_1(self):
        versiones = dict(l.split("==") for l in self.lineas())
        self.assertTrue(versiones["numpy"].startswith("1."), "numpy 2 no esta probado con Lumen")
        mayor, menor = (int(x) for x in re.match(r"(\d+)\.(\d+)", versiones["opencv-python"]).groups())
        self.assertTrue(mayor == 4 and menor <= 12, "OpenCV 5 no tiene HOGDescriptor; 4.13+ pide numpy 2")


if __name__ == "__main__":
    unittest.main()
