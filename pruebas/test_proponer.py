"""Equipos que propone Lumen con los heroes del jugador (IA.md, pieza 7; 2026-12-03)."""

import unittest
from types import SimpleNamespace
from unittest import mock

import entorno  # noqa: F401  (antes que lumen)

from lumen.ia import proponer as PR


def heroe(dano: int, grupo: str, extra: str = "", color: str = "rojo"):
    texto = f"Inflicts damage equal to {dano}% of Attack on one enemy.{extra}"
    return {"skill_1": {"rangos": [texto]}, "skill_2": {"rangos": [texto]}, "ulti": {"texto": texto}, "grupo": grupo}


def biblioteca(fichas, colores=None, tengo=None):
    colores = colores or {}
    return {pid: SimpleNamespace(tengo=pid in (tengo or fichas), color=colores.get(pid, "rojo")) for pid in fichas}


class Proponer(unittest.TestCase):
    def setUp(self):
        self.parche = mock.patch.object(PR, "necesidades", return_value=(set(), False))
        self.necesidades = self.parche.start()
        self.addCleanup(self.parche.stop)

    def test_los_cuatro_que_mas_pegan(self):
        fichas = {f"h{i}": heroe(100 * i, f"g{i}") for i in range(1, 7)}
        props = PR.proponer("indura", biblioteca(fichas), fichas)
        self.assertEqual(set(props[0].heroes), {"h6", "h5", "h4", "h3"})
        self.assertEqual(props[0].titulo, "Lo mejor que tienes")
        self.assertNotIn("h6", props[1].heroes, "la alternativa cambia al mas fuerte")

    def test_no_repite_personaje(self):
        fichas = {"meliodas_a": heroe(900, "Meliodas"), "meliodas_b": heroe(800, "Meliodas"),
                  **{f"h{i}": heroe(100 * i, f"g{i}") for i in range(1, 5)}}
        equipo = PR.proponer("indura", biblioteca(fichas), fichas)[0].heroes
        self.assertIn("meliodas_a", equipo)
        self.assertNotIn("meliodas_b", equipo)

    def test_solo_con_los_que_tienes(self):
        fichas = {f"h{i}": heroe(100 * i, f"g{i}") for i in range(1, 7)}
        self.assertEqual(PR.proponer("indura", biblioteca(fichas, tengo={"h1", "h2", "h3"}), fichas), [])
        props = PR.proponer("indura", biblioteca(fichas, tengo={"h1", "h2", "h3", "h4"}), fichas)
        self.assertEqual(set(props[0].heroes), {"h1", "h2", "h3", "h4"})

    def test_mete_a_quien_quita_la_postura(self):
        self.necesidades.return_value = ({"quitar_postura"}, False)
        fichas = {f"h{i}": heroe(100 + 100 * i, f"g{i}") for i in range(1, 6)}
        fichas["postura"] = heroe(50, "gp", " Cancels Stances on one enemy.")
        props = PR.proponer("serpiente_pisos1a3", biblioteca(fichas), fichas)
        self.assertIn("postura", props[0].heroes)
        self.assertIn("quita la postura", props[0].motivos["postura"])

    def test_un_solo_color_si_el_jefe_lo_pide(self):
        self.necesidades.return_value = (set(), True)
        fichas = {f"r{i}": heroe(500 + i, f"r{i}") for i in range(2)}
        fichas.update({f"a{i}": heroe(100 + i, f"a{i}") for i in range(4)})
        colores = {p: ("azul" if p.startswith("a") else "rojo") for p in fichas}
        props = PR.proponer("ciervo_piso4", biblioteca(fichas, colores), fichas)
        un_color = next(p for p in props if p.titulo == "De un solo color")
        self.assertEqual(set(un_color.heroes), {"a0", "a1", "a2", "a3"})


class Datos(unittest.TestCase):
    def test_lo_que_pide_cada_jefe(self):
        self.assertIn("quitar_postura", PR.necesidades("serpiente_pisos1a3")[0])
        self.assertEqual(PR.necesidades("ciervo_piso4")[1], True)  # todo del mismo color
        self.assertIn("golpes", PR.necesidades("pajaro_piso4")[0])

    def test_con_los_heroes_reales(self):
        from lumen import personajes as P
        b = P.cargar()
        for pid in list(b)[:30]:
            b[pid].tengo = True
        props = PR.proponer("pajaro_pisos1a3", b)
        self.assertTrue(props)
        for p in props:
            self.assertEqual(len(p.heroes), 4)
            self.assertEqual(len({P.ficha(h).get("grupo") for h in p.heroes}), 4)


if __name__ == "__main__":
    unittest.main()
