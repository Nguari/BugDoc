"""Tests de l'espace de travail : tests non vérifiables, secrets, liens, limites."""
import io
import os
import zipfile

import pytest

from agent import espace as module_espace
from agent import outils
from agent.espace import Espace, contient_un_secret
from agent.langages import JAVA, JAVASCRIPT, PHP, PYTHON


def faux_lancer_tests(ok=True, appels=None):
    def _lancer(fichiers, commande=None, delai_secondes=10.0, runtime="python"):
        if appels is not None:
            appels.append(runtime)
        return {"ok": ok, "code_retour": 0 if ok else 1, "delai_depasse": False,
                "stdout": "1 passed" if ok else "1 failed", "stderr": ""}
    return _lancer


# ---------------------------------------------------------------- tests non vérifiables
def test_un_projet_java_seul_n_est_pas_verifiable(monkeypatch):
    monkeypatch.setattr(outils, "lancer_tests", lambda *a, **k: pytest.fail("Docker ne doit pas être appelé"))
    resultat = Espace({"App.java": "class App {}"}, langage=JAVA).lancer_tests()
    assert resultat["succes"] is False and resultat["verifiable"] is False
    assert "ne peut pas être vérifiée" in resultat["sortie"]


def test_un_projet_php_seul_n_est_pas_verifiable():
    resultat = Espace({"index.php": "<?php echo 1;"}, langage=None).lancer_tests()
    assert resultat["verifiable"] is False


def test_projet_mixte_python_et_java_reussit_si_les_tests_python_passent(monkeypatch):
    appels = []
    monkeypatch.setattr(outils, "lancer_tests", faux_lancer_tests(True, appels))
    fichiers = {"a.py": "x = 1", "test_a.py": "def test(): pass", "App.java": "class App {}"}
    resultat = Espace(fichiers, langage=None).lancer_tests()
    assert resultat["succes"] is True and resultat["verifiable"] is True
    assert appels == ["python"]
    assert "Non testés automatiquement : Java" in resultat["sortie"]


def test_projet_mixte_echoue_si_les_tests_python_echouent(monkeypatch):
    monkeypatch.setattr(outils, "lancer_tests", faux_lancer_tests(False))
    fichiers = {"a.py": "x = 1", "test_a.py": "def test(): pass", "App.java": "class App {}"}
    resultat = Espace(fichiers, langage=None).lancer_tests()
    assert resultat["succes"] is False and resultat["verifiable"] is True


def test_docker_indisponible_leve_une_erreur_et_n_est_pas_un_echec_de_tests(monkeypatch):
    monkeypatch.setattr(outils, "lancer_tests", lambda *a, **k: {
        "ok": False, "code_retour": None, "delai_depasse": False,
        "sandbox_indisponible": True, "stdout": "", "stderr": "Docker est requis."})
    with pytest.raises(outils.SandboxIndisponible, match="Docker est requis"):
        Espace({"a.py": "x = 1"}).lancer_tests()


def test_javascript_sans_test_donne_un_message_clair(monkeypatch):
    monkeypatch.setattr(outils, "lancer_tests", lambda *a, **k: pytest.fail("rien à lancer"))
    resultat = Espace({"a.js": "module.exports = 1"}, langage=JAVASCRIPT).lancer_tests()
    assert resultat["succes"] is False and "Aucun test JavaScript" in resultat["sortie"]


def test_aucun_fichier_de_code():
    resultat = Espace({"README.md": "# titre"}, langage=None).lancer_tests()
    assert resultat["succes"] is False and resultat["verifiable"] is False


# ---------------------------------------------------------------- limites d'écriture
def test_ecrire_refuse_un_nouveau_fichier_quand_le_plafond_est_atteint(monkeypatch):
    monkeypatch.setattr(module_espace, "NB_MAX_FICHIERS", 2)
    espace = Espace({"a.py": "1", "b.py": "2"})
    with pytest.raises(ValueError, match="Trop de fichiers"):
        espace.ecrire("c.py", "3")
    espace.ecrire("a.py", "modifié")  # remplacer un fichier existant reste possible
    assert espace.lire("a.py") == "modifié"


def test_ecrire_refuse_un_fichier_trop_gros():
    with pytest.raises(ValueError, match="trop gros"):
        Espace().ecrire("a.py", "x" * (module_espace.TAILLE_MAX_FICHIER + 1))


# ---------------------------------------------------------------- liens symboliques
@pytest.mark.skipif(os.name == "nt", reason="liens symboliques non fiables sous Windows")
def test_un_lien_symbolique_n_est_pas_charge(tmp_path):
    secret = tmp_path / "hors_projet.py"
    secret.write_text("SECRET = 1\n", encoding="utf-8")
    projet = tmp_path / "projet"
    projet.mkdir()
    (projet / "a.py").write_text("x = 1\n", encoding="utf-8")
    (projet / "lien.py").symlink_to(secret)
    assert Espace.depuis_dossier(projet).lister() == ["a.py"]


# ---------------------------------------------------------------- secrets
@pytest.mark.parametrize("nom, texte", [
    ("application.properties", 'spring.datasource.password="azerty123"\n'),
    ("application.properties", "db.password=azerty123\n"),
    ("config.json", '{"api_key": "abcdef123456"}'),
    ("config.json", '{"cle": "AIza' + "a" * 35 + '"}'),
    ("wp-config.php", "<?php define('DB_PASSWORD', 'motdepasse1');"),
    ("settings.yml", "token: abcdefghij\n"),
    ("cle.json", "-----BEGIN PRIVATE KEY-----\nabc\n"),
])
def test_les_fichiers_de_configuration_avec_secret_sont_ecartes_du_zip(nom, texte):
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w") as archive:
        archive.writestr("main.py", "x = 1\n")
        archive.writestr(nom, texte)
    espace = Espace.depuis_archive(tampon.getvalue())
    assert nom not in espace.fichiers and espace.fichiers_ecartes == [nom]
    assert "main.py" in espace.fichiers


@pytest.mark.parametrize("nom, texte", [
    ("config.json", '{"mode": "debug", "port": 8080}'),
    ("application.properties", "spring.application.name=demo\n"),
    (".env.example", "GEMINI_API_KEY=ta_cle_ici\n"),
    ("README.md", 'Exemple : password = "exemple123"\n'),
    ("settings.yml", "password: ${DB_PASSWORD}\n"),
])
def test_les_fichiers_sans_secret_ou_modeles_sont_conserves(nom, texte):
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w") as archive:
        archive.writestr("main.py", "x = 1\n")
        archive.writestr(nom, texte)
    espace = Espace.depuis_archive(tampon.getvalue())
    assert nom in espace.fichiers and espace.fichiers_ecartes == []


def test_le_code_qui_lit_un_mot_de_passe_n_est_pas_un_secret():
    assert not contient_un_secret("password = input('Mot de passe : ')", fichier_de_code=True)
    assert not contient_un_secret("password = os.environ['DB_PASSWORD']", fichier_de_code=True)
    assert contient_un_secret('password = "azerty123"', fichier_de_code=True)


def test_depuis_dossier_ecarte_aussi_les_secrets(tmp_path):
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "application.properties").write_text("db.password=azerty123\n", encoding="utf-8")
    espace = Espace.depuis_dossier(tmp_path, langage=None)
    assert espace.lister() == ["a.py"] and espace.fichiers_ecartes == ["application.properties"]