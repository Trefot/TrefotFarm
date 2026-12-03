"""Perros piso 4 con Odin, Gawain, Freyja roja y Thonar azul.

Guion (si algo se sale de el, se rinde y reinicia, que es lo mas rapido con este equipo):
  Siempre se selecciona el perro que NO esta en la burbuja (la burbuja es su postura y no se puede
  seleccionar): el DERECHO en la fase 1 y el lobo azul IZQUIERDO en la fase 2. Las cartas que quitan
  postura se la quitan al de la burbuja igualmente.
  Fase 1 T1: postura de Thonar | otra de Thonar | 2 normales de Freyja.
  Fase 1 T2: talento de Odin | Freyja (si su ulti aun no esta) o Thonar (si ya esta; primero la otra,
             la postura se guarda para la fase 2) | single de Gawain | relleno (nunca Odin) |
             single de Odin, SIEMPRE como cuarta y ultima carta.
  Fase 2 T1: quitar la postura (postura de Thonar, single de Odin o area de Gawain) | area de Gawain
             o de Odin | ulti de Freyja | area de Odin o cualquier carta de G/F/O.
  Fase 3 T1: no se lanza ninguna carta: solo se mueven cartas (el golpe
             secundario de la ulti de Freyja termina la pelea).

Empieza desde cualquier pantalla de la taberna / menu de batalla / bestias demoniacas.
"""

import time
from collections import defaultdict
from collections.abc import Sequence

from lumen import cartas as C
from lumen import avisos, botin, entrada, juego, ventana
from lumen.cartas import Carta, Rango, TipoCarta
from lumen.control import control
from lumen.ia.diario import Diario
from lumen.equipo import Equipo, Puesto
from lumen.motor import Modo, Opcion, TerminarModo
from lumen.rutas import LOGS, RAIZ
from lumen.vision import Plantilla, guardar_imagen

# ---------------------------------------------------------------------- el equipo
EQUIPO = Equipo(
    "perros_odin",
    "Odin, Gawain, Freyja roja, Thonar azul",
    # En el orden de la pantalla del equipo (izquierda a derecha)
    [
        Puesto("Daño a un objetivo (F1) y en área (F2), con su Talent", ("dano_single", "dano_area"), "odin"),
        Puesto("Daño a un objetivo (F1) y en área (F2)", ("dano_single", "dano_area"), "gawain"),
        Puesto("Ulti en F2 cuyo golpe extra remata la F3", ("ulti_remate",), "freyja_roja"),
        Puesto("Quitar la postura del perro izquierdo (F1)", ("quita_postura",), "thonar_azul"),
    ],
    obligatorias={
        "odin.single", "odin.area", "gawain.single", "gawain.area",
        "freyja_roja.normal_1", "freyja_roja.normal_2", "freyja_roja.ulti",
        "thonar_azul.postura", "thonar_azul.otra",
    },
)

FREYJA_NORMALES = ("freyja_roja.normal_1", "freyja_roja.normal_2")
THONAR_POSTURA = ("thonar_azul.postura",)
THONAR_OTRA = ("thonar_azul.otra",)
PROTEGIDAS_FASE2 = ("gawain.area", "odin.area", "freyja_roja.ulti", "thonar_azul.postura")
TURNOS_MAXIMOS = {1: 2, 2: 1, 3: 1}
PAUSA_ENTRE_CARTAS = 0.5  # sin confirmacion o con fusiones: conservar margen de animacion
# Era 0,25 (0.36.5) y los toques perdidos pasaron del 6 % a 22-34 % (logs del 2026-11-13): el juego aun anima la
# carta anterior e ignora el toque, y cada fallo cuesta ~5 s. Igual que las demas.
PAUSA_CARTA_CONFIRMADA = 0.5
REPETICIONES_HUECO = 3  # comprobaciones extra (0,25 s) antes de dar por perdido el toque de una carta
HUECOS_QUIETOS = 0.6  # segundos con la misma cantidad de huecos antes de empezar un turno (PC lentos)
# Primer turno de la pelea con menos de 3 huecos: tienen que llevar asi este tiempo. Los lobos (2026-11-10) empezaban
# la mitad de las peleas con "1 cartas por jugar" en plena animacion; la postura no entraba y reiniciaba el nivel.
HUECOS_QUIETOS_PRIMER_TURNO = 2.5
# Con 1 solo "hueco" al empezar la pelea, aun mas: en los lobos el circulo magico del suelo, durante las animaciones
# "Active Unique" del principio, parece una casilla (0,79-0,81) unos 5 s antes de que salgan las 4 de verdad (0,9+).
HUECOS_QUIETOS_UN_HUECO = 8.0


class Reiniciar(Exception):
    """La estrategia pide rendirse y repetir la pelea."""


# ----------------------------------------------------------------- estrategia pura
class Estrategia:
    """Decide UNA carta por llamada. No toca la pantalla: pide objetivo/talento al bot.

    ``decidir`` devuelve (indice_en_mano, objetivo, usar_talento). objetivo es "izq", "der" o None.
    """

    def decidir(self, fase: int, turno: int, accion: int, mano: list[Carta], total: int = 4) -> tuple[int, str | None, bool]:
        limite = TURNOS_MAXIMOS.get(fase)
        if limite is not None and turno > limite:
            raise Reiniciar(f"la fase {fase} va por el turno {turno} y debia acabar en {limite}")
        if fase == 1 and turno <= 1:
            return self._f1t1(mano, accion)
        if fase == 1:
            return self._f1t2(mano, accion, max(total, 4))
        if fase == 2:
            return self._f2(mano, accion)
        return self._f3(mano), None, False

    def _f1t1(self, mano, accion):
        if accion == 0:
            return self._o_reiniciar(mano, ("thonar_azul.postura",), "F1T1: falta la postura de Thonar"), "der", False
        if accion == 1:
            return self._o_reiniciar(mano, ("thonar_azul.otra",), "F1T1: falta la otra carta de Thonar"), "der", False
        return self._o_reiniciar(mano, FREYJA_NORMALES, "F1T1: faltan cartas normales de Freyja"), None, False

    def _f1t2(self, mano, accion, total=4):
        if accion == 0:
            if self.mejor(mano, ("freyja_roja.ulti",)) is not None:
                orden = (THONAR_OTRA, FREYJA_NORMALES, THONAR_POSTURA)  # la ulti se guarda para la fase 2
            else:
                orden = (FREYJA_NORMALES, THONAR_OTRA, THONAR_POSTURA)  # cargar la ulti
            idx = self.primera(mano, orden)
            if idx is None:
                raise Reiniciar("F1T2: no hay cartas de Freyja ni de Thonar")
            return idx, "der", True
        if accion >= total - 1:
            # La single de Odin va SIEMPRE como ultima carta del turno (cuarta).
            return self._o_reiniciar(mano, ("odin.single",), "F1T2: falta la single de Odin"), None, False
        if accion == 1:
            return self._o_reiniciar(mano, ("gawain.single",), "F1T2: falta la single de Gawain"), None, False
        # Relleno: nunca una carta de Odin (su single va al final) ni lo que se necesita en la fase 2.
        idx = self.primera(mano, (THONAR_OTRA, FREYJA_NORMALES, ("gawain.single",), THONAR_POSTURA))
        if idx is not None:
            return idx, None, False
        for carta in reversed(mano):
            if carta.jugable and carta.nombre not in PROTEGIDAS_FASE2 and not (carta.nombre or "").startswith("odin."):
                return carta.posicion, None, False
        # Una copia de sobra de las que se guardan (la single de Odin para el final, lo de la fase 2), quedandose con la
        # mejor: con 2 singles de Odin y 2 areas de Gawain reiniciaba sin necesidad (2026-11-10). El guion original de
        # La single de Odin sirve de relleno.
        idx = self.sobrante(mano, ("odin.single",) + PROTEGIDAS_FASE2)
        if idx is not None:
            return idx, None, False
        raise Reiniciar("F1T2: solo quedan cartas de Odin o que se necesitan en la fase 2")

    def _f2(self, mano, accion):
        if accion == 0:
            # Primero quitar la postura (la burbuja roja del perro derecho), apuntando al lobo azul.
            idx = self.primera(mano, (THONAR_POSTURA, ("odin.single",), ("gawain.area",)))
            if idx is None:
                raise Reiniciar("F2: no hay carta para quitar la postura (Thonar, single de Odin o area de Gawain)")
            return idx, "izq", False
        if accion == 1:
            idx = self.primera(mano, (("gawain.area",), ("odin.area",)))
            if idx is None:
                raise Reiniciar("F2: no queda area de Gawain ni de Odin")
            return idx, None, False
        if accion == 2:
            return self._o_reiniciar(mano, ("freyja_roja.ulti",), "F2: falta la ulti de Freyja"), None, False
        idx = self.primera(mano, (("odin.area",), ("gawain.area",)))
        if idx is not None:
            return idx, None, False
        g = EQUIPO.grupos
        idx = self.mejor(mano, g["gawain"] + g["freyja_roja"] + g["odin"])
        return (idx if idx is not None else self.derecha_jugable(mano)), None, False

    def _f3(self, mano):
        """No se pone ninguna carta (ni siquiera las que parecen bloqueadas): el golpe extra de la ulti
        de Freyja termina la pelea. Los huecos se gastan MOVIENDO cartas: arrastrar una carta sobre
        la de su izquierda gasta un hueco sin atacar. Devuelve (origen, destino).

        (En la segunda pelea real se puso una "bloqueada" que en realidad era la ulti de Thonar,
        que tiene el dibujo gris, y ataco. Por eso aqui ya no se pone nada.)
        """
        for izq, der in zip(mano, mano[1:]):
            if izq.tipo not in (TipoCarta.SUELO, TipoCarta.NINGUNA) and der.tipo not in (TipoCarta.SUELO, TipoCarta.NINGUNA):
                return (der.posicion, izq.posicion)
        raise Reiniciar("F3: no hay cartas que mover")

    # ------------------------------------------------------------------ ayudantes
    def primera(self, mano: list[Carta], grupos) -> int | None:
        """La mejor carta del primer grupo (en orden de preferencia) que tenga alguna en la mano."""
        for grupo in grupos:
            idx = self.mejor(mano, grupo)
            if idx is not None:
                return idx
        return None

    @staticmethod
    def mejor(mano: list[Carta], nombres: Sequence[str]) -> int | None:
        """La carta de mayor rango con alguno de esos nombres (la mas a la derecha si empatan)."""
        candidatas = [c for c in mano if c.jugable and c.nombre in nombres]
        if not candidatas:
            return None
        return max(candidatas, key=lambda c: (c.rango.value if c.rango != Rango.NINGUNO else -1, c.posicion)).posicion

    @staticmethod
    def sobrante(mano: list[Carta], nombres: Sequence[str]) -> int | None:
        """La peor copia de una carta que esta repetida en la mano (se queda la mejor), en el orden de ``nombres``."""
        for nombre in nombres:
            copias = [c for c in mano if c.jugable and c.nombre == nombre]
            if len(copias) >= 2:
                return min(copias, key=lambda c: (c.rango.value if c.rango != Rango.NINGUNO else -1, -c.posicion)).posicion
        return None

    def _o_reiniciar(self, mano, nombres, motivo) -> int:
        idx = self.mejor(mano, nombres)
        if idx is None:
            raise Reiniciar(motivo)
        return idx

    @staticmethod
    def derecha_jugable(mano: list[Carta]) -> int:
        for carta in reversed(mano):
            if carta.jugable:
                return carta.posicion
        return len(mano) - 1

    @staticmethod
    def fusiones_al_jugar(mano: list[Carta], idx: int) -> int:
        """Cuantas fusiones automaticas provoca jugar esta carta (para esperar la animacion)."""
        resto = [[c.nombre, c.rango] for c in mano if c.posicion != idx and c.tipo not in (TipoCarta.NINGUNA, TipoCarta.SUELO)]
        fusiones, i = 0, 0
        while i < len(resto) - 1:
            (na, ra), (nb, rb) = resto[i], resto[i + 1]
            if na is not None and na == nb and ra == rb and ra in (Rango.BRONCE, Rango.PLATA):
                resto[i] = [na, Rango.PLATA if ra == Rango.BRONCE else Rango.ORO]
                del resto[i + 1]
                fusiones += 1
                i = max(0, i - 1)
                continue
            i += 1
        return fusiones


# ----------------------------------------------------------------------- el modo
def _misma_imagen(a, b) -> bool:
    """La misma carta de la mano (para recordar una que el juego no acepto)."""
    import cv2

    return a.shape == b.shape and float(cv2.absdiff(a, b).mean()) < 12


# 2026-11-16: el pajaro reinicio 22 veces seguidas (la ventana cambio de tamano y leia mal las cartas). Tantas
# peleas seguidas sin ganar ya no es mala suerte (con 60 % de victorias: 1 vez entre 10 000): parar y avisar.
SIN_GANAR_MAXIMO = 10
VECES_HEROE = 5  # cartas de un heroe vistas en la sesion para contarlo en el equipo
FOTOS_BARRA_MAXIMAS = 60  # jefes sin barra medida: tiras de arriba guardadas solas para medirla despues
MIRAR_MANO_AUTO_S = 8.0  # jugando en AUTO, cada cuanto se mira la mano para saber con que equipo se juega


def heroes_con_talento() -> set[str]:
    global _TALENTOS
    if _TALENTOS is None:
        try:
            import yaml

            from lumen.rutas import RAIZ

            _TALENTOS = set(yaml.safe_load((RAIZ / "lumen" / "datos" / "talentos.yaml").read_text(encoding="utf-8")) or [])
        except Exception:
            _TALENTOS = {"odin"}
    return _TALENTOS


_TALENTOS: set | None = None


def enfriamiento_talento(heroes: set) -> tuple[int, int | None]:
    """(turnos entre usos, limite de usos o None) del talento del equipo, leidos de su texto (7dshub):
    "(Cooldown: 3 turns)", "(Limit 3 times)". Sin dato, cada 3 turnos (lo mas comun)."""
    import re

    from lumen import personajes as P

    for pid in sorted(heroes & heroes_con_talento()):
        texto = ((P.ficha(pid) or {}).get("talento") or {}).get("texto", "")
        texto = re.sub(r"\[[0-9A-Fa-f]{6}\]|\[-\]", "", texto)  # sin los colores del juego ("[FFAE00]3[-]")
        cd = re.search(r"cooldown:\s*(\d+)", texto, re.I)
        limite = re.search(r"limit (?:once|(\d+) times?)", texto, re.I)
        n_limite = (int(limite.group(1)) if limite.group(1) else 1) if limite else None
        return (int(cd.group(1)) if cd else 3), n_limite
    return 3, None
PRIMERA_RECOMPENSA = Plantilla("demonic_beasts/first_reward.png")  # titulo "First Reward" (primera vez de la semana)
PUNTO_CONTINUAR = (275, 800)  # tocar abajo, fuera de las casillas, para pasar la pantalla
ESPERA_PRIMERA = 3.0  # s como mucho esperando que "First Reward" se quede quieta para la foto (eran 6: parecia atascado)
# "Challenge restrictions removed!": sale los lunes en los pisos de la bestia (ya se puede ir al Floor 4 sin pasar los
# pisos 1-3). Recortada de una captura del usuario (2026-11-24); se cierra tocandola.
RESTRICCIONES_QUITADAS = Plantilla("demonic_beasts/restricciones_quitadas.png")
AUTO = Plantilla("demons/auto.jpg")  # el boton AUTO de la pelea (el mismo en demonios y bestias)
AUTO_QUIETO = 4.0  # s con casillas libres sin que se llenen: el AUTO no esta puesto


class PerrosPiso4(Modo):
    MINUTOS_PELEA = 8  # se rinde si una pelea dura mas
    id = "perros_piso4"
    nombre = "Skoll & Hati · Floor 4"
    descripcion = (
        "Demonic Beast de los perros, Floor 4, con Odin, Gawain, Freyja (Strength) y Thonar (Speed). "
        "Puede empezar desde la Tavern, el menú Battle o la pantalla de Floors."
    )
    titulo_juego = "Skoll & Hati"
    subtitulo_juego = "Demonic Beast · Floor 4"
    imagen = "demonic_beasts/skollandhati.png"
    duracion = "~2,5 min por pelea"
    fases = 3
    nombres_estados = {
        "ir_a_perros": "Entrando a Demonic Beasts",
        "elegir_piso": "Eligiendo el Floor 4",
        "preparar": "Revisando el equipo",
        "pelea": "Peleando",
        "victoria": "¡Victoria! Guardando el botín",
        "derrota": "Derrota: volviendo a intentar",
        "rendirse": "Rindiéndose para repetir la pelea",
    }
    equipo = EQUIPO
    bestia = juego.perros  # la bestia en el carrusel (el pajaro y el ciervo del Floor 4 ponen la suya)
    piso3_superado = None  # su "Floor 3 Cleared" (el boton que abre el Floor 4); None = el de los perros
    opciones = [
        Opcion("victorias", "Victorias (0 = sin límite)", "entero", 0, maximo=9999),
        Opcion("extra", "Marcar 'Extra' al abrir el piso (primeras N)", "entero", 0, maximo=99),
        Opcion("pociones", "Usar pociones de stamina", "si_no", True),
        Opcion("max_pociones", "Máximo de pociones (0 = sin límite)", "entero", 0, maximo=999),
    ]
    pausa_entre_pasos = 0.45
    rendirse_si_bloqueada = True  # mano bloqueada al empezar un turno: rendirse y repetir
    reiniciar_si_muere = False  # ciervo: con un personaje muerto ya no sale (el usuario, 2026-11-24)
    leer_vida_jefe = False  # los lobos son dos jefes: su barra aun no esta medida (lumen/vida_jefe.py)
    jugar_auto = False  # True: se pone el AUTO del juego y no se juegan cartas (bestias Floor 1-3, opcion "AUTO")
    talento_turno_1 = False  # activar el talento del equipo al empezar la pelea (las bestias Floor 1-3, opcion)

    def __init__(self, valores: dict):
        super().__init__(valores)
        self.estrategia = Estrategia()
        self.victorias = self.derrotas = self.reinicios = self.pociones = self.extras = 0
        self.seguidas_sin_ganar = 0
        self.heroes_vistos: dict[str, int] = {}  # heroe -> cartas suyas vistas (para saber el equipo)
        self.derrotas_por_fase = defaultdict(int)
        self.equipo_verificado = False
        self.diario = Diario(self.id)  # cada decision y como acabo la pelea (IA.md, pieza 5)
        self._nueva_pelea()

    def estado_inicial(self):
        return "ir_a_perros"

    def estados(self):
        return {
            "ir_a_perros": self.ir_a_perros,
            "elegir_piso": self.elegir_piso,
            "preparar": self.preparar,
            "pelea": self.pelea,
            "victoria": self.victoria,
            "derrota": self.derrota,
            "rendirse": self.rendirse,
        }

    def en_zona_segura(self) -> bool:
        return self.estado in ("ir_a_perros", "elegir_piso", "preparar")

    def _nueva_pelea(self):
        self.foto_primera = False
        self.auto_puesto = False
        self.huecos_sin_mi, self.bajadas_solas, self.auto_quitado_en = -1, 0, 0.0
        self.auto_huecos, self.auto_quieto_desde = -1, None
        self.fase: int | None = None
        self.turno_fase = 0
        self.turno_abierto = False
        self.huecos_turno = 0
        self.lecturas_turno = 0
        self.huecos_leidos = 0  # huecos de la lectura anterior (el turno empieza cuando la cuenta se queda quieta)
        self.huecos_quietos_desde = 0.0
        self.reinicio_pedido = False
        self.objetivo_actual: str | None = None
        self.talento_usado = False
        self.talento_inicial_usado = False
        self.turnos_pelea = 0  # turnos jugados en la pelea (para el cooldown del talento)
        self.turnos_sin_jugar = 0
        self.cartas_jugadas_turno = None
        self.talento_usado_en = None
        self.usos_talento = 0
        self.inicio_pelea = time.time()
        self.ultimo_turno = time.time()  # para guardar una captura si no llega ningun turno
        self.foto_sin_turno_hecha = False
        self.foto_recompensa = False
        self.destruida_desde: float | None = None  # cuando se vio "Creature Destroyed" (fin de la pelea)
        self.ultimo_boton_texto = 0.0
        self.ultima_pantalla_victoria = None
        self.primera_vista_desde = None
        self.previa_primera = None
        self.previa_recompensa = None  # captura anterior de la pantalla de recompensas (para verla quieta)
        self.ok_visto_desde: float | None = None

    def _stats(self):
        total = self.victorias + self.derrotas + self.reinicios
        self.publicar_stats(
            victorias=self.victorias,
            derrotas=self.derrotas,
            reinicios=self.reinicios,
            pociones=self.pociones,
            tasa=(100 * self.victorias / total) if total else 0.0,
            fase=self.fase or 0,
        )

    # ------------------------------------------------------------- navegacion
    def comprobaciones_globales(self, pantalla, origen) -> bool:
        if super().comprobaciones_globales(pantalla, origen):
            return True
        # Avisos de los lunes en las bestias que el bot no cerraba (el usuario, 2026-11-24)
        import numpy as np

        if isinstance(pantalla, np.ndarray) and self.clic_si(RESTRICCIONES_QUITADAS, pantalla, origen, umbral=0.8,
                                                             espera=1.0):
            self.log("Aviso de la semana («Challenge restrictions removed!»): lo cierro.", "aviso")
            return True
        return False

    def ir_a_perros(self, p, o):
        if self.clic_si(juego.cancelar, p, o):
            self.log("Habia una pelea a medias; la doy por perdida y empiezo de nuevo.", "aviso")
            return None
        self.clic_si(juego.menu_batalla, p, o, umbral=0.6)
        if self.clic_si(juego.pestana_weekly, p, o, umbral=0.85, espera=1.0):
            return None
        self.clic_si(juego.nido_criaturas, p, o)
        if juego.pantalla_bestias.esta(p) and not self.bestia.esta(p):
            self._deslizar_hacia_perros(p, o)
            return None
        self.clic_si(self.bestia, p, o)
        if self._piso4().esta(p):
            self.log("En la pantalla de pisos de los Perros.", "ok")
            return "elegir_piso"
        return None

    def _piso4(self):
        return self.piso3_superado or juego.piso3_superado

    def _deslizar_hacia_perros(self, p, o):
        actual = next((i for i, b in enumerate(juego.ORDEN_BESTIAS) if b.esta(p)), None)
        objetivo = juego.ORDEN_BESTIAS.index(self.bestia)
        hacia_derecha = actual is None or actual < objetivo
        desde, hasta = juego.COORD["deslizar_der"], juego.COORD["deslizar_izq"]
        if not hacia_derecha:
            desde, hasta = hasta, desde
        entrada.arrastrar(desde, hasta, o)

    def elegir_piso(self, p, o):
        if juego.ok.esta(p):  # hay que abrir el piso 4
            if self.extras < int(self.valores["extra"]) and self.clic_si(juego.extra, p, o, espera=1.0):
                self.extras += 1
                self.log(f"Usado 'extra' {self.extras}/{self.valores['extra']}.")
            self.clic_si(juego.ok, p, o)
            return None
        self.clic_si(self._piso4(), p, o)
        if juego.empezar.esta(p):
            return "preparar"
        return None

    def preparar(self, p, o):
        if juego.pocion_stamina.esta(p):
            limite = int(self.valores["max_pociones"])
            if not self.valores["pociones"] or (limite and self.pociones >= limite):
                self.log("Sin estamina y no puedo usar mas pociones. Termino.", "aviso")
                self.publicar_stats(motivo_fin="sin_estamina")  # el plan del dia salta las tareas con estamina
                raise TerminarModo()
            if self.clic_si(juego.usar_pocion, p, o, umbral=0.8):
                self.pociones += 1
                self._stats()
                return None
        # Un aviso con OK tapa la pantalla ("weekly reset soon... Proceed anyway?", prueba del usuario, 2026-11-09):
        # Start se sigue viendo detras (oscurecido) y pulsarlo cerraba el aviso: en bucle. Primero el OK.
        if self.clic_si(juego.ok, p, o, espera=1.0):
            self.log("Acepto un aviso (OK).", "aviso")
            return None
        if not self.equipo_verificado and juego.empezar.esta(p):
            self._verificar_equipo(p)  # puede terminar el modo si el equipo no es el del guion
        if self.clic_si(juego.empezar, p, o):
            self.toques_start = getattr(self, "toques_start", 0) + 1
            if self.toques_start >= 3:
                self._aceptar_aviso(p, o)
        elif getattr(self, "toques_start", 0) >= 3:
            self._aceptar_aviso(p, o)
        # Surtr no tiene pantalla de carga: de Start pasa directo a la pelea y el bot se quedaba "revisando el equipo"
        # con la pelea en marcha (prueba del usuario, 2026-12-03). Tras pulsar Start, el boton de pausa = ya pelea.
        ya_pelea = getattr(self, "toques_start", 0) > 0 and juego.pausa.esta(p, 0.8) and not juego.empezar.esta(p)
        if juego.carga_bestias.esta(p) or juego.carga_taberna.esta(p) or ya_pelea:
            self.toques_start = 0
            self._nueva_pelea()
            self.diario.terminar("abandonada")  # la anterior acabo sin verse el final
            config, prueba = self._configuracion()
            lecciones = getattr(self.estrategia, "destino", "")  # p. ej. "rata_f2": se aprende por piso
            self.diario.empezar(equipo=self.equipo_de_la_sesion(), memoria_por_equipo=True,
                                estrategia=self.stats.get("estrategia", ""),
                                **({"config": config, "prueba": prueba} if config else {}),
                                **({"lecciones": lecciones} if lecciones else {}))
            self.log("¡A pelear!", "ok")
            return "pelea"
        return None

    BOTONES_AVISO = ("yes", "sí", "si", "enter", "start battle", "battle start", "proceed")

    def _aceptar_aviso(self, p, o):
        """Tras pulsar Start a veces sale un aviso que pide confirmar: el bot no lo conocia y seguia pulsando Start
        debajo, en bucle (prueba del usuario, 2026-11-09). Se acepta por su OK o por el texto de su boton, y la
        primera vez se guarda una foto en logs/avisos para reconocerlo mejor."""
        if time.time() - getattr(self, "ultimo_aviso", 0.0) < 2:
            return
        self.ultimo_aviso = time.time()
        if not getattr(self, "foto_aviso", False):
            self.foto_aviso = True
            try:
                ruta = LOGS / "avisos" / f"{self.id}_{time.strftime('%Y%m%d_%H%M%S')}.png"
                guardar_imagen(ruta, p)
                self.log(f"Algo no avanza (¿un aviso?): guardo una captura en logs/avisos ({ruta.name}).", "aviso")
            except Exception:
                pass
        if self.clic_si(juego.ok, p, o, espera=1.0):
            self.log("Acepto un aviso (OK).", "aviso")
            return
        if self.clic_boton_por_texto(p, o):
            return
        from lumen import ocr

        if not ocr.disponible():
            return
        for texto, (x, y, w, h) in ocr.lineas_con_posicion(p):
            if texto.strip().lower().strip(".!") in self.BOTONES_AVISO:
                entrada.clic((x + w // 2, y + h // 2), o, espera=0.8)
                self.log(f"Acepto un aviso: toco «{texto.strip()}».", "aviso")
                return

    def _configuracion(self) -> tuple[dict | None, bool]:
        """Con que parametros juega el juego inteligente esta pelea (IA.md, pieza 6). Solo si lo usa."""
        jugador = getattr(self.estrategia, "jugador", None)
        if jugador is None:
            return None, False
        from lumen.ia import aprendizaje, diario

        from lumen.ia import perfiles
        equipo = self.equipo_de_la_sesion() or ()
        jugador.equipo = equipo
        destino = getattr(self.estrategia, "destino", "") or self.id
        historia = perfiles.filtrar(diario.leer(self.id, 1000), destino, equipo)
        config, prueba = perfiles.elegir(historia, destino, equipo, explorar=bool(self.valores.get("aprender", True)))
        jugador.params = config
        if prueba:
            self.log(f"Aprendiendo: esta pelea pruebo {aprendizaje.diferencia(config) or 'lo de siempre'}.")
        return config, prueba

    def _verificar_equipo(self, p):
        """Una vez por sesion, antes del primer Start: el equipo en pantalla debe ser el del guion."""
        self.equipo_verificado = True
        errores, sin_retrato = EQUIPO.verificar_en_pantalla(p)
        if errores:
            self.log("El equipo no es el del guion: " + "; ".join(errores) + ".", "error")
            self.log("Pon a Odin, Gawain, Freyja roja y Thonar azul (izquierda a derecha) y vuelve a iniciar.", "error")
            raise TerminarModo()
        if sin_retrato:
            self.log(
                "No puedo comprobar el equipo: faltan los retratos de " + ", ".join(sin_retrato)
                + " (pagina Personajes -> Retratos del equipo).", "aviso")
        else:
            self.log("Equipo comprobado: Odin, Gawain, Freyja roja y Thonar azul.", "ok")

    # ------------------------------------------------------------------ pelea
    def pelea(self, p, o):
        self.clic_si(juego.saltar, p, o)
        self.clic_si(juego.mision_semanal, p, o, punto=juego.COORD["mision_semanal"])
        self.clic_si(juego.info_mision, p, o)
        if self.clic_si(juego.criatura_destruida, p, o):
            self.destruida_desde = self.destruida_desde or time.time()
        if juego.derrota.esta(p) or juego.cerrar.esta(p):
            return "derrota"
        if juego.victoria.esta(p):
            return "victoria"
        # Tras destruir la bestia puede salir una pantalla sin imagen guardada (las recompensas aseguradas de la
        # semana): en la prueba de la 0.2.2 el bot se quedo ahi 2 minutos. A los 5 s se lee y se toca su boton.
        if self.destruida_desde and time.time() - self.destruida_desde > 5 and time.time() - self.ultimo_boton_texto > 2:
            self.ultimo_boton_texto = time.time()
            self.clic_boton_por_texto(p, o)
        # Con el boton de pausa a la vista sigue la pelea: el retrato del pajaro de arriba se parecia a su imagen de
        # los pisos y el bot se quedo 8 min "eligiendo el Floor 4" con la pelea en marcha (2026-11-24).
        if self._piso4().esta(p) and not juego.pausa.esta(p, 0.8):
            self.log("Volvi a la pantalla de pisos sin ver el final de la pelea.", "aviso")
            return "elegir_piso"
        if time.time() - self.inicio_pelea > self.MINUTOS_PELEA * 60:
            self.log("La pelea dura demasiado; me rindo.", "aviso")
            return "rendirse"
        if self.jugar_auto:
            return self._pelea_auto(p, o)
        if not self.turno_abierto and self._auto_puesto_sin_querer(p, o):
            return None

        talento = self._talento_visible(p)
        # 0.75 y no 0.8: el boton del talento tapa un poco la 2.a casilla y con Nidhoggr (fase 2) el ultimo hueco
        # libre daba 0.79; el bot no veia su turno y se quedaba quieto (captura de la prueba de la 0.7.5).
        huecos = C.contar_huecos(p, 0.75)
        if self.turno_abierto:
            return self._jugar_turno() if huecos > 0 else None
        # El boton del talento de Odin solo vale si tambien hay huecos: con Nidhoggr (prueba de la 0.4.0) se veia
        # sin huecos y el bot "empezaba" un turno por segundo sin jugar nada durante toda la fase 2.
        talento = talento and huecos > 0
        if talento or huecos >= 1:
            # En un PC lento (maquina virtual, prueba de la 0.13.0) los huecos aparecen poco a poco y el bot
            # empezaba el turno con 2 de 4: solo cuentan las lecturas con la misma cantidad que la anterior.
            if huecos != self.huecos_leidos:
                self.huecos_leidos = huecos
                self.huecos_quietos_desde = time.time()
                self.lecturas_turno = 0
            self.lecturas_turno += 1
            # Lecturas seguidas antes de empezar (evita arrancar en una animacion): 2 con 3 o mas huecos y 3 con
            # menos. Antes hacian falta 3 huecos: con Nidhoggr (fase 2) y Ratatoskr, que dejan menos, el bot jugaba
            # el primer turno y se quedaba quieto hasta rendirse (prueba de la 0.7.4). Ademas la cuenta tiene que
            # llevar quieta un momento: en un PC normal ya lo esta al llegar a esas lecturas.
            espera = HUECOS_QUIETOS
            if huecos < 3 and not getattr(self, "turnos_pelea", 0):
                espera = HUECOS_QUIETOS_UN_HUECO if huecos == 1 else HUECOS_QUIETOS_PRIMER_TURNO
            quieta = time.time() - self.huecos_quietos_desde >= espera
            if talento or (quieta and self.lecturas_turno >= (2 if huecos >= 3 else 3)):
                self.lecturas_turno = 0
                self.huecos_leidos = 0
                return self._empezar_turno(p, max(huecos, 4) if talento else huecos)
        else:
            self.lecturas_turno = 0
            self.huecos_leidos = 0
        self._foto_sin_turno(p)
        return None

    def _auto_puesto_sin_querer(self, p, o) -> bool:
        """Jugando cartas, el AUTO del juego puede seguir puesto de la tarea anterior (una bestia en AUTO): el
        juego llena las casillas solo y el bot nunca ve su turno quieto (prueba del usuario, 2026-11-09). Se nota
        porque las casillas libres BAJAN sin que el bot haya jugado: a la segunda vez se toca AUTO para quitarlo."""
        huecos = C.contar_huecos(p, 0.75)
        if 0 <= huecos < self.huecos_sin_mi and time.time() - self.ultimo_turno > 3:
            self.bajadas_solas += 1
        self.huecos_sin_mi = huecos
        if self.bajadas_solas >= 2 and time.time() - self.auto_quitado_en > 8 and self.clic_si(AUTO, p, o, umbral=0.8, espera=1.0):
            self.log("El AUTO del juego estaba puesto: lo quito para jugar yo las cartas.", "aviso")
            self.bajadas_solas, self.auto_quitado_en = 0, time.time()
            return True
        return False

    def _mirar_equipo_auto(self, p):
        """Jugando en AUTO el bot no leia las cartas y la sesion se guardaba sin equipo: en Mis equipos no salia
        el tuyo de los Floor 1-3 (el usuario, 2026-11-24). Cada pocos segundos se mira la mano solo para saber de
        que heroes son; hasta reconocer a los 4."""
        if self.equipo_de_la_sesion() or time.time() - getattr(self, "_mano_auto_en", 0.0) < MIRAR_MANO_AUTO_S:
            return
        self._mano_auto_en = time.time()
        try:
            from lumen import inteligencia

            if getattr(self, "_reconocedor", None) is None:
                self._reconocedor = inteligencia.Jugador(1)
            mano = C.leer_mano(p)
            inteligencia.agrupar_por_dibujo(mano, self._reconocedor._identificar)
            self._anotar_heroes(mano)
        except Exception:
            pass

    def _pelea_auto(self, p, o):
        """Con el AUTO del juego: no se juegan cartas. AUTO se toca cuando hay casillas libres que nadie llena
        en AUTO_QUIETO s: asi se pone al principio y, si el juego lo dejo puesto de la pelea anterior (o un toque
        lo quito), no se queda apagado. Con AUTO puesto el juego llena las casillas enseguida."""
        self._mirar_equipo_auto(p)
        huecos = C.contar_huecos(p, 0.75)
        if huecos == 0:
            self.auto_huecos, self.auto_quieto_desde = 0, None
            return None
        if huecos != self.auto_huecos:
            self.auto_huecos, self.auto_quieto_desde = huecos, time.time()
            return None
        if time.time() - self.auto_quieto_desde >= AUTO_QUIETO and self.clic_si(AUTO, p, o, umbral=0.8, espera=1.0):
            self.log("Pongo el AUTO del juego." if not self.auto_puesto else "El AUTO no estaba puesto: lo toco otra vez.")
            self.auto_puesto = True
            self.auto_quieto_desde = time.time()
        return None

    def _foto_sin_turno(self, p):
        """Si pasa 1 min sin ningun turno, guarda una captura (una por pelea) para ver que hay en pantalla."""
        if self.foto_sin_turno_hecha or time.time() - self.ultimo_turno < 60:
            return
        self.foto_sin_turno_hecha = True
        ruta = LOGS / "sin_turno" / f"{self.id}_{time.strftime('%Y%m%d_%H%M%S')}.png"
        try:
            guardar_imagen(ruta, p)
            self.log(f"1 min sin ver mi turno: guardo una captura en logs/sin_turno ({ruta.name}).", "aviso")
        except Exception:
            pass

    FASE_DE_CAPA = {"verde": 1, "azul": 2, "morado": 3, "rojo": 4}  # pajaro y ciervo: una barra de color por fase

    def _fase_por_barra(self) -> int | None:
        vida = getattr(self, "vida_jefe", None)
        return self.FASE_DE_CAPA.get(getattr(vida, "capa", None)) if vida is not None else None

    def _detectar_fase(self, p, huecos: int) -> int | None:
        if juego.fase_3_perros.esta(p, 0.8):
            return 3
        if juego.fase_2.esta(p, 0.8):
            return 2
        if juego.fase_1.esta(p, 0.8) and huecos > 1:
            return 1
        return None

    def _anotar_heroes(self, mano):
        """Cuenta de que heroe es cada carta reconocida ("thor_the_god_of_thunder_azul.skill_1@4" -> el heroe):
        con eso se sabe con que equipo se jugo aunque el modo valga para cualquiera (bestias Floor 1-3)."""
        for c in mano:
            if c.nombre and "." in c.nombre:
                heroe = c.nombre.split(".")[0]
                self.heroes_vistos[heroe] = self.heroes_vistos.get(heroe, 0) + 1

    def equipo_de_la_sesion(self) -> list[str] | None:
        fijo = super().equipo_de_la_sesion()
        if fijo:
            return fijo
        # Los 4 heroes cuyas cartas mas se vieron (al menos VECES_HEROE veces: no una carta mal reconocida)
        vistos = sorted(((n, h) for h, n in self.heroes_vistos.items() if n >= VECES_HEROE), reverse=True)[:4]
        return sorted(h for _, h in vistos) if len(vistos) == 4 else None

    def _foto_barra(self, p):
        """Guarda la parte de arriba (la barra de vida) de cada turno: asi se mide sin pedir capturas al usuario."""
        if not hasattr(p, "shape"):
            return
        try:
            carpeta = RAIZ / "capturas" / "vida_jefe" / type(self).__name__.lower()
            carpeta.mkdir(parents=True, exist_ok=True)
            if len(list(carpeta.glob("*.png"))) >= FOTOS_BARRA_MAXIMAS:
                return
            nombre = f"{time.strftime('%Y%m%d_%H%M%S')}_f{self.fase or 0}t{self.turno_fase + 1}.png"
            guardar_imagen(carpeta / nombre, p[:160])
        except Exception:
            pass  # una foto que no se guarda no para la pelea

    def _empezar_turno(self, p, huecos: int):
        self.ultimo_turno = time.time()
        self.vida_jefe = None
        if self.leer_vida_jefe:
            from lumen import vida_jefe

            self.vida_jefe = vida_jefe.leer(p)  # para el registro, la fase y no gastar cartas de mas
        else:
            self._foto_barra(p)
        detectada = self._detectar_fase(p, huecos)
        por_barra = self._fase_por_barra()
        if por_barra and self.fase and por_barra == self.fase + 1 and not (detectada and detectada > self.fase):
            # El letrero de la fase no siempre se ve: con la barra ya de la fase siguiente se jugaban 1-2 turnos con
            # lo de la anterior (los 10 pajaros del 2026-11-22: fase 3 con la barra roja; ciervo: fase 2 en morado,
            # gastando ultis que hacian falta despues). Solo se avanza de una en una: un color mal leido no salta.
            detectada = por_barra
        if self.fase is None:
            self.fase = detectada or 1
        elif detectada and detectada > self.fase:  # solo hacia delante
            self.fase = detectada
            self.turno_fase = 0
            self.objetivo_actual = None
            self.log(f"Fase {self.fase}.", "ok")
        self.turno_fase += 1
        # Turnos seguidos sin jugar ninguna carta (solo moverlas): para explicar la derrota
        if getattr(self, "cartas_jugadas_turno", None) == 0:
            self.turnos_sin_jugar = getattr(self, "turnos_sin_jugar", 0) + 1
        elif getattr(self, "cartas_jugadas_turno", None):
            self.turnos_sin_jugar = 0
        self.cartas_jugadas_turno = 0
        self.turno_abierto = True
        self.huecos_turno = huecos
        self.talento_usado = False
        self._stats()
        vida = f" Vida del jefe: {self.vida_jefe.texto()}." if self.vida_jefe else ""
        self.log(f"Fase {self.fase}, turno {self.turno_fase}: {huecos} cartas por jugar.{vida}")
        if self.rendirse_si_bloqueada and self.fase != 3 and juego.mano_bloqueada.esta(p, 0.6):
            self.log("Mano bloqueada desde el inicio: reinicio.", "aviso")
            return "rendirse"
        if self.reiniciar_si_muere and huecos < 4:
            # Cada personaje vivo da una carta por turno: menos de 4 es que murio alguno (se vio 4 -> 3 -> 2 -> 1)
            self.log(f"Murió un personaje (solo {huecos} cartas por turno): reinicio.", "aviso")
            return "rendirse"
        if self._reiniciar_por_bloqueo(p):
            return "rendirse"
        self.turnos_pelea = getattr(self, "turnos_pelea", 0) + 1
        if self.talento_turno_1 and self._talento_listo() and self._hay_talento(p):
            # Cada vez que se recarga, no solo en el turno 1 (casi todos tienen "Cooldown: 3 turns"; algunos, un limite
            # de usos): antes se usaba una vez por pelea y se desperdiciaba (2026-11-09).
            primera = getattr(self, "talento_usado_en", None) is None
            self.talento_inicial_usado = True
            self.talento_usado_en, self.usos_talento = self.turnos_pelea, getattr(self, "usos_talento", 0) + 1
            self.log("Turno 1: activo el talento antes de jugar." if primera else "El talento ya se recargó: lo uso.")
            entrada.clic(juego.COORD["talento"], self.capturar()[1], espera=0.1)
            self.esperar_corto(2.5)  # la animacion del talento
        return self._jugar_turno()

    def _reiniciar_por_bloqueo(self, p) -> bool:
        """Las bestias con guion propio dicen en que fases una mano entera bloqueada ya es una pelea perdida."""
        return False

    def _talento_listo(self) -> bool:
        usado = getattr(self, "talento_usado_en", None)
        if usado is None:
            return True
        enfriamiento, limite = enfriamiento_talento(set(getattr(self, "heroes_vistos", {})))
        if limite and getattr(self, "usos_talento", 0) >= limite:
            return False
        return self.turnos_pelea - usado >= enfriamiento

    def _jugar_turno(self):
        """Juega cartas hasta llenar los huecos. Se puede retomar si se corta a medias."""
        ultima_accion, repeticiones = None, 0
        pendiente, huecos_pendientes = None, None
        # Cartas que se jugaron y no entraron en su hueco: el juego no las acepta (bloqueadas aunque no se vean
        # oscuras). Se tratan como bloqueadas el resto del turno en vez de repetirlas (prueba de la 0.2.4).
        ultima_carta, rechazadas = None, []
        # Antes de darla por bloqueada se toca otra vez: el juego a veces no registra el toque (justo tras apuntar a
        # un perro o usar el talento) y el guion de los lobos reiniciaba con la pelea bien (2026-11-10).
        retocadas = []
        limite = time.time() + 45
        while time.time() < limite:
            p, o = self.capturar()
            if juego.victoria.esta(p) or juego.derrota.esta(p):
                self.turno_abierto = False
                return None
            huecos = C.contar_huecos(p, 0.7)
            if pendiente is not None and huecos < huecos_pendientes:
                self.diario.confirmar(pendiente, True)
                pendiente = None
            if huecos == 0:
                completado = getattr(self.estrategia, "turno_completado", None)
                if completado is not None:
                    completado(self.fase, self.turno_fase)
                self.turno_abierto = False
                self.log("Turno terminado.", "debug")
                return None
            if ultima_accion is not None and self.huecos_turno - huecos < ultima_accion:
                # Las casillas libres solo bajan en un turno: si suben es una mala lectura (la animacion de una ulti).
                # Con la ulti de Freyja ya jugada leyo 2 libres, volvio a "la 3.a carta" y reinicio (2026-11-10).
                self.esperar_corto(0.3)
                continue
            if ultima_accion is None:
                self.huecos_turno = max(self.huecos_turno, huecos)
            accion = self.huecos_turno - huecos
            if accion == ultima_accion:
                # La carta anterior aun no ocupa su hueco (animacion/fusion): esperar un poco.
                repeticiones += 1
                # Una carta que entra lo hace en <= 1 s (medido en 313 cartas) y ya se espero 1,6 s: reintentar pronto
                # (antes, 8 x 0,25 s mas: ~5 s por toque perdido).
                if repeticiones < REPETICIONES_HUECO:
                    self.esperar_corto(0.25)
                    continue
                if ultima_carta is not None and ultima_carta.imagen is not None and                         not any(_misma_imagen(ultima_carta.imagen, r) for r in retocadas):
                    retocadas.append(ultima_carta.imagen)
                    self.log(f"{ultima_carta} no entró: el toque no llegó, la vuelvo a tocar.", "aviso")
                elif ultima_carta is not None and ultima_carta.imagen is not None:
                    rechazadas.append(ultima_carta.imagen)
                    self.log(f"{ultima_carta} no entra en su hueco: la trato como bloqueada este turno.", "aviso")
                else:
                    self.log("El hueco no se lleno; repito la accion.", "aviso")
            repeticiones = 0

            mano = C.leer_mano(p)
            if self.equipo is EQUIPO:
                # Solo en los perros con su equipo: en otros modos ponia nombres de este equipo a cartas parecidas
                # (la Freyja verde del ciervo salia "freyja_roja", roja, 2026-11-13) y el reconocedor no las miraba.
                mano = EQUIPO.etiquetar(mano)
            for c in mano:
                if c.imagen is not None and any(_misma_imagen(c.imagen, r) for r in rechazadas):
                    c.tipo = TipoCarta.BLOQUEADA
            self.log("Mano: " + " ".join(str(c) for c in mano), "debug")
            try:
                jugador = getattr(self.estrategia, "jugador", None)
                if jugador is not None:
                    from lumen.ia import estado as estado_ia
                    jugador.observacion = estado_ia.observar(p)
                    jugador.equipo = self.equipo_de_la_sesion() or ()
                idx, objetivo, talento = self.estrategia.decidir(self.fase, self.turno_fase, accion, mano, self.huecos_turno)
                self._anotar_heroes(mano)
                if self.diario.pelea is not None:
                    self.diario.pelea["equipo"] = self.equipo_de_la_sesion() or []
            except Reiniciar as motivo:
                if not self.rendirse_si_bloqueada:
                    # Floor 1-3: rendirse estropea la vuelta entera (la rata, 2026-11-09: mano leida como bloqueada
                    # y el bot se rindio en un turno que se podia seguir). Mejor esperar a que el turno se resuelva.
                    self.log(f"No encuentro jugada ({motivo}): espero sin rendirme.", "aviso")
                    self.diario.nota(f"Sin jugada: {motivo}")
                    self.turno_abierto = False
                    return None
                self.log(f"Reinicio: {motivo}", "aviso")
                self.diario.nota(f"Reinicio: {motivo}")
                self.turno_abierto = False
                return "rendirse"
            if talento and not self.talento_usado:
                self._activar_talento_odin()
                self.talento_usado = True
            if pendiente is not None:
                self.diario.confirmar(pendiente, False)  # no se observo que el intento anterior entrara
            pendiente = self.diario.decision(self.fase, self.turno_fase, accion, mano, idx,
                                 getattr(getattr(self.estrategia, "jugador", None), "razones", None), confirmada=False)
            if pendiente is not None and jugador is not None:
                pendiente["observacion"] = jugador.observacion
            huecos_pendientes = huecos
            if objetivo:
                antes = self.objetivo_actual
                self._apuntar(objetivo)
                if self.objetivo_actual != antes:
                    self.esperar_corto(0.4)  # que el juego acabe de marcar al perro antes de tocar la carta
            if isinstance(idx, tuple):  # mover una carta sobre otra (gasta el hueco sin atacar)
                ultima_carta = None  # un arrastre fallido no bloquea la carta del ataque anterior
                origen, destino = mano[idx[0]], mano[idx[1]]
                self.log(f"Accion {accion + 1}: muevo {origen} sobre {destino}")
                entrada.arrastrar(origen.rect, destino.rect, o)
            else:
                carta = mano[idx]
                self.log(f"Accion {accion + 1}: juego {carta}")
                self.cartas_jugadas_turno = (getattr(self, "cartas_jugadas_turno", 0) or 0) + 1
                entrada.clic(carta.rect, o, espera=0)
                ultima_carta = carta
            es_ulti = not isinstance(idx, tuple) and mano[idx].tipo == TipoCarta.ULTI
            # La ulti tiene una animacion larga: con 1,6 s la rata la dio por "no entra" y la aparto (2026-11-09).
            confirmada = self._esperar_hueco(huecos, 4.0 if es_ulti else 1.6)
            if confirmada:
                self.diario.confirmar(pendiente, True)
                pendiente = None
                self.log("Carta colocada.", "debug")
            else:
                self.log("La carta aun no ocupa su hueco; lo vuelvo a comprobar.", "debug")
            fusiones = 0 if isinstance(idx, tuple) else self.estrategia.fusiones_al_jugar(mano, idx)
            pausa = PAUSA_ENTRE_CARTAS
            if confirmada and not fusiones and not es_ulti and not isinstance(idx, tuple):
                pausa = PAUSA_CARTA_CONFIRMADA
            self.esperar_corto(pausa + (0.6 if fusiones == 1 else 1.1 if fusiones > 1 else 0))
            ultima_accion = accion
            self.ultimo_turno = time.time()  # la foto "sin turno" cuenta desde la ultima carta, no desde el inicio
            # Tambien la ultima carta se comprueba: el turno solo acaba cuando no quedan huecos.
            # (En la primera pelea real la ultima carta a veces no entraba y el bot no se enteraba.)
        self.log("El turno tardo demasiado; lo retomo en el siguiente paso.", "aviso")
        return None

    def _esperar_hueco(self, huecos_antes: int, limite: float = 1.6) -> bool:
        """Tras clicar una carta: espera a que ocupe su hueco (quedan menos huecos libres)."""
        fin = time.time() + limite
        while time.time() < fin:
            self.esperar_corto(0.15)
            p, _ = self.capturar()
            if C.contar_huecos(p, 0.7) < huecos_antes:
                return True
        return False

    @staticmethod
    def esperar_corto(segundos: float):
        control.esperar(segundos)

    # ---------------------------------------------------------- objetivo y talento
    def _lados_seleccionados(self, p) -> set[str]:
        lados = set()
        if juego.perro_izq_seleccionado.esta(p, 0.8):
            lados.add("izq")
        if juego.perro_der_seleccionado.esta(p, 0.8):
            lados.add("der")
        return lados

    def _apuntar(self, lado: str):
        if self.objetivo_actual == lado:
            return
        punto = juego.COORD["perro_izquierdo" if lado == "izq" else "perro_derecho"]
        for intento in range(3):
            p, o = self.capturar()
            if lado in self._lados_seleccionados(p):
                self.objetivo_actual = lado
                return
            self.log(f"Apuntando al perro {lado} ({intento + 1}/3).", "debug")
            entrada.clic(punto, o, espera=0.1)
            fin = time.time() + 0.8
            while time.time() < fin:
                p, _ = self.capturar()
                if lado in self._lados_seleccionados(p):
                    self.objetivo_actual = lado
                    return
                self.esperar_corto(0.08)
        self.log(f"No pude confirmar el perro {lado}; sigo igual.", "aviso")
        self.objetivo_actual = lado

    def _meta_cumplida(self) -> bool:
        meta = int(self.valores.get("victorias") or 0)
        if meta and self.victorias >= meta:
            self.log(f"Llegue a {meta} victorias.", "ok")
            return True
        return False

    def _hay_talento(self, p) -> bool:
        """Si el equipo tiene talento (el boton redondo sobre las casillas). Solo 9 heroes lo tienen
        (lumen/datos/talentos.yaml, de 7dshub): el bot lo tocaba siempre y perdia tiempo (prueba del usuario,
        2026-11-09). Vale con ver el de Odin o haber visto en la mano cartas de un heroe con talento."""
        if self._talento_visible(p):
            return True
        return bool(set(getattr(self, "heroes_vistos", {})) & heroes_con_talento())

    def _talento_visible(self, p) -> bool:
        plantilla = EQUIPO.plantilla("odin.talento")
        return plantilla is not None and plantilla.esta(p, 0.75)

    def _activar_talento_odin(self):
        p, o = self.capturar()
        confirmable = self._talento_visible(p)
        for intento in range(3):
            self.log(f"Talento de Odin ({intento + 1}/3).")
            entrada.clic(juego.COORD["talento"], o, espera=0.1)
            if not confirmable:
                self.esperar_corto(2.5)  # sin captura del talento no se puede confirmar
                return
            fin = time.time() + 1.2
            while time.time() < fin:
                self.esperar_corto(0.08)
                p, _ = self.capturar()
                if not self._talento_visible(p):
                    self.esperar_corto(2.5)
                    return
        self.log("No pude confirmar el talento de Odin; sigo igual.", "aviso")

    # ----------------------------------------------------------------- finales
    def victoria(self, p, o):
        if not getattr(self, "foto_primera", False) and PRIMERA_RECOMPENSA.esta(p, 0.8):
            # "First Reward": lo que da la primera vez de la semana cada piso. Salia tras la victoria y el bot no lo
            # apuntaba en el Botin (solo la pantalla VICTORY). Lo pidio el usuario al empezar la semana (2026-11-09).
            ahora = time.time()
            desde = getattr(self, "primera_vista_desde", None) or ahora
            self.primera_vista_desde = desde
            estable = botin.quieta_primera(getattr(self, "previa_primera", None), p)
            if not estable and ahora - desde < ESPERA_PRIMERA:
                self.previa_primera = p
                return None
            self.foto_primera = True
            self.guardar_recompensa(p, self.victorias + 1, primera=True, estable=estable)
            self.log("Recompensa de la primera vez de la semana: la apunto en el Botín.", "ok")
            entrada.clic(PUNTO_CONTINUAR, o, espera=1.0)  # tocar para seguir (si no, tarda unos segundos sola)
            return None
        self.clic_si(juego.info_mision, p, o)
        if not self.foto_recompensa and juego.ok.esta(p):
            # La pantalla con el boton OK tras ganar es la que lista las recompensas: foto antes de cerrarla,
            # pero con la pantalla quieta (si no, salen cofres a medio abrir como objetos). Maximo 6 s.
            self.ok_visto_desde = self.ok_visto_desde or time.time()
            estable = botin.quieta(self.previa_recompensa, p)
            if not estable and time.time() - self.ok_visto_desde < 6:
                self.previa_recompensa = p
                return None
            self.guardar_recompensa(p, self.victorias + 1, estable=estable)
            self.foto_recompensa = True
        self.clic_si(juego.ok, p, o)
        if self._volvio_a_pisos(p):
            if not self.foto_recompensa and self.ultima_pantalla_victoria is not None:
                # No se vio el OK: la ultima pantalla antes de la carga es lo mas parecido.
                self.guardar_recompensa(self.ultima_pantalla_victoria, self.victorias + 1, estable=False)
                self.foto_recompensa = True
            self.victorias += 1
            self.diario.terminar("victoria", self.fase)
            minutos = (time.time() - self.inicio_pelea) / 60
            self.log(f"¡VICTORIA #{self.victorias}! ({minutos:.1f} min)", "ok")
            self.seguidas_sin_ganar = 0
            self._stats()
            if self._meta_cumplida():
                raise TerminarModo()
            return "elegir_piso"
        self.ultima_pantalla_victoria = p
        return None

    def derrota(self, p, o):
        self.clic_si(juego.info_mision, p, o)
        self.clic_si(juego.ok, p, o)
        self.clic_si(juego.cerrar, p, o)
        if self._volvio_a_pisos(p):
            self.diario.terminar("reinicio" if self.reinicio_pedido else "derrota", self.fase)
            if self.reinicio_pedido:
                self.reinicios += 1
            else:
                self.derrotas += 1
                self.derrotas_por_fase[self.fase or 0] += 1
                self.log(self.texto_derrota(), "error")
            self._stats()
            self._sin_ganar(p)
            return "elegir_piso"
        return None

    def _sin_ganar(self, p):
        self.seguidas_sin_ganar += 1
        if self.seguidas_sin_ganar < SIN_GANAR_MAXIMO:
            return
        self.log(f"{self.seguidas_sin_ganar} peleas seguidas sin ganar (reinicios o derrotas): algo va mal, no es "
                 "mala suerte. Paro para no gastar la noche y te mando la pantalla al móvil.", "error")
        try:
            foto, _ = ventana.capturar()
        except Exception:
            foto = p
        avisos.enviar(f"LumenFarm ({self.nombre}): {self.seguidas_sin_ganar} peleas seguidas sin ganar. "
                      "Bot detenido: revisa la pantalla.", foto)
        raise TerminarModo()

    def texto_derrota(self) -> str:
        """Tan visible como la victoria, con el turno y, si se sabe, por que (2026-11-13: el usuario no encontraba
        en el registro donde habia perdido)."""
        minutos = (time.time() - self.inicio_pelea) / 60
        texto = f"✗ DERROTA #{self.derrotas} en la fase {self.fase or '?'}, turno {self.turno_fase} ({minutos:.1f} min)"
        sin_jugar = getattr(self, "turnos_sin_jugar", 0)
        if sin_jugar >= 2:
            texto += f": {sin_jugar} turnos seguidos sin poder jugar ninguna carta (todas bloqueadas)"
        return texto

    def _volvio_a_pisos(self, p) -> bool:
        """La pelea termino del todo: pantalla de carga de las bestias o ya en la pantalla de pisos.
        (Tras rendirse, el juego puede volver a los pisos sin que el bot llegue a ver la carga.)"""
        return juego.carga_bestias.esta(p) or self._piso4().esta(p)

    def rendirse(self, p, o):
        self.reinicio_pedido = True
        if juego.ok.esta(p):
            return "derrota"
        if self.clic_si(juego.rendirse, p, o):
            return None
        self.clic_si(juego.pausa, p, o)
        return None

    def al_terminar(self):
        self.diario.terminar("abandonada", self.fase)  # se paro el bot a media pelea
        total = self.victorias + self.derrotas + self.reinicios
        self.log(
            f"Resumen: {self.victorias} victorias, {self.derrotas} derrotas, {self.reinicios} reinicios "
            f"de {total} peleas; {self.pociones} pociones.",
            "ok",
        )
        if self.derrotas_por_fase:
            self.log("Derrotas por fase: " + ", ".join(f"F{f}: {n}" for f, n in sorted(self.derrotas_por_fase.items())))
