"""Tests du sandbox Docker avec un faux Docker : aucune dépendance à Docker."""
import os
import subprocess
from types import SimpleNamespace

import pytest

from agent import outils


class FauxDocker:
    """Remplace subprocess.run : enregistre les appels et rejoue des réponses."""

    def __init__(self, inspect_ok=True, run_timeout=False, rm_ok=True):
        self.appels = []
        self.inspect_ok, self.run_timeout, self.rm_ok = inspect_ok, run_timeout, rm_ok
        self.modes = {}

    def __call__(self, commande, **options):
        self.appels.append((list(commande), options))
        action = commande[1]
        if action == "image":
            code = 0 if self.inspect_ok else 1
            return SimpleNamespace(returncode=code, stdout="", stderr="" if code == 0 else "No such image")
        if action == "run":
            self._noter_les_droits(commande)
            if self.run_timeout:
                raise subprocess.TimeoutExpired(commande, options.get("timeout"))
            return SimpleNamespace(returncode=0, stdout="1 passed", stderr="")
        if action == "rm":
            return SimpleNamespace(returncode=0 if self.rm_ok else 1, stdout="", stderr="" if self.rm_ok else "erreur")
        raise AssertionError(f"commande inattendue : {commande}")

    def _noter_les_droits(self, commande):
        montage = next(a for a in commande if a.startswith("type=bind"))
        source = montage.split("source=")[1].split(",")[0]
        for dossier, _, noms in os.walk(source):
            for nom in noms:
                chemin = os.path.join(dossier, nom)
                self.modes[os.path.relpath(chemin, source)] = os.stat(chemin).st_mode & 0o777
            self.modes[os.path.relpath(dossier, source) + "/"] = os.stat(dossier).st_mode & 0o777

    def commande_run(self):
        return next(c for c, _ in self.appels if c[1] == "run")


@pytest.fixture
def docker(monkeypatch):
    faux = FauxDocker()
    monkeypatch.setattr(outils.shutil, "which", lambda nom: "/usr/bin/docker")
    monkeypatch.setattr(outils.subprocess, "run", faux)
    return faux


def test_docker_absent_est_signale_comme_sandbox_indisponible(monkeypatch):
    monkeypatch.setattr(outils.shutil, "which", lambda nom: None)
    resultat = outils.lancer_tests({"a.py": "x = 1"})
    assert resultat["ok"] is False
    assert resultat["sandbox_indisponible"] is True
    assert "Docker est requis" in resultat["stderr"]


def test_image_absente_est_signalee_comme_sandbox_indisponible(monkeypatch):
    monkeypatch.setattr(outils.shutil, "which", lambda nom: "/usr/bin/docker")
    monkeypatch.setattr(outils.subprocess, "run", FauxDocker(inspect_ok=False))
    resultat = outils.lancer_tests({"a.py": "x = 1"})
    assert resultat["sandbox_indisponible"] is True
    assert "docker build" in resultat["stderr"]


def test_les_garde_fous_sont_dans_la_commande_docker(docker):
    resultat = outils.lancer_tests({"a.py": "x = 1"})
    assert resultat["ok"] is True and "sandbox_indisponible" not in resultat
    commande = docker.commande_run()
    for option, valeur in [("--network", "none"), ("--cap-drop", "ALL"), ("--pull", "never"),
                           ("--security-opt", "no-new-privileges"), ("--pids-limit", "64"),
                           ("--user", outils.UTILISATEUR_SANDBOX)]:
        assert commande[commande.index(option) + 1] == valeur
    assert "--read-only" in commande
    assert any(a.endswith("target=/workspace,readonly") for a in commande)


def test_le_demarrage_du_conteneur_a_une_marge_de_temps(docker):
    outils.lancer_tests({"a.py": "x = 1"}, delai_secondes=10)
    options_run = next(o for c, o in docker.appels if c[1] == "run")
    assert options_run["timeout"] == 10 + outils.MARGE_DEMARRAGE


def test_delai_depasse_supprime_le_conteneur(monkeypatch):
    faux = FauxDocker(run_timeout=True)
    monkeypatch.setattr(outils.shutil, "which", lambda nom: "/usr/bin/docker")
    monkeypatch.setattr(outils.subprocess, "run", faux)
    resultat = outils.lancer_tests({"a.py": "while True: pass"})
    assert resultat["delai_depasse"] is True and resultat["ok"] is False
    nom = faux.commande_run()[faux.commande_run().index("--name") + 1]
    assert any(c[1:3] == ["rm", "--force"] and c[3] == nom for c, _ in faux.appels)


@pytest.mark.skipif(os.name == "nt", reason="les droits Unix n'existent pas sous Windows")
def test_les_fichiers_sont_lisibles_par_l_utilisateur_du_conteneur(docker):
    outils.lancer_tests({"a.py": "x = 1", "paquet/b.py": "y = 2"})
    assert docker.modes["a.py"] & 0o044 == 0o044
    assert docker.modes["paquet/b.py"] & 0o044 == 0o044
    assert docker.modes["./"] & 0o055 == 0o055 and docker.modes["paquet/"] & 0o055 == 0o055


@pytest.mark.parametrize("chemin", ["../a.py", "/etc/passwd", "C:\\a.py"])
def test_un_chemin_interdit_est_refuse_avant_tout_lancement(docker, chemin):
    with pytest.raises(ValueError):
        outils.lancer_tests({chemin: "x = 1"})
    assert not any(c[1] == "run" for c, _ in docker.appels)


def test_runtime_inconnu():
    with pytest.raises(ValueError):
        outils.lancer_tests({"a.py": "x = 1"}, runtime="ruby")