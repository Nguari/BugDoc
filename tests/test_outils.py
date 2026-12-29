import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from outils import lancer_tests, lancer_tests_docker, lire_fichier


def test_lire_fichier_ok(tmp_path: Path) -> None:
    fichier = tmp_path / "notes.txt"
    fichier.write_text("Bonjour Mouhamed", encoding="utf-8")

    assert lire_fichier(str(fichier)) == "Bonjour Mouhamed"


def test_lire_fichier_introuvable(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        lire_fichier(str(tmp_path / "absent.txt"))


def test_lire_fichier_est_un_dossier(tmp_path: Path) -> None:
    with pytest.raises(IsADirectoryError):
        lire_fichier(str(tmp_path))


def test_lancer_tests_node_absent_message_clair(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("outils.shutil.which", lambda cmd: None if cmd == "node" else "/usr/bin/pytest")

    resultat = lancer_tests(
        fichiers_tests={"index.js": "console.log('ok');"},
        commande=["node", "index.js"],
    )

    assert resultat["ok"] is False
    assert resultat["code_retour"] is None
    assert resultat["delai_depasse"] is False
    assert resultat["stderr"] == "Node.js n'est pas installé"
    assert "Traceback" not in str(resultat["stderr"])


def test_lancer_tests_cache_gemini_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "cle-secrete-test")

    script_verif = (
        "import os\n"
        "def test_cle_masquee():\n"
        "    assert 'GEMINI_API_KEY' not in os.environ\n"
    )

    resultat = lancer_tests(
        fichiers_tests={"test_env.py": script_verif},
        commande=[sys.executable, "-m", "pytest", "-q"],
    )

    assert resultat["ok"] is True, resultat["stderr"]
    assert resultat["code_retour"] == 0


def test_lancer_tests_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    script_lent = (
        "import time\n"
        "def test_trop_long():\n"
        "    time.sleep(2)\n"
    )

    resultat = lancer_tests(
        fichiers_tests={"test_lent.py": script_lent},
        commande=[sys.executable, "-m", "pytest", "-q"],
        delai_secondes=0.2,
    )

    assert resultat["ok"] is False
    assert resultat["delai_depasse"] is True


def test_lancer_tests_docker_repli_local_si_absent(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "cle-secrete-docker")
    monkeypatch.setattr("outils.shutil.which", lambda cmd: None if cmd == "docker" else sys.executable)

    script_ok = (
        "import os\n"
        "def test_ok():\n"
        "    assert 'GEMINI_API_KEY' not in os.environ\n"
    )

    resultat = lancer_tests_docker(
        fichiers_tests={"test_ok.py": script_ok},
        commande=[sys.executable, "-m", "pytest", "-q"],
    )

    assert resultat["ok"] is True, resultat["stderr"]
    assert resultat["mode"] == "repli_local"