"""Indura, Enviar solicitud: la sala propia, invitar a Favoritos, 3 cartas y rendirse (capturas del 2026-11-27)."""
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

import entorno  # noqa: F401
from lumen.modos import indura as M
from lumen.vision import leer_imagen

CARPETA = Path(__file__).with_name("indura_sala")
F = {n: leer_imagen(CARPETA / f"{n}.jpg") for n in ("menu_death_match", "niveles", "sala_vacia", "invitar_favoritos",
                                                     "invitar_amigos", "sala_con_amigo", "pelea", "rendirse",
                                                     "despues_de_salir", "sala_lista_empezar")}
NEGRA = np.zeros((940, 550, 3), np.uint8)


class Reconocer(unittest.TestCase):
    """Cada imagen se ve en su pantalla y no en las demas."""

    CASOS = {
        "DM_INDURA": ("menu_death_match", "despues_de_salir"),
        "NIVELES_INDURA": ("niveles",),
        "SALA_INVITAR": ("sala_vacia",),
        "AMIGO_LISTO": ("sala_con_amigo",),
        "INVITAR_VENTANA": ("invitar_favoritos", "invitar_amigos"),
        "RENDIRSE_TEXTO": ("rendirse",),
    }
    UMBRAL = {"DM_INDURA": 0.75, "NIVELES_INDURA": 0.8, "SALA_INVITAR": 0.8, "AMIGO_LISTO": 0.75,
              "INVITAR_VENTANA": 0.85, "RENDIRSE_TEXTO": 0.8}

    def test_cada_una_en_su_pantalla(self):
        for nombre, donde in self.CASOS.items():
            plantilla, umbral = getattr(M, nombre), self.UMBRAL[nombre]
            for pantalla, img in F.items():
                with self.subTest(nombre=nombre, pantalla=pantalla):
                    self.assertEqual(plantilla.esta(img, umbral), pantalla in donde)

    def test_invite_all_solo_en_amarillo(self):
        self.assertTrue(M.INVITAR_TODOS.esta(F["invitar_amigos"], 0.9))
        self.assertFalse(M.INVITAR_TODOS.esta(F["invitar_favoritos"], 0.9))  # gris: nadie a quien invitar

    def test_nivel_y_boton_de_rendirse(self):
        self.assertTrue(M.NIVEL_SALA["Chaos"].esta(F["niveles"], 0.75))
        self.assertTrue(M.RENDIRSE.esta(F["pelea"], 0.8))
        self.assertTrue(M.RENDIRSE_OK.esta(F["rendirse"], 0.8))
        self.assertTrue(M.AUTO.esta(F["pelea"], 0.8))
        self.assertEqual(M.cartas.casillas_libres_demonio(F["pelea"]), 3)


class Flujo(unittest.TestCase):
    def setUp(self):
        self.m = M.Indura({"partidas": M.ENVIAR, "nivel": "Chaos", "victorias": 0, "jugar": "Mis cartas",
                           "espera": "9.3", "minutos_sin_invitacion": 20})
        self.m.log = lambda *a, **k: None
        self.clics = []
        self.siguiente = []
        self.m.capturar = lambda: (self.siguiente.pop(0) if self.siguiente else NEGRA, (0, 0))

        def clic_si(plantilla, p, o, umbral=0.7, punto=None, espera=0.25):
            if plantilla.esta(p, umbral):
                self.clics.append(plantilla.nombre)
                return True
            return False

        for parche in (mock.patch.object(self.m, "clic_si", side_effect=clic_si),
                       mock.patch.object(M.entrada, "clic", side_effect=lambda r, o, espera=0: self.clics.append(r))):
            parche.start()
            self.addCleanup(parche.stop)

    def test_opciones_solo_en_indura(self):
        self.assertIn("partidas", [o.clave for o in M.Indura.opciones])
        self.assertNotIn("partidas", [o.clave for o in M.DemonioRojo.opciones])
        self.assertEqual(M.Indura({"partidas": M.ENVIAR}).estado_inicial(), "abrir_sala")
        self.assertTrue(M.Indura({"partidas": M.AMIGOS_ANTES}).de_amigos)  # el nombre de la 0.46.0

    def test_abre_la_sala(self):
        self.assertIsNone(self.m.abrir_sala(F["menu_death_match"], (0, 0)))
        self.assertEqual(self.clics[-1], "dm_indura")
        self.assertIsNone(self.m.abrir_sala(F["niveles"], (0, 0)))
        self.assertEqual(self.clics[-1], "sala_chaos")
        self.assertEqual(self.m.abrir_sala(F["sala_vacia"], (0, 0)), "sala_propia")

    def test_invita_a_favoritos_y_cierra(self):
        self.m.abrir_sala(F["sala_vacia"], (0, 0))
        self.assertIsNone(self.m.sala_propia(F["sala_vacia"], (0, 0)))
        self.assertEqual(self.clics[-1], "sala_invitar")
        self.siguiente = [F["invitar_amigos"]]  # tras tocar Favoritos (aqui, con Invite All amarillo)
        self.assertIsNone(self.m.sala_propia(F["invitar_favoritos"], (0, 0)))
        self.assertIn(M.PESTANA_FAVORITOS, self.clics)
        self.assertIn("invitar_todos", self.clics)
        self.assertEqual(self.clics[-1], "invitar_cerrar")

    def test_empieza_cuando_la_otra_cuenta_esta_lista(self):
        self.m.abrir_sala(F["sala_vacia"], (0, 0))
        self.assertIsNone(self.m.sala_propia(F["sala_con_amigo"], (0, 0)))
        self.assertEqual(self.clics[-1], "sala_preparacion")
        self.m.sala_propia(F["sala_con_amigo"], (0, 0))  # enseguida no lo repite: el toque puede estar entrando
        self.assertEqual(self.clics.count("sala_preparacion"), 1)
        self.assertEqual(self.m.sala_propia(F["pelea"], (0, 0)), "pelea_corta")

    def test_si_no_reconoce_el_boton_toca_su_sitio(self):
        self.m.abrir_sala(F["sala_vacia"], (0, 0))
        with mock.patch.object(M.SALA_PREPARACION, "buscar", return_value=None):
            self.m.sala_propia(F["sala_con_amigo"], (0, 0))
        self.assertEqual(self.clics[-1], M.PUNTO_PREPARACION)

    def test_pulsa_aunque_la_otra_cuenta_aun_no_este_lista(self):
        # entro alguien (ya no esta el hexagono de invitar) pero sin "Preparation Complete" todavia
        self.m.abrir_sala(F["sala_vacia"], (0, 0))
        with mock.patch.object(M.AMIGO_LISTO, "buscar", return_value=None):
            self.m.sala_propia(F["sala_con_amigo"], (0, 0))
            self.m.preparar_en -= 7  # tampoco espera a que la otra este lista para repetirlo
            self.m.sala_propia(F["sala_con_amigo"], (0, 0))
        self.assertEqual(self.clics.count("sala_preparacion"), 2)

    def test_vuelve_a_pulsar_si_su_toque_no_entro(self):
        # 2026-12-03: la sala se quedaba como en esta captura (la otra lista, yo "Preparing for Battle") sin empezar
        self.m.abrir_sala(F["sala_vacia"], (0, 0))
        for _ in range(3):
            self.m.sala_propia(F["sala_con_amigo"], (0, 0))
            self.m.preparar_en -= 7
        self.assertEqual(self.clics.count("sala_preparacion"), 3)

    def test_ya_lista_no_pulsa_preparation(self):
        # con las dos listas el boton grande es "Death Match Start" y "Cancel Preparation" va aparte
        self.m.abrir_sala(F["sala_vacia"], (0, 0))
        with mock.patch.object(M.SALA_EMPEZAR, "esta", return_value=False):
            self.m.sala_propia(F["sala_lista_empezar"], (0, 0))
        self.assertNotIn("sala_preparacion", self.clics)
        self.assertNotIn(M.PUNTO_PREPARACION, self.clics)

    def test_sola_en_la_sala_no_pulsa(self):
        self.m.abrir_sala(F["sala_vacia"], (0, 0))
        self.m.invitado_en = M.time.time()
        self.m.sala_propia(F["sala_vacia"], (0, 0))
        self.assertNotIn("sala_preparacion", self.clics)

    def test_fuera_de_la_sala_no_se_cree_dentro(self):
        # 0.47.3: el texto "Preparation Complete" llego a 0.65 en el menu Death Match y no entraba a Indura
        with mock.patch.object(M.AMIGO_LISTO, "esta", return_value=True):
            for pantalla in ("menu_death_match", "despues_de_salir", "niveles"):
                self.assertFalse(self.m._en_sala_propia(F[pantalla]), pantalla)
            self.assertIsNone(self.m.abrir_sala(F["menu_death_match"], (0, 0)))
            self.assertEqual(self.clics[-1], "dm_indura")
            self.clics.clear()
            self.m.invitado_en = M.time.time()
            self.assertEqual(self.m.sala_propia(F["menu_death_match"], (0, 0)), "abrir_sala")
            self.assertEqual(self.clics, [])  # no toca el sitio del boton fuera de la sala

    def test_pantalla_desconocida_espera_antes_de_volver_atras(self):
        # 2026-12-01: si no reconocia la pantalla de niveles pulsaba atras enseguida y entraba y salia sin parar
        reloj = [1000.0]
        with mock.patch.object(M.time, "time", side_effect=lambda: reloj[0]), \
                mock.patch.object(M.ATRAS, "esta", return_value=True), mock.patch.object(M.avisos, "enviar"):
            self.m.abrir_sala(NEGRA, (0, 0))
            reloj[0] += 5
            self.m.abrir_sala(NEGRA, (0, 0))
            self.assertNotIn("back", self.clics)
            reloj[0] += 6
            self.m.abrir_sala(NEGRA, (0, 0))
            self.assertIn("back", self.clics)

    def test_los_dos_listos_pulsa_death_match_start(self):
        self.m.abrir_sala(F["sala_vacia"], (0, 0))
        self.m.preparar_en = M.time.time()  # ya pulso Preparation Complete
        self.assertIsNone(self.m.sala_propia(F["sala_lista_empezar"], (0, 0)))
        self.assertEqual(self.clics, ["sala_empezar"])
        self.assertTrue(M.SALA_EMPEZAR.esta(F["sala_lista_empezar"], 0.8))
        for otra in ("sala_vacia", "sala_con_amigo", "menu_death_match", "pelea"):
            self.assertFalse(M.SALA_EMPEZAR.esta(F[otra], 0.8), otra)

    def test_tres_cartas_y_se_rinde(self):
        reloj = [1000.0]
        self.m._empezar_pelea_corta()
        with mock.patch.object(M.cartas, "casillas_libres_demonio", side_effect=[3, 2, 1, 0]), \
                mock.patch.object(M.time, "time", side_effect=lambda: reloj.__setitem__(0, reloj[0] + 5) or reloj[0]):
            for _ in range(3):
                self.m.pelea_corta(F["pelea"], (0, 0))
            self.assertEqual(self.m.lanzadas, 2)
            self.assertNotIn("pelea_rendirse", self.clics)
            self.m.pelea_corta(F["pelea"], (0, 0))
        self.assertEqual(self.m.lanzadas, 3)
        self.assertEqual(self.clics[-1], "pelea_rendirse")
        self.assertNotIn("auto", self.clics)
        self.assertEqual(self.m.pelea_corta(F["rendirse"], (0, 0)), "abrir_sala")
        self.assertEqual(self.clics[-1], "rendirse_ok")
        self.assertEqual(self.m.victorias, 1)

    def test_no_reconoce_la_ventana_de_salir_y_toca_el_ok(self):
        # 2026-12-01: tocaba la bandera pero no confirmaba (las imagenes de esa ventana no llegaban a 0,8)
        reloj = [1000.0]
        self.m._empezar_pelea_corta()
        self.m.lanzadas = 3
        with mock.patch.object(M.time, "time", side_effect=lambda: reloj[0]), \
                mock.patch.object(M.RENDIRSE_TEXTO, "buscar", return_value=None), \
                mock.patch.object(M.juego.ok, "buscar", return_value=None):
            self.m.pelea_corta(F["pelea"], (0, 0))
            self.assertEqual(self.clics[-1], "pelea_rendirse")
            reloj[0] += 1
            self.m.pelea_corta(F["rendirse"], (0, 0))  # aun no: la ventana esta saliendo
            self.assertEqual(self.clics.count("pelea_rendirse"), 1)  # no vuelve a tocar la bandera (la cerraria)
            reloj[0] += 2
            self.m.pelea_corta(F["rendirse"], (0, 0))
            self.assertEqual(self.clics[-1], M.PUNTO_OK_RENDIRSE)
            reloj[0] += 3
            self.assertEqual(self.m.pelea_corta(F["despues_de_salir"], (0, 0)), "abrir_sala")
        self.assertEqual(self.m.victorias, 1)

    def test_la_ventana_de_salir_con_el_ok_de_siempre(self):
        self.m._empezar_pelea_corta()
        self.m.bandera_en = M.time.time()
        with mock.patch.object(M.RENDIRSE_TEXTO, "buscar", return_value=None), \
                mock.patch.object(M.RENDIRSE_OK, "buscar", return_value=None):
            self.assertEqual(self.m.pelea_corta(F["rendirse"], (0, 0)), "abrir_sala")
        self.assertEqual(self.clics[-1], M.juego.ok.nombre)


if __name__ == "__main__":
    unittest.main()


class EsperaTrasSalir(unittest.TestCase):
    """Tras rendirse, esperar un tiempo fijo (2:50) antes de volver a abrir la sala (2026-12-01)."""

    def setUp(self):
        M.MEDIDAS.unlink(missing_ok=True)
        self.addCleanup(lambda: M.MEDIDAS.unlink(missing_ok=True))
        self.m = M.Indura({"partidas": M.ENVIAR, "nivel": "Chaos", "victorias": 0, "jugar": "Mis cartas",
                           "espera": "9.3", "minutos_sin_invitacion": 20, "espera_ayuda": 0})
        self.m.log = lambda *a, **k: None
        self.clics = []
        self.reloj = [1000.0]

        def clic_si(plantilla, p, o, umbral=0.7, punto=None, espera=0.25):
            if plantilla.esta(p, umbral):
                self.clics.append(plantilla.nombre)
                return True
            return False

        for parche in (mock.patch.object(self.m, "clic_si", side_effect=clic_si),
                       mock.patch.object(M.entrada, "clic", side_effect=lambda r, o, espera=0: self.clics.append(r)),
                       mock.patch.object(M.time, "time", side_effect=lambda: self.reloj[0])):
            parche.start()
            self.addCleanup(parche.stop)

    def test_espera_fija_y_apunta_lo_que_tardo(self):
        M.MEDIDAS.write_text("[280, 320]", encoding="utf-8")  # lo medido ya no cambia la espera
        self.assertEqual(self.m.espera_tras_salir(), M.ESPERA_AYUDA)
        self.assertTrue(150 <= M.ESPERA_AYUDA < 180, "un poco menos de 3 min")
        self.m._rendido()
        self.reloj[0] += M.ESPERA_AYUDA - 10
        self.assertIsNone(self.m.abrir_sala(F["menu_death_match"], (0, 0)))
        self.assertEqual(self.clics, [])  # aun no entra a Indura
        self.reloj[0] += 10
        self.m.abrir_sala(F["menu_death_match"], (0, 0))
        self.assertEqual(self.clics, ["dm_indura"])
        self.reloj[0] += 60
        self.assertEqual(self.m.abrir_sala(F["sala_vacia"], (0, 0)), "sala_propia")
        self.assertEqual(self.m.medidas()[-1], M.ESPERA_AYUDA + 60)

    def test_la_opcion_manda(self):
        self.m.valores["espera_ayuda"] = 120
        self.assertEqual(self.m.espera_tras_salir(), 120)

    def test_no_termina_por_minutos_mientras_espera(self):
        self.m.valores["espera_ayuda"] = 1800  # 30 min, mas que "minutos sin invitaciones" (20)
        self.m._rendido()
        self.reloj[0] += 1790
        self.m.abrir_sala(F["menu_death_match"], (0, 0))  # no lanza TerminarModo
        self.assertEqual(self.clics, [])
        self.reloj[0] += 10
        self.m.abrir_sala(F["menu_death_match"], (0, 0))
        self.assertEqual(self.clics, ["dm_indura"])

    def test_solo_guarda_las_ultimas(self):
        for i in range(M.MEDIDAS_MAX + 3):
            self.m._guardar_medida(100 + i)
        self.assertEqual(len(self.m.medidas()), M.MEDIDAS_MAX)
        self.assertEqual(self.m.medidas()[-1], 100 + M.MEDIDAS_MAX + 2)


class PocionDeEstamina(unittest.TestCase):
    """Enviar solicitud: el que invita no reconocia la ventana de la pocion de estamina y se quedaba en bucle."""

    def setUp(self):
        import cv2
        from pathlib import Path
        self.pocion = cv2.imread(str(Path(__file__).with_name("oro_ventana_pocion.png")))
        self.otra = cv2.imread(str(Path(__file__).with_name("menu_batalla_2026.png")))
        self.m = M.Indura({"partidas": M.ENVIAR, "nivel": "Chaos", "victorias": 0, "jugar": "Mis cartas",
                           "espera": "9.3", "minutos_sin_invitacion": 20, "espera_ayuda": 0})
        self.mensajes, self.toques = [], []
        self.m.log = lambda texto, *a, **k: self.mensajes.append(texto)
        parche = mock.patch.object(M.entrada, "clic", side_effect=lambda r, o, espera=0: self.toques.append(r))
        parche.start()
        self.addCleanup(parche.stop)

    def test_usa_la_pocion(self):
        self.assertTrue(self.m.comprobaciones_globales(self.pocion, (0, 0)))
        self.assertEqual(len(self.toques), 1)
        x, y, w, h = self.toques[0]
        self.assertTrue(200 < x + w / 2 < 350 and 700 < y + h / 2 < 750, self.toques)  # el boton Use
        self.assertEqual(self.m.pociones, 1)

    def test_sin_ventana_no_toca_nada(self):
        self.assertFalse(self.m.comprobaciones_globales(self.otra, (0, 0)))
        self.assertEqual(self.toques, [])
