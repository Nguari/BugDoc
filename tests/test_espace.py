"""Tests de l'espace de travail : garde-fous et exécution des tests."""
import io
import zipfile

import pytest

from agent.espace import Espace
from agent.langages import JAVA, JAVASCRIPT, PHP


def test_chemin_qui_sort_de_l_espace_est_refuse():
    with pytest.raises(ValueError):
        Espace({"a.py": "x = 1"}).lire("../secret.py")


def test_chemin_absolu_est_refuse():
    with pytest.raises(ValueError):
        Espace().ecrire("/tmp/a.py", "x = 1")
    with pytest.raises(ValueError):
        Espace().ecrire("C:\\a.py", "x = 1")


def test_chemin_d_entree_dangereux_est_refuse():
    with pytest.raises(ValueError, match="Chemin interdit"):
        Espace({"../outside.py": "x = 1"})


def test_seuls_les_fichiers_py_peuvent_etre_ecrits():
    with pytest.raises(ValueError):
        Espace().ecrire("notes.txt", "bonjour")


def test_espace_javascript_n_ecrit_que_les_extensions_du_langage():
    espace = Espace(langage=JAVASCRIPT)
    espace.ecrire("module.js", "module.exports = {};")

    with pytest.raises(ValueError, match="JavaScript"):
        espace.ecrire("module.py", "x = 1")


@pytest.mark.parametrize(
    ("langage", "fichier"),
    [(JAVA, "Main.java"), (PHP, "index.php")],
)
def test_espace_java_et_php_peut_lire_et_ecrire_le_code(langage, fichier):
    espace = Espace({fichier: "source"}, langage=langage)

    espace.ecrire(fichier, "corrigé")

    assert espace.lire(fichier) == "corrigé"


def test_fichier_inconnu_donne_un_message_utile():
    with pytest.raises(FileNotFoundError, match="a.py"):
        Espace({"a.py": "x = 1"}).lire("b.py")


def test_ecrire_dans_l_espace_ne_modifie_pas_le_dossier(tmp_path):
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    espace = Espace.depuis_dossier(tmp_path)
    espace.ecrire("a.py", "x = 2\n")
    assert (tmp_path / "a.py").read_text(encoding="utf-8") == "x = 1\n"
    assert espace.lire("a.py") == "x = 2\n"


def test_les_dossiers_techniques_sont_ignores(tmp_path):
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / ".venv").mkdir()
    (tmp_path / ".venv" / "b.py").write_text("y = 2\n", encoding="utf-8")
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "c.py").write_text("z = 3\n", encoding="utf-8")
    assert Espace.depuis_dossier(tmp_path).lister() == ["a.py"]


def test_espace_javascript_charge_les_js_et_ignore_node_modules(tmp_path):
    (tmp_path / "app.js").write_text("module.exports = 1;\n", encoding="utf-8")
    (tmp_path / "ignored.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "dependency.js").write_text(
        "module.exports = 2;\n", encoding="utf-8"
    )

    assert Espace.depuis_dossier(tmp_path, langage=JAVASCRIPT).lister() == ["app.js"]


def test_espace_charge_les_sources_java_php_et_leur_configuration(tmp_path):
    (tmp_path / "Main.java").write_text("class Main {}\n", encoding="utf-8")
    (tmp_path / "composer.json").write_text("{}\n", encoding="utf-8")
    (tmp_path / "phpunit.xml").write_text("<phpunit />\n", encoding="utf-8")
    (tmp_path / "build.gradle").write_text("plugins {}\n", encoding="utf-8")
    (tmp_path / "index.php").write_text("<?php echo 'ok';\n", encoding="utf-8")
    (tmp_path / "vendor").mkdir()
    (tmp_path / "vendor" / "autoload.php").write_text(
        "<?php // dépendance\n", encoding="utf-8"
    )

    assert Espace.depuis_dossier(tmp_path, langage=None).lister() == [
        "Main.java",
        "build.gradle",
        "composer.json",
        "index.php",
        "phpunit.xml",
    ]


def test_archive_charge_le_projet_mixte_et_son_contexte():
    sortie = io.BytesIO()
    with zipfile.ZipFile(sortie, "w") as archive:
        archive.writestr("mon-projet/src/app.py", "def run(): return True\n")
        archive.writestr("mon-projet/web/app.js", "module.exports = 1;\n")
        archive.writestr("mon-projet/tests/test_app.py", "def test_ok(): assert True\n")
        archive.writestr("mon-projet/README.md", "# Mon projet\n")
        archive.writestr("mon-projet/pyproject.toml", "[tool.pytest.ini_options]\n")
        archive.writestr("mon-projet/.env", "SECRET=ne-pas-lire\n")
        archive.writestr("mon-projet/node_modules/lib/index.js", "ignored")
        archive.writestr("mon-projet/image.png", b"\x89PNG")

    espace = Espace.depuis_archive(sortie.getvalue())

    assert espace.lister() == [
        "mon-projet/README.md",
        "mon-projet/pyproject.toml",
        "mon-projet/src/app.py",
        "mon-projet/tests/test_app.py",
        "mon-projet/web/app.js",
    ]
    assert ".env" not in espace.lire_projet()
    assert "SECRET" not in espace.lire_projet()


def test_archive_ignore_les_chemins_sortant_du_projet():
    sortie = io.BytesIO()
    with zipfile.ZipFile(sortie, "w") as archive:
        archive.writestr("../outside.py", "secret = True\n")
        archive.writestr("project/app.py", "x = 1\n")

    espace = Espace.depuis_archive(sortie.getvalue())

    assert espace.lister() == ["project/app.py"]


def test_archive_peut_contenir_plus_de_5000_entrees_ignorees():
    sortie = io.BytesIO()
    with zipfile.ZipFile(sortie, "w") as archive:
        archive.writestr("project/app.py", "x = 1\n")
        for numero in range(5001):
            archive.writestr(
                f"project/node_modules/package-{numero}/index.js",
                "module.exports = {};\n",
            )

    espace = Espace.depuis_archive(sortie.getvalue())

    assert espace.lister() == ["project/app.py"]


def test_archive_trop_volumineuse_est_refusee(monkeypatch):
    sortie = io.BytesIO()
    with zipfile.ZipFile(sortie, "w") as archive:
        archive.writestr("project/app.py", "x = 1\n")
    monkeypatch.setattr("agent.espace.TAILLE_MAX_ARCHIVE", 1)

    with pytest.raises(ValueError, match="dépasse la limite"):
        Espace.depuis_archive(sortie.getvalue())


def test_lire_projet_refuse_un_contexte_trop_volumineux():
    espace = Espace({"module.py": "x" * 120_001}, langage=None)

    with pytest.raises(ValueError, match="trop volumineux"):
        espace.lire_projet()


def test_espace_mixte_refuse_d_ecrire_un_fichier_de_contexte():
    espace = Espace(langage=None)

    with pytest.raises(ValueError, match="Python, JavaScript, Java et PHP"):
        espace.ecrire("README.md", "texte")


def test_javascript_sans_fichier_de_test_n_est_pas_declare_reussi():
    resultat = Espace(
        {"app.js": "module.exports = 1;"},
        langage=JAVASCRIPT,
    ).lancer_tests()

    assert resultat["succes"] is False
    assert "Aucun test JavaScript trouvé" in resultat["sortie"]


@pytest.mark.parametrize(
    ("langage", "fichier", "nom"),
    [(JAVA, "Main.java", "Java"), (PHP, "index.php", "PHP")],
)
def test_tests_java_php_indiquent_que_l_execution_n_est_pas_disponible(
    langage, fichier, nom
):
    resultat = Espace({fichier: "source"}, langage=langage).lancer_tests()

    assert resultat["succes"] is False
    assert f"tests {nom}" in resultat["sortie"]
    assert "n'est pas prise en charge" in resultat["sortie"]


CODE = "def double(n):\n    return n * 2\n"
TEST_OK = "from m import double\n\ndef test_double():\n    assert double(2) == 4\n"


def test_tests_qui_passent(require_python_sandbox):
    resultat = Espace({"m.py": CODE, "test_m.py": TEST_OK}).lancer_tests()
    assert resultat["succes"] is True


def test_tests_qui_echouent(require_python_sandbox):
    code_faux = CODE.replace("* 2", "+ 1")
    resultat = Espace({"m.py": code_faux, "test_m.py": TEST_OK}).lancer_tests()
    assert resultat["succes"] is False
    assert "failed" in resultat["sortie"]


def test_boucle_infinie_est_coupee_par_le_delai(
    monkeypatch, require_python_sandbox
):
    monkeypatch.setattr("agent.espace.DELAI_TESTS", 2)
    boucle = "def double(n):\n    while True:\n        pass\n"
    resultat = Espace({"m.py": boucle, "test_m.py": TEST_OK}).lancer_tests()
    assert resultat["succes"] is False
    assert "Délai" in resultat["sortie"]


JS_MODULE = "function add(a, b) { return a + b; }\nmodule.exports = { add };\n"
JS_TEST_OK = (
    "const { test } = require('node:test');\n"
    "const assert = require('node:assert/strict');\n"
    "const { add } = require('./math');\n"
    "test('additionne deux nombres', () => assert.equal(add(2, 3), 5));\n"
)


def test_tests_javascript_qui_passent(require_node_sandbox):
    resultat = Espace(
        {"math.js": JS_MODULE, "math.test.js": JS_TEST_OK},
        langage=JAVASCRIPT,
    ).lancer_tests()

    assert resultat["succes"] is True


def test_tests_javascript_qui_echouent(require_node_sandbox):
    code_faux = JS_MODULE.replace("a + b", "a - b")
    resultat = Espace(
        {"math.js": code_faux, "math.test.js": JS_TEST_OK},
        langage=JAVASCRIPT,
    ).lancer_tests()

    assert resultat["succes"] is False
    assert "not ok" in resultat["sortie"]


def test_projet_mixte_execute_python_et_javascript(require_all_sandboxes):
    fichiers = {
        "py/m.py": CODE,
        "py/test_m.py": TEST_OK,
        "js/math.js": JS_MODULE,
        "js/math.test.js": JS_TEST_OK,
    }

    resultat = Espace(fichiers, langage=None).lancer_tests()

    assert resultat["succes"] is True
    assert "Tests Python" in resultat["sortie"]
    assert "Tests JavaScript" in resultat["sortie"]


def test_erreur_claire_si_docker_est_absent(monkeypatch):
    monkeypatch.setattr("agent.outils.shutil.which", lambda _: None)
    resultat = Espace(
        {"math.js": JS_MODULE, "math.test.js": JS_TEST_OK},
        langage=JAVASCRIPT,
    ).lancer_tests()

    assert resultat["succes"] is False
    assert "Docker est requis" in resultat["sortie"]