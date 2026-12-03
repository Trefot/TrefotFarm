"""Surtr (Floor 1-3): el bot llega solo a su sala. Capturas reales del 2026-12-03: carrusel con Surtr en el centro,
su lista de pisos ("Hall of Genesis Floor N") y la pantalla del equipo con Start."""

import unittest
from pathlib import Path
from unittest import mock

import entorno  # noqa: F401  (antes que lumen)

from lumen import juego, ocr
from lumen.modos import MODOS
from lumen.vision import leer_imagen

AQUI = Path(__file__).parent

# Lo que leyo la OCR de Windows en las capturas (para probar sin OCR, p. ej. en la nube)
LINEAS = {
    "carrusel": [("Demonic Beast Battle", (169, 150, 217, 18)), ("Ratatoskr", (11, 526, 65, 11)),
                 ("Surtr and the Primordial Flame", (67, 596, 413, 23)),
                 ("Obtain Floor 1 First Clear Reward", (116, 788, 217, 12)),
                 ("Obtain Floor 2 First Clear Reward", (116, 816, 220, 12)),
                 ("Clear Hall of Genesis Floor 3 to receive the guaranteed reward.", (69, 903, 416, 14))],
    "pisos": [("Surtr and the Primordial Flame", (164, 138, 227, 12)), ("Challen�e", (43, 214, 57, 12)),
              ("Reward", (51, 229, 42, 10)), ("Hall of Genesis Floor 3", (215, 322, 139, 11)),
              ("Reward", (391, 348, 37, 9)), ("Hall of Genesis Floor 2", (214, 471, 139, 11)),
              ("Hall of Genesis Floor I", (216, 620, 136, 11)), ("Set Party", (248, 908, 87, 19))],
}


class Surtr(unittest.TestCase):
    def setUp(self):
        self.modo = MODOS["surtr_pisos1a3"]({})

    def _con_ocr(self, nombre):
        lineas = LINEAS[nombre]
        for p in (mock.patch.object(ocr, "disponible", lambda: True),
                  mock.patch.object(ocr, "lineas_con_posicion", lambda img, **k: lineas)):
            p.start()
            self.addCleanup(p.stop)
        return leer_imagen(AQUI / f"surtr_{nombre}.jpg")

    def test_esta_disponible(self):
        self.assertEqual(self.modo.titulo_juego, "Surtr")
        self.assertIs(juego.ORDEN_BESTIAS[-1], juego.surtr)  # el ultimo del carrusel, despues de la rata

    def test_carrusel_por_su_imagen(self):
        p = leer_imagen(AQUI / "surtr_carrusel.jpg")
        self.assertTrue(juego.pantalla_bestias.esta(p))
        self.assertTrue(juego.surtr.esta(p))
        self.assertFalse(juego.rata.esta(p))  # la rata asoma a la izquierda, pero no es la del centro
        self.assertEqual(self.modo._bestia_en_carrusel(p), 5)

    def test_el_carrusel_no_son_los_pisos(self):
        p = self._con_ocr("carrusel")
        self.assertFalse(self.modo._en_pisos(p))  # "Obtain Floor N First Clear Reward" no cuenta

    def test_lista_de_pisos(self):
        p = self._con_ocr("pisos")
        self.assertFalse(juego.pantalla_bestias.esta(p))
        self.assertTrue(self.modo._en_pisos(p))
        self.assertEqual(self.modo._bestia_de_los_pisos(p), 5)  # son los de Surtr, no los de otra bestia
        for piso, y in ((1, 620), (2, 471), (3, 322)):
            self.modo.piso = piso
            self.assertEqual(self.modo._leer_piso(p)[1], y)

    def test_pantalla_del_equipo(self):
        self.assertTrue(juego.empezar.esta(leer_imagen(AQUI / "surtr_preparar.jpg")))

    def test_de_start_pasa_directo_a_la_pelea(self):
        """Surtr no tiene pantalla de carga: tras pulsar Start, ver la pelea (boton de pausa) ya es pelear."""
        pelea = leer_imagen(AQUI / "surtr_pelea.jpg")
        self.modo.diario = mock.MagicMock()
        self.modo.toques_start = 0
        self.assertIsNone(self.modo.preparar(pelea, (0, 0)))  # sin haber pulsado Start no se da por empezada
        self.modo.toques_start = 1
        self.assertEqual(self.modo.preparar(pelea, (0, 0)), "pelea")

    def test_la_ocr_lee_la_captura_real(self):
        if not ocr.disponible():
            self.skipTest("sin la OCR de Windows")
        p = leer_imagen(AQUI / "surtr_pisos.jpg")
        self.assertTrue(self.modo._en_pisos(p))
        self.assertEqual(self.modo._bestia_de_los_pisos(p), 5)


if __name__ == "__main__":
    unittest.main()
