"""Fila "Metas": solo los materiales con meta activa, "+" para ver los demas y cifras con punto de miles (2026-12-01)."""
import unittest

import entorno  # noqa: F401  (antes que lumen)
from PyQt5.QtWidgets import QApplication

from lumen import metas
from lumen.gui import metas as M

DESTINO = "perros_piso4"


class FilaSoloConMeta(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.fila = M.FilaMateriales(34, "premio_mini", centrar=False)
        self.lista = [p.objeto for p in M.materiales(DESTINO)]
        self.assertGreaterEqual(len(self.lista), 3)
        self.con_meta = [metas.Meta(self.lista[1], 8, 29808, 0)]
        self.tocados = []
        self.fila.tocado.connect(self.tocados.append)

    def casillas(self):
        return [w for w in (self.fila.fila.itemAt(i).widget() for i in range(self.fila.fila.count())) if w]

    def test_solo_la_meta_y_el_mas(self):
        self.fila.pintar(DESTINO, self.con_meta)
        casillas = self.casillas()
        self.assertEqual(len(casillas), 2, "la meta y el +")
        self.assertIn("Meta: 8 de 29.808", casillas[0].toolTip())
        self.assertIn(f"otros {len(self.lista) - 1} materiales", casillas[1].toolTip())
        self.assertEqual(self.fila.objetos, self.lista, "objetos sigue siendo todo el destino")

    def test_el_mas_despliega_y_recoge(self):
        self.fila.pintar(DESTINO, self.con_meta)
        self.casillas()[-1].mousePressEvent(None)
        self.assertEqual(len(self.casillas()), len(self.lista) + 1, "todos y el −")
        self.casillas()[-1].mousePressEvent(None)
        self.assertEqual(len(self.casillas()), 2)

    def test_elegir_un_material_recoge_la_fila(self):
        self.fila.pintar(DESTINO, self.con_meta)
        self.casillas()[-1].mousePressEvent(None)
        self.casillas()[0].mousePressEvent(None)  # el primero, sin meta
        self.assertEqual(self.tocados, [self.lista[0]])
        self.assertFalse(self.fila.ver_todos)
        self.fila.pintar(DESTINO, self.con_meta, abierto=self.lista[0])  # la pagina repinta con la franja abierta
        self.assertEqual(len(self.casillas()), 3, "el que se edita sigue a la vista, con la meta y el +")

    def test_sin_metas_solo_el_mas(self):
        self.fila.pintar(DESTINO, [])
        self.assertEqual(len(self.casillas()), 1)

    def test_otro_destino_empieza_recogida(self):
        self.fila.pintar(DESTINO, self.con_meta)
        self.casillas()[-1].mousePressEvent(None)
        self.fila.pintar("pajaro_piso4", [])
        self.assertFalse(self.fila.ver_todos)

    def test_cifras_con_punto_de_miles(self):
        self.assertEqual(M.miles(29808), "29.808")
        self.assertEqual(M.miles(8), "8")
        self.assertEqual(M.miles(1234567), "1.234.567")
        self.assertEqual(M.cuenta_meta(self.con_meta[0]), "8/29.808")


if __name__ == "__main__":
    unittest.main()
