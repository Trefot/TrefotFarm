"""Indura con "Mis cartas": ganaba pero a veces tardaba mucho porque dejaba la pelea en AUTO (el usuario, 2026-12-01)."""
import unittest
from unittest import mock

import entorno  # noqa: F401
from lumen import cartas, entrada
from lumen.modos import indura as M


class AutoSoloTrasVariosTurnos(unittest.TestCase):
    def setUp(self):
        self.m = M.Indura({"partidas": M.AMIGOS,
                           "nivel": "Chaos", "jugar": "Mis cartas", "victorias": 0, "espera": "9.3",
                           "minutos_sin_invitacion": 0})
        self.m.log = lambda *a, **k: None
        self.autos = []
        self.m.clic_si = lambda plantilla, p, o, **k: plantilla is M.AUTO and not self.autos.append(1)
        self.libres = [6]
        for parche in (mock.patch.object(cartas, "casillas_libres_demonio", lambda p: self.libres[0]),
                       mock.patch.object(cartas, "leer_mano_demonio", lambda p: []),  # no se reconoce nada
                       mock.patch.object(M.estrategias, "reconocer", lambda e, mano: None),
                       mock.patch.object(entrada, "clic")):
            parche.start()
            self.addCleanup(parche.stop)

    def _turno(self, vistazos=30):
        self.libres = [0]
        self.m._jugar_carta(None, (0, 0))  # fin del turno anterior
        self.libres = [6]
        for _ in range(vistazos):
            self.m._jugar_carta(None, (0, 0))

    def test_muchos_vistazos_en_un_turno_no_ponen_auto(self):
        self._turno(vistazos=60)  # antes: AUTO a la 3.a lectura
        self.assertEqual(self.autos, [])
        self.assertFalse(self.m.auto_puesto)

    def test_auto_al_tercer_turno_sin_reconocer(self):
        self._turno()
        self._turno()
        self.assertEqual(self.autos, [])
        self._turno()
        self.assertEqual(len(self.autos), 1)
        self.assertTrue(self.m.auto_puesto)


class CadaPeleaEmpiezaDeCero(unittest.TestCase):
    def test_no_arrastra_el_auto_de_la_pelea_anterior(self):
        m = M.Indura({"partidas": M.AMIGOS, "nivel": "Chaos", "jugar": "Mis cartas", "victorias": 0,
                      "espera": "9.3", "minutos_sin_invitacion": 0})
        m.log = lambda *a, **k: None
        m.auto_puesto, m.estrategia, m.turnos_sin_reconocer = True, object(), {1, 2, 3}
        with mock.patch.object(M.AUTO, "esta", lambda *a, **k: True):
            self.assertEqual(m.esperar_amigo(None, (0, 0)), "pelea")  # la pelea ya habia empezado
        self.assertFalse(m.auto_puesto)
        self.assertIsNone(m.estrategia)
        self.assertEqual(m.turnos_sin_reconocer, set())


if __name__ == "__main__":
    unittest.main()
