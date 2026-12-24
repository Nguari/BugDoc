"""Tests de la boucle de l'agent avec un faux Gemini (aucun appel réseau)."""
import os
import shutil

os.environ.setdefault("GEMINI_API_KEY", "cle-de-test")  # avant l'import du client

import pytest
from google.genai import types

import agent.boucle as boucle
from agent.espace import Espace
from agent.langages import JAVASCRIPT

CODE_BUGGE = (
    "def maximum(liste):\n"
    "    plus_grand = liste[0]\n"
    "    for x in liste:\n"
    "        if x < plus_grand:\n"
    "            plus_grand = x\n"
    "    return plus_grand\n"
)
CODE_CORRIGE = CODE_BUGGE.replace("x < plus_grand", "x > plus_grand")
TEST = "from maximum import maximum\n\ndef test_maximum():\n    assert maximum([1, 3, 2]) == 3\n"


def appel(nom, **args):
    partie = types.Part(function_call=types.FunctionCall(name=nom, args=args, id="id-" + nom))
    contenu = types.Content(role="model", parts=[partie])
    return types.GenerateContentResponse(candidates=[types.Candidate(content=contenu)])


class FauxClient:
    """Rejoue une suite de réponses prévues à l'avance."""

    def __init__(self, reponses):
        self.reponses = list(reponses)
        self.models = self
        self.configs = []

    def generate_content(self, model, contents, config):
        self.configs.append(config)
        return self.reponses.pop(0) if len(self.reponses) > 1 else self.reponses[0]


@pytest.fixture
def projet(tmp_path):
    (tmp_path / "maximum.py").write_text(CODE_BUGGE, encoding="utf-8")
    (tmp_path / "test_maximum.py").write_text(TEST, encoding="utf-8")
    return tmp_path


def test_l_agent_corrige_et_les_tests_decident_du_succes(projet, monkeypatch):
    monkeypatch.setattr(boucle, "client", FauxClient([
        appel("lister_fichiers"),
        appel("lire_fichier", chemin="maximum.py"),
        appel("lancer_tests"),
        appel("ecrire_fichier", chemin="maximum.py", contenu=CODE_CORRIGE),
        appel("lancer_tests"),
        appel("terminer", explication="Le signe était inversé."),
    ]))
    vues = []
    resultat = boucle.corriger_code(str(projet), rappel=vues.append)

    assert resultat.succes is True
    assert "x > plus_grand" in resultat.code_corrige["maximum.py"]
    assert [e.outil for e in resultat.etapes][-1] == "terminer"
    assert len(vues) == len(resultat.etapes)  # l'interface voit chaque étape
    # le fichier de l'étudiant n'a pas été touché
    assert (projet / "maximum.py").read_text(encoding="utf-8") == CODE_BUGGE


def test_succes_faux_si_l_agent_affirme_sans_prouver(projet, monkeypatch):
    """L'agent dit qu'il a fini sans corriger : les tests échouent, donc pas de succès."""
    monkeypatch.setattr(boucle, "client", FauxClient([
        appel("lancer_tests"),
        appel("terminer", explication="J'ai tout corrigé."),
    ]))
    resultat = boucle.corriger_code(str(projet))
    assert resultat.succes is False


def test_chemin_interdit_est_renvoye_a_l_agent(projet, monkeypatch):
    monkeypatch.setattr(boucle, "client", FauxClient([
        appel("lire_fichier", chemin="../secret.py"),
        appel("terminer", explication="Fin."),
    ]))
    resultat = boucle.corriger_code(str(projet))
    assert "Chemin interdit" in resultat.etapes[0].sortie


def test_limite_d_etapes(projet, monkeypatch):
    monkeypatch.setattr(boucle, "client", FauxClient([appel("lister_fichiers")]))
    resultat = boucle.corriger_code(str(projet))
    assert len(resultat.etapes) == boucle.MAX_ETAPES
    assert "limite" in resultat.explication


def test_dossier_sans_python(tmp_path):
    resultat = boucle.corriger_code(str(tmp_path))
    assert resultat.succes is False
    assert "Aucun fichier Python" in resultat.explication


def test_outil_lire_projet_fournit_le_contenu_des_fichiers():
    espace = Espace(
        {"README.md": "# Projet\n", "src/app.py": "def run(): pass\n"},
        langage=None,
    )

    resultat = boucle._executer_outil(espace, "lire_projet", {})

    assert "# Projet" in resultat["contenu"]
    assert "def run(): pass" in resultat["contenu"]
    assert "src/app.py" in resultat["contenu"]


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js requis")
def test_l_agent_corrige_du_javascript_et_lance_node_test(tmp_path, monkeypatch):
    code_bugge = (
        "function maximum(nombres) {\n"
        "    let plusGrand = 0;\n"
        "    for (const nombre of nombres) {\n"
        "        if (nombre > plusGrand) plusGrand = nombre;\n"
        "    }\n"
        "    return plusGrand;\n"
        "}\n"
        "module.exports = { maximum };\n"
    )
    code_corrige = code_bugge.replace(
        "let plusGrand = 0;", "let plusGrand = nombres[0];"
    )
    test_js = (
        "const { test } = require('node:test');\n"
        "const assert = require('node:assert/strict');\n"
        "const { maximum } = require('./maximum');\n"
        "test('maximum supporte les valeurs négatives', () => {\n"
        "    assert.equal(maximum([-8, -3, -15]), -3);\n"
        "});\n"
    )
    (tmp_path / "maximum.js").write_text(code_bugge, encoding="utf-8")
    (tmp_path / "maximum.test.js").write_text(test_js, encoding="utf-8")
    faux_client = FauxClient([
        appel("lister_fichiers"),
        appel("lire_fichier", chemin="maximum.js"),
        appel("lancer_tests"),
        appel("ecrire_fichier", chemin="maximum.js", contenu=code_corrige),
        appel("lancer_tests"),
        appel("terminer", explication="La valeur de départ était incorrecte."),
    ])
    monkeypatch.setattr(boucle, "client", faux_client)

    resultat = boucle.corriger_code(str(tmp_path), langage=JAVASCRIPT)

    assert resultat.succes is True
    assert "let plusGrand = nombres[0]" in resultat.code_corrige["maximum.js"]
    assert "JavaScript" in faux_client.configs[0].system_instruction