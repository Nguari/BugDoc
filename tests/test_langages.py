import pytest

from agent.langages import JAVA, JAVASCRIPT, PHP, PYTHON, detecter_langage
from agent.prompts import construire_prompt_systeme


def test_detecter_langage_python():
    assert detecter_langage("module.py") is PYTHON
    assert detecter_langage("MODULE.PY") is PYTHON


def test_detecter_langage_javascript():
    assert detecter_langage("module.js") is JAVASCRIPT
    assert detecter_langage("module.mjs") is JAVASCRIPT
    assert detecter_langage("module.cjs") is JAVASCRIPT


def test_detecter_langage_java_et_php():
    assert detecter_langage("src/Main.java") is JAVA
    assert detecter_langage("src/index.php") is PHP
    assert detecter_langage("templates/page.phtml") is PHP


@pytest.mark.parametrize("chemin", ["module.ts", "module", ""])
def test_detecter_langage_inconnu_donne_un_message_clair(chemin):
    with pytest.raises(ValueError, match=r"Langage inconnu.*\.py.*\.js"):
        detecter_langage(chemin)


def test_prompt_contient_les_consignes_extensions_et_dossiers_du_langage():
    prompt = construire_prompt_systeme(PYTHON)

    assert "bugs en Python" in prompt
    assert ".py" in prompt
    assert "pytest" in prompt
    assert "node_modules" in prompt


def test_prompt_javascript_indique_node_test():
    prompt = construire_prompt_systeme(JAVASCRIPT)

    assert "JavaScript" in prompt
    assert ".js" in prompt
    assert "node:test" in prompt
    assert "node_modules" in prompt


@pytest.mark.parametrize(
    ("langage", "nom"),
    [(JAVA, "Java"), (PHP, "PHP")],
)
def test_prompt_indique_que_les_tests_ne_sont_pas_executables(langage, nom):
    prompt = construire_prompt_systeme(langage)

    assert nom in prompt
    assert "ne peuvent pas être exécutés automatiquement" in prompt


def test_prompt_projet_mixte_demande_de_lire_tout_le_projet():
    prompt = construire_prompt_systeme(None)

    assert "bugs en Python, JavaScript, Java et PHP" in prompt
    assert "lire_projet" in prompt
    assert "chaque fichier de code" in prompt
    assert "configuration" in prompt
    assert "documentation" in prompt
