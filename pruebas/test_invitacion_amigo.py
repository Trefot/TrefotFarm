"""Demonios: aceptar la invitacion de un amigo (foto del usuario del 2026-11-27, Indura Chaos)."""
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

import entorno  # noqa: F401
from lumen.modos import indura as M
from lumen.vision import leer_imagen

FOTO = leer_imagen(Path(__file__).with_name("invitacion_amigo.jpg"))
NEGRA = np.zeros((940, 550, 3), np.uint8)


class Reconocer(unittest.TestCase):
    def test_ve_accept_invitation(self):
        rect = M.ACEPTAR_AMIGO.buscar(FOTO, 0.8)
        self.assertIsNotNone(rect)
        x, y, w, h = rect
        self.assertTrue(290 < x + w / 2 < 430 and 750 < y + h / 2 < 800)  # el verde, no "View Later"

    def test_no_la_confunde_con_la_de_tiempo_real(self):
        self.assertFalse(M.ACEPTAR.esta(FOTO, 0.7))


class Esperar(unittest.TestCase):
    def setUp(self):
        self.m = M.Indura({"partidas": M.AMIGOS, "nivel": "Chaos", "victorias": 0, "jugar": "AUTO",
                           "espera": "9.3", "minutos_sin_invitacion": 20})
        self.m.log = lambda *a, **k: None
        self.capturas = []
        self.m.capturar = lambda: (self.capturas.pop(0) if self.capturas else NEGRA, (0, 0))
        self.toques = []
        parche = mock.patch.object(M.entrada, "clic", side_effect=lambda r, o, espera=0: self.toques.append(r))
        parche.start()
        self.addCleanup(parche.stop)
        for p in (mock.patch.object(M.control, "esperar"), mock.patch.object(M.control, "revisar")):
            p.start()
            self.addCleanup(p.stop)

    def test_empieza_esperando_y_vuelve_a_esperar(self):
        self.assertEqual(self.m.estado_inicial(), "buscar")
        self.assertEqual(self.m.estados()["buscar"], self.m.esperar_amigo)
        self.assertEqual(self.m._volver(), "buscar")
        buscar = M.Indura({"partidas": M.BUSCAR, "nivel": "Chaos"})
        self.assertEqual((buscar.estado_inicial(), buscar._volver()), ("ir_a_indura", "ir_a_indura"))

    def test_acepta_y_va_a_la_sala(self):
        self.assertEqual(self.m.esperar_amigo(FOTO, (0, 0)), "preparar")
        self.assertEqual(len(self.toques), 1)

    def test_otro_demonio_lo_deja_para_luego(self):
        otra = FOTO.copy()
        otra[585:620, 150:400] = 0  # sin el titulo "Indura of Retribution"
        clics = []
        with mock.patch.object(self.m, "clic_si", side_effect=lambda pl, p, o, umbral=0.7, punto=None, espera=0.25:
                               pl.esta(p, umbral) and not clics.append(pl.nombre)):
            self.assertIsNone(self.m.esperar_amigo(otra, (0, 0)))
        self.assertEqual(clics, ["ver_luego"])

    def test_buzon_abre_invites_y_acepta_la_de_indura(self):
        carpeta = Path(__file__).with_name("indura_sala")
        buzon, invites = leer_imagen(carpeta / "buzon.jpg"), leer_imagen(carpeta / "buzon_invites.jpg")
        menu = leer_imagen(carpeta / "menu_death_match.jpg")
        clics = []
        with mock.patch.object(self.m, "clic_si", side_effect=lambda pl, p, o, umbral=0.7, punto=None, espera=0.25:
                               pl.esta(p, umbral) and not clics.append(pl.nombre)):
            self.assertIsNone(self.m.esperar_amigo(menu, (0, 0)))  # abre el sobre
            self.assertEqual(clics, ["sobre"])
            self.assertIsNone(self.m.esperar_amigo(buzon, (0, 0)))  # pestana Invites
            self.assertEqual(clics[-1], "pestana_invites")
            # pulsa el Accept de la fila y se queda: sale la ventana de la invitacion (foto del 2026-12-01)
            self.assertIsNone(self.m.esperar_amigo(invites, (0, 0)))
            x, y, w, h = self.toques[-1]
            self.assertTrue(420 < x + 9 < 520 and 370 < y < 520)  # el Accept verde de la fila de Indura
            # la ventana sale con el buzon detras: aunque el titulo no se reconozca, se acepta
            with mock.patch.object(M.INVITACION_INDURA, "esta", return_value=False):
                self.assertEqual(self.m.esperar_amigo(FOTO, (0, 0)), "preparar")
        self.assertNotIn("ver_luego", clics)

    def test_buzon_sin_indura_cierra_y_espera(self):
        invites = leer_imagen(Path(__file__).with_name("indura_sala") / "buzon_invites.jpg").copy()
        invites[440:480, 290:440] = 240  # sin "Indura of Retribution"
        clics = []
        with mock.patch.object(self.m, "clic_si", side_effect=lambda pl, p, o, umbral=0.7, punto=None, espera=0.25:
                               pl.esta(p, umbral) and not clics.append(pl.nombre)):
            self.assertIsNone(self.m.esperar_amigo(invites, (0, 0)))
            self.assertEqual(clics, ["invitar_cerrar"])
            self.assertIsNone(self.m.esperar_amigo(leer_imagen(Path(__file__).with_name("indura_sala") / "menu_death_match.jpg"), (0, 0)))
            self.assertEqual(clics, ["invitar_cerrar"])  # no vuelve a abrir el sobre hasta pasados 20 s
        self.assertEqual(self.toques, [])

    def test_si_el_toque_no_entra_sigue_esperando(self):
        self.capturas = [FOTO]
        self.assertIsNone(self.m.esperar_amigo(FOTO, (0, 0)))

    def test_sin_invitacion_espera_y_al_final_termina(self):
        self.assertIsNone(self.m.esperar_amigo(NEGRA, (0, 0)))
        self.assertEqual(self.toques, [])
        self.m.buscando_desde -= 21 * 60
        with self.assertRaises(M.TerminarModo):
            self.m.esperar_amigo(NEGRA, (0, 0))


if __name__ == "__main__":
    unittest.main()
