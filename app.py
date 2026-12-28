"""BugDoc - Interface Streamlit.

Lancement : python -m streamlit run app.py

BUGDOC_MODE_SIMULATION=true -> exemple de démonstration, aucune IA n'est appelée.
Par défaut, l'application appelle la vraie boucle de l'agent (agent.boucle).
"""

import difflib
import fnmatch
import hashlib
import html
import io
import os
import re
import shutil
import stat
import sys
import time
import zipfile
import zlib
from collections.abc import Callable
from pathlib import Path, PurePosixPath

import streamlit as st
from dotenv import load_dotenv

# Doit rester le premier appel Streamlit, même si la clé est absente.
st.set_page_config(
    page_title="BugDoc AI - Agent de correction de bugs",
    page_icon="🐞",
    layout="centered",
    initial_sidebar_state="expanded",
)

load_dotenv()
MODE_SIMULATION = os.getenv("BUGDOC_MODE_SIMULATION", "").lower() == "true"

# agent/__init__.py crée le client Gemini dès le premier import « agent.* », et
# ce client exige une clé. En simulation (aucun appel), on fournit une valeur
# factice le temps de l'import, puis on retire la VARIABLE. Le client déjà créé
# garde cependant cette valeur tant que Python tourne : on le marque pour ne
# jamais l'utiliser en mode réel.
CLE_PRESENTE = bool(os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY"))
if not CLE_PRESENTE and not MODE_SIMULATION:
    st.error(
        "La clé API Gemini est absente. Ajoute GEMINI_API_KEY dans le fichier "
        ".env à la racine du projet, puis relance l'application."
    )
    st.stop()

CLE_FACTICE = "cle-factice-mode-simulation"
client_deja_cree = "agent.llm" in sys.modules
if not CLE_PRESENTE:
    os.environ["GEMINI_API_KEY"] = CLE_FACTICE
try:
    from agent.boucle import corriger_code
    from agent.espace import Espace, TAILLE_MAX_ARCHIVE, TAILLE_MAX_FICHIER
    from agent.langages import (
        EXTENSIONS_CODE,
        REGISTRE_LANGAGES,
        detecter_langage,
    )
    from agent.modeles import Etape, Resultat
    from agent.uml import LIMITE_DESCRIPTION, TYPES, generer_diagramme
except ImportError as erreur_import:
    st.error(
        f"Module introuvable : {erreur_import.name}. Lance "
        "« python -m pip install -r requirements.txt »."
    )
    st.stop()
finally:
    if not CLE_PRESENTE:
        os.environ.pop("GEMINI_API_KEY", None)
        # Ici et non après le « try » : un import peut échouer après agent.llm.
        if not client_deja_cree and "agent.llm" in sys.modules:
            sys.modules["agent.llm"].client_factice = True



def client_est_factice():
    """Vrai si le client en mémoire a été créé avec la clé factice."""
    llm = sys.modules.get("agent.llm")
    if getattr(llm, "client_factice", False):
        return True
    # Attribut interne de google-genai : repère un client créé avant l'application.
    interne = getattr(getattr(llm, "client", None), "_api_client", None)
    return getattr(interne, "api_key", None) == CLE_FACTICE


if not MODE_SIMULATION and client_est_factice():
    st.error(
        "Le client Gemini a été créé en mode simulation, sans vraie clé. "
        "Redémarre l'application (Ctrl+C, puis relance-la)."
    )
    st.stop()

# ---------------------------------------------------------------------------
# 1. RÉGLAGES
# ---------------------------------------------------------------------------
TAILLE_MAX_OCTETS = TAILLE_MAX_ARCHIVE
NOMS_RESERVES_WINDOWS = {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"} | {
    f"{prefixe}{chiffre}" for prefixe in ("COM", "LPT") for chiffre in "123456789¹²³"
}
TAILLE_MAX_EXPORT = 100_000_000  # contenu décompressé recopié dans le ZIP corrigé
DOSSIERS_EXCLUS_EXPORT = {
    ".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache",
}
MODE_CODE = "Corriger du code"
MODE_UML = "Diagramme UML"
MODES = [MODE_CODE, MODE_UML]
MIMES_LANGAGES = {
    "Python": "text/x-python",
    "JavaScript": "text/javascript",
    "Java": "text/x-java-source",
    "PHP": "application/x-httpd-php",
}
EXTENSIONS_ACCEPTEES = tuple(
    sorted(
        extension[1:]
        for langage in REGISTRE_LANGAGES.values()
        for extension in langage.extensions
    ) + ["zip"]
)

# Noms affichés pour chaque outil de l'agent.
LIBELLES_OUTILS = {
    "lister_fichiers": "Exploration du projet",
    "lire_fichier": "Lecture d'un fichier",
    "ecrire_fichier": "Écriture d'un fichier",
    "lancer_tests": "Exécution des tests",
    "terminer": "Conclusion",
}

# Petite icône devant chaque étape du déroulé.
ICONES_OUTILS = {
    "lister_fichiers": "📂",
    "lire_fichier": "📖",
    "ecrire_fichier": "✏️",
    "lancer_tests": "🧪",
    "terminer": "🏁",
}

# ---------------------------------------------------------------------------
# 2. DONNÉES FACTICES (utilisées seulement si MODE_SIMULATION = True)
# ---------------------------------------------------------------------------
ORIGINAL_FACTICE = (
    "def maximum(liste):\n"
    "    maximum = liste[0]\n"
    "    for x in liste:\n"
    "        if x < maximum:\n"
    "            maximum = x\n"
    "    return maximum\n"
)

CORRIGE_FACTICE = ORIGINAL_FACTICE.replace("x < maximum", "x > maximum")

RESULTAT_FACTICE = Resultat(
    succes=True,
    explication=(
        "Le signe de comparaison est inversé. Avec « < », la fonction garde "
        "le plus petit élément rencontré. Avec « > », elle garde le plus "
        "grand, comme son nom l'indique."
    ),
    code_corrige={"maximum.py": CORRIGE_FACTICE},
    etapes=[
        Etape("lire_fichier", {"chemin": "maximum.py"}, ORIGINAL_FACTICE),
        Etape("ecrire_fichier", {"chemin": "test_maximum.py"}, "Fichier écrit."),
        Etape(
            "lancer_tests",
            {},
            "Tests échoués\n1 failed : assert maximum([1, 3, 2]) == 3 (obtenu : 1)",
        ),
        Etape("ecrire_fichier", {"chemin": "maximum.py"}, "Fichier écrit."),
        Etape("lancer_tests", {}, "Tests réussis\n1 passed"),
        Etape("terminer", {}, "Le signe de comparaison était inversé."),
    ],
)

ORIGINAL_FACTICE_JS = (
    "function maximum(nombres) {\n"
    "    let plusGrand = 0;\n"
    "    for (const nombre of nombres) {\n"
    "        if (nombre > plusGrand) plusGrand = nombre;\n"
    "    }\n"
    "    return plusGrand;\n"
    "}\n"
    "module.exports = { maximum };\n"
)

CORRIGE_FACTICE_JS = ORIGINAL_FACTICE_JS.replace(
    "let plusGrand = 0;", "let plusGrand = nombres[0];"
)

RESULTAT_FACTICE_JS = Resultat(
    succes=True,
    explication=(
        "La valeur initiale de `plusGrand` était 0. Pour une liste de nombres "
        "négatifs, la fonction renvoyait donc 0 au lieu du maximum. Elle part "
        "maintenant du premier élément."
    ),
    code_corrige={"maximum.js": CORRIGE_FACTICE_JS},
    etapes=[
        Etape("lire_fichier", {"chemin": "maximum.js"}, ORIGINAL_FACTICE_JS),
        Etape("ecrire_fichier", {"chemin": "maximum.test.js"}, "Fichier écrit."),
        Etape(
            "lancer_tests",
            {},
            "Tests échoués\n1 test failed : maximum([-8, -3, -15]) renvoie 0 au lieu de -3",
        ),
        Etape("ecrire_fichier", {"chemin": "maximum.js"}, "Fichier écrit."),
        Etape("lancer_tests", {}, "Tests réussis\n1 test passed"),
        Etape("terminer", {}, "La valeur de départ ne gérait pas les nombres négatifs."),
    ],
)

RESULTATS_FACTICES = {
    "Python": (RESULTAT_FACTICE, ORIGINAL_FACTICE),
    "JavaScript": (RESULTAT_FACTICE_JS, ORIGINAL_FACTICE_JS),
}

# ---------------------------------------------------------------------------
# 3. STYLE
# Les couleurs reprennent le thème de .streamlit/config.toml (vert sarcelle).
# Attention : le HTML des blocs <div> (en-tête, marque) est écrit sur une seule
# ligne logique. Y ajouter des lignes vides ou des retraits de 4 espaces ferait
# afficher le code comme du texte.
# ---------------------------------------------------------------------------
STYLE_CSS = """
<style>
#MainMenu, footer { visibility: hidden; }
.block-container { padding-top: 1.6rem; max-width: 900px; }

/* En-tête de la page */
.bd-hero { background: linear-gradient(135deg, #0B3B39 0%, #0F5F59 100%);
           border-radius: 20px; padding: 1.3rem 1.9rem 1.4rem 1.9rem;
           margin-bottom: 1.3rem; }
.bd-badge { display: inline-block; background: rgba(255,255,255,0.14);
            color: #EDF4F3 !important; border-radius: 999px;
            padding: 0.22rem 0.85rem; font-size: 0.85rem; }
.bd-titre { color: #FFFFFF !important; font-size: clamp(2.8rem, 8vw, 4.4rem);
            font-weight: 800; letter-spacing: -0.03em; line-height: 1.05;
            margin: 0.7rem 0 0 0; }
.bd-sous-titre { color: #CFE3E0 !important; font-size: 1.15rem;
                 margin: 0.5rem 0 0 0; max-width: 38rem; }
.bd-puce-clair { display: inline-block; background: #DDEBE9;
                 color: #0B3B39 !important; border-radius: 8px;
                 padding: 0.2rem 0.65rem; font-size: 0.85rem; font-weight: 600;
                 margin: 0 0.35rem 0.35rem 0; }

/* Barre latérale */
.bd-marque { display: flex; align-items: center; gap: 0.7rem;
             margin: 0.2rem 0 1rem 0; }
.bd-marque-logo { font-size: 2rem; line-height: 1; }
.bd-marque-nom { font-size: 1.45rem; font-weight: 800; color: #0B3B39;
                 letter-spacing: -0.02em; line-height: 1.1; }
.bd-marque-leg { font-size: 0.85rem; color: #5b6574; }

.bd-section { font-size: 0.8rem; font-weight: 700; color: #5b6574;
              letter-spacing: 0.04em; margin: 1.2rem 0 0.4rem 0; }
.bd-fichier { background: #F3F8F7; border: 1px solid #DCE9E7;
              border-radius: 12px; padding: 0.6rem 0.8rem; font-size: 0.9rem;
              color: #0B3B39; margin-top: 0.8rem; }

/* Composants Streamlit */
[data-testid="stMetric"] { background: #F3F8F7; border: 1px solid #DCE9E7;
                           border-radius: 14px; padding: 0.8rem 1rem; }
[data-testid="stMetricValue"] { color: #0F766E; }
[data-testid="stFileUploaderDropzone"] { border: 2px dashed #5FA8A0;
                                         border-radius: 14px;
                                         background: #F7FBFA; }
[data-testid="stExpander"] { border-radius: 12px; }
button[role="tab"] { font-weight: 600; }
button[kind="primary"], [data-testid="stBaseButton-primary"] {
    border-radius: 10px; font-weight: 700; padding: 0.55rem 1rem; }
</style>
"""


def construire_en_tete():
    """En-tête compact : nom et phrase d'accroche."""
    return (
        '<div class="bd-hero">'
        '<span class="bd-badge">Hackathon Agents IA ISI 2026</span>'
        '<div class="bd-titre">BugDoc AI</div>'
        '<div class="bd-sous-titre">Corrige ton code, vérifie-le par des tests, '
        "ou modélise ton système en diagramme UML.</div>"
        "</div>"
    )


MARQUE_HTML = (
    '<div class="bd-marque"><span class="bd-marque-logo">🐞</span>'
    '<div><div class="bd-marque-nom">BugDoc AI</div>'
    '<div class="bd-marque-leg">Agent de correction de bugs</div></div></div>'
)



# ---------------------------------------------------------------------------
# 4. FONCTIONS (une fonction = un rôle précis)
# ---------------------------------------------------------------------------
def reinitialiser():
    """Efface l'analyse en cours et vide la zone de dépôt (nouvelle clé d'envoi)."""
    st.session_state["analyse"] = None
    st.session_state["empreinte"] = None
    st.session_state["cle_envoi"] = st.session_state.get("cle_envoi", 0) + 1


def ecriture_reussie(etape):
    return etape.outil == "ecrire_fichier" and etape.sortie.startswith("Fichier écrit")


def normaliser(nom):
    """« ./a.py » et « .\\a.py » désignent le même fichier que « a.py »."""
    return PurePosixPath(nom.replace("\\", "/")).as_posix()


def chemin_export(nom):
    """Chemin normalisé s'il peut être écrit dans un ZIP, sinon None."""
    brut = nom.replace("\\", "/")
    chemin = PurePosixPath(brut)
    base = chemin.name.lower()
    if (
        chemin.as_posix() == "."
        or chemin.is_absolute()
        or ".." in chemin.parts
        or ":" in brut
        or "\x00" in brut
        or any(p.lower() in DOSSIERS_EXCLUS_EXPORT for p in chemin.parts)
        or (base.startswith(".env") and base != ".env.example")
    ):
        return None
    return chemin.as_posix()


def nom_windows_valide(chemin):
    """Chaque partie du chemin doit pouvoir être créée sous Windows."""
    for partie in chemin.split("/"):
        if partie.endswith((".", " ")):
            return False
        if any(c in '<>:"|?*\\' or ord(c) < 32 for c in partie):
            return False
        # « con.py » et « CON .txt » sont réservés comme « CON ».
        if partie.split(".")[0].rstrip(" ").upper() in NOMS_RESERVES_WINDOWS:
            return False
    return True


def conflits_windows(noms):
    """Chemins qui ne pourraient pas être extraits correctement sous Windows.

    Noms invalides, ou fichiers et DOSSIERS qui ne diffèrent que par la casse.
    """
    noms = set(noms)
    vus = {}  # début de chemin en minuscules -> variantes rencontrées
    for nom in noms:
        parties = nom.split("/")
        for i in range(1, len(parties) + 1):
            debut = "/".join(parties[:i])
            vus.setdefault(debut.lower(), set()).add((debut, i < len(parties)))

    conflits = set()
    for nom in noms:
        parties = nom.split("/")
        debuts = ("/".join(parties[:i]).lower() for i in range(1, len(parties) + 1))
        if not nom_windows_valide(nom) or any(len(vus[d]) > 1 for d in debuts):
            conflits.add(nom)
    return conflits


def nom_ecrit(etape):
    return normaliser(etape.sortie.removeprefix("Fichier écrit : "))


def fichiers_crees(etapes, originaux):
    """Fichiers écrits avec succès qui n'existaient pas dans le dépôt."""
    ecrits = {
        nom_ecrit(e)
        for e in etapes
        if ecriture_reussie(e) and e.sortie.startswith("Fichier écrit : ")
    }
    return sorted(ecrits - {normaliser(n) for n in originaux})


def contenus_crees(etapes, originaux):
    """Contenu final des fichiers créés, lu dans les arguments des étapes.

    Resultat.code_corrige ne les contient pas, mais chaque écriture réussie
    conserve le texte exact transmis à Espace.ecrire.
    """
    nouveaux = set(fichiers_crees(etapes, originaux))
    contenus = {}
    for etape in etapes:
        if not ecriture_reussie(etape):
            continue
        nom = nom_ecrit(etape)
        if nom in nouveaux:
            contenu = etape.arguments.get("contenu")
            if isinstance(contenu, str):
                contenus[nom] = contenu
            else:  # dernière version inconnue : on ne garde pas une ancienne
                contenus.pop(nom, None)
    return contenus


def non_recuperables(etapes, originaux, archive=None):
    """Fichiers créés qu'on ne peut pas livrer sans risque.

    Contenu absent, chemin refusé à l'export, ou chemin déjà pris par un
    fichier que l'agent n'a pas lu.
    """
    existants = {normaliser(n) for n in originaux}
    if archive is not None:
        with zipfile.ZipFile(io.BytesIO(archive)) as source:
            # Les entrées de dossiers et les chemins exclus ne sont pas exportés.
            existants |= {
                chemin_export(e.filename) for e in source.infolist() if not e.is_dir()
            } - {None}
    pris = {n.lower() for n in existants}
    contenus = contenus_crees(etapes, originaux)
    crees = fichiers_crees(etapes, originaux)
    casses = [n.lower() for n in crees]
    incompatibles = conflits_windows(existants | set(crees))
    return [
        n for n in crees
        if n not in contenus
        or n.lower() in pris
        or casses.count(n.lower()) > 1
        or n in incompatibles
        or chemin_export(n) is None
    ]


def aucun_test_execute(sortie):
    """Repère un succès vide : tout ignoré (pytest) ou zéro test (node:test)."""
    for section in re.split(r"(?m)^--- Tests ", sortie):
        if re.search(r"(?m)^(#|ℹ) pass 0\s*$", section):
            return True
        if re.search(r"\d+ (skipped|deselected|xfailed)", section) and not re.search(
            r"\d+ (passed|xpassed)", section
        ):
            return True
    return False


def evaluer(resultat, originaux=None, archive=None):
    """Statut réellement prouvé par le déroulé : (code, titre, explication).

    resultat.succes ne suffit pas : la boucle garde un ancien succès si un test
    ultérieur plante, ou si un fichier est écrit après le dernier test.
    """
    originaux = resultat.code_corrige if originaux is None else originaux
    dernier_test, ecrit_depuis, erreur_depuis = None, False, False
    for etape in resultat.etapes:
        if etape.outil == "lancer_tests":
            dernier_test, ecrit_depuis, erreur_depuis = etape.sortie, False, False
        elif etape.outil != "terminer" and etape.sortie.startswith("Erreur : "):
            erreur_depuis = True
        elif ecriture_reussie(etape):
            ecrit_depuis = True

    if dernier_test is None:
        return ("non_teste", "Non testé",
                "Aucun test n'a été exécuté : rien ne prouve que le code est correct.")
    if dernier_test.startswith("Erreur"):
        return ("erreur_test", "Non vérifié",
                "La dernière exécution des tests a rencontré une erreur technique. "
                "Un succès plus ancien ne compte pas.")
    if erreur_depuis:
        return ("erreur_outil", "Non vérifié",
                "Un outil a échoué après les derniers tests. Consulte le déroulé.")
    if ecrit_depuis:
        return ("non_verifie", "Non vérifié",
                "Un fichier a été modifié après les derniers tests.")
    if not dernier_test.startswith("Tests réussis"):
        if "n'est pas prise en charge" in dernier_test:
            return ("non_executable", "Non vérifié",
                    "Une partie du projet est dans un langage sans exécution "
                    "automatique des tests. Consulte le déroulé.")
        return ("echec", "Tests échoués", "Les derniers tests ne passent pas.")
    if not resultat.succes:
        return ("incoherent", "Non vérifié",
                "Le moteur ne déclare pas la correction comme réussie.")
    if aucun_test_execute(dernier_test):
        return ("aucun_execute", "Non vérifié",
                "Le testeur a terminé sans erreur, mais aucun test n'a réellement "
                "été exécuté.")

    perdus = non_recuperables(resultat.etapes, originaux, archive)
    if perdus:
        return ("incomplet", "Incomplet",
                "La correction ne peut pas être livrée en entier : " + ", ".join(perdus) + ".")

    # Des tests écrits ou modifiés par l'IA ne prouvent pas à eux seuls la correction.
    tests_touches = sorted(
        n for n in [*resultat.code_corrige, *fichiers_crees(resultat.etapes, originaux)]
        if est_un_test(n)
    )
    if tests_touches:
        return ("a_relire", "À relire",
                "Les tests passent, mais l'agent les a écrits ou modifiés : "
                + ", ".join(tests_touches) + ". Relis-les avant de conclure.")
    return ("valide", "Tests réussis",
            "Les derniers tests passent sur la dernière version. Relis aussi les "
            "tests : ils ne couvrent pas forcément tous les cas.")


def diagnostic_tests(sortie):
    """Traduit les problèmes connus de la sortie des tests en conseils."""
    bas = sortie.lower()
    conseils = []
    if "docker est requis" in bas:
        conseils.append("Docker n'est pas installé : installe Docker Desktop.")
    elif "daemon" in bas or "docker api" in bas:
        conseils.append("Docker ne répond pas : démarre Docker Desktop.")
    elif "image docker" in bas and "indisponible" in bas:
        conseils.append("Image Docker absente : construis les images (voir README).")
    if "délai de" in bas or "délai dépassé" in bas:
        conseils.append("Les tests ont dépassé le délai : boucle infinie ou machine lente.")
    if "aucun test" in bas:
        conseils.append("Aucun test exécutable n'a été trouvé.")
    if "n'est pas prise en charge" in bas:
        conseils.append("Les tests Java et PHP ne sont pas exécutés automatiquement.")
    if "modulenotfounderror" in bas or "cannot find module" in bas:
        conseils.append(
            "Module introuvable : les dépendances du projet ne sont pas "
            "installées dans la sandbox."
        )
    return conseils


def afficher_resume_analyse(emplacement):
    """Résumé de la dernière analyse, affiché dans la barre latérale."""
    analyse = st.session_state.get("analyse")
    with emplacement.container():
        st.markdown('<div class="bd-section">Dernière analyse</div>', unsafe_allow_html=True)
        if analyse is None:
            st.caption("Aucune analyse pour le moment.")
            return
        resultat = analyse["resultat"]
        nb_tests = sum(1 for e in resultat.etapes if e.outil == "lancer_tests")
        code, titre, _ = evaluer(
            resultat, analyse["originaux"], analyse["archive"]
        )
        if analyse["simulation"]:
            titre = "Exemple simulé"
        icone = "🎬" if analyse["simulation"] else ("✅" if code == "valide" else "⚠️")
        st.markdown(
            f"{icone} **{titre}**  \n`{Path(analyse['nom']).name}`"
            f"  \n{len(resultat.etapes)} étapes, {nb_tests} exécutions de tests"
        )


def afficher_resume_diagramme(emplacement):
    """Résumé du dernier diagramme généré, affiché dans la barre latérale."""
    diagramme = st.session_state.get("diagramme_uml")
    with emplacement.container():
        st.markdown('<div class="bd-section">Dernier diagramme</div>', unsafe_allow_html=True)
        if not diagramme:
            st.caption("Aucun diagramme pour le moment.")
            return
        st.markdown(
            f"🧩 **{diagramme['type']}**  \n"
            f"{len(diagramme['code'].splitlines())} lignes de code Mermaid"
        )


def reinitialiser_diagramme():
    """Efface le diagramme affiché."""
    st.session_state["diagramme_uml"] = None


def afficher_infos_fichier(emplacement, nom=None, nb_fichiers=0, taille_octets=0):
    """Fiche du fichier déposé, dans la barre latérale (vide s'il n'y en a pas)."""
    if nom is None:
        emplacement.empty()
        return
    with emplacement.container():
        st.markdown('<div class="bd-section">Fichier déposé</div>', unsafe_allow_html=True)
        st.markdown(
            f'<div class="bd-fichier">📄 <b>{html.escape(Path(nom).name)}</b><br>'
            f"{nb_fichiers} fichier(s) retenu(s) · {taille_octets // 1000} Ko</div>",
            unsafe_allow_html=True,
        )


def afficher_barre_laterale():
    """Barre latérale : mode, options, fiche du fichier, résumé et explications.

    Retourne le mode choisi et les deux emplacements (fichier déposé, dernier
    résultat) à mettre à jour pendant que la page principale s'exécute.
    """
    with st.sidebar:
        st.markdown(MARQUE_HTML, unsafe_allow_html=True)
        if MODE_SIMULATION:
            st.warning("Mode simulation : le résultat affiché est un exemple.")
        else:
            st.caption("Mode agent : l'analyse est réalisée par Gemini.")

        st.markdown('<div class="bd-section">Mode</div>', unsafe_allow_html=True)
        mode = st.radio(
            "Mode",
            MODES,
            key="mode_app",
            label_visibility="collapsed",
            help="Corriger du code Python, JavaScript, Java ou PHP, "
                 "ou générer un diagramme UML à partir d'une description.",
        )

        st.markdown('<div class="bd-section">Options</div>', unsafe_allow_html=True)
        with st.container(border=True):
            if mode == MODE_CODE:
                st.toggle(
                    "Étapes en direct",
                    value=True,
                    key="opt_direct",
                    help="Affiche chaque action de l'agent pendant l'analyse.",
                )
                st.toggle(
                    "Aperçu du code déposé",
                    value=False,
                    key="opt_apercu",
                    help="Affiche le code (ou la liste des fichiers) avant l'analyse.",
                )
                st.radio(
                    "Vue de la correction",
                    ["Différences", "Fichier complet"],
                    key="opt_vue",
                    help="Différences : seulement les lignes modifiées. "
                         "Fichier complet : le code corrigé en entier.",
                )
                st.selectbox(
                    "Langage d'un projet ZIP",
                    ["Automatique"] + [langage.nom for langage in REGISTRE_LANGAGES.values()],
                    key="opt_langage_zip",
                    help="Pour un fichier seul, le langage est déduit de l'extension.",
                )
            else:
                st.toggle(
                    "Afficher le code Mermaid",
                    value=False,
                    key="opt_mermaid",
                    help="Affiche le code source du diagramme sous le dessin.",
                )
        if mode == MODE_CODE:
            st.button("Nouvelle analyse", on_click=reinitialiser, width="stretch")
        else:
            st.button("Nouveau diagramme", on_click=reinitialiser_diagramme, width="stretch")

        emplacement_fichier = st.empty()
        emplacement_resume = st.empty()

        st.markdown('<div class="bd-section">Aide</div>', unsafe_allow_html=True)
        with st.expander("Comment ça marche"):
            st.markdown(
                "1. Tu déposes un projet ZIP ou un fichier de code pris en charge.\n"
                "2. L'agent lit le code, les tests et le contexte du projet.\n"
                "3. Il corrige, puis relance les tests pour vérifier.\n"
                "4. Tu relis la correction et tu décides de la garder."
            )
        with st.expander("Langages et garde-fous"):
            st.markdown(
                "".join(
                    f'<span class="bd-puce-clair">{html.escape(langage.nom)}</span>'
                    for langage in REGISTRE_LANGAGES.values()
                )
                + '<span class="bd-puce-clair">Projets ZIP</span>',
                unsafe_allow_html=True,
            )
            st.markdown(
                "- Copie de travail : tes fichiers ne sont jamais modifiés\n"
                "- Délai maximum pour chaque exécution de tests\n"
                "- Nombre d'étapes de l'agent limité\n"
                "- Tests automatiques : Python et JavaScript seulement\n"
                "- Tu valides la correction avant de la garder"
            )
        st.caption("Hackathon Agents IA ISI 2026  \nAlioune · Mouhamed · Jules · Hawo")
    if mode == MODE_CODE:
        afficher_resume_analyse(emplacement_resume)
    else:
        afficher_resume_diagramme(emplacement_resume)
    return mode, emplacement_fichier, emplacement_resume


def decoder_fichier(donnees_fichier):
    """Transforme les octets en texte. Retourne (contenu, erreur)."""
    try:
        # « utf-8-sig » accepte aussi les fichiers avec BOM (fréquent sous Windows).
        return donnees_fichier.decode("utf-8-sig"), None
    except UnicodeDecodeError:
        return None, (
            "Ce fichier ne peut pas être lu : il doit être encodé en UTF-8. "
            "Dans VS Code : barre du bas > Encodage > Enregistrer avec encodage."
        )


def langage_choisi(nom):
    """Langage à transmettre à corriger_code (None = tous, pour un ZIP)."""
    if not nom.lower().endswith(".zip"):
        return detecter_langage(nom)
    choix = st.session_state.get("opt_langage_zip", "Automatique")
    return next((l for l in REGISTRE_LANGAGES.values() if l.nom == choix), None)


def analyser(
    nom: str,
    fichiers: dict[str, str],
    rappel: Callable[[Etape], None] | None = None,
) -> tuple[Resultat, dict[str, str]]:
    """Lance l'analyse. Retourne le résultat et les originaux correspondants.

    En simulation, les originaux sont ceux de l'EXEMPLE, jamais ceux de
    l'utilisateur, pour ne pas mélanger un faux résultat avec ses fichiers.
    """
    if MODE_SIMULATION:
        candidats = fichiers if nom.lower().endswith(".zip") else [nom]
        langage = next(
            (
                detecter_langage(chemin)
                for chemin in candidats
                if Path(chemin).suffix.lower() in EXTENSIONS_CODE
                and detecter_langage(chemin).nom in RESULTATS_FACTICES
            ),
            None,
        )
        if langage is None:
            return Resultat(
                succes=False,
                explication=(
                    "Le mode simulation ne propose des exemples que pour "
                    "Python et JavaScript. Aucun test n'a été exécuté."
                ),
            ), {}
        resultat, original = RESULTATS_FACTICES[langage.nom]
        for etape in resultat.etapes:
            time.sleep(0.3)  # simule le temps de travail de l'agent
            if rappel is not None:
                rappel(etape)
        return resultat, {next(iter(resultat.code_corrige)): original}

    return corriger_code(fichiers, rappel=rappel, langage=langage_choisi(nom)), fichiers


def message_erreur(erreur):
    """Message sûr : on n'affiche jamais le texte brut (il peut être sensible)."""
    code = getattr(erreur, "code", None)
    texte = str(erreur).lower()
    if code == 429:
        return "Quota Gemini dépassé. Attends quelques minutes ou change de clé."
    if code in (401, 403) or "api key" in texte or "api_key" in texte:
        return "Clé API refusée. Vérifie GEMINI_API_KEY dans le fichier .env."
    if code == 404:
        return "Modèle Gemini introuvable. Vérifie la ligne MODELE du fichier .env."
    if code in (500, 502, 503, 504):
        return "Gemini est momentanément indisponible. Réessaie dans un instant."
    if isinstance(code, int):
        return f"Gemini a refusé la requête (code {code})."
    if type(erreur).__module__.startswith(("httpx", "httpcore")) or isinstance(
        erreur, (ConnectionError, TimeoutError)
    ):
        return "Connexion à Gemini impossible. Vérifie ta connexion internet."
    if isinstance(erreur, OSError):
        return "Erreur de fichier ou de programme. Vérifie Docker et l'espace disque."
    return f"L'analyse a échoué ({type(erreur).__name__}). Regarde le terminal VS Code."


def afficher_etape_en_direct(etape):
    """Appelée par l'agent à chaque étape : affichée tout de suite dans la page."""
    libelle = LIBELLES_OUTILS.get(etape.outil, etape.outil)
    cible = etape.arguments.get("chemin", "")
    ligne = f"{libelle}" + (f" : `{cible}`" if cible else "")
    if etape.outil == "lancer_tests" and etape.sortie:
        ligne += " : " + etape.sortie.splitlines()[0].lower()
    st.write("- " + ligne)


def construire_diff(original, corrige, nom):
    """Différences ligne par ligne, au format « diff » (rouge/vert)."""
    lignes = difflib.unified_diff(
        original.splitlines(),
        corrige.splitlines(),
        fromfile=f"{nom} (avant)",
        tofile=f"{nom} (après)",
        lineterm="",
    )
    return "\n".join(lignes)


def afficher_generation_diagramme(emplacement_resume=None):
    """Formulaire et aperçu du générateur de diagrammes UML."""
    st.subheader("Modéliser un système en diagramme UML")
    st.caption(
        "Choisis un diagramme et décris les éléments, leurs rôles, leurs actions "
        "et leurs relations."
    )

    with st.container(border=True):
        with st.form("formulaire_diagramme_uml"):
            type_diagramme = st.selectbox(
                "Type de diagramme",
                options=list(TYPES),
                key="type_diagramme_uml",
            )
            description = st.text_area(
                "Description du système à modéliser",
                key="description_diagramme_uml",
                max_chars=LIMITE_DESCRIPTION,
                height=150,
                placeholder=(
                    "Ex. Une bibliothèque gère des livres et des membres. "
                    "Un membre peut emprunter plusieurs livres, puis les rendre."
                ),
                help=(
                    "Précise les acteurs ou entités, leurs données, les actions "
                    "possibles, les états et les relations. "
                    f"{LIMITE_DESCRIPTION} caractères maximum."
                ),
            )
            soumis = st.form_submit_button(
                "Générer le diagramme",
                key="generer_diagramme_uml",
                type="primary",
                width="stretch",
                disabled=MODE_SIMULATION,
            )

        if MODE_SIMULATION:
            st.info(
                "La génération UML utilise Gemini et est désactivée en mode simulation."
            )

        if soumis:
            with st.spinner("Gemini modélise le diagramme..."):
                resultat = generer_diagramme(
                    description,
                    type_diagramme,
                )
            if resultat.succes:
                st.session_state["diagramme_uml"] = {
                    "type": resultat.type_diagramme,
                    "code": resultat.code,
                }
            else:
                st.error(resultat.erreur)

        diagramme = st.session_state.get("diagramme_uml")
        if diagramme:
            with st.form("formulaire_modification_diagramme_uml"):
                modification = st.text_area(
                    "Modification à apporter au diagramme",
                    key="description_modification_diagramme_uml",
                    max_chars=LIMITE_DESCRIPTION,
                    placeholder="Ex. Ajoute une classe Emprunt liée au membre et au livre.",
                    help=(
                        "Décris uniquement les changements souhaités. "
                        "Le diagramme affiché sera fourni à Gemini comme contexte."
                    ),
                )
                modifier = st.form_submit_button(
                    "Modifier le diagramme",
                    key="modifier_diagramme_uml",
                    disabled=MODE_SIMULATION,
                )
            if modifier:
                with st.spinner("Gemini met à jour le diagramme..."):
                    resultat = generer_diagramme(
                        modification,
                        diagramme["type"],
                        code_precedent=diagramme["code"],
                    )
                if resultat.succes:
                    st.session_state["diagramme_uml"] = {
                        "type": resultat.type_diagramme,
                        "code": resultat.code,
                    }
                    diagramme = st.session_state["diagramme_uml"]
                else:
                    st.error(resultat.erreur)

            st.markdown(f"#### {diagramme['type']}")
            st.mermaid_chart(
                diagramme["code"],
                alt=f"{diagramme['type']} généré à partir de la description.",
                width="stretch",
            )
            if st.session_state.get("opt_mermaid", False):
                with st.expander("Voir le code Mermaid"):
                    st.code(diagramme["code"], language="mermaid")
            st.download_button(
                "Télécharger le diagramme",
                data=diagramme["code"],
                file_name="diagramme-uml.mmd",
                mime="text/plain",
                key="telecharger_diagramme_uml",
            )
    if emplacement_resume is not None:
        afficher_resume_diagramme(emplacement_resume)


def afficher_etape(numero, etape):
    """Une étape de l'agent : ce qu'il a fait et ce qu'il a obtenu."""
    libelle = LIBELLES_OUTILS.get(etape.outil, etape.outil)
    icone = ICONES_OUTILS.get(etape.outil, "▪️")
    cible = etape.arguments.get("chemin", "")
    verdict = ""
    if etape.outil == "lancer_tests" and etape.sortie:
        verdict = " ✅" if etape.sortie.startswith("Tests réussis") else " ❌"
    titre = f"{numero}. {icone} {libelle}" + (f" : {cible}" if cible else "") + verdict
    with st.expander(titre):
        st.caption("Ce que l'outil a renvoyé à l'agent")
        sortie = etape.sortie
        if len(sortie) > 2000:
            sortie = sortie[:2000] + "\n[...suite coupée...]"
        st.code(sortie, language=None)


def construire_archive(octets, corrections):
    """Recopie le ZIP d'origine en remplaçant les fichiers corrigés.

    Les images et données non lues par l'agent sont conservées. Sont exclus :
    secrets .env, dépendances, caches, liens et chemins dangereux.
    Retourne None si le projet est trop gros, illisible, si une correction a un
    chemin refusé, ou si un nom ne passe pas sous Windows (on ne livre pas un
    ZIP incomplet sans le dire).
    """
    propres, vus = {}, set()
    for nom, contenu in corrections.items():
        cible = chemin_export(nom)
        if cible is None or cible.lower() in vus:
            return None
        vus.add(cible.lower())
        propres[cible] = contenu
    corrections = propres
    try:
        with zipfile.ZipFile(io.BytesIO(octets)) as source:
            entrees = {}
            for entree in source.infolist():
                nom = chemin_export(entree.filename)
                if (
                    nom is None
                    or entree.is_dir()
                    or stat.S_ISLNK(entree.external_attr >> 16)
                ):
                    continue
                entrees[nom] = entree

            copies = {n: e for n, e in entrees.items() if n not in corrections}
            if conflits_windows([*copies, *corrections]):
                return None
            taille = sum(e.file_size for e in copies.values())
            taille += sum(len(c.encode("utf-8")) for c in corrections.values())
            if taille > TAILLE_MAX_EXPORT:
                return None

            sortie = io.BytesIO()
            with zipfile.ZipFile(sortie, "w", zipfile.ZIP_DEFLATED) as archive:
                for nom, entree in copies.items():
                    archive.writestr(nom, source.read(entree))
                for nom, contenu in corrections.items():
                    archive.writestr(nom, contenu.encode("utf-8"))
            return sortie.getvalue()
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError, zlib.error, OSError):
        return None


def construire_zip(fichiers):
    """ZIP d'un fichier seul et de ses ajouts ; None si un chemin est refusé."""
    if conflits_windows(chemin_export(n) or n for n in fichiers):
        return None
    sortie = io.BytesIO()
    ecrits = set()
    with zipfile.ZipFile(sortie, "w", zipfile.ZIP_DEFLATED) as archive:
        for nom, contenu in fichiers.items():
            cible = chemin_export(nom)
            if cible is None or cible.lower() in ecrits:
                return None
            ecrits.add(cible.lower())
            archive.writestr(cible, contenu.encode("utf-8"))
    return sortie.getvalue()


def langage_de(nom):
    """Langage du registre, ou None pour un fichier qui n'est pas du code."""
    try:
        return detecter_langage(nom)
    except ValueError:  # extension inconnue : README.md, package.json...
        return None


def est_un_test(nom):
    """Utilise les motifs de tests du registre des langages."""
    base = Path(nom).name
    langage = langage_de(nom)
    if langage is None:
        return False
    motifs = list(langage.motifs_tests)
    if langage.testeur == "pytest":
        motifs += ["*_test.py", "conftest.py"]  # aussi pris en compte par pytest
    return any(fnmatch.fnmatchcase(base, m) for m in motifs)


def afficher_corrections(analyse):
    resultat, originaux = analyse["resultat"], analyse["originaux"]

    perdus = non_recuperables(resultat.etapes, originaux, analyse["archive"])
    nouveaux = {
        n: c for n, c in contenus_crees(resultat.etapes, originaux).items()
        if n not in perdus
    }
    if perdus:
        st.warning(
            "Correction incomplète. Fichiers non récupérables : " + ", ".join(perdus)
        )
    fichiers = {**resultat.code_corrige, **nouveaux}
    if not fichiers:
        st.info("Aucun fichier à télécharger.")
        return

    vue = st.session_state.get("opt_vue", "Différences")
    bases = [Path(n).name.lower() for n in fichiers]
    for nom, corrige in fichiers.items():
        # Même nom dans deux dossiers : on garde le chemin pour les distinguer.
        repete = bases.count(Path(nom).name.lower()) > 1
        nom_telecharge = nom.replace("/", "__") if repete else Path(nom).name
        langage = langage_de(nom)
        coloration = langage.nom.lower() if langage else None
        type_mime = MIMES_LANGAGES.get(langage.nom, "text/plain") if langage else "text/plain"
        st.markdown(f"**{nom}**" + (" (nouveau fichier)" if nom in nouveaux else ""))
        if est_un_test(nom):
            st.warning(
                "Test écrit ou modifié par l'agent. Vérifie qu'il contrôle "
                "vraiment le comportement attendu."
            )
        if vue == "Fichier complet" or nom in nouveaux:
            st.code(corrige, language=coloration)
        else:
            diff = construire_diff(originaux.get(nom, ""), corrige, nom)
            st.code(diff or "Seule la fin du fichier diffère.", language="diff")
            with st.expander("Voir le fichier corrigé en entier"):
                st.code(corrige, language=coloration)
        st.download_button(
            f"Télécharger {nom if repete else Path(nom).name}",
            data=corrige.encode("utf-8"),
            file_name=nom_telecharge,
            mime=type_mime,
            key=f"download-{nom}",
        )

    if perdus or analyse["simulation"]:
        pass  # aucun ZIP : il serait incomplet ou ne concernerait pas tes fichiers
    elif analyse["archive"] is not None:
        projet = construire_archive(analyse["archive"], fichiers)
        if projet is None:
            st.warning(
                "ZIP complet indisponible : projet trop gros, illisible, ou noms en "
                "conflit ou invalides sous Windows. "
                "Télécharge les fichiers un par un."
            )
        else:
            st.download_button(
                "Télécharger le projet corrigé",
                data=projet,
                file_name="projet-corrige.zip",
                mime="application/zip",
                type="primary",
            )
            st.caption("Le ZIP exclut les fichiers .env, les dépendances et les caches.")
    elif nouveaux:
        complet = construire_zip({**originaux, **fichiers})
        if complet is None:
            st.warning("ZIP indisponible : un nom est refusé ou invalide sous Windows.")
        else:
            st.download_button(
                "Télécharger la correction complète",
                data=complet,
                file_name="correction-complete.zip",
                mime="application/zip",
                type="primary",
            )
    st.caption("Rien n'est appliqué à tes fichiers : relis avant de remplacer.")


def afficher_resultat(analyse):
    """Bandeau de statut, chiffres clés, puis trois onglets."""
    resultat = analyse["resultat"]
    code, titre, detail = evaluer(resultat, analyse["originaux"], analyse["archive"])
    nb_tests = sum(1 for e in resultat.etapes if e.outil == "lancer_tests")

    st.header("Résultat de l'analyse")
    st.caption(f"Projet analysé : {analyse['nom']}")
    if analyse["simulation"]:
        if resultat.etapes:
            st.success(
                "Exemple de démonstration chargé. Tes fichiers n'ont pas été "
                "analysés et aucun test n'a été exécuté."
            )
        else:
            st.error("Pas d'exemple de démonstration pour ce langage.")
    elif code == "valide":
        st.success(detail)
    elif code == "echec":
        st.error(detail)
    else:
        st.warning(detail)

    derniers = [e.sortie for e in resultat.etapes if e.outil == "lancer_tests"]
    if derniers and code != "valide" and not analyse["simulation"]:
        for conseil in diagnostic_tests(derniers[-1]):
            st.info(conseil)
    if analyse["langage"] and analyse["archive"] is not None:
        st.caption(f"Les tests couvrent uniquement {analyse['langage']}.")

    col_statut, col_fichiers, col_tests = st.columns(3)
    col_statut.metric("Statut", "Simulé" if analyse["simulation"] else titre)
    col_fichiers.metric("Fichiers modifiés", len(resultat.code_corrige))
    col_tests.metric("Exécutions de tests", nb_tests)

    onglet_resume, onglet_correction, onglet_deroule = st.tabs(
        ["Explication", "Correction", "Déroulé de l'agent"]
    )
    with onglet_resume:
        st.write(resultat.explication or "Aucune explication fournie.")
    with onglet_correction:
        afficher_corrections(analyse)
    with onglet_deroule:
        if not resultat.etapes:
            st.info("Aucune étape enregistrée.")
        for numero, etape in enumerate(resultat.etapes, start=1):
            afficher_etape(numero, etape)


# ---------------------------------------------------------------------------
# 5. PROGRAMME PRINCIPAL
# ---------------------------------------------------------------------------
st.markdown(STYLE_CSS, unsafe_allow_html=True)
mode, emplacement_fichier, emplacement_resume = afficher_barre_laterale()
st.markdown(construire_en_tete(), unsafe_allow_html=True)

if mode == MODE_UML:
    afficher_infos_fichier(emplacement_fichier)
    afficher_generation_diagramme(emplacement_resume)
    st.stop()

# st.session_state = la mémoire de l'application. Streamlit relance tout
# app.py à chaque clic ; sans cette mémoire, le résultat disparaîtrait.
st.session_state.setdefault("empreinte", None)  # signature du dépôt
st.session_state.setdefault("analyse", None)    # dernière analyse

fichier = st.file_uploader(
    "Dépose un projet ZIP ou un fichier de code",
    type=EXTENSIONS_ACCEPTEES,
    key=f"envoi-{st.session_state.get('cle_envoi', 0)}",
    help=(
        f"ZIP de {TAILLE_MAX_ARCHIVE // 1_000_000} Mo maximum, ou un fichier de "
        f"code seul de {TAILLE_MAX_FICHIER // 1000} Ko maximum."
    ),
)

if fichier is None:
    afficher_infos_fichier(emplacement_fichier)
    st.info("Dépose un projet ZIP ou un fichier de code à analyser.")
    # Le résultat survit à un passage par le mode UML.
    if st.session_state["analyse"] is not None:
        st.divider()
        afficher_resultat(st.session_state["analyse"])
    st.stop()

octets = fichier.getvalue()
est_projet = fichier.name.lower().endswith(".zip")

# Empreinte (SHA-256) : nom, contenu et langage choisi. Tout changement efface
# l'ancien résultat, y compris si le nouveau dépôt est invalide.
empreinte = hashlib.sha256(
    "\0".join(
        [fichier.name, str(st.session_state.get("opt_langage_zip")) if est_projet else ""]
    ).encode("utf-8") + b"\0" + octets
).hexdigest()
if empreinte != st.session_state["empreinte"]:
    st.session_state["empreinte"] = empreinte
    st.session_state["analyse"] = None
    afficher_resume_analyse(emplacement_resume)

if len(octets) > TAILLE_MAX_OCTETS:
    st.error(
        f"Cet envoi fait {len(octets) / 1_000_000:.1f} Mo, la limite est de "
        f"{TAILLE_MAX_OCTETS / 1_000_000:.0f} Mo. Dépose un fichier plus petit."
    )
    st.stop()

ignores = []
doublons = []
if est_projet:
    try:
        originaux = Espace.depuis_archive(octets).fichiers
        with zipfile.ZipFile(io.BytesIO(octets)) as archive:
            ignores = [
                e.filename for e in archive.infolist()
                if not e.is_dir()
                and PurePosixPath(e.filename.replace("\\", "/")).as_posix()
                not in originaux
            ]
            vus = set()
            for e in archive.infolist():
                if e.is_dir():
                    continue
                cle = PurePosixPath(e.filename.replace("\\", "/")).as_posix().lower()
                if cle in vus:
                    doublons.append(e.filename)
                vus.add(cle)
    except ValueError as erreur_archive:  # messages clairs de agent/espace.py
        st.error(f"Impossible de lire ce projet ZIP : {erreur_archive}")
        st.stop()
    except (zipfile.BadZipFile, zlib.error, NotImplementedError, RuntimeError, OSError):
        st.error(
            "Archive invalide : elle est corrompue, protégée par mot de passe ou "
            "utilise une compression non prise en charge."
        )
        st.stop()
    langages = sorted(
        {detecter_langage(n) for n in originaux
         if Path(n).suffix.lower() in EXTENSIONS_CODE},
        key=lambda l: l.nom,
    )
else:
    try:
        langages = [detecter_langage(fichier.name)]
    except ValueError as erreur_langage:
        st.error(str(erreur_langage))
        st.stop()
    if len(octets) > TAILLE_MAX_FICHIER:
        st.error(f"Ce fichier dépasse la limite de {TAILLE_MAX_FICHIER // 1000} Ko.")
        st.stop()
    contenu, erreur = decoder_fichier(octets)
    if erreur:
        st.error(erreur)
        st.stop()
    if contenu.strip() == "":
        st.warning("Ce fichier est vide : il n'y a aucun code à analyser.")
        st.stop()
    originaux = {Path(fichier.name).name: contenu}

taille_projet = sum(len(texte.encode("utf-8")) for texte in originaux.values())
afficher_infos_fichier(emplacement_fichier, fichier.name, len(originaux), taille_projet)

tests_par_langage = {"pytest": "tests avec pytest", "node": "tests avec node:test",
                     "aucun": "sans exécution des tests"}
st.markdown(
    "**Langages détectés :** "
    + ", ".join(f"{l.nom} ({tests_par_langage[l.testeur]})" for l in langages)
)

if doublons:
    st.warning(
        "Chemins en double dans le ZIP (une seule version sera utilisée) : "
        + ", ".join(doublons[:10])
    )

if est_projet:
    with st.expander(f"Fichiers lus par l'agent ({len(originaux)})"):
        st.code("\n".join(sorted(originaux)), language=None)
    hors_utf8 = [
        n for n in ignores
        if Path(n).suffix.lower() in EXTENSIONS_CODE
        and not any(p.lower() in DOSSIERS_EXCLUS_EXPORT | {"vendor", "build", "dist", "target", "coverage"}
                    for p in PurePosixPath(n).parts)
    ]
    if hors_utf8:
        st.warning(
            "Code non lu (encodage non UTF-8 ou chemin refusé) : "
            + ", ".join(hors_utf8[:10])
        )
    if ignores:
        with st.expander(f"Fichiers non lus par l'agent ({len(ignores)})"):
            st.code("\n".join(ignores[:200]), language=None)

if st.session_state.get("opt_apercu", False):
    nom_apercu = (
        st.selectbox("Fichier à afficher", sorted(originaux))
        if est_projet else next(iter(originaux))
    )
    with st.expander("Voir le code déposé"):
        langage_apercu = (
            detecter_langage(nom_apercu).nom.lower()
            if Path(nom_apercu).suffix.lower() in EXTENSIONS_CODE else None
        )
        st.code(originaux[nom_apercu], language=langage_apercu)

if (
    not MODE_SIMULATION
    and any(l.testeur != "aucun" for l in langages)
    and shutil.which("docker") is None
):
    st.warning(
        "Docker est introuvable : l'agent pourra proposer une correction, mais "
        "elle ne sera pas vérifiée par des tests."
    )

if st.button(
    "Analyser le fichier",
    key="analyser_fichier",
    type="primary",
    width="stretch",
):
    st.session_state["analyse"] = None
    etapes_recues = []
    direct = st.session_state.get("opt_direct", True)

    def suivre(etape):
        etapes_recues.append(etape)
        if direct:
            afficher_etape_en_direct(etape)

    echec = None
    with st.status("L'agent analyse ton code...", expanded=True) as statut:
        st.write("Préparation d'une copie du projet...")
        try:
            resultat, avant = analyser(fichier.name, originaux, rappel=suivre)
            langage = None if MODE_SIMULATION else langage_choisi(fichier.name)
            st.session_state["analyse"] = {
                "resultat": resultat,
                "originaux": avant,
                "nom": fichier.name,
                "archive": octets if est_projet else None,
                "langage": langage.nom if langage else None,
                "simulation": MODE_SIMULATION,
            }
            statut.update(label="Analyse terminée", state="complete", expanded=False)
        except Exception as erreur_agent:  # jamais de trace brute à l'écran
            echec = message_erreur(erreur_agent)
            statut.update(label="L'analyse a échoué", state="error")
    if echec:
        st.error(echec)
        if etapes_recues:
            st.caption("Étapes réalisées avant l'arrêt (aucune correction conservée) :")
            for numero, etape in enumerate(etapes_recues, start=1):
                afficher_etape(numero, etape)
    afficher_resume_analyse(emplacement_resume)

if st.session_state["analyse"] is not None:
    st.divider()
    afficher_resultat(st.session_state["analyse"])
