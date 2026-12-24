import pytest

from agent.langages import JAVASCRIPT, PYTHON, detecter_langage
from agent.prompts import construire_prompt_systeme


def test_detecter_langage_python():
    assert detecter_langage("module.py") is PYTHON
    assert detecter_langage("MODULE.PY") is PYTHON


def test_detecter_langage_javascript():
    assert detecter_langage("module.js") is JAVASCRIPT
    assert detecter_langage("module.mjs") is JAVASCRIPT
    assert detecter_langage("module.cjs") is JAVASCRIPT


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


def test_prompt_projet_mixte_demande_de_lire_tout_le_projet():
    prompt = construire_prompt_systeme(None)

    assert "bugs en Python et JavaScript" in prompt
    assert "lire_projet" in prompt
    assert "chaque fichier de code" in prompt
    assert "configuration" in prompt
    assert "documentation" in prompt
