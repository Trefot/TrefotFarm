"""Lectura del botin en la pantalla de recompensas (Victory): que objetos salieron, cuantos y el oro.

- Las casillas siguen una cuadricula fija (medida con capturas reales): columnas cada 81 px desde
  x=85 y filas en y=405 (una fila), 362/449 (dos) o 319/406/493 (tres). Se detectan las que se
  puedan por su borde y con eso se sabe cuantas filas hay; luego se revisa cada casilla.
- Que objeto es: se compara la parte de arriba del icono (sin el numero ni el cartel "Guaranteed")
  con el catalogo de objetos que se va aprendiendo. Un icono nuevo se guarda como "sin nombre" y
  el usuario le pone nombre una sola vez en la pagina Recompensas.
- Cantidad: los digitos blancos de la esquina inferior derecha (si no hay, es 1).
- Oro: los digitos amarillos junto a la moneda.
Los digitos se comparan con assets/digitos (dibujados con fuentes con remate parecidas a la del juego).

Catalogo de objetos en dos capas, como los personajes: la base (lumen/datos/objetos.yaml y
assets/objetos/, la publica el administrador con los nombres puestos) y la local de cada jugador
(recompensas/objetos/), que se mezcla encima. Un objeto puede estar "unido" a otro (era el mismo,
leido raro: cuenta como el otro) o "descartado" (no era un objeto: p. ej. un cofre a medio abrir).

Galeria: los objetos del inventario del juego con su nombre, tipo y descripcion (los captura el admin
con lumen/modos/captura_objetos.py; base en lumen/datos/galeria_objetos.yaml + assets/objetos/<id>_ficha.png,
local en capturas/objetos/). Un objeto del botin que se parece a uno de la galeria toma su nombre solo.
"""

import threading
from pathlib import Path

import cv2
import numpy as np
import yaml

from lumen.archivos import escribir_texto
from lumen.rutas import ASSETS, RAIZ
from lumen.vision import guardar_imagen, leer_imagen

COLUMNAS_X = [85 + 81 * i for i in range(5)]
FILAS_Y = {1: [405], 2: [362, 449], 3: [319, 406, 493]}
# Victoria de Death Match (Indura, demonios): una fila de 5 algo mas abajo y a la izquierda (5 fotos del usuario,
# 2026-12-01). Con la rejilla de las bestias no se encontraba ninguna casilla y el botin salia vacio.
COLUMNAS_X_DM = [42 + 81 * i for i in range(5)]
FILAS_Y_DM = {1: [414]}
REJILLAS = [(COLUMNAS_X, FILAS_Y), (COLUMNAS_X_DM, FILAS_Y_DM)]
LADO = 63
ZONA_ORO = (85, 540, 175, 572)  # x1, y1, x2, y2: "24,000" a la derecha de la moneda
UMBRAL_OBJETO = 0.88  # parecido minimo de forma para decir que dos iconos son el mismo objeto
MARGEN_IDENTIDAD = 0.025  # coincidencias casi empatadas quedan pendientes
SNAP_REJILLA = 12  # px: un borde detectado a esta distancia de una casilla de la rejilla es esa casilla
DIF_COLOR_MAX = 18.0  # y diferencia maxima de color medio (cubo azul y cubo gris: misma forma)

CARPETA = RAIZ / "recompensas" / "objetos"
CATALOGO = CARPETA / "catalogo.yaml"
CARPETA_BASE = ASSETS / "objetos"
CATALOGO_BASE = Path(__file__).resolve().parent / "datos" / "objetos.yaml"
_lock = threading.RLock()

CARPETA_GALERIA = RAIZ / "capturas" / "objetos"
GALERIA = CARPETA_GALERIA / "galeria.yaml"
GALERIA_BASE = Path(__file__).resolve().parent / "datos" / "galeria_objetos.yaml"
# Icono de la ficha del inventario (86 px) reducido a 63 px frente al icono del botin: el mismo objeto
# da 0.97 y los demas <=0.33 (medido con el orbe de Skoll y Hati y los 7 objetos del botin). Pero los
# cubos de esencia tienen la misma forma y solo cambia el color (cubo gris frente a Blue Magic Essence:
# forma 0.89, color 53): tambien se exige color parecido (DIF_COLOR_MAX; mismo objeto: 0.8-3.5).
LADO_FICHA = LADO
UMBRAL_GALERIA = 0.85
UMBRAL_PREMIO = 0.8  # icono del botin frente a la casilla de la tabla de premios (mismo objeto: 0.84-0.99)

# Pantalla quieta: entre dos capturas seguidas con el OK ya visible, la zona del botin cambia 1-4
# (fondo animado) si esta quieta y 10-22 si aun se abren cofres o llegan casillas (medido en peleas reales).
ZONA_BOTIN = (280, 600)
DIF_QUIETA = 5.0


def _quieta(anterior, actual, detector) -> bool:
    if anterior is None or anterior.shape != actual.shape:
        return False
    y1, y2 = ZONA_BOTIN
    if float(cv2.absdiff(anterior[y1:y2], actual[y1:y2]).mean()) >= DIF_QUIETA:
        return False
    antes, ahora = detector(anterior), detector(actual)
    if not ahora or len(antes) != len(ahora):
        return False
    for a, b in zip(antes, ahora):
        if a != b:
            return False
        x, y = b[:2]
        lado = b[2] if len(b) > 2 else LADO
        # Una animacion pequena puede pasar desapercibida en la media de toda
        # la pantalla. Cada casilla tambien tiene que estar quieta.
        if float(cv2.absdiff(anterior[y:y+lado, x:x+lado], actual[y:y+lado, x:x+lado]).mean()) >= DIF_QUIETA:
            return False
    return True


def quieta(anterior, actual) -> bool:
    return _quieta(anterior, actual, casillas)


def quieta_primera(anterior, actual) -> bool:
    return _quieta(anterior, actual, casillas_primera)


# ------------------------------------------------------------------ casillas
def _cajas_por_borde(pantalla) -> list[tuple[int, int]]:
    zona = pantalla[280:540]
    bordes = cv2.dilate(cv2.Canny(cv2.cvtColor(zona, cv2.COLOR_BGR2GRAY), 60, 160), np.ones((2, 2), np.uint8))
    contornos, _ = cv2.findContours(bordes, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    cajas = []
    for c in contornos:
        x, y, w, h = cv2.boundingRect(c)
        if 54 <= w <= 68 and 54 <= h <= 68 and abs(w - h) <= 6:
            cajas.append((x, y + 280))
    return cajas


def _hay_objeto(celda) -> bool:
    """Una casilla con objeto tiene marco y dibujo brillantes; el fondo detras esta oscuro."""
    v = cv2.cvtColor(celda, cv2.COLOR_BGR2HSV)[..., 2]
    return float(v.mean()) > 95 and float(v.std()) > 25


MARCO_MIN = 0.45  # casilla con objeto: su marco (reales 0,55-0,90; fondo 0,00-0,25; 242 fotos, 2026-11-13)


def marco(pantalla, x: int, y: int) -> float:
    """Cuanto se ve el marco cuadrado de una casilla: lo minimo de sus 4 lados con borde (0-1)."""
    y1, x1 = max(0, y - 3), max(0, x - 3)
    zona = pantalla[y1:y + LADO + 3, x1:x + LADO + 3]
    if zona.shape[0] < LADO or zona.shape[1] < LADO:
        return 0.0
    c = cv2.Canny(cv2.cvtColor(zona, cv2.COLOR_BGR2GRAY), 60, 160) > 0
    return float(min(c[:7].any(0).mean(), c[-7:].any(0).mean(), c[:, :7].any(1).mean(), c[:, -7:].any(1).mean()))


def casillas(pantalla) -> list[tuple[int, int]]:
    """Esquinas (x, y) de las casillas con objeto, en orden de lectura.

    Por el marco de cada casilla de la rejilla: con los bordes sueltos veia 1 de 5 (el texto "Guaranteed Reward"
    tapa el borde de abajo) y, sin bordes, el fondo claro del pajaro pasaba por 8 objetos (2026-11-13)."""
    mejor = []
    for columnas, filas in REJILLAS:  # la de las bestias primero: en un empate, se queda con ella
        for ys in filas.values():
            encontradas = [(x, y) for y in ys for x in columnas if marco(pantalla, x, y) >= MARCO_MIN]
            if len(encontradas) > len(mejor):
                mejor = encontradas
    return mejor


# ------------------------------------------------------------------ digitos
_digitos: list[tuple[str, np.ndarray]] | None = None
TAM_DIGITO = (10, 14)


def _normalizar(mascara) -> np.ndarray:
    v = cv2.resize(mascara.astype(np.float32), TAM_DIGITO, interpolation=cv2.INTER_AREA).flatten()
    return (v - v.mean()) / (v.std() + 1e-6)


def _referencias():
    global _digitos
    if _digitos is None:
        _digitos = [(f.name[0], _normalizar(leer_imagen(f)[..., 0] > 128)) for f in sorted((ASSETS / "digitos").glob("*.png"))]
    return _digitos


def _clasificar(mascara) -> str:
    v = _normalizar(mascara)
    return max(_referencias(), key=lambda r: float((v * r[1]).mean()))[0]


def _componentes(mascara, alto_min: int, alto_max: int):
    n, etiquetas, stats, _ = cv2.connectedComponentsWithStats(mascara.astype(np.uint8), connectivity=8)
    comps = []
    for i in range(1, n):
        x, y, w, h, area = stats[i]
        if alto_min <= h <= alto_max and 2 <= w <= 14 and area >= 10:
            comps.append((x, y, w, h, etiquetas[y : y + h, x : x + w] == i))
    return sorted(comps, key=lambda c: c[0])


def _grupo_derecho(comps, ancho: int, hueco: int = 3):
    """Los digitos de un numero van juntos, pegados al borde derecho, con la misma altura y
    alineados abajo; lo que no cumple eso es parte del dibujo (p. ej. una arista del cubo)."""
    grupo = []
    for c in reversed(comps):
        x, y, w, h, _ = c
        if not grupo:
            if ancho - (x + w) <= 8:
                grupo.append(c)
            continue
        ref_x, ref_y, _, ref_h, _ = grupo[0]
        if ref_x - (x + w) <= hueco and abs(h - ref_h) <= 2 and abs((y + h) - (ref_y + ref_h)) <= 2:
            grupo.insert(0, c)
        else:
            break
    return grupo


# ---- digitos reales del juego (assets/digitos_juego.npz)
# Los numeros de cantidad van siempre en el mismo sitio de la casilla, alineados a la derecha: unidades y
# decenas en huecos fijos. Cada digito se compara con la media de sus apariciones reales en fotos de botin,
# pesando mas los pixeles que no cambian entre fotos (el digito y su contorno, no el dibujo de detras).
# Medido en 71 casillas (cada una sin usarse a si misma de referencia): 68 bien, frente a ~la mitad con
# los digitos dibujados (_referencias), que leian "5"->1, "2"->1 o 7, "10"->1, "30"->15.
# Faltan 6-9 (aun no han salido): para ellos queda el metodo viejo y la esquina se guarda para aprenderlos.
HUECO_UNIDADES = (42, 57, 50, 61)  # y1, y2, x1, x2 dentro de la casilla
HUECO_DECENAS = (42, 57, 42, 52)
HOLGURA_DIGITO = 2
MAX_DIF_UNIDADES = 24.0  # diferencia media ponderada (0-255) por encima: ahi no hay numero (cantidad 1)
MAX_DIF_DECENAS = 10.0  # mas estricta: un "1" fino se confunde con el fondo de los numeros de una cifra
DIGITOS_JUEGO = ASSETS / "digitos_juego.npz"
DIGITOS_NUEVOS = RAIZ / "recompensas" / "digitos_nuevos"
_digitos_juego: dict | None = None


def _plantillas_digitos() -> dict:
    """{"uni": {"5": (media, peso)...}, "dec": {...}}"""
    global _digitos_juego
    if _digitos_juego is None:
        _digitos_juego = {"uni": {}, "dec": {}}
        if DIGITOS_JUEGO.is_file():
            datos = np.load(DIGITOS_JUEGO)
            for clave in datos.files:
                hueco, digito, parte = clave.split("_")
                if parte == "media":
                    _digitos_juego[hueco][digito] = (datos[clave], datos[f"{hueco}_{digito}_peso"])
    return _digitos_juego


def _diferencia(gris, caja, plantilla) -> float:
    media, peso = plantilla
    y1, y2, x1, x2 = caja
    mejor = float("inf")
    for dy in range(-HOLGURA_DIGITO, HOLGURA_DIGITO + 1):
        for dx in range(-HOLGURA_DIGITO, HOLGURA_DIGITO + 1):
            r = gris[y1 + dy:y2 + dy, x1 + dx:x2 + dx]
            if r.shape != media.shape:
                continue
            mejor = min(mejor, float((np.abs(r - media) * peso).sum() / peso.sum()))
    return mejor


MIN_BLANCOS_DECENA = 8


def _blancos_decena(celda) -> int:
    y1, y2, x1, x2 = HUECO_DECENAS
    hsv = cv2.cvtColor(celda[y1:y2, x1:x2], cv2.COLOR_BGR2HSV)
    return int(((hsv[..., 1] < 45) & (hsv[..., 2] > 215)).sum())


def _cantidad_por_digitos_juego(celda) -> int | None:
    """La cantidad con los digitos reales; None si las unidades no se parecen a ninguno conocido."""
    plantillas = _plantillas_digitos()
    if not plantillas["uni"]:
        return None
    gris = cv2.cvtColor(celda, cv2.COLOR_BGR2GRAY).astype(np.float32)
    dif, unidad = min((_diferencia(gris, HUECO_UNIDADES, t), d) for d, t in plantillas["uni"].items())
    if dif > MAX_DIF_UNIDADES:
        return None
    decena = ""
    if plantillas["dec"]:
        dif_d, d = min((_diferencia(gris, HUECO_DECENAS, t), d) for d, t in plantillas["dec"].items())
        decena = d if dif_d <= MAX_DIF_DECENAS else ""
        if not decena and _blancos_decena(celda) >= MIN_BLANCOS_DECENA:
            # Sobre un fondo claro (cubo amarillo) el "1" no se parece a su plantilla, pero el numero del juego es
            # blanco puro y el fondo tiene color: con blanco en el hueco de las decenas, hay decena. Medido en 88 fotos:
            # las de una cifra tienen 0 pixeles blancos ahi; las de dos, 5 o mas (los "15" amarillos, 10-14).
            decena = d
    if unidad == "0" and not decena:
        # Una cantidad no puede ser "0": tiene que haber una decena delante. Sobre un fondo muy claro (el cubo
        # amarillo, prueba del usuario 2026-11-09) el "1" de "10" daba 19,8 y se descartaba: se leia 1. Con unas
        # unidades "0" claras, la mejor decena vale con el margen de las unidades.
        if plantillas["dec"] and dif_d <= MAX_DIF_UNIDADES:
            decena = d
        else:
            return None  # "20", "30"...: una decena que aun no se conoce
    return int(decena + unidad)


def _cantidad_dibujada(celda) -> int:
    """El metodo viejo, con digitos dibujados con fuentes parecidas (respaldo para los que aun no se tienen)."""
    esquina = celda[36:62, 30:LADO]
    hsv = cv2.cvtColor(esquina, cv2.COLOR_BGR2HSV)
    blanco = (hsv[..., 2] >= 185) & (hsv[..., 1] <= 80)
    grupo = _grupo_derecho(_componentes(blanco, 8, 20), esquina.shape[1])
    texto = "".join(_clasificar(m) for *_, m in grupo)
    return int(texto) if texto.isdigit() and int(texto) > 0 else 1


def leer_cantidad(celda) -> int:
    cantidad = _cantidad_por_digitos_juego(celda)
    if cantidad is not None:
        return cantidad
    respaldo = _cantidad_dibujada(celda)
    if respaldo > 1:  # hay un numero que aun no se conoce (6-9): guardar la esquina para aprenderlo
        try:
            import time

            guardar_imagen(DIGITOS_NUEVOS / f"{time.strftime('%Y%m%d_%H%M%S')}_{respaldo}.png", celda)
        except Exception:
            pass
    return respaldo


def leer_oro(pantalla) -> int | None:
    x1, y1, x2, y2 = ZONA_ORO
    hsv = cv2.cvtColor(pantalla[y1:y2, x1:x2], cv2.COLOR_BGR2HSV)
    brillante = hsv[..., 2] >= 150
    comps = _componentes(brillante, 10, 22)  # la coma es baja: se ignora
    # Solo el primer numero: en Monedas SA pone "12,000 (+6000)" (oro del evento) y el "(" es mas alto que los
    # digitos (18 px frente a 13-14): ahi se corta. Antes salia 120004469 (2026-11-22).
    if comps:
        alto = comps[0][3]
        cortar = next((i for i, c in enumerate(comps) if abs(c[3] - alto) > 2), len(comps))
        comps = comps[:cortar]
    texto = "".join(_clasificar(m) for *_, m in comps)
    return int(texto) if texto.isdigit() else None


# ------------------------------------------------------------------ catalogo de objetos
def icono(celda) -> np.ndarray:
    """Parte de arriba del icono: sin el numero de cantidad ni el cartel 'Guaranteed Reward'."""
    return celda[5:40, 5:LADO - 5].copy()


def _leer_yaml(ruta: Path) -> dict:
    if not ruta.is_file():
        return {}
    with ruta.open(encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def cargar_catalogo() -> dict[str, dict]:
    """La base con lo local encima. Las entradas de la base llevan '_base' (no se guardan en local)."""
    with _lock:
        catalogo = {oid: {**(datos or {}), "_base": True} for oid, datos in _leer_yaml(CATALOGO_BASE).items()}
        for oid, datos in _leer_yaml(CATALOGO).items():
            catalogo[oid] = {**catalogo.get(oid, {}), **(datos or {})}
        return catalogo


def guardar_catalogo(catalogo: dict) -> None:
    """Guarda en local solo lo que no esta igual en la base."""
    with _lock:
        base = _leer_yaml(CATALOGO_BASE)
        local = {}
        for oid, datos in catalogo.items():
            propio = {k: v for k, v in (datos or {}).items() if not k.startswith("_")}
            if base.get(oid) != propio:
                local[oid] = propio
        CARPETA.mkdir(parents=True, exist_ok=True)
        escribir_texto(CATALOGO, yaml.safe_dump(local, allow_unicode=True, sort_keys=False))


def ruta_icono(oid: str) -> Path:
    local = CARPETA / f"{oid}.png"
    return local if local.is_file() else CARPETA_BASE / f"{oid}.png"


def destino(oid: str, catalogo: dict) -> str | None:
    """El objeto que cuenta de verdad: sigue las uniones; None si se descarto."""
    vistos = set()
    while oid and oid not in vistos:
        vistos.add(oid)
        datos = catalogo.get(oid) or {}
        if datos.get("descartado"):
            return None
        if not datos.get("unido_a"):
            return oid
        oid = datos["unido_a"]
    return oid


def visibles(catalogo: dict) -> list[str]:
    """Objetos que se muestran (sin los unidos a otro ni los descartados)."""
    return [oid for oid, d in catalogo.items() if not (d or {}).get("unido_a") and not (d or {}).get("descartado")]


# ------------------------------------------------------------------ galeria del inventario
def cargar_galeria_local() -> dict[str, dict]:
    return _leer_yaml(GALERIA)


def guardar_galeria_local(galeria: dict) -> None:
    with _lock:
        CARPETA_GALERIA.mkdir(parents=True, exist_ok=True)
        escribir_texto(GALERIA, yaml.safe_dump(galeria, allow_unicode=True, sort_keys=False, width=110))


def cargar_galeria() -> dict[str, dict]:
    """La galeria publicada con la capturada en esta PC encima (de cada texto, la lectura mas completa)."""
    galeria = {gid: dict(g or {}) for gid, g in _leer_yaml(GALERIA_BASE).items()}
    for gid, g in cargar_galeria_local().items():
        previo = galeria.get(gid, {})
        galeria[gid] = {**previo, **(g or {})}
        for campo in ("tipo", "descripcion"):
            galeria[gid][campo] = max((previo.get(campo) or "", (g or {}).get(campo) or ""), key=len)
    return galeria


def ruta_ficha(gid: str) -> Path:
    local = CARPETA_GALERIA / f"{gid}_ficha.png"
    return local if local.is_file() else CARPETA_BASE / f"{gid}_ficha.png"


def ruta_miniatura(oid: str, catalogo: dict | None = None) -> Path:
    """Imagen completa de la base para la interfaz, separada del recorte del reconocedor."""
    from lumen import premios
    catalogo = cargar_catalogo() if catalogo is None else catalogo
    real = destino(oid, catalogo) or oid
    datos = catalogo.get(real) or {}
    gid = datos.get("galeria")
    if gid and ruta_ficha(gid).is_file():
        return ruta_ficha(gid)
    premio = datos.get("premio")
    if premio and (premios.ICONOS / f"{premio}.png").is_file():
        return premios.ICONOS / f"{premio}.png"
    return ruta_icono(real)


def guardar_ficha(gid: str, icono_ficha) -> None:
    guardar_imagen(CARPETA_GALERIA / f"{gid}_ficha.png", icono_ficha)


def _icono_de_ficha(gid: str):
    """El icono de la galeria como se ve en el botin (63 px, parte de arriba)."""
    img = leer_imagen(ruta_ficha(gid))
    if img is None:
        return None
    return icono(cv2.resize(img, (LADO_FICHA, LADO_FICHA), interpolation=cv2.INTER_AREA))


_cache_galeria: dict[str, tuple] = {}


def _parecido(img, ref):
    if img is None or ref is None or img.shape != ref.shape or img.ndim != 3 or img.shape[2] != 3:
        return None
    if float(img.std(axis=(0, 1)).max()) < 8 or float(ref.std(axis=(0, 1)).max()) < 8:
        return None
    ampliada = cv2.copyMakeBorder(ref, 2, 2, 2, 2, cv2.BORDER_REFLECT)
    mapa = cv2.matchTemplate(ampliada, img, cv2.TM_CCOEFF_NORMED)
    _, valor, _, (x, y) = cv2.minMaxLoc(mapa)
    alineada = ampliada[y:y+img.shape[0], x:x+img.shape[1]]
    dif_color = float(np.abs(img.reshape(-1, 3).mean(0) - alineada.reshape(-1, 3).mean(0)).max())
    return valor if dif_color <= DIF_COLOR_MAX else None


def _con_margen(puntajes, umbral):
    ordenados = sorted(puntajes, key=lambda p: (-p[1], p[0]))
    if not ordenados or ordenados[0][1] < umbral:
        return None
    if len(ordenados) > 1 and ordenados[0][1] - ordenados[1][1] < MARGEN_IDENTIDAD:
        return None
    return ordenados[0][0]


def en_galeria(img_icono, galeria: dict) -> str | None:
    puntajes = []
    for gid in galeria:
        ruta = ruta_ficha(gid)
        firma = (str(ruta), ruta.stat().st_mtime_ns if ruta.is_file() else None)
        anterior = _cache_galeria.get(gid)
        if anterior is None or anterior[0] != firma:
            _cache_galeria[gid] = (firma, _icono_de_ficha(gid))
        valor = _parecido(img_icono, _cache_galeria[gid][1])
        if valor is not None:
            puntajes.append((gid, valor))
    return _con_margen(puntajes, UMBRAL_GALERIA)


_cache_premios: dict[str, tuple] = {}


def en_premios(img_icono, candidatos) -> str | None:
    """El objeto de las tablas de premios (assets/premios/<id>.png, la casilla entera de la ventana
    "Recompensa") con ese icono, entre ``candidatos``. Reducida a la casilla del botin (63 px), el mismo
    objeto da 0.84-0.99 y el siguiente mejor <=0.94 (Brokkr/Eitri, solo cambia el color de la gema): por eso
    se busca solo entre lo que puede salir en ese contenido."""
    from lumen import premios

    puntajes = []
    for objeto in sorted(candidatos):
        ruta = premios.ICONOS / f"{objeto}.png"
        firma = (str(ruta), ruta.stat().st_mtime_ns if ruta.is_file() else None)
        anterior = _cache_premios.get(objeto)
        if anterior is None or anterior[0] != firma:
            ref = leer_imagen(ruta)
            _cache_premios[objeto] = (firma, None if ref is None else icono(cv2.resize(ref, (LADO, LADO), interpolation=cv2.INTER_AREA)))
        valor = _parecido(img_icono, _cache_premios[objeto][1])
        if valor is not None:
            puntajes.append((objeto, valor))
    return _con_margen(puntajes, UMBRAL_PREMIO)


def _datos_galeria(g: dict) -> dict:
    return {k: g[k] for k in ("nombre", "tipo", "descripcion") if g.get(k)}


def vincular_galeria() -> int:
    """Pone nombre, tipo y descripcion de la galeria a los objetos del botin que se le parecen.
    El nombre que ya les puso el jugador se respeta. Devuelve cuantos vinculo."""
    with _lock:
        galeria = cargar_galeria()
        if not galeria:
            return 0
        catalogo = cargar_catalogo()
        hechos = 0
        for oid in visibles(catalogo):
            datos = catalogo[oid]
            img = leer_imagen(ruta_icono(oid))
            if datos.get("galeria"):
                # Vinculos de antes de exigir el color (v3.6.4 llamo "Blue Magic Essence" al cubo gris): deshacer.
                gid_viejo = datos["galeria"]
                if img is not None and gid_viejo in galeria and en_galeria(img, {gid_viejo: galeria[gid_viejo]}) is None:
                    for campo, valor in _datos_galeria(galeria[gid_viejo]).items():
                        if datos.get(campo) == valor:
                            datos[campo] = "" if campo == "nombre" else None
                    datos.pop("galeria", None)
                    for campo in ("tipo", "descripcion"):
                        if datos.get(campo) is None:
                            datos.pop(campo, None)
                    hechos += 1
                elif gid_viejo in galeria:
                    # Vinculo bueno: si la galeria tiene ahora un texto mas completo, se actualiza ("Enha...").
                    for campo in ("tipo", "descripcion"):
                        nuevo = galeria[gid_viejo].get(campo) or ""
                        if len(nuevo) > len(datos.get(campo) or ""):
                            datos[campo] = nuevo
                            hechos += 1
                continue
            gid = en_galeria(img, galeria) if img is not None else None
            if gid:
                nombre_propio = datos.get("nombre")
                datos.update(_datos_galeria(galeria[gid]), galeria=gid)
                if nombre_propio:
                    datos["nombre"] = nombre_propio
                hechos += 1
        if hechos:
            guardar_catalogo(catalogo)
        return hechos


def identificar(img_icono, catalogo: dict) -> str | None:
    """Id del objeto; si no se parece a ninguno conocido, se agrega al catalogo como 'sin nombre'.
    None si se parece a uno descartado (no es un objeto)."""
    mejor, mejor_valor = None, UMBRAL_OBJETO
    for oid in catalogo:
        ref = leer_imagen(ruta_icono(oid))
        if ref is None or ref.shape != img_icono.shape:
            continue
        valor = float(cv2.matchTemplate(img_icono, ref, cv2.TM_CCOEFF_NORMED).max())
        dif_color = float(np.abs(img_icono.reshape(-1, 3).mean(0) - ref.reshape(-1, 3).mean(0)).max())
        if valor >= mejor_valor and dif_color <= DIF_COLOR_MAX:
            mejor, mejor_valor = oid, valor
    if mejor:
        return destino(mejor, catalogo)
    galeria = cargar_galeria()
    gid = en_galeria(img_icono, galeria) if galeria else None
    n = 1
    while f"objeto_{n}" in catalogo:
        n += 1
    oid = f"objeto_{n}"
    # Si esta en la galeria del inventario, entra ya con su nombre y descripcion.
    catalogo[oid] = {"nombre": "", **(_datos_galeria(galeria[gid]) if gid else {}), **({"galeria": gid} if gid else {})}
    guardar_imagen(CARPETA / f"{oid}.png", img_icono)
    return oid


# Cartas: en la pantalla de victoria el juego no ensena la carta sino su reverso, del color de su rareza (gris R,
# morado SSR, rojo UR). Recortados de fotos reales del 2026-11-09/10: eran los "Sin nombre (46/47/48)".
CARPETA_REVERSOS = ASSETS / "reversos"


def reverso_carta(img_icono) -> str | None:
    """'R', 'SSR', 'UR'... si el icono es el reverso de una carta; None si no lo es."""
    mejor, mejor_valor = None, UMBRAL_OBJETO
    for ruta in sorted(CARPETA_REVERSOS.glob("*.png")):
        ref = leer_imagen(ruta)
        if ref is None or ref.shape != img_icono.shape:
            continue
        valor = float(cv2.matchTemplate(img_icono, ref, cv2.TM_CCOEFF_NORMED).max())
        dif_color = float(np.abs(img_icono.reshape(-1, 3).mean(0) - ref.reshape(-1, 3).mean(0)).max())
        if valor >= mejor_valor and dif_color <= DIF_COLOR_MAX:
            mejor, mejor_valor = ruta.stem.upper(), valor
    return mejor


def carta_por_reverso(rareza: str, catalogo: dict, modo: str) -> str | None:
    """La carta de esa rareza que da el modo (lumen/datos/premios.yaml). Si hay varias (UR de los perros F4:
    Skoll, Hati o el Mural antiguo) cuenta como una sola "Carta UR". None si el modo no da cartas de esa rareza."""
    from lumen import premios
    cartas = sorted(o for o in premios.objetos_de(modo) if premios.info(o).get("rareza") == rareza)
    if not cartas:
        return None
    if len(cartas) == 1:
        info = premios.info(cartas[0])
        oid = f"premio_{cartas[0]}"
        datos = {"nombre": info.get("nombre") or cartas[0], "descripcion": info.get("descripcion", ""),
                 "premio": cartas[0]}
    else:
        oid = f"carta_{rareza.lower()}_{modo}"
        nombres = [premios.info(o).get("nombre") or o for o in cartas]
        datos = {"nombre": f"Carta {rareza} ({', '.join(nombres[:-1])} o {nombres[-1]})",
                 "descripcion": "En el botin solo se ve el reverso de la carta: no se sabe cual de ellas es."}
    catalogo.setdefault(oid, {}).update({k: v for k, v in datos.items() if k not in catalogo.get(oid, {})})
    ruta = CARPETA / f"{oid}.png"
    if not ruta.exists():
        guardar_imagen(ruta, leer_imagen(CARPETA_REVERSOS / f"{rareza.lower()}.png"))
    return destino(oid, catalogo)


def identificar_verificado(img_icono, catalogo, modo=""):
    """SOLO la galeria de objetos del usuario (2026-11-13: "que use solo nuestra propia galeria"). Un objeto que no
    esta en la galeria no se cuenta (queda pendiente) y nunca se crea un objeto a partir de una foto: su imagen es
    la de la galeria. Si el catalogo ya tiene ese objeto organizado (nombre, union), se usa ese.
    Las cartas (su reverso) se sacan de la tabla de premios del modo."""
    rareza = reverso_carta(img_icono)
    if rareza:
        return carta_por_reverso(rareza, catalogo, modo) if modo else None
    galeria = cargar_galeria()
    gid = en_galeria(img_icono, galeria)
    if not gid:
        return None
    enlazados = [o for o in catalogo if (catalogo[o] or {}).get("galeria") == gid]
    if not enlazados:
        # Un objeto del catalogo aun sin enlazar que es este de la galeria (misma imagen): se enlaza, sin duplicar
        ref = _icono_de_ficha(gid)
        parecidos = []
        for oid in visibles(catalogo):
            if (catalogo[oid] or {}).get("galeria"):
                continue
            valor = _parecido(ref, leer_imagen(ruta_icono(oid))) if ref is not None else None
            if valor is not None and valor >= UMBRAL_OBJETO:
                parecidos.append((oid, valor))
        if parecidos:
            oid = max(parecidos, key=lambda p: p[1])[0]
            catalogo[oid]["galeria"] = gid
            enlazados = [oid]
    if enlazados:
        buenos = [o for o in enlazados if destino(o, catalogo)]
        return destino(sorted(buenos)[0], catalogo) if buenos else None  # descartado por el usuario: no cuenta
    oid = f"galeria_{gid}"
    datos = catalogo.setdefault(oid, {})
    datos.update(_datos_galeria(galeria.get(gid) or {}), galeria=gid)
    ruta = CARPETA / f"{oid}.png"
    oficial = _icono_de_ficha(gid)
    if not ruta.exists() and oficial is not None:
        guardar_imagen(ruta, oficial)
    return oid


# "First Reward" (la primera vez que se supera cada piso en la semana): sus objetos van en casillas grandes (~89 px)
# en el centro. Se reducen al tamano de las del botin normal (LADO) para leerlas igual. Medido el 2026-11-09.
ZONA_PRIMERA = (420, 580)  # alto (y) donde van sus casillas
LADO_PRIMERA = (82, 96)


def casillas_primera(pantalla) -> list[tuple[int, int, int]]:
    """(x, y, lado) de las casillas de la pantalla "First Reward", de izquierda a derecha."""
    y1, y2 = ZONA_PRIMERA
    zona = pantalla[y1:y2]
    bordes = cv2.dilate(cv2.Canny(cv2.cvtColor(zona, cv2.COLOR_BGR2GRAY), 60, 160), np.ones((2, 2), np.uint8))
    contornos, _ = cv2.findContours(bordes, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    cajas = []
    for c in contornos:
        x, y, w, h = cv2.boundingRect(c)
        if LADO_PRIMERA[0] <= w <= LADO_PRIMERA[1] and LADO_PRIMERA[0] <= h <= LADO_PRIMERA[1] and abs(w - h) <= 8:
            if not any(abs(x - cx) < 20 for cx, _, _ in cajas):
                cajas.append((x, y + y1, max(w, h)))
    return sorted(cajas)


def _dif_con_holgura(gris, caja, plantilla, holgura: int) -> float:
    media, peso = plantilla
    y1, y2, x1, x2 = caja
    mejor = float("inf")
    for dy in range(-holgura, holgura + 1):
        for dx in range(-holgura, holgura + 1):
            r = gris[y1 + dy:y2 + dy, x1 + dx:x2 + dx]
            if r.shape == media.shape:
                mejor = min(mejor, float((np.abs(r - media) * peso).sum() / peso.sum()))
    return mejor


def cantidad_primera(celda_grande) -> int:
    """La cantidad en una casilla grande de "First Reward": su numero no guarda la misma proporcion que en el botin
    normal, asi que se prueba la casilla a varios tamanos y con mas holgura, y vale el digito que gane con margen
    (medido: el "2" del cristal da 26 frente a 39 del siguiente; sin numero, nada baja de 46)."""
    plantillas = _plantillas_digitos()
    if not plantillas["uni"]:
        return 1
    mejor = (float("inf"), None, None)
    for lado in range(58, 72, 2):
        gris = cv2.cvtColor(cv2.resize(celda_grande, (lado, lado), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
        gris = gris.astype(np.float32)
        if lado < LADO:
            gris = cv2.copyMakeBorder(gris, 0, LADO - lado, 0, LADO - lado, cv2.BORDER_REPLICATE)
        difs = sorted((_dif_con_holgura(gris, HUECO_UNIDADES, t, 4), d) for d, t in plantillas["uni"].items())
        segunda = difs[1][0] if len(difs) > 1 else float("inf")
        if difs[0][0] < mejor[0]:
            mejor = (difs[0][0], difs[0][1], (gris, segunda))
    dif, unidad, (gris, segunda) = mejor[0], mejor[1], mejor[2] if mejor[2] else (None, 0)
    if unidad is None or dif > MAX_DIF_PRIMERA or segunda - dif < MARGEN_PRIMERA:
        return 1
    decena = ""
    if plantillas["dec"]:
        dif_d, d = min((_dif_con_holgura(gris, HUECO_DECENAS, t, 4), d) for d, t in plantillas["dec"].items())
        decena = d if dif_d <= MAX_DIF_PRIMERA - 8 else ""
    if unidad == "0" and not decena:
        return 1
    return int(decena + unidad)


MAX_DIF_PRIMERA = 32.0
MARGEN_PRIMERA = 8.0


def analizar_primera(pantalla, modo="") -> dict:
    """Los objetos de la pantalla "First Reward" (sin oro)."""
    with _lock:
        catalogo = cargar_catalogo()
        objetos: dict[str, int] = {}
        pendientes = []
        for x, y, lado in casillas_primera(pantalla):
            celda = cv2.resize(pantalla[y:y + lado, x:x + lado], (LADO, LADO), interpolation=cv2.INTER_AREA)
            oid = identificar_verificado(icono(celda), catalogo, modo)
            if oid is None:
                pendientes.append({"x": int(x), "y": int(y), "lado": int(lado)})
                continue
            objetos[oid] = objetos.get(oid, 0) + cantidad_primera(pantalla[y:y + lado, x:x + lado])
        guardar_catalogo(catalogo)
        return {"objetos": objetos, "oro": None, "pendientes": pendientes, "lectura_incompleta": bool(pendientes)}


def analizar(pantalla, modo="") -> dict:
    """{'objetos': {id: cantidad}, 'oro': int | None}. Agrega al catalogo los objetos nuevos."""
    with _lock:
        catalogo = cargar_catalogo()
        objetos: dict[str, int] = {}
        pendientes = []
        for x, y in casillas(pantalla):
            celda = pantalla[y : y + LADO, x : x + LADO]
            oid = identificar_verificado(icono(celda), catalogo, modo)
            if oid is None:
                pendientes.append({"x": int(x), "y": int(y), "lado": LADO})
                continue
            objetos[oid] = objetos.get(oid, 0) + leer_cantidad(celda)
        guardar_catalogo(catalogo)
        return {"objetos": objetos, "oro": leer_oro(pantalla), "pendientes": pendientes, "lectura_incompleta": bool(pendientes)}


def nombre(oid: str, catalogo: dict | None = None) -> str:
    catalogo = catalogo if catalogo is not None else cargar_catalogo()
    oid = destino(oid, catalogo) or oid
    return (catalogo.get(oid) or {}).get("nombre") or f"Sin nombre ({oid.split('_')[-1]})"
