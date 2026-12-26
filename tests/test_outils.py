import subprocess

import pytest

from agent import outils


def _resultat_processus(args, code=0, stdout="", stderr=""):
    return subprocess.CompletedProcess(
        args, returncode=code, stdout=stdout, stderr=stderr
    )


def test_docker_absent_refuse_explicitement_l_execution(monkeypatch):
    monkeypatch.setattr(outils.shutil, "which", lambda _: None)

    resultat = outils.lancer_tests({"test_app.py": "assert True"})

    assert resultat["ok"] is False
    assert "Docker est requis" in resultat["stderr"]


def test_execution_docker_est_sans_reseau_et_en_lecture_seule(
    monkeypatch,
):
    executions = []
    monkeypatch.setattr(outils.shutil, "which", lambda _: "docker")

    def faux_run(args, **kwargs):
        if args[1:3] == ["image", "inspect"]:
            return _resultat_processus(args)
        executions.append(args)
        return _resultat_processus(args, stdout="1 passed")

    monkeypatch.setattr(outils.subprocess, "run", faux_run)

    resultat = outils.lancer_tests(
        {"test_app.py": "assert True"},
        commande=["python", "-m", "pytest"],
        runtime="python",
    )

    assert resultat["ok"] is True
    commande = executions[0]
    assert commande[commande.index("--network") + 1] == "none"
    assert "--read-only" in commande
    assert commande[commande.index("--cap-drop") + 1] == "ALL"
    assert commande[commande.index("--memory") + 1] == "512m"
    assert commande[commande.index("--pids-limit") + 1] == "64"
    montage = commande[commande.index("--mount") + 1]
    assert "target=/workspace,readonly" in montage


def test_image_docker_absente_donne_la_commande_de_construction(monkeypatch):
    executions = []
    monkeypatch.setattr(outils.shutil, "which", lambda _: "docker")

    def faux_run(args, **kwargs):
        executions.append(args)
        return _resultat_processus(
            args, code=1, stderr="No such image: bugdoc/python-sandbox:1"
        )

    monkeypatch.setattr(outils.subprocess, "run", faux_run)

    resultat = outils.lancer_tests({"test_app.py": "assert True"})

    assert resultat["ok"] is False
    assert "docker build" in resultat["stderr"]
    assert len(executions) == 1


def test_delai_depasse_force_la_suppression_du_conteneur(monkeypatch):
    executions = []
    monkeypatch.setattr(outils.shutil, "which", lambda _: "docker")

    def faux_run(args, **kwargs):
        executions.append(args)
        if args[1:3] == ["image", "inspect"]:
            return _resultat_processus(args)
        if args[1] == "run":
            raise subprocess.TimeoutExpired(args, timeout=1, output=b"en cours")
        return _resultat_processus(args)

    monkeypatch.setattr(outils.subprocess, "run", faux_run)

    resultat = outils.lancer_tests(
        {"test_app.py": "assert True"},
        commande=["python", "-m", "pytest"],
        delai_secondes=1,
    )

    nom_conteneur = executions[1][executions[1].index("--name") + 1]
    assert resultat["delai_depasse"] is True
    assert resultat["stdout"] == "en cours"
    assert executions[2][1:] == ["rm", "--force", nom_conteneur]


def test_chemin_de_fichier_hors_du_projet_est_refuse(monkeypatch):
    monkeypatch.setattr(outils.shutil, "which", lambda _: "docker")
    monkeypatch.setattr(
        outils.subprocess,
        "run",
        lambda args, **kwargs: _resultat_processus(args),
    )

    with pytest.raises(ValueError, match="Chemin de test interdit"):
        outils.lancer_tests({"../outside.py": "source"})
