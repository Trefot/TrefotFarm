"""Equipos que propone Lumen con los heroes que tiene el jugador (pieza 7 de IA.md, primera parte).

Para un contenido, puntua cada heroe que el jugador marco como suyo en Personajes:
- el dano de sus cartas en oro y de su ulti (textos de 7dshub en fichas.yaml, leidos con lumen/ia/efectos.py),
- multiplicado por su pasiva, sus reliquias y su gracia contra ese jefe (lumen/ia/pasivas.py),
- con un extra si tiene lo que pide el jefe (quitar postura, varios golpes contra la Inmortalidad, ignorar la
  evasion, limpiar), sacado de sus mecanicas (jefes.yaml) y requisitos (requisitos_bestias.yaml).

Arma los 4 mejores sin repetir personaje (el juego no deja dos del mismo grupo: dos Meliodas), cuidando que alguien
cubra cada cosa que pide el jefe. Si el jefe pide jugar todo de un color, propone tambien un equipo de un solo color.
Las propuestas no se han probado: cuando el jugador juega con una, Lumen la mide como cualquier equipo suyo
(Mejores equipos) y la mas rapida pasa a recomendada.
"""

import re
from dataclasses import dataclass, field
from functools import lru_cache

import yaml

from lumen.ia import efectos as EF
from lumen.ia import pasivas

TAMANO = 4
EXTRA_CUBRE = 0.25  # +25 % al heroe por cada cosa del jefe que cubre
PESO_ULTI = 0.5  # la ulti sale menos que las cartas: pesa la mitad
PROPUESTAS = 3

# Lo que pide el jefe -> que efecto de una carta lo cubre (y como se dice)
NECESIDADES = {
    "quitar_postura": "quita la postura",
    "golpes": "varios golpes (Inmortalidad)",
    "ignora_evasion": "ignora la evasión",
    "limpiar": "limpia desventajas",
}
_DE_MECANICA = {"quitar_postura": "quitar_postura", "golpes": "golpes", "limpiar": "limpiar"}
_DE_REQUISITO = {"postura_contraataque": "quitar_postura", "quitar_inmortalidad": "golpes",
                 "quitar_evasion": "ignora_evasion", "curar_bloqueo": "limpiar"}
_COLOR = {"mismo_color", "secuencia_colores", "mismo_atributo"}


@dataclass
class Propuesta:
    heroes: list[str]
    puntos: float
    motivos: dict[str, list[str]] = field(default_factory=dict)  # heroe -> por que esta
    titulo: str = "Lo mejor que tienes"


def _limpio(texto: str) -> str:
    return re.sub(r"\[[0-9A-Fa-f]{6}\]|\[-\]|\[/?[bi]\]", "", texto or "").replace("\\n", " ").replace("\n", " ")


def _destinos(modo: str) -> list[str]:
    """Los destinos de jefes.yaml de un modo: "pajaro_pisos1a3" -> pajaro_f1..f3; los demas, el suyo."""
    if modo.endswith("_pisos1a3"):
        base = modo[: -len("_pisos1a3")]
        return [f"{base}_f{n}" for n in (1, 2, 3)]
    return [modo]


@lru_cache(maxsize=1)
def _requisitos() -> dict:
    from lumen.ia import requisitos

    return requisitos._datos()


def necesidades(modo: str) -> tuple[set[str], bool]:
    """(lo que pide el jefe en alguna fase, si pide jugar por colores)."""
    from lumen.ia import decidir

    pide, color = set(), False
    for destino in _destinos(modo):
        fases = ((decidir._jefes().get(destino) or {}).get("fases") or {})
        for fase in fases:
            for m in decidir.mecanicas_de(destino, fase):
                if m.tipo == "evasion":
                    pide.add("ignora_evasion")
                pide.update(_DE_MECANICA[c] for c in m.contra if c in _DE_MECANICA)
                color = color or bool(set(m.contra) & _COLOR)
    for reqs in (_requisitos().get(modo) or {}).values():
        for r in reqs or []:
            if r.get("tipo") in _DE_REQUISITO:
                pide.add(_DE_REQUISITO[r["tipo"]])
            color = color or r.get("tipo") in _COLOR
    return pide, color


def _cartas(ficha: dict) -> dict[str, str]:
    """carta -> texto en su mejor rango (oro y la ulti)."""
    salida = {}
    for cid in ("skill_1", "skill_2"):
        rangos = (ficha.get(cid) or {}).get("rangos") or []
        if rangos:
            salida[cid] = rangos[-1]
    if (ficha.get("ulti") or {}).get("texto"):
        salida["ulti"] = ficha["ulti"]["texto"]
    return salida


@dataclass
class Valor:
    puntos: float
    cubre: set[str]
    motivos: list[str]


def valorar(pid: str, ficha: dict, modo: str, pide: set[str]) -> Valor:
    """Lo que aporta un heroe en ese contenido."""
    dano, cubre, general, jefe = 0.0, set(), 1.0, 1.0
    for cid, texto in _cartas(ficha).items():
        efs = EF.efectos(_limpio(texto))
        golpes = [e for e in efs if e.tipo == "dano" and e.valor]
        area = any(e.objetivo == "todos" for e in golpes)
        f = pasivas.factor(f"{pid}.{cid}", modo, lambda _n, a=area: a)
        g = pasivas.factor(f"{pid}.{cid}", "", lambda _n, a=area: a)  # sin jefe: lo que sube siempre
        general, jefe = max(general, g), max(jefe, f / g if g else 1.0)
        dano += sum(e.valor for e in golpes) * f * (PESO_ULTI if cid == "ulti" else 1.0)
        tipos = {e.tipo for e in efs}
        cubre.update(t for t in ("quitar_postura", "ignora_evasion", "limpiar") if t in tipos)
        if len(golpes) >= 2:
            cubre.add("golpes")
    cubre &= pide
    motivos = []
    if jefe > 1.01:
        motivos.append(f"pasiva o reliquia contra este jefe (x{jefe:.1f})")
    if general > 1.01:
        motivos.append(f"su pasiva sube su daño (x{general:.1f})")
    motivos += [NECESIDADES[c] for c in sorted(cubre)]
    return Valor(dano * (1 + EXTRA_CUBRE * len(cubre)), cubre, motivos)


def _armar(candidatos: list[tuple[str, Valor]], grupo, pide: set[str], fuera: set[str] = frozenset()) -> list[str]:
    """Los 4 mejores sin repetir personaje; si nadie cubre algo que pide el jefe, entra el mejor que lo cubra."""
    equipo, grupos = [], set()
    disponibles = [(pid, v) for pid, v in candidatos if pid not in fuera]
    for pid, _v in disponibles:
        if len(equipo) == TAMANO:
            break
        if grupo(pid) not in grupos:
            equipo.append(pid)
            grupos.add(grupo(pid))
    valores = dict(disponibles)
    for necesidad in sorted(pide):
        if any(necesidad in valores[p].cubre for p in equipo):
            continue
        quien = next((pid for pid, v in disponibles if necesidad in v.cubre and pid not in equipo), None)
        if quien is None or not equipo:
            continue
        # sale el mas flojo que no cubra nada que haga falta y no choque de grupo
        for sale in sorted(equipo, key=lambda p: valores[p].puntos):
            resto = {grupo(p) for p in equipo if p != sale}
            if not valores[sale].cubre and grupo(quien) not in resto:
                equipo[equipo.index(sale)] = quien
                break
    return equipo


def proponer(modo: str, biblioteca: dict, fichas: dict | None = None, n: int = PROPUESTAS) -> list[Propuesta]:
    """Hasta ``n`` equipos con los heroes que el jugador tiene, del mejor al peor. Vacio con menos de 4 heroes."""
    from lumen import personajes as P

    ficha_de = (lambda pid: fichas.get(pid) or {}) if fichas is not None else (lambda pid: P.ficha(pid) or {})
    mios = [pid for pid, pj in biblioteca.items() if getattr(pj, "tengo", False) and ficha_de(pid)]
    if len(mios) < TAMANO:
        return []
    pide, por_color = necesidades(modo)
    valores = {pid: valorar(pid, ficha_de(pid), modo, pide) for pid in mios}
    candidatos = sorted(valores.items(), key=lambda kv: -kv[1].puntos)
    grupo = lambda pid: ficha_de(pid).get("grupo") or pid  # noqa: E731

    def propuesta(heroes: list[str], titulo: str) -> Propuesta:
        return Propuesta(heroes, round(sum(valores[h].puntos for h in heroes)),
                         {h: valores[h].motivos for h in heroes if valores[h].motivos}, titulo)

    salida, vistos = [], set()

    def anadir(heroes: list[str], titulo: str):
        if len(heroes) == TAMANO and frozenset(heroes) not in vistos:
            vistos.add(frozenset(heroes))
            salida.append(propuesta(heroes, titulo))

    mejor = _armar(candidatos, grupo, pide)
    anadir(mejor, "Lo mejor que tienes")
    if por_color:  # el jefe pide jugar por colores: el mejor equipo de un solo color
        colores = {}
        for pid, _v in candidatos:
            colores.setdefault(getattr(biblioteca[pid], "color", ""), []).append((pid, valores[pid]))
        de_un_color = [_armar(lista, grupo, pide) for lista in colores.values() if len(lista) >= TAMANO]
        de_un_color = [e for e in de_un_color if len(e) == TAMANO]
        if de_un_color:
            anadir(max(de_un_color, key=lambda e: sum(valores[h].puntos for h in e)), "De un solo color")
    # Alternativas: sin el mas fuerte de la anterior, para tener opciones con otros heroes
    fuera, base = set(), mejor
    while len(salida) < n and base:
        fuera.add(max(base, key=lambda h: valores[h].puntos))
        base = _armar(candidatos, grupo, pide, fuera)
        if len(base) < TAMANO:
            break
        anadir(base, "Otra opción")
    return salida[:n]
