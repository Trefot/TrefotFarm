"""Probar un PR antes de aprobarlo: el PC del administrador sigue su rama; los demas, master (2026-12-03)."""

import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import entorno  # noqa: F401  (antes que lumen)

from lumen import actualizador as A
from lumen import config
from lumen import publicar  # aqui, antes de simular git: publicar guarda su _git al importarse


class ProbarRama(unittest.TestCase):
    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.repo, check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, version: str, mensaje: str) -> str:
        (self.repo / "lumen/__init__.py").write_text(f'__version__ = "{version}"\n')
        self.git("add", ".")
        self.git("commit", "-q", "-m", mensaje)
        return self.git("rev-parse", "HEAD")

    def setUp(self):
        temporal = tempfile.TemporaryDirectory()
        self.addCleanup(temporal.cleanup)
        self.repo = Path(temporal.name)
        self.git("init", "-q", "-b", "master")
        self.git("config", "user.name", "prueba")
        self.git("config", "user.email", "prueba@example.invalid")
        self.git("remote", "add", "origin", "https://example.invalid/repo.git")
        (self.repo / "lumen").mkdir()
        (self.repo / "requirements.txt").write_text("paquete==1\n")
        self.master = self.commit("1.0.0", "base")
        self.git("checkout", "-q", "-b", "claude/prueba")
        self.rama = self.commit("1.1.0", "lo del PR")
        self.git("checkout", "-q", "master")
        self.remotas = {"master": self.master, "claude/prueba": self.rama}
        self.git("update-ref", "refs/remotes/origin/master", self.master)
        self.git("update-ref", "refs/remotes/origin/claude/prueba", self.rama)
        original = A._git

        def sin_red(*args, **kwargs):
            if args[0] == "fetch":  # "GitHub": la rama tiene que existir en self.remotas
                nombre = args[-1].split(":")[0].removeprefix("+refs/heads/")
                if nombre not in self.remotas:
                    raise A.ErrorActualizacion(f"couldn't find remote ref {nombre}")
                self.git("update-ref", f"refs/remotes/origin/{nombre}", self.remotas[nombre])
                return ""
            if args[0] == "ls-remote":
                return "\n".join(f"{sha}\trefs/heads/{n}" for n, sha in self.remotas.items() if n.startswith("claude/"))
            return original(*args, **kwargs)

        for parche in (mock.patch.object(A, "RAIZ", self.repo), mock.patch.object(A, "LOGS", self.repo / "logs"),
                       mock.patch.object(A, "_git", side_effect=sin_red), mock.patch.object(A, "_pip")):
            parche.start()
            self.addCleanup(parche.stop)
        config.guardar({"rama_pruebas": "", "rama_aplicada": "master"})
        self.addCleanup(config.guardar, {"rama_pruebas": "", "rama_aplicada": "master"})

    def test_sin_elegir_sigue_master(self):
        estado = A.revisar()
        self.assertEqual((estado.rama, estado.hay_update), ("master", False))
        self.assertEqual(A.ramas_de_prueba(), ["claude/prueba"])

    def test_probar_y_volver(self):
        A.probar_rama("claude/prueba")
        estado = A.revisar()
        self.assertTrue(estado.hay_update)
        self.assertEqual((estado.rama, estado.version_remota), ("claude/prueba", "1.1.0"))
        A.actualizar()
        self.assertEqual(self.git("rev-parse", "HEAD"), self.rama)
        self.assertEqual(A._rama_aplicada(), "claude/prueba")
        self.assertFalse(A.revisar().hay_update, "ya probandola: nada nuevo")
        # volver a master es ir "hacia atras": tambien cuenta como actualizacion
        A.volver_a_master()
        self.assertTrue(A.revisar().hay_update)
        A.actualizar()
        self.assertEqual(self.git("rev-parse", "HEAD"), self.master)
        self.assertEqual(A._rama_aplicada(), "master")

    def test_vuelve_sola_si_el_pr_se_aprueba(self):
        A.probar_rama("claude/prueba")
        A.actualizar()
        self.remotas["master"] = self.rama  # aprobado: master ya lo tiene
        estado = A.revisar()
        self.assertEqual(estado.rama, "master")
        self.assertIn("aprobada", estado.aviso)
        self.assertEqual(A.rama(), "master")

    def test_vuelve_sola_si_la_rama_se_borra(self):
        A.probar_rama("claude/prueba")
        A.actualizar()
        del self.remotas["claude/prueba"]
        estado = A.revisar()
        self.assertEqual(estado.rama, "master")
        self.assertIn("ya no está", estado.aviso)

    def test_solo_ramas_de_pr(self):
        for mala in ("master", "otra/rama", "claude/../x", "-x"):
            with self.assertRaises(A.ErrorActualizacion):
                A.probar_rama(mala)
        config.guardar({"rama_pruebas": "--upload-pack=algo"})
        self.assertEqual(A.rama(), "master")

    def test_publicar_sigue_en_master(self):
        self.assertEqual(publicar.RAMA, "master")


if __name__ == "__main__":
    unittest.main()
