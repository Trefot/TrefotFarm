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


class UltimaFaseUnObjetivo(unittest.TestCase):
    """En la Phase 3 de Indura el usuario juega las ultis y los de un objetivo de Sho y Roxy, no los de area."""

    def test_la_estrategia_trae_la_fase_3(self):
        e = M.estrategias.cargar("indura")[0]
        fase3 = e.prioridad_de(3)
        self.assertIs(e.prioridad_de(2), e.prioridad)
        self.assertTrue(all(c.endswith(".ulti") for c in fase3[:4]))
        self.assertEqual(fase3[4:6], ["sh_kusakabe_azul.skill_1", "roxy_of_madness_azul.skill_1"])
        self.assertLess(fase3.index("roxy_of_madness_azul.skill_1"), fase3.index("cleaner_enjin_claro.skill_2"))
        self.assertEqual(sorted(fase3), sorted(e.prioridad), "las mismas cartas, en otro orden")

    def test_la_estrategia_trae_la_fase_1(self):
        # 2026-12-03: empezar con el area de Enjin, el area de Sho y el de un objetivo de Sho
        e = M.estrategias.cargar("indura")[0]
        fase1 = e.prioridad_de(1)
        self.assertEqual(fase1[:3], ["cleaner_enjin_claro.skill_2", "sh_kusakabe_azul.skill_2",
                                     "sh_kusakabe_azul.skill_1"])
        self.assertEqual(sorted(fase1), sorted(e.prioridad), "las mismas cartas, en otro orden")
        self.assertEqual(e.prioridad_de(2), e.prioridad, "la fase 2 sigue con la de siempre")

    def test_elige_el_de_un_objetivo_en_la_fase_3(self):
        from lumen.cartas import Carta, Rango, TipoCarta
        e = M.estrategias.cargar("indura")[0]
        area = Carta(0, (0, 0, 1, 1), None, TipoCarta.NORMAL, Rango.ORO)
        area.nombre = "cleaner_enjin_claro.skill_2"
        uno = Carta(1, (0, 0, 1, 1), None, TipoCarta.NORMAL, Rango.BRONCE)
        uno.nombre = "sh_kusakabe_azul.skill_1"
        self.assertIs(e.elegir([area, uno]), area)
        self.assertIs(e.elegir([area, uno], 3), uno)

    def _modo(self, lecturas):
        m = M.Indura({"partidas": M.AMIGOS, "nivel": "Chaos", "jugar": "Mis cartas", "victorias": 0,
                      "espera": "9.3", "minutos_sin_invitacion": 0})
        m.log = lambda *a, **k: None
        lecturas = iter(lecturas)
        m.leer_fase = lambda p: next(lecturas)
        return m

    def test_la_fase_avanza_de_una_en_una(self):
        m = self._modo([1, 2, None, 3, 1])
        vistas = []
        for _ in range(5):
            m._mirar_fase(None)
            vistas.append(m.fase_pelea)
        self.assertEqual(vistas, [1, 2, 2, 3, 3], "no vuelve atras ni se pierde con una lectura vacia")

    def test_inteligente_sabe_la_fase(self):
        # 2026-12-03: Inteligente creia toda la pelea en la fase 1 (no aprendia nada distinto para la 3)
        m = self._modo([2, 3])
        m._empezar_pelea()
        self.assertEqual(m.jugador.fase, 1)
        m._mirar_fase(None)
        m._mirar_fase(None)
        self.assertEqual(m.jugador.fase, 3)
        self.assertIn("inmunidad_habilidades", {x.tipo for x in m.jugador.mecanicas},
                      "Inteligente sabe lo que pide el jefe en la fase 3 (la ulti quita la inmunidad)")
        mano = [cartas.Carta(0, (0, 0, 1, 1), None, cartas.TipoCarta.NORMAL, cartas.Rango.ORO)]
        m._apuntar(mano, 0)
        self.assertEqual(m.decision_pendiente["fase"], 3, "el diario apunta la fase de cada jugada")
        with mock.patch.object(m.diario, "terminar") as terminar:
            m._cerrar_diario("victoria")
        terminar.assert_called_once_with("victoria", 3)
        m.diario.pelea = None
        m._empezar_pelea()
        self.assertEqual(m.jugador.fase, 1, "la pelea siguiente empieza en la 1")

    def test_un_salto_necesita_dos_lecturas_iguales(self):
        m = self._modo([3, 1, 3, 3])
        vistas = []
        for _ in range(4):
            m._mirar_fase(None)
            vistas.append(m.fase_pelea)
        self.assertEqual(vistas, [1, 1, 1, 3])

    def test_lee_el_letrero(self):
        with mock.patch.object(M.ocr, "disponible", lambda: True), \
                mock.patch.object(M.ocr, "leer_region", lambda p, r, **k: ["Phase 3"]):
            self.assertEqual(M.Indura.leer_fase(object()), 3)
        with mock.patch.object(M.ocr, "disponible", lambda: True), \
                mock.patch.object(M.ocr, "leer_region", lambda p, r, **k: ["Phase l"]):
            self.assertIsNone(M.Indura.leer_fase(object()))

    def test_el_letrero_esta_en_la_region(self):
        import cv2
        from pathlib import Path
        p = cv2.imread(str(Path(__file__).parent / "indura_sala" / "pelea.jpg"))
        import numpy as np
        hsv = cv2.cvtColor(p[95:150, 0:150], cv2.COLOR_BGR2HSV)  # alrededor de la cara del demonio
        dorado = (hsv[..., 0] > 15) & (hsv[..., 0] < 35) & (hsv[..., 1] > 60) & (hsv[..., 2] > 150)
        ys, xs = np.where(dorado)
        x1, y1, x2, y2 = M.REGION_FASE
        self.assertTrue(x1 <= xs.min() and xs.max() <= x2 and y1 <= ys.min() + 95 and ys.max() + 95 <= y2,
                        "el letrero dorado cabe entero en la region")
