"""Botin de la victoria de Death Match (Indura): una fila de 5 casillas en otro sitio (fotos del 2026-12-01)."""
import unittest
from pathlib import Path

import entorno  # noqa: F401
from lumen import botin
from lumen.vision import leer_imagen

CARPETA = Path(__file__).with_name("botin_dm")


class RejillaDeathMatch(unittest.TestCase):
    def test_encuentra_las_5_casillas(self):
        for foto in sorted(CARPETA.glob("*.jpg")):
            with self.subTest(foto=foto.name):
                self.assertEqual(botin.casillas(leer_imagen(foto)), [(42 + 81 * i, 414) for i in range(5)])


if __name__ == "__main__":
    unittest.main()
