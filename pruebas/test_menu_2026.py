"""Menu Battle nuevo (actualizacion del juego, 2026-11-27): captura real con el nombre tapado."""
import unittest
from pathlib import Path

import cv2

from lumen import juego
from lumen.modos import fuerte_solgres as F, indura as I


class MenuBattle2026(unittest.TestCase):
    def setUp(self):
        self.p = cv2.imread(str(Path(__file__).with_name("menu_batalla_2026.png")))

    def test_reconoce_las_casillas(self):
        self.assertTrue(F.MAZMORRA_ORO.esta(self.p))
        self.assertTrue(F.ESPECIAL_FS.esta(self.p))
        self.assertTrue(I.BOSS_BATTLE.esta(self.p, 0.75))

    def test_las_casillas_estan_en_su_sitio(self):
        x, y, w, h = F.MAZMORRA_ORO.buscar(self.p)
        self.assertTrue(160 < x + w / 2 < 270 and 460 < y < 500, "Gold Dungeon")
        x, y, w, h = I.BOSS_BATTLE.buscar(self.p, 0.75)
        self.assertTrue(160 < x + w / 2 < 270 and 740 < y < 790, "Death Match")

    def test_no_se_confunden_con_otras_pantallas(self):
        otra = cv2.imread(str(Path(__file__).with_name("oro_lista_pisos.png")))
        self.assertFalse(F.MAZMORRA_ORO.esta(otra))
        self.assertFalse(I.BOSS_BATTLE.esta(otra, 0.75))


    def test_bestias_en_la_pestana_weekly(self):
        semanal = cv2.imread(str(Path(__file__).with_name("menu_weekly_2026.png")))
        self.assertTrue(juego.pestana_weekly.esta(self.p, 0.85), "en Daily: tocar Weekly")
        self.assertFalse(juego.pestana_weekly.esta(semanal, 0.85), "ya en Weekly: no tocarla")
        self.assertTrue(juego.nido_criaturas.esta(semanal))
        self.assertFalse(juego.nido_criaturas.esta(self.p))


    def test_ruleta_de_anuncios(self):
        ruleta = cv2.imread(str(Path(__file__).with_name("ad_bonus.png")))
        self.assertTrue(juego.anuncio_ruleta.esta(ruleta, 0.8))
        self.assertFalse(juego.anuncio_ruleta.esta(self.p, 0.8))
        self.assertFalse(juego.anuncio_ruleta.esta(cv2.imread(str(Path(__file__).with_name("resultado_tickets.png"))), 0.8))



class NivelesDemonio(unittest.TestCase):
    """Ventana nueva de Real-time Join Request: "No veo el nivel Normal de Red Demon" sin parar (2026-11-27)."""

    def _modo(self, lineas):
        from unittest import mock
        from lumen import entrada, ocr
        m = I.Indura.__new__(I.Indura)
        m.nombre, m.log = "Red Demon", lambda *a, **k: None
        self.clics, self.arrastres = [], []
        self.parches = [mock.patch.object(ocr, "disponible", lambda: True),
                        mock.patch.object(ocr, "lineas_con_posicion", lambda p, **k: lineas),
                        mock.patch.object(entrada, "clic", lambda pt, o, espera=0: self.clics.append(pt)),
                        mock.patch.object(entrada, "arrastrar", lambda a, b, o, *x, **k: self.arrastres.append((a, b)))]
        for pa in self.parches:
            pa.start()
            self.addCleanup(pa.stop)
        return m

    def test_toca_el_nivel_que_lee(self):
        m = self._modo([("Normal", (150, 626, 61, 13)), ("Hard", (358, 626, 41, 14))])
        self.assertTrue(m._nivel_por_texto(None, (0, 0), "Hard"))
        self.assertEqual(self.clics, [(378, 633)])

    def test_desliza_hacia_los_niveles_altos(self):
        m = self._modo([("Normal", (150, 626, 61, 13)), ("Hard", (358, 626, 41, 14))])
        self.assertFalse(m._nivel_por_texto(None, (0, 0), "Chaos"))
        self.assertEqual(self.arrastres, [I.DESLIZAR_NIVELES])

    def test_desliza_hacia_los_niveles_bajos(self):
        m = self._modo([("Hell", (150, 626, 40, 13)), ("Chaos", (358, 626, 50, 14))])
        self.assertFalse(m._nivel_por_texto(None, (0, 0), "Normal"))
        self.assertEqual(self.arrastres, [I.DESLIZAR_NIVELES[::-1]])

    def test_la_pestana_de_indura_cae_dentro_de_la_ventana_nueva(self):
        """En (490, 258) tocaba fuera de la pestana: la ventana se cerraba y Indura quedaba en bucle 45 min."""
        x, y = I.PESTANA_INDURA
        self.assertTrue(270 <= y <= 315 and 455 <= x <= 530)

    def test_indura_sigue_al_nivel_tras_dos_toques_a_la_pestana(self):
        from unittest import mock
        p = cv2.imread(str(Path(__file__).with_name("niveles_demonio_2026.png")))
        m = self._modo([("Chaos", (150, 626, 50, 13))])
        m.nombre, m.valores, m.pestana_elegida, m.pestana_forzada = "Indura", {"nivel": "Chaos"}, False, False
        puntos = []
        m.clic_si = lambda plantilla, p, o, punto=None, **k: puntos.append(punto) or False
        with mock.patch.object(I.VENTANA_UNION, "esta", lambda *a, **k: True),              mock.patch.object(type(m.pestana_elegida_img), "esta", lambda *a, **k: False):
            self.assertIsNone(m.elegir(p, (0, 0)))
            self.assertIsNone(m.elegir(p, (0, 0)))
            self.assertEqual(puntos, [I.PESTANA_INDURA, I.PESTANA_INDURA])
            self.assertEqual(m.elegir(p, (0, 0)), "buscar")
        self.assertIn((175, 632), self.clics)

    def test_la_ocr_lee_la_captura_real(self):
        from lumen import ocr
        if not ocr.disponible():
            self.skipTest("sin OCR")
        p = cv2.imread(str(Path(__file__).with_name("niveles_demonio_2026.png")))
        textos = [t for t, (x, y, w, h) in ocr.lineas_con_posicion(p) if I.FRANJA_NIVELES[0] <= y + h // 2 <= I.FRANJA_NIVELES[1]]
        self.assertIn("Normal", textos)


if __name__ == "__main__":
    unittest.main()


class DeathMatchEnDaily(unittest.TestCase):
    """El menu Battle recuerda la ultima pestana: abierto en Weekly, Indura no encontraba Death Match (2026-12-01)."""

    def _toques(self, captura):
        from unittest import mock
        from lumen import entrada
        m = I.Indura({"nivel": "Chaos", "partidas": I.BUSCAR})
        m.log = lambda *a, **k: None
        toques = []
        with mock.patch.object(entrada, "clic", lambda pt, o, espera=0: toques.append(pt)):
            m.ir_a_indura(cv2.imread(str(Path(__file__).with_name(captura))), (0, 0))
        return toques

    def test_en_weekly_toca_daily(self):
        toques = self._toques("menu_weekly_2026.png")
        self.assertEqual(len(toques), 1)
        x, y, w, h = toques[0]
        self.assertTrue(238 <= x <= 302 and 139 <= y <= 161, toques)

    def test_en_daily_toca_death_match(self):
        toques = self._toques("menu_batalla_2026.png")
        self.assertEqual(len(toques), 1)
        x, y, w, h = toques[0]
        self.assertTrue(160 < x + w / 2 < 270 and 740 < y < 790, toques)


class MenuDeathMatchSinIcono(unittest.TestCase):
    """Indura (Buscar partidas): en el menu Death Match no encontraba "Join Real-time" y se quedaba congelado sin
    decir nada (2026-12-01). Ahora reconoce el menu por la tarjeta de Indura y, ante una pantalla desconocida, lo dice
    y vuelve atras."""

    def setUp(self):
        from unittest import mock
        from lumen import entrada
        self.m = I.Indura({"nivel": "Chaos", "partidas": I.BUSCAR})
        self.mensajes, self.toques = [], []
        self.m.log = lambda texto, *a, **k: self.mensajes.append(texto)
        parche = mock.patch.object(entrada, "clic", lambda pt, o, espera=0: self.toques.append(pt))
        parche.start()
        self.addCleanup(parche.stop)

    def _captura(self, nombre):
        return cv2.imread(str(Path(__file__).parent / nombre))

    def test_toca_join_real_time_con_el_icono(self):
        self.m.ir_a_indura(self._captura("indura_sala/menu_death_match.jpg"), (0, 0))
        self.assertEqual(len(self.toques), 1)
        x, y, w, h = self.toques[0]
        self.assertTrue(460 <= x + w / 2 <= 520 and 215 <= y + h / 2 <= 260, self.toques)

    def test_sin_icono_toca_el_sitio_del_boton(self):
        from unittest import mock
        with mock.patch.object(I.TIEMPO_REAL, "buscar", lambda *a, **k: None):
            self.assertIsNone(self.m.ir_a_indura(self._captura("indura_sala/menu_death_match.jpg"), (0, 0)))
        self.assertEqual(self.toques, [I.PUNTO_UNIRSE])
        self.assertIsNone(self.m.desconocida_desde)

    def test_la_tarjeta_no_se_confunde_con_otras_pantallas(self):
        for nombre in ("menu_batalla_2026.png", "menu_weekly_2026.png", "indura_sala/niveles.jpg",
                       "niveles_demonio_2026.png", "botin_sa/menu_fuerte_solgres.png"):
            self.assertFalse(I.DM_INDURA.esta(self._captura(nombre), 0.85), nombre)

    def test_pantalla_desconocida_lo_dice_y_vuelve_atras(self):
        from unittest import mock
        reloj = [1000.0]
        atras = []
        self.m.clic_si = lambda plantilla, p, o, **k: plantilla is I.ATRAS and not atras.append(1)
        with mock.patch.object(I.time, "time", lambda: reloj[0]), \
                mock.patch.object(I.Plantilla, "esta", lambda *a, **k: False), \
                mock.patch.object(I.avisos, "enviar"):
            self.m.ir_a_indura(None, (0, 0))
            self.assertTrue(any("No reconozco" in t for t in self.mensajes))
            self.assertEqual(atras, [])
            reloj[0] += I.ESPERA_DESCONOCIDA
            self.m.ir_a_indura(None, (0, 0))
            self.assertEqual(atras, [1])
            reloj[0] += 1
            self.m.ir_a_indura(None, (0, 0))
            self.assertEqual(atras, [1], "no vuelve atras en cada paso")


class EnviarSolicitudEnWeekly(unittest.TestCase):
    """Enviar solicitud: con el menu Battle en Weekly volvia atras y entraba otra vez en Weekly sin parar."""

    def test_en_weekly_toca_daily(self):
        from unittest import mock
        from lumen import entrada
        m = I.Indura({"nivel": "Chaos", "partidas": I.ENVIAR, "minutos_sin_invitacion": 0})
        m.log = lambda *a, **k: None
        toques = []
        with mock.patch.object(entrada, "clic", lambda pt, o, espera=0: toques.append(pt)):
            m.abrir_sala(cv2.imread(str(Path(__file__).with_name("menu_weekly_2026.png"))), (0, 0))
        self.assertEqual(len(toques), 1)
        x, y, w, h = toques[0]
        self.assertTrue(238 <= x <= 302 and 139 <= y <= 161, toques)


class DailyPorElContenidoDeWeekly(unittest.TestCase):
    """"No va a Daily" (el usuario, 2026-12-01): si la imagen de la pestana Daily no coincide, el contenido de Weekly
    basta para tocar su sitio. Y estando ya en Daily nunca se toca Daily: se va a Death Match."""

    def _toques(self, captura, partidas, sin_pestana=False):
        from unittest import mock
        from lumen import entrada
        m = I.Indura({"nivel": "Chaos", "partidas": partidas, "minutos_sin_invitacion": 0})
        m.log = lambda *a, **k: None
        toques = []
        parches = [mock.patch.object(entrada, "clic", lambda pt, o, espera=0: toques.append(pt))]
        if sin_pestana:
            parches.append(mock.patch.object(juego.pestana_daily, "buscar", lambda *a, **k: None))
        for pa in parches:
            pa.start()
            self.addCleanup(pa.stop)
        p = cv2.imread(str(Path(__file__).with_name(captura)))
        (m.abrir_sala if partidas == I.ENVIAR else m.ir_a_indura)(p, (0, 0))
        return toques

    def test_weekly_sin_imagen_de_la_pestana(self):
        for partidas in (I.BUSCAR, I.ENVIAR):
            self.assertEqual(self._toques("menu_weekly_2026.png", partidas, sin_pestana=True), [I.PUNTO_DAILY],
                             partidas)

    def test_el_punto_cae_en_la_pestana_daily(self):
        p = cv2.imread(str(Path(__file__).with_name("menu_weekly_2026.png")))
        x, y, w, h = juego.pestana_daily.buscar(p, 0.75)
        self.assertTrue(x <= I.PUNTO_DAILY[0] <= x + w + 20 and y <= I.PUNTO_DAILY[1] <= y + h)

    def test_en_daily_va_a_death_match(self):
        for partidas in (I.BUSCAR, I.ENVIAR):
            toques = self._toques("menu_batalla_2026.png", partidas)
            self.assertEqual(len(toques), 1, partidas)
            x, y, w, h = toques[0]
            self.assertTrue(740 < y < 790, (partidas, toques))

    def test_weekly_no_se_ve_en_otras_pantallas(self):
        for nombre in ("menu_batalla_2026.png", "indura_sala/menu_death_match.jpg", "niveles_demonio_2026.png",
                       "indura_sala/niveles.jpg", "botin_sa/menu_fuerte_solgres.png", "oro_lista_pisos.png"):
            p = cv2.imread(str(Path(__file__).with_name(nombre)) if "/" not in nombre
                           else str(Path(__file__).parent / nombre))
            self.assertFalse(juego.nido_criaturas.esta(p, 0.75), nombre)
            self.assertFalse(juego.pestana_daily.esta(p, 0.75), nombre)
