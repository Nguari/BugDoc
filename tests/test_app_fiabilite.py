"""Tests de fiabilité de app.py : ni réseau, ni Gemini, ni Docker."""
import io
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from agent.modeles import Etape, Resultat

APP = Path(__file__).resolve().parents[1] / "app.py"
OK = "Tests réussis\n1 passed"


def T(sortie=OK):
    return Etape("lancer_tests", {}, sortie)


def W(nom, contenu="x = 1\n"):
    args = {"chemin": nom} if contenu is None else {"chemin": nom, "contenu": contenu}
    return Etape("ecrire_fichier", args, f"Fichier écrit : {nom}")


def zipper(fichiers):
    sortie = io.BytesIO()
    with zipfile.ZipFile(sortie, "w") as archive:
        for nom, contenu in fichiers.items():
            archive.writestr(nom, contenu)
    return sortie.getvalue()


def lancer(mp, resultat, nom="maximum.py", data=b"x = 1\n"):
    mp.setenv("BUGDOC_MODE_SIMULATION", "false")
    mp.setenv("GEMINI_API_KEY", "cle-de-test")

    def faux(fichiers, rappel=None, langage=None):
        if isinstance(resultat, Exception):
            raise resultat
        for etape in resultat.etapes:
            rappel(etape)
        return resultat

    mp.setattr("agent.boucle.corriger_code", faux)
    app = AppTest.from_file(APP, default_timeout=20).run()
    app.file_uploader[0].upload(nom, data).run()
    assert not app.exception
    app.button(key="analyser_fichier").click().run()
    assert not app.exception, app.exception
    return app


def statut(app):
    return app.metric[0].value


def boutons(app):
    return [b.label for b in app.get("download_button")]


# 2. Erreur d'outil après les derniers tests
@pytest.mark.parametrize("outil", ["ecrire_fichier", "lire_fichier", "lancer_tests", "autre"])
def test_erreur_outil_apres_tests(monkeypatch, outil):
    etapes = [T(), Etape(outil, {"chemin": "maximum.py"}, "Erreur : panne")]
    assert statut(lancer(monkeypatch, Resultat(True, "", {}, etapes))) != "Tests réussis"


def test_erreur_suivie_de_nouveaux_tests_reussis(monkeypatch):
    etapes = [Etape("lire_fichier", {}, "Erreur : panne"), T()]
    assert statut(lancer(monkeypatch, Resultat(True, "", {}, etapes))) == "Tests réussis"


# 3. Tests créés par l'agent
@pytest.mark.parametrize("nom", ["test_neuf.py", "neuf_test.py", "conftest.py"])
def test_test_cree_par_agent(monkeypatch, nom):
    app = lancer(monkeypatch, Resultat(True, "", {}, [W(nom), T()]))
    assert statut(app) == "À relire"
    assert f"Télécharger {nom}" in boutons(app)


# 4. Fichiers créés nécessaires à la correction
CORRECTION = {"maximum.py": "import aide\n"}


def test_module_cree_recuperable(monkeypatch):
    etapes = [W("maximum.py", "import aide\n"), W("aide.py", "A = 1\n"), T()]
    app = lancer(monkeypatch, Resultat(True, "", CORRECTION, etapes))
    assert statut(app) == "Tests réussis"
    assert "Télécharger aide.py" in boutons(app)
    assert "Télécharger la correction complète" in boutons(app)


def test_module_cree_sans_contenu(monkeypatch):
    etapes = [W("maximum.py"), W("aide.py", None), T()]
    app = lancer(monkeypatch, Resultat(True, "", CORRECTION, etapes))
    assert statut(app) == "Incomplet"
    assert "Télécharger la correction complète" not in boutons(app)


def test_module_cree_ecrase_un_fichier_non_lu(monkeypatch):
    data = zipper({"maximum.py": "x = 1\n", "build/aide.py": "ORIGINAL\n"})
    etapes = [W("build/aide.py", "IA\n"), T()]
    app = lancer(monkeypatch, Resultat(True, "", CORRECTION, etapes), "p.zip", data)
    assert statut(app) == "Incomplet"
    assert "Télécharger le projet corrigé" not in boutons(app)


def test_vraie_boucle_contenu_identique(monkeypatch):
    """La vraie boucle et le vrai Espace, avec Gemini et Docker simulés."""
    monkeypatch.setenv("GEMINI_API_KEY", "cle-de-test")
    from google.genai import types
    import agent.boucle as boucle

    def tour(nom, args):
        part = types.Part(function_call=types.FunctionCall(name=nom, args=args))
        contenu = types.Content(role="model", parts=[part])
        return types.GenerateContentResponse(candidates=[types.Candidate(content=contenu)])

    tours = iter([
        tour("ecrire_fichier", {"chemin": "./maximum.py", "contenu": "import aide\n"}),
        tour("ecrire_fichier", {"chemin": "aide.py", "contenu": "A = 1\n"}),
        tour("ecrire_fichier", {"chemin": "aide.py", "contenu": "A = 2\n"}),
        tour("lancer_tests", {}),
        tour("terminer", {"explication": "ok"}),
    ])
    monkeypatch.setattr(boucle, "_appeler_modele", lambda m, c: next(tours))
    monkeypatch.setattr(
        "agent.outils.lancer_tests",
        lambda *a, **k: {"ok": True, "stdout": "1 passed", "stderr": "", "code_retour": 0},
    )
    resultat = boucle.corriger_code({"maximum.py": "x = 1\n"})

    espace = fonctions()
    crees = espace["contenus_crees"](resultat.etapes, {"maximum.py": "x = 1\n"})
    assert crees == {"aide.py": "A = 2\n"}
    assert resultat.code_corrige == {"maximum.py": "import aide\n"}


# 1 et 5. Clé Gemini : sous-processus pour partir d'un Python neuf
def executer(script, simulation):
    env = {k: v for k, v in os.environ.items() if k not in ("GEMINI_API_KEY", "GOOGLE_API_KEY")}
    env["BUGDOC_MODE_SIMULATION"] = simulation
    r = subprocess.run([sys.executable, "-c", script], env=env, cwd=APP.parent,
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr[-2000:]


def test_set_page_config_est_le_premier_appel_streamlit():
    code = APP.read_text("utf-8")
    premier = code.index("st.set_page_config(")
    for appel in ("st.error(", "st.stop(", "st.markdown(", "st.session_state"):
        assert premier < code.index(appel), appel


def test_sans_cle_mode_reel():
    executer(
        "from streamlit.testing.v1 import AppTest\n"
        f"a = AppTest.from_file({str(APP)!r}, default_timeout=20).run()\n"
        "assert not a.exception\n"
        "assert any('absente' in e.value for e in a.error)\n",
        "false",
    )


def test_client_factice_jamais_utilise_en_mode_reel():
    executer(
        "import os\n"
        "from streamlit.testing.v1 import AppTest\n"
        f"a = AppTest.from_file({str(APP)!r}, default_timeout=20).run()\n"
        "assert not a.exception and 'GEMINI_API_KEY' not in os.environ\n"
        "os.environ['BUGDOC_MODE_SIMULATION'] = 'false'\n"
        "os.environ['GEMINI_API_KEY'] = 'cle-ajoutee-ensuite'\n"
        "a.run()\n"
        "assert not a.exception\n"
        "assert any('Redémarre' in e.value for e in a.error)\n",
        "true",
    )


# Contrôles de la passe précédente
@pytest.mark.parametrize("etapes,attendu", [
    ([W("maximum.py"), T()], "Tests réussis"),
    ([W("maximum.py")], "Non testé"),
    ([T(), W("maximum.py")], "Non vérifié"),
    ([T("Tests échoués\nDocker est requis")], "Tests échoués"),
    ([T("Tests réussis\n--- Tests Python ---\n1 skipped in 0.01s")], "Non vérifié"),
    ([T("Tests réussis\n--- Tests JavaScript ---\n# tests 0\n# pass 0")], "Non vérifié"),
])
def test_statuts(monkeypatch, etapes, attendu):
    res = Resultat(True, "", {"maximum.py": "x = 2\n"}, etapes)
    assert statut(lancer(monkeypatch, res)) == attendu


def test_test_existant_modifie(monkeypatch):
    res = Resultat(True, "", {"test_a.py": "pass\n"}, [W("test_a.py"), T()])
    assert statut(lancer(monkeypatch, res, "test_a.py")) == "À relire"


def test_memes_noms(monkeypatch):
    data = zipper({"a/u.py": "x=1\n", "b/u.py": "x=1\n"})
    res = Resultat(True, "", {"a/u.py": "x=2\n", "b/u.py": "x=3\n"}, [T()])
    app = lancer(monkeypatch, res, "p.zip", data)
    assert {"Télécharger a/u.py", "Télécharger b/u.py"} <= set(boutons(app))


def test_erreurs_sans_secret(monkeypatch):
    class Quota(Exception):
        code = 429

    for erreur, mot in [(Quota("SECRET"), "Quota"), (ConnectionError("SECRET"), "Connexion"),
                        (RuntimeError("SECRET"), "RuntimeError")]:
        texte = " ".join(e.value for e in lancer(monkeypatch, erreur).error)
        assert mot in texte and "SECRET" not in texte


def test_archives_invalides(monkeypatch):
    monkeypatch.setenv("BUGDOC_MODE_SIMULATION", "true")
    for data in [b"pas un zip", zipper({"a.txt": "x"}), zipper({"../a.py": "x"}),
                 zipper({"a.py": "#" * 100_001})]:
        app = AppTest.from_file(APP, default_timeout=20).run()
        app.file_uploader[0].upload("p.zip", data).run()
        assert not app.exception and app.error


def test_resultat_conserve_apres_uml(monkeypatch):
    app = lancer(monkeypatch, Resultat(True, "", {}, [T()]))
    app.radio(key="mode_app").set_value("Diagramme UML").run()
    app.radio(key="mode_app").set_value("Corriger du code").run()
    assert not app.exception and statut(app) == "Tests réussis"


# Chemins, export et écritures successives
def fonctions():
    """Charge les fonctions de app.py sans exécuter la page."""
    import ast
    import fnmatch
    import stat
    import zlib
    from pathlib import PurePosixPath

    from agent.langages import detecter_langage

    arbre = ast.parse(APP.read_text("utf-8"))
    constantes = {"TAILLE_MAX_EXPORT", "DOSSIERS_EXCLUS_EXPORT", "NOMS_RESERVES_WINDOWS"}
    arbre.body = [
        n for n in arbre.body
        if isinstance(n, ast.FunctionDef)
        or (isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") in constantes)
    ]
    espace = dict(io=io, zipfile=zipfile, stat=stat, zlib=zlib, fnmatch=fnmatch,
                  Path=Path, PurePosixPath=PurePosixPath, detecter_langage=detecter_langage)
    # Les annotations (Callable, Etape...) ne doivent pas être évaluées ici.
    import __future__
    drapeau = __future__.annotations.compiler_flag
    exec(compile(arbre, str(APP), "exec", flags=drapeau), espace)
    return espace


@pytest.mark.parametrize("nom", ["aide.py", "./aide.py", ".\\aide.py"])
def test_conflit_archive_quel_que_soit_le_chemin(nom):
    archive = zipper({"aide.py": "ORIGINAL\n"})
    assert fonctions()["non_recuperables"]([W(nom)], {}, archive) == ["aide.py"]


@pytest.mark.parametrize("nom", ["./maximum.py", "src\\..\\maximum.py"])
def test_chemin_equivalent_ou_dangereux_dans_les_etapes(nom):
    f = fonctions()
    crees = f["fichiers_crees"]([W(nom)], {"maximum.py": ""})
    perdus = f["non_recuperables"]([W(nom)], {"maximum.py": ""})
    # « ./maximum.py » est le fichier existant ; « .. » est refusé.
    assert (crees, perdus) == ([], []) if nom.startswith("./") else (crees == perdus and crees)


def test_espace_reel_normalise_les_chemins():
    from agent.espace import Espace
    espace = Espace({})
    for nom in ["aide.py", "./aide.py", ".\\aide.py"]:
        assert espace.ecrire(nom, "x") == "Fichier écrit : aide.py"


def test_ecritures_successives_chemins_equivalents():
    etapes = [W("src/aide.py", "1"), W("./src/aide.py", "2"), W("src\\aide.py", "3")]
    f = fonctions()
    assert f["fichiers_crees"](etapes, {}) == ["src/aide.py"]
    assert f["contenus_crees"](etapes, {}) == {"src/aide.py": "3"}


def test_derniere_ecriture_sans_contenu():
    etapes = [W("aide.py", "1"), W("./aide.py", None)]
    f = fonctions()
    assert f["contenus_crees"](etapes, {}) == {}
    assert f["non_recuperables"](etapes, {}) == ["aide.py"]


def test_ecriture_echouee_garde_la_derniere_reussie():
    echec = Etape("ecrire_fichier", {"chemin": "aide.py", "contenu": "2"}, "Erreur : trop gros")
    assert fonctions()["contenus_crees"]([W("aide.py", "1"), echec], {}) == {"aide.py": "1"}


DANGEREUX = ["../x.py", "a/../../x.py", "/x.py", "C:\\x.py", "..\\x.py", ".env",
             "venv/x.py", "node_modules/x.js", "a/.git/x.py", "__pycache__/x.py"]


@pytest.mark.parametrize("nom", DANGEREUX)
def test_export_refuse_une_correction_dangereuse(nom):
    source = zipper({"maximum.py": "x\n"})
    assert fonctions()["construire_archive"](source, {nom: "IA"}) is None


def test_export_normalise_sans_doublon():
    source = zipper({"a/u.py": "ancien"})
    octets = fonctions()["construire_archive"](source, {".\\a\\u.py": "nouveau"})
    with zipfile.ZipFile(io.BytesIO(octets)) as z:
        assert z.namelist() == ["a/u.py"] and z.read("a/u.py") == b"nouveau"


def test_export_refuse_deux_contenus_pour_un_chemin():
    source = zipper({"u.py": "x"})
    assert fonctions()["construire_archive"](source, {"u.py": "1", "./u.py": "2"}) is None


@pytest.mark.parametrize("nom", ["venv/aide.py", "node_modules/aide.js", "a/__pycache__/aide.py"])
def test_fichier_cree_en_dossier_exclu(monkeypatch, nom):
    app = lancer(monkeypatch, Resultat(True, "", CORRECTION, [W(nom), T()]),
                 "p.zip", zipper({"maximum.py": "x = 1\n"}))
    assert statut(app) == "Incomplet"
    assert "Télécharger le projet corrigé" not in boutons(app)
    assert f"Télécharger {Path(nom).name}" not in boutons(app)


def test_zip_fichier_seul_refuse_un_chemin_dangereux():
    f = fonctions()
    assert f["construire_zip"]({"a.py": "1", "../x.py": "2"}) is None
    with zipfile.ZipFile(io.BytesIO(f["construire_zip"]({"a.py": "1", ".\\b.py": "2"}))) as z:
        assert z.namelist() == ["a.py", "b.py"]


# Client Gemini déjà présent
def test_client_factice_deja_importe_est_detecte():
    executer(
        "import os\n"
        "os.environ['GEMINI_API_KEY'] = 'cle-factice-mode-simulation'\n"
        "import agent.llm\n"
        "del os.environ['GEMINI_API_KEY']\n"
        "from streamlit.testing.v1 import AppTest\n"
        f"a = AppTest.from_file({str(APP)!r}, default_timeout=20).run()\n"
        "os.environ['BUGDOC_MODE_SIMULATION'] = 'false'\n"
        "os.environ['GEMINI_API_KEY'] = 'cle-ajoutee-ensuite'\n"
        "a.run()\n"
        "assert any('Redémarre' in e.value for e in a.error)\n",
        "true",
    )


def test_client_factice_marque_meme_si_un_import_echoue_ensuite():
    executer(
        "import os, sys\n"
        "from streamlit.testing.v1 import AppTest\n"
        "sys.modules['agent.uml'] = None  # provoque un ImportError après agent.llm\n"
        f"a = AppTest.from_file({str(APP)!r}, default_timeout=20).run()\n"
        "assert any('Module introuvable' in e.value for e in a.error)\n"
        "assert sys.modules['agent.llm'].client_factice\n"
        "del sys.modules['agent.uml']\n"
        "os.environ['BUGDOC_MODE_SIMULATION'] = 'false'\n"
        "os.environ['GEMINI_API_KEY'] = 'cle-ajoutee-ensuite'\n"
        "a.run()\n"
        "assert any('Redémarre' in e.value for e in a.error)\n",
        "true",
    )


def test_client_reel_deja_importe_non_bloque():
    executer(
        "import os\n"
        "os.environ['GEMINI_API_KEY'] = 'cle-fournie-au-depart'\n"
        "import agent.llm\n"
        "from streamlit.testing.v1 import AppTest\n"
        f"a = AppTest.from_file({str(APP)!r}, default_timeout=20).run()\n"
        "assert not a.exception and not a.error\n",
        "false",
    )


# Extensions non reconnues par le registre
HORS_REGISTRE = ["README.md", "package.json", "requirements.txt"]


@pytest.mark.parametrize("nom", HORS_REGISTRE)
def test_fichier_hors_registre_n_est_pas_un_test(nom):
    assert fonctions()["est_un_test"](nom) is False


@pytest.mark.parametrize("vue", ["Différences", "Fichier complet"])
@pytest.mark.parametrize("cree", [False, True], ids=["modifie", "cree"])
@pytest.mark.parametrize("nom", HORS_REGISTRE)
def test_fichier_hors_registre_affiche_et_telechargeable(monkeypatch, nom, cree, vue):
    # Cas défensif : des étapes fabriquées, le vrai moteur n'écrit que du code.
    projet = {"maximum.py": "x = 1\n"}
    if cree:
        etapes, corrige = [W(nom, "nouveau\n"), T()], {}
    else:
        projet[nom] = "ancien\n"
        etapes, corrige = [W(nom, "nouveau\n"), T()], {nom: "nouveau\n"}
    app = lancer(monkeypatch, Resultat(True, "", corrige, etapes), "p.zip", zipper(projet))
    if vue == "Fichier complet":
        app.radio(key="opt_vue").set_value(vue).run()
    assert not app.exception, app.exception
    assert statut(app) == "Tests réussis"
    assert {f"Télécharger {nom}", "Télécharger le projet corrigé"} <= set(boutons(app))


@pytest.mark.parametrize("nom", HORS_REGISTRE)
def test_fichier_hors_registre_tests_echoues(monkeypatch, nom):
    res = Resultat(False, "", {nom: "n\n"}, [W(nom, "n\n"), T("Tests échoués")])
    app = lancer(monkeypatch, res, "p.zip", zipper({"maximum.py": "x", nom: "a"}))
    assert statut(app) == "Tests échoués"


def test_moteur_reel_refuse_d_ecrire_hors_code():
    from agent.espace import Espace
    for nom in HORS_REGISTRE:
        with pytest.raises(ValueError):
            Espace({}).ecrire(nom, "x")


# Collisions de casse (règle de Windows, vérifiée ici sur des chaînes)
@pytest.mark.parametrize("fichiers", [
    {"Aide.py": "1", "aide.py": "2"},
    {"src/a.py": "1", "SRC\\A.py": "2"},
])
def test_construire_zip_refuse_collision_de_casse(fichiers):
    assert fonctions()["construire_zip"](fichiers) is None


@pytest.mark.parametrize("source,corrections", [
    ({"aide.py": "x"}, {"Aide.py": "1"}),
    ({"m.py": "x"}, {"Aide.py": "1", "aide.py": "2"}),
])
def test_construire_archive_refuse_collision_de_casse(source, corrections):
    assert fonctions()["construire_archive"](zipper(source), corrections) is None


def test_deux_fichiers_crees_differant_par_la_casse(monkeypatch):
    res = Resultat(True, "", {}, [W("Aide.py"), W("aide.py"), T()])
    app = lancer(monkeypatch, res)
    assert statut(app) == "Incomplet"
    assert "Télécharger la correction complète" not in boutons(app)


# Compatibilité d'extraction sous Windows (règles vérifiées sur des chaînes)
COLLISIONS = [
    ["A.txt", "a.txt"],
    ["src/A.py", "src/a.py"],
    ["src/a.py", "SRC/b.py"],
    ["p/Src/x/a.py", "p/src/x/b.py"],
    ["docs", "Docs/a.md"],  # un fichier et un dossier de même nom
]
INVALIDES = [
    "CON", "con.py", "src/AUX.txt", "nul/a.py", "COM1.py", "lpt9.tar.py", "CON .py",
    "a.py.", "a.py ", "dossier./a.py", "dossier /a.py", "a?.py", "a|b.py",
]
VALIDES = ["COM0.py", "LPT0.txt", "com0.tar.py", "src/lpt0/a.py", "console.py", "src/com10.py", "auxiliaire/a.py", ".gitignore", "mon fichier.py"]


@pytest.mark.parametrize("noms", COLLISIONS)
def test_zip_projet_refuse_collision_dans_la_source(noms):
    source = zipper({"maximum.py": "x", **{n: "1" for n in noms}})
    assert fonctions()["construire_archive"](source, {"maximum.py": "y"}) is None


@pytest.mark.parametrize("noms", COLLISIONS)
def test_zip_fichier_seul_refuse_collision(noms):
    assert fonctions()["construire_zip"]({n: "1" for n in noms}) is None


@pytest.mark.parametrize("nom", INVALIDES)
def test_zip_refuse_un_nom_invalide_sous_windows(nom):
    f = fonctions()
    source = zipper({"maximum.py": "x", nom: "1"})
    assert f["construire_archive"](source, {"maximum.py": "y"}) is None
    assert f["construire_archive"](zipper({"maximum.py": "x"}), {nom: "1"}) is None
    assert f["construire_zip"]({"maximum.py": "x", nom: "1"}) is None


@pytest.mark.parametrize("nom", VALIDES)
def test_zip_accepte_un_nom_valide(nom):
    f = fonctions()
    assert f["construire_archive"](zipper({"m.py": "x", nom: "1"}), {"m.py": "y"}) is not None
    assert f["construire_zip"]({"m.py": "x", nom: "1"}) is not None


def test_collision_dans_un_dossier_exclu_sans_effet():
    source = zipper({"m.py": "x", "node_modules/A.js": "1", "node_modules/a.js": "2"})
    assert fonctions()["construire_archive"](source, {"m.py": "y"}) is not None


@pytest.mark.parametrize("nom", ["CON.py", "aide.py.", "SRC/aide.py"])
def test_fichier_cree_incompatible_windows(monkeypatch, nom):
    data = zipper({"src/maximum.py": "x = 1\n"})
    res = Resultat(True, "", {"src/maximum.py": "x = 2\n"}, [W(nom), T()])
    app = lancer(monkeypatch, res, "p.zip", data)
    assert statut(app) == "Incomplet"
    assert "Télécharger le projet corrigé" not in boutons(app)


def test_projet_en_collision_averti_sans_zip(monkeypatch):
    data = zipper({"maximum.py": "x = 1\n", "A.txt": "1", "a.txt": "2"})
    res = Resultat(True, "", {"maximum.py": "x = 2\n"}, [T()])
    app = lancer(monkeypatch, res, "p.zip", data)
    assert "Télécharger le projet corrigé" not in boutons(app)
    assert "Télécharger maximum.py" in boutons(app)
    assert any("Windows" in w.value for w in app.warning)


@pytest.mark.parametrize("nom", [
    f"{prefixe}{chiffre}{extension}"
    for prefixe, extension in (("COM", ".py"), ("LPT", ".txt"))
    for chiffre in "123456789¹²³"
])
def test_ports_reserves_toujours_refuses(nom):
    f = fonctions()
    for variante in (nom, nom.lower(), f"src/{nom}"):
        assert not f["nom_windows_valide"](variante), variante
    assert f["construire_zip"]({nom: "1"}) is None
