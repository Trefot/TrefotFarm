"""Reglas de Ratatoskr, tal como las explico el usuario jugando una partida (2026-11-09)."""

import unittest

import entorno  # noqa: F401  (antes que lumen)

import cv2
from pathlib import Path

from lumen.modos import bestias_pisos1a3 as B
from lumen.modos import rata as R

C = R.CartaRata


def mano():
    """0 Bleed, 1 Shock, 2 Poison, 3 normal de un objetivo, 4 de area, 5 ulti."""
    return [C(0, {"bleed"}), C(1, {"shock"}), C(2, {"poison"}), C(3), C(4, area=True), C(5, ulti=True)]


class Desventajas(unittest.TestCase):
    def test_solo_las_que_se_aplican(self):
        self.assertEqual(R.desventajas_del_texto("Inflicts damage on one enemy. Shocks for 4 turn(s)."), {"shock"})
        self.assertEqual(R.desventajas_del_texto("Makes target(s) Bleed for 2 turn(s)."), {"bleed"})
        self.assertEqual(R.desventajas_del_texto(
            "Releases 80%. Release: Deals additional damage using remaining damage in Shock, Poison, and Bleed Debuffs."),
            set(), "la definicion de Release las nombra pero no las pone")

    def test_la_que_la_mandaria_donde_ya_esta_no_se_usa(self):
        d = R.decidir(1, 1, 1, {1, 2, 3}, mano(), 1, True)
        self.assertIn(2, d.bloquear, "Poison la manda al 1, donde ya esta")
        self.assertNotIn(0, d.bloquear)


class Piso1(unittest.TestCase):
    def test_a_la_rata_y_al_acabar_el_turno_la_mueve(self):
        d = R.decidir(1, 1, 1, {1, 2, 3}, mano(), 1, True)
        self.assertEqual(d.objetivo, "rata")
        self.assertEqual(d.forzar, {0, 1}, "Bleed o Shock: que no quede en el 1")

    def test_la_desventaja_va_la_ultima(self):
        """2026-12-03: las cartas se ejecutan al final del turno; tras la desventaja la rata salta y lo que iba detras
        caia en el tronco. Mientras haya ataques, las desventajas esperan a la ultima casilla."""
        d = R.decidir(1, 1, 1, {1, 2, 3}, mano(), 4, False)
        self.assertTrue({0, 1, 2} <= d.bloquear)
        self.assertFalse(d.forzar)

    def test_sin_ataques_puede_usar_la_desventaja_antes(self):
        solo = [C(0, {"bleed"}), C(1, {"shock"})]
        d = R.decidir(1, 1, 1, {1, 2, 3}, solo, 3, False)
        self.assertNotIn(0, d.bloquear)

    def test_una_sola_desventaja_por_turno(self):
        d = R.decidir(1, 1, 1, {1, 2, 3}, mano(), 1, True, {"bleed"})
        self.assertTrue({0, 1, 2} <= d.bloquear)
        self.assertFalse(d.forzar, "ya salto: no forzar otra")

    def test_si_solo_quedan_desventajas_las_tira_igual(self):
        """En vivo (2026-12-03) gasto 3 acciones moviendo cartas: el usuario prefiere tirarlas aunque peguen al tronco."""
        cartas = [C(0, {"bleed"}), C(1, {"shock"}), C(2, {"poison"})]
        d = R.decidir(1, 1, 1, {1, 2, 3}, cartas, 3, False, {"bleed"})
        self.assertFalse({0, 1} & d.bloquear)
        self.assertNotIn(2, d.bloquear, "aunque la mande donde ya esta: el juego la mostraba jugable (2026-12-03)")


class TroncoRoto(unittest.TestCase):
    """El usuario (2026-12-03): si el tronco de destino esta roto no hay donde ir, y la desventaja ya no la mueve."""

    def test_floor2_sin_troncos_a_los_lados_las_desventajas_limpian_la_mano(self):
        d = R.decidir(2, 2, 1, {1}, mano(), 4, False)
        self.assertNotIn(0, d.bloquear, "Bleed manda al 3, roto")
        self.assertNotIn(1, d.bloquear, "Shock manda al 2, roto")
        self.assertEqual(d.objetivo, "rata")

    def test_floor2_con_un_lado_vivo_solo_guarda_la_que_va_alli(self):
        d = R.decidir(2, 1, 1, {1, 2}, mano(), 4, False)
        self.assertIn(1, d.bloquear, "Shock la mandaria al 2, que sigue en pie")
        self.assertNotIn(0, d.bloquear, "Bleed va al 3, roto")

    def test_floor1_la_que_no_la_mueve_no_espera_a_la_ultima(self):
        d = R.decidir(1, 1, 1, {1, 2}, mano(), 4, False)
        self.assertNotIn(0, d.bloquear, "Bleed al 3 roto: es como un ataque")
        self.assertIn(1, d.bloquear, "Shock al 2: la moveria, a la ultima casilla")


class Piso2(unittest.TestCase):
    def test_romper_troncos_sin_moverla(self):
        d = R.decidir(2, 1, 1, {1, 2, 3}, mano(), 4, False)
        self.assertIn(d.objetivo, (2, 3))
        self.assertTrue({0, 1, 2} <= d.bloquear, "no moverla mientras haya troncos")

    def test_sin_troncos_a_la_rata_y_guarda_un_poison(self):
        d = R.decidir(2, 1, 1, {1}, mano(), 4, False)
        self.assertEqual(d.objetivo, "rata")
        self.assertIn(2, d.bloquear, "el unico Poison se guarda")


class Piso3(unittest.TestCase):
    def test_con_las_tres_desventajas_las_lanza(self):
        d = R.decidir(3, 1, 1, {1, 2, 3}, mano(), 4, False)
        self.assertEqual(d.forzar, {0, 1, 2})

    def test_sin_las_tres_las_guarda_y_sin_ultis(self):
        cartas = [c for c in mano() if c.indice != 1]  # falta el Shock
        d = R.decidir(3, 1, 1, {1, 2, 3}, cartas, 4, False)
        self.assertTrue({0, 2, 5} <= d.bloquear, "guardar desventajas; la ulti la moveria al azar")
        self.assertEqual(d.objetivo, 2)

    def test_sin_nada_que_jugar_tira_las_desventajas_repetidas(self):
        """En vivo (2026-12-03): sin Shock, con ultis y area, perdio turnos enteros moviendo cartas."""
        cartas = [C(0, {"bleed"}), C(1, {"bleed"}), C(2, {"poison"}), C(3, area=True), C(4, ulti=True)]
        d = R.decidir(3, 1, 1, {1, 2, 3}, cartas, 4, False, golpes_area=2)  # el destino ya no aguanta mas area
        self.assertNotIn(1, d.bloquear, "el Bleed repetido")
        self.assertTrue({0, 2, 3, 4} <= d.bloquear, "una de cada se guarda; area y ulti, no")

    def test_sin_repetidas_tira_las_que_tiene(self):
        cartas = [C(0, {"bleed"}), C(2, {"poison"}), C(3, area=True), C(4, ulti=True)]
        d = R.decidir(3, 1, 1, {1, 2, 3}, cartas, 4, False, golpes_area=2)
        self.assertFalse({0, 2} & d.bloquear)
        self.assertTrue({3, 4} <= d.bloquear)

    def test_tras_el_trio_nada_de_area(self):
        """En vivo (2026-12-03): tras el trio, un area rompio el tronco de destino."""
        cartas = [C(3), C(4, area=True)]
        d = R.decidir(3, 2, 1, {1, 2, 3}, cartas, 1, True, {"bleed", "shock", "poison"})
        self.assertIn(4, d.bloquear)
        self.assertNotIn(3, d.bloquear)

    def test_area_mientras_el_tronco_de_destino_aguante(self):
        """El usuario (2026-12-03): un tronco aguanta unas 3 cartas de area; se lanzan si se pueden lanzar."""
        cartas = [C(3), C(4, area=True), R.CartaRata(6, area=True, peso=2)]
        d = R.decidir(3, 1, 1, {1, 2, 3}, cartas, 4, False, golpes_area=0)
        self.assertFalse({4, 6} & d.bloquear)
        d = R.decidir(3, 1, 1, {1, 2, 3}, cartas, 4, False, golpes_area=1)
        self.assertNotIn(4, d.bloquear, "1 + 1 = 2: aun aguanta")
        self.assertIn(6, d.bloquear, "1 + 2 = 3 (oro): lo romperia")
        d = R.decidir(3, 1, 1, {1, 2, 3}, cartas, 4, False, golpes_area=2)
        self.assertTrue({4, 6} <= d.bloquear)

    def test_si_solo_quedan_de_area_las_tira(self):
        """En vivo (2026-12-03): con solo cartas de area y una ulti, movia cartas."""
        cartas = [C(2, area=True), C(6, area=True), C(5, ulti=True, area=True)]
        d = R.decidir(3, 1, 1, {1, 2, 3}, cartas, 3, False)
        self.assertFalse({2, 6} & d.bloquear)
        self.assertIn(5, d.bloquear, "la ulti la moveria al azar")

    def test_la_desventaja_que_no_la_mueve_se_usa(self):
        """El usuario (2026-12-03): uso las desventajas cuando no hay tronco donde moverla (guardando una de cada)."""
        cartas = [C(0, {"bleed"}), C(1, {"bleed"}), C(2, {"poison"}), C(3)]
        d = R.decidir(3, 2, 1, {1, 2}, cartas, 4, False)  # el 3 roto: Bleed ya no la mueve
        self.assertNotIn(1, d.bloquear, "el Bleed de sobra")
        self.assertIn(0, d.bloquear, "uno se guarda para el trio")

    def test_sin_a_donde_moverse_ultis_libres(self):
        cartas = [C(0, {"bleed"}), C(3), C(5, ulti=True)]
        d = R.decidir(3, 2, 1, {1}, cartas, 4, False)
        self.assertNotIn(5, d.bloquear)

    def test_apuesta_con_una_ulti_de_un_objetivo(self):
        """Sin desventajas y con solo 2 troncos (uno el de destino): una ulti que no sea de area, a la rata."""
        cartas = [C(3), C(4, ulti=True, area=True), C(5, ulti=True)]
        d = R.decidir(3, 2, 1, {1, 2}, cartas, 4, False)
        self.assertEqual(d.forzar, {5})
        self.assertIn(4, d.bloquear, "solo UNA ulti")
        self.assertEqual(d.objetivo, "rata")

    def test_con_desventajas_no_apuesta(self):
        cartas = [C(0, {"shock"}), C(3), C(5, ulti=True)]
        d = R.decidir(3, 2, 1, {1, 2}, cartas, 4, False)
        self.assertFalse(d.forzar)
        self.assertIn(5, d.bloquear)

    def test_ulti_de_ultimo_recurso_con_el_tronco_2_roto(self):
        cartas = [c for c in mano() if c.indice != 1]
        d = R.decidir(3, 3, 1, {1, 3}, cartas, 4, False)
        self.assertEqual(d.forzar, {5})

    def test_colocada_rompe_los_otros_sin_pegarle_y_guarda_las_tres(self):
        d = R.decidir(3, 1, 3, {1, 2, 3}, mano(), 4, False)
        self.assertIn(d.objetivo, (1, 2))
        self.assertTrue({4, 5} <= d.bloquear, "area y ulti le pegarian a ella (rebota)")
        self.assertTrue({0, 1, 2} <= d.bloquear, "para la fase siguiente")

    def test_sin_troncos_la_remata(self):
        d = R.decidir(3, 3, 3, {3}, mano(), 4, False)
        self.assertEqual(d.objetivo, "rata")
        self.assertFalse({4, 5} & d.bloquear)


class EnPantalla(unittest.TestCase):
    def leer(self, nombre):
        return cv2.imread(str(Path(__file__).with_name(f"{nombre}.png")))

    def test_donde_esta_la_rata_y_que_troncos_viven(self):
        m = B.RataPisos1a3({"jugar": "Inteligente"})
        self.assertEqual(m.rata_tronco(self.leer("rata_centro")), 1)
        self.assertEqual(m.rata_tronco(self.leer("rata_derecha")), 3)
        p = self.leer("rata_f3")
        self.assertEqual(m.rata_tronco(p), 2)
        self.assertEqual(m.troncos_vivos(p), {1, 2, 3})


if __name__ == "__main__":
    unittest.main()


class CadaTurno(unittest.TestCase):
    def test_marca_el_objetivo_al_empezar_cada_turno(self):
        from unittest import mock

        from lumen import entrada

        m = B.RataPisos1a3({"jugar": "Inteligente"})
        m.piso = 1
        p = cv2.imread(str(Path(__file__).with_name("rata_centro.png")))
        clics = []
        with mock.patch.object(entrada, "clic", lambda r, o, **k: clics.append(r)), \
                mock.patch.object(m, "capturar", lambda: (p, (0, 0))), \
                mock.patch.object(m, "_detectar_fase", lambda p, h: 1), \
                mock.patch.object(B.BestiaPisos1a3, "_empezar_turno", lambda s, p, h: None), \
                mock.patch.object(m, "log", lambda *a, **k: None):
            m._empezar_turno(p, 4)
            m._empezar_turno(p, 4)
        self.assertEqual(clics, [B.RataPisos1a3.ESPIRALES["centro"][1]] * 2, "a la rata, en el tronco del centro")


class Pasivas(unittest.TestCase):
    """La pasiva de Valenti azul: sus ataques de area envenenan (lo senalo el usuario, 2026-11-09)."""

    def test_valenti_azul_y_jormungand_rojo_dan_las_tres(self):
        from lumen.cartas import Carta, Rango, TipoCarta as T

        m = B.RataPisos1a3({"jugar": "Inteligente"})
        nombres = ["valenti_of_obsession_azul.skill_1", "valenti_of_obsession_azul.skill_2",
                   "valenti_of_obsession_azul.ulti", "world_serpent_jormungand_rojo.skill_2"]
        mano = [Carta(i, tipo=T.ULTI if n.endswith("ulti") else T.NORMAL, rango=Rango.ULTI if n.endswith("ulti")
                      else Rango.BRONCE, nombre=n) for i, n in enumerate(nombres)]
        desventajas = [c.desventajas for c in m._cartas_rata(mano)]
        self.assertEqual(desventajas, [{"shock"}, {"poison"}, {"poison"}, {"bleed"}])

    def test_texto_de_la_pasiva(self):
        texto = ("If the hero uses an all-target attack and deals damage, enemies hit by the attack are Poisoned for "
                 "2 turns.")
        self.assertEqual(R.desventajas_de_pasiva(texto), {"area": {"poison"}, "uno": set()})


class Piso2EnElJuego(unittest.TestCase):
    """Prueba del 2026-11-09: la rata se fue al tronco 3 y el area rompio el del centro."""

    def test_si_sale_del_centro_la_devuelve_con_poison(self):
        d = R.decidir(2, 1, 3, {1, 2, 3}, mano(), 4, False)
        self.assertEqual(d.forzar, {2}, "Poison la trae al tronco 1")
        self.assertTrue({0, 1} <= d.bloquear, "Bleed y Shock la sacarian otra vez")

    def test_el_area_que_envenena_por_la_pasiva_no_se_bloquea(self):
        valenti_area = C(4, {"poison"}, area=True, pasiva={"poison"})  # Valenti azul: su area envenena
        d = R.decidir(2, 1, 1, {1, 2, 3}, [C(0, {"bleed"}), valenti_area], 4, False)
        self.assertNotIn(4, d.bloquear, "el juego deja jugarla y la rata sigue en el centro")
        self.assertIn(0, d.bloquear)

    def test_troncos_del_floor_2_por_su_espiral(self):
        m = B.RataPisos1a3({"jugar": "Inteligente"})
        m.piso = 2
        leer = lambda n: cv2.imread(str(Path(__file__).with_name(f"{n}.png")))  # noqa: E731
        self.assertEqual(m.troncos_vivos(leer("rata_f2_tres")), {1, 2, 3})
        self.assertEqual(m.troncos_vivos(leer("rata_f2_solo_der")), {3}, "la barra se ve negra, pero sigue en pie")
        self.assertEqual(m.troncos_vivos(leer("rata_f2_solo_centro")), {1})

    def test_fuera_del_centro_y_sin_poison_nada_de_area(self):
        """Run del 2026-11-09: con la rata bajada, el area rompio el tronco 1 y quedo inmortal."""
        cartas = [C(0, {"bleed"}), C(3), C(4, area=True), C(5, ulti=True)]
        d = R.decidir(2, 2, None, {1}, cartas, 4, False)  # se ve la espiral del 1: no esta encima
        self.assertTrue({4, 5} <= d.bloquear)
        self.assertNotIn(3, d.bloquear, "un ataque a un objetivo, a la rata, si")
        self.assertNotIn(0, d.bloquear, "el 3 esta roto: el Bleed ya no la mueve (el usuario, 2026-12-03)")
        self.assertEqual(d.objetivo, "rata")

    def test_fuera_y_sin_poison_bleed_y_shock_se_usan(self):
        """En vivo (2026-12-03): fuera del centro y sin Poison perdia turnos enteros moviendo cartas."""
        cartas = [C(0, {"bleed"}), C(1, {"shock"}), C(4, area=True), C(5, ulti=True)]
        d = R.decidir(2, 2, 3, {1, 2, 3}, cartas, 4, False)
        self.assertNotIn(1, d.bloquear, "Shock: del 3 al 2, sigue fuera")
        self.assertTrue({4, 5} <= d.bloquear)

    def test_fuera_sin_nada_mas_una_ulti_de_un_objetivo(self):
        cartas = [C(4, area=True), C(5, ulti=True), C(6, ulti=True, area=True)]
        d = R.decidir(2, 2, 3, {1, 2, 3}, cartas, 4, False)
        self.assertNotIn(5, d.bloquear)
        self.assertTrue({4, 6} <= d.bloquear)

    def test_tras_el_poison_el_area_ya_no_rompe_el_centro(self):
        """En vivo (2026-12-03): tras el Poison movia cartas; al ejecutarse ya estara encima del 1."""
        cartas = [C(3), C(4, area=True)]
        d = R.decidir(2, 1, 2, {1, 2, 3}, cartas, 3, False, {"poison"})
        self.assertNotIn(4, d.bloquear)

    def test_encima_del_centro_y_troncos_rotos_mucho_dano(self):
        d = R.decidir(2, 2, 1, {1}, mano(), 4, False)
        self.assertEqual(d.objetivo, "rata")
        self.assertFalse({4, 5} & d.bloquear, "area y ulti libres")

    def test_la_rata_tiene_mas_tiempo(self):
        self.assertGreater(B.RataPisos1a3.MINUTOS_PELEA, 8)


class Piso3Trio(unittest.TestCase):
    """Prueba del 2026-11-09: jugaba la primera desventaja del trio y despues guardaba las otras dos."""

    def test_acaba_el_trio_empezado(self):
        cartas = [C(0, {"bleed"}), C(2, {"poison"}), C(3), C(5, ulti=True)]
        d = R.decidir(3, 1, 1, {1, 2, 3}, cartas, 3, False, {"shock"})
        self.assertEqual(d.forzar, {0, 2}, "faltan Bleed y Poison: van ya")

    def test_con_las_tres_puestas_guarda_el_resto(self):
        d = R.decidir(3, 1, 1, {1, 2, 3}, mano(), 1, True, {"shock", "bleed", "poison"})
        self.assertTrue({0, 1, 2, 5} <= d.bloquear)
        self.assertFalse(d.forzar)

    def test_el_modo_recuerda_lo_que_jugo(self):
        m = B.RataPisos1a3({"jugar": "Inteligente"})
        cartas = [type("C", (), {"posicion": 7})(), type("C", (), {"posicion": 3})()]
        m._cartas_rata = lambda mano: [C(0, {"shock"}), C(1)]
        m._apuntar_desventajas((7, None, False), cartas)
        m._apuntar_desventajas(((3, 7), None, False), cartas)  # mover no cuenta
        self.assertEqual(m._puestas_turno, {"shock"})


class Piso3Objetivo(unittest.TestCase):
    """Prueba del 2026-11-09: el Shock de un objetivo fue al tronco marcado, no a la rata."""

    def test_el_trio_va_a_la_rata(self):
        d = R.decidir(3, 1, 1, {1, 2, 3}, mano(), 4, False)
        self.assertEqual(d.objetivo, "rata")

    def test_cambia_la_marca_a_mitad_de_turno(self):
        from unittest import mock
        from lumen import entrada

        m = B.RataPisos1a3({"jugar": "Inteligente"})
        m.piso, m.objetivo_actual = 3, "tronco 2"
        clics = []
        with mock.patch.object(entrada, "clic", lambda punto, o, **k: clics.append(punto)), \
                mock.patch.object(m, "capturar", lambda: (None, (0, 0))), \
                mock.patch.object(m, "log", lambda *a, **k: None):
            m._cambiar_objetivo("rata")
            m._cambiar_objetivo("rata")
        self.assertEqual(len(clics), 1, "una vez, y no repite si ya la tiene marcada")
        self.assertEqual(m.objetivo_actual, "rata")


class Piso3Fase2(unittest.TestCase):
    """Prueba del 2026-11-09: en la fase 2 tiro 4 ultis seguidas y el area rompio el tronco de destino."""

    def test_en_la_fase_2_no_hay_ulti_de_recurso(self):
        d = R.decidir(3, 2, 3, {1, 3}, [C(0, {"bleed"}), C(3), C(4, area=True), C(5, ulti=True)], 4, False)
        self.assertFalse(d.forzar)
        self.assertTrue({0, 4, 5} <= d.bloquear, "sin ultis ni area; solo de un objetivo")
        self.assertNotIn(3, d.bloquear)

    def test_en_la_fase_3_solo_una_ulti_por_turno(self):
        cartas = [C(3), C(5, ulti=True), C(6, ulti=True)]
        self.assertEqual(R.decidir(3, 3, 1, {1, 3}, cartas, 4, False).forzar, {5})
        d = R.decidir(3, 3, 1, {1, 3}, cartas, 3, False, {"ulti"})
        self.assertFalse(d.forzar)
        self.assertIn(6, d.bloquear)
