"""Cartas del botin: en la victoria sale el reverso (solo la rareza) y la carta se saca de la tabla del modo.
Fotos reales del 2026-11-09/10, donde salian como "Sin nombre (46/47/48)"."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

import entorno  # noqa: F401
from lumen import botin
from lumen.vision import leer_imagen

AQUI = Path(__file__).parent


class BotinCartas(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        raiz = Path(self.tmp.name)
        for nombre, valor in (
            ("CARPETA", raiz / "objetos"),
            ("CATALOGO", raiz / "catalogo.yaml"),
            ("CATALOGO_BASE", raiz / "base.yaml"),
            ("GALERIA", raiz / "galeria.yaml"),
        ):
            p = mock.patch.object(botin, nombre, valor)
            p.start()
            self.addCleanup(p.stop)

    def _icono(self, foto, columna):
        pantalla = leer_imagen(AQUI / foto)
        x, y = botin.casillas(pantalla)[columna]
        return botin.icono(pantalla[y:y + botin.LADO, x:x + botin.LADO])

    def test_reconoce_la_rareza_del_reverso(self):
        self.assertEqual(botin.reverso_carta(self._icono("botin_cartas_perros_piso4_v7.jpg", 4)), "R")
        self.assertEqual(botin.reverso_carta(self._icono("botin_cartas_perros_piso4_v3.jpg", 3)), "UR")
        self.assertEqual(botin.reverso_carta(self._icono("botin_cartas_indura_v1.jpg", 2)), "SSR")
        # Lo que no es una carta no es un reverso (garra, cubo de esencia, orbe)
        for col in (0, 1, 3):
            self.assertIsNone(botin.reverso_carta(self._icono("botin_cartas_perros_piso4_v7.jpg", col)))

    def test_carta_r_es_la_del_modo(self):
        """El objeto 48: en los perros F4 es el Campamento; en el pajaro F4, su Campo de batalla."""
        icono = self._icono("botin_cartas_perros_piso4_v7.jpg", 4)
        catalogo = {}
        oid = botin.identificar_verificado(icono, catalogo, "perros_piso4")
        self.assertEqual(oid, "premio_campamento_aliadas")
        self.assertEqual(catalogo[oid]["nombre"], "Campamento de las fuerzas aliadas")
        self.assertEqual(catalogo[oid]["premio"], "campamento_aliadas")
        self.assertEqual(botin.identificar_verificado(icono, catalogo, "pajaro_piso4"), "premio_campo_hraesvelgr")

    def test_varias_cartas_de_la_misma_rareza_cuentan_juntas(self):
        icono = self._icono("botin_cartas_perros_piso4_v3.jpg", 3)
        catalogo = {}
        oid = botin.identificar_verificado(icono, catalogo, "perros_piso4")
        self.assertEqual(oid, "carta_ur_perros_piso4")
        self.assertEqual(catalogo[oid]["nombre"], "Carta UR (Hati, Skoll o Mural antiguo)")

    def test_ssr_de_indura_es_el_eliminador_oscuro(self):
        catalogo = {}
        oid = botin.identificar_verificado(self._icono("botin_cartas_indura_v1.jpg", 2), catalogo, "indura")
        self.assertEqual(oid, "premio_carta_eliminador_oscuro")

    def test_sin_modo_o_sin_esa_rareza_queda_pendiente(self):
        icono = self._icono("botin_cartas_perros_piso4_v7.jpg", 4)
        catalogo = {}
        self.assertIsNone(botin.identificar_verificado(icono, catalogo))
        self.assertIsNone(botin.identificar_verificado(icono, catalogo, "indura"))  # Indura no da cartas R
        self.assertEqual(catalogo, {})

    def test_el_nombre_que_ponga_el_usuario_se_respeta(self):
        icono = self._icono("botin_cartas_perros_piso4_v7.jpg", 4)
        catalogo = {"premio_campamento_aliadas": {"nombre": "Campamento"}}
        botin.identificar_verificado(icono, catalogo, "perros_piso4")
        self.assertEqual(catalogo["premio_campamento_aliadas"]["nombre"], "Campamento")

    def test_foto_entera_cuenta_la_carta(self):
        datos = botin.analizar(leer_imagen(AQUI / "botin_cartas_perros_piso4_v7.jpg"), modo="perros_piso4")
        self.assertEqual(datos["objetos"].get("premio_campamento_aliadas"), 1)


if __name__ == "__main__":
    unittest.main()
