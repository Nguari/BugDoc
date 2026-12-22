"""BugDoc - Interface Streamlit.

Lancement : streamlit run app.py

MODE_SIMULATION = True  -> résultat factice, aucune IA n'est appelée.
MODE_SIMULATION = False -> appelle la vraie boucle de l'agent (agent.boucle).

Le seul endroit qui change entre simulation et agent réel est la fonction
analyser(). Tout le reste de l'interface (affichage, mémoire, boutons)
reste identique.
"""

import difflib
import hashlib
import tempfile
import time
from pathlib import Path

import streamlit as st

from agent.boucle import corriger_code
from agent.modeles import Etape, Resultat

# ---------------------------------------------------------------------------
# 1. RÉGLAGES
# ---------------------------------------------------------------------------
MODE_SIMULATION = True        # passer à False quand la vraie boucle est prête
TAILLE_MAX_OCTETS = 200_000   # au-delà, on refuse le fichier (quota et lenteur)

# Noms affichés pour chaque outil de l'agent.
LIBELLES_OUTILS = {
    "lister_fichiers": "Exploration du projet",
    "lire_fichier": "Lecture d'un fichier",
    "ecrire_fichier": "Écriture d'un fichier",
    "lancer_tests": "Exécution des tests",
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
            "1 failed : assert maximum([1, 3, 2]) == 3 (résultat obtenu : 1)",
        ),
        Etape("ecrire_fichier", {"chemin": "maximum.py"}, "Fichier écrit."),
        Etape("lancer_tests", {}, "1 passed"),
    ],
)

# ---------------------------------------------------------------------------
# 3. STYLE (sobre : on garde le thème Streamlit défini dans config.toml)
# ---------------------------------------------------------------------------
STYLE = """
<style>
#MainMenu, footer { visibility: hidden; }
.block-container { padding-top: 2.2rem; max-width: 860px; }
.bd-titre { font-size: 2.2rem; font-weight: 700; letter-spacing: -0.02em;
            margin: 0; line-height: 1.15; }
.bd-sous-titre { color: #5b6574; font-size: 1.05rem; margin: 0.3rem 0 1.6rem 0; }
</style>
<p class="bd-titre">BugDoc</p>
<p class="bd-sous-titre">Un agent qui trouve les bugs de ton code Python,
les corrige et le prouve par des tests.</p>
"""

st.set_page_config(
    page_title="BugDoc - Agent de correction de bugs",
    page_icon="🐞",
    layout="centered",
    initial_sidebar_state="expanded",
)


# ---------------------------------------------------------------------------
# 4. FONCTIONS (une fonction = un rôle précis)
# ---------------------------------------------------------------------------
def afficher_barre_laterale():
    """Explications courtes et mode de fonctionnement."""
    with st.sidebar:
        st.subheader("Comment ça marche")
        st.markdown(
            "1. Tu déposes un fichier Python.\n"
            "2. L'agent lit le code et écrit des tests.\n"
            "3. Il corrige, puis relance les tests pour vérifier.\n"
            "4. Tu relis la correction et tu décides de la garder."
        )
        st.divider()
        if MODE_SIMULATION:
            st.warning("Mode simulation : le résultat affiché est un exemple.")
        else:
            st.success("Mode agent : l'analyse est réalisée par l'IA.")
        st.caption(
            "Ton fichier n'est jamais modifié : l'agent travaille sur une copie."
        )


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


def analyser(nom, contenu):
    """Lance l'analyse. Retourne (resultat, code_original).

    >>> POINT D'INTÉGRATION <<<
    En simulation, on renvoie l'exemple. Sinon, on enregistre le fichier dans
    un dossier temporaire (corriger_code attend un DOSSIER) et on appelle
    la vraie boucle de l'agent.
    """
    if MODE_SIMULATION:
        time.sleep(1.2)  # petite pause pour voir l'indicateur de progression
        return RESULTAT_FACTICE, ORIGINAL_FACTICE

    with tempfile.TemporaryDirectory() as dossier:
        (Path(dossier) / Path(nom).name).write_text(contenu, encoding="utf-8")
        return corriger_code(dossier), contenu


def choisir_fichier_corrige(resultat, nom):
    """Retourne (nom, contenu) du fichier corrigé à montrer, ou (None, None)."""
    if not resultat.code_corrige:
        return None, None
    if nom in resultat.code_corrige:
        return nom, resultat.code_corrige[nom]
    premier = next(iter(resultat.code_corrige))
    return premier, resultat.code_corrige[premier]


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


def afficher_etape(numero, etape):
    """Une étape de l'agent : ce qu'il a fait et ce qu'il a obtenu."""
    libelle = LIBELLES_OUTILS.get(etape.outil, etape.outil)
    cible = etape.arguments.get("chemin", "")
    titre = f"{numero}. {libelle}" + (f" : {cible}" if cible else "")
    with st.expander(titre):
        st.caption("Ce que l'outil a renvoyé à l'agent")
        sortie = etape.sortie
        if len(sortie) > 2000:
            sortie = sortie[:2000] + "\n[...suite coupée...]"
        st.code(sortie, language=None)


def afficher_resultat(resultat, original, nom_fichier):
    """Affiche le résultat : indicateurs, puis trois onglets."""
    nb_tests = sum(1 for e in resultat.etapes if e.outil == "lancer_tests")

    st.header("Résultat de l'analyse")
    col_statut, col_etapes, col_tests = st.columns(3)
    col_statut.metric("Statut", "Corrigé" if resultat.succes else "Non corrigé")
    col_etapes.metric("Étapes de l'agent", len(resultat.etapes))
    col_tests.metric("Exécutions de tests", nb_tests)

    if resultat.succes:
        st.success("Les tests passent avec la correction proposée.")
    else:
        st.error(
            "L'agent n'a pas réussi à corriger ce code. Consulte le déroulé "
            "pour voir où il s'est arrêté."
        )

    onglet_resume, onglet_correction, onglet_deroule = st.tabs(
        ["Explication", "Correction", "Déroulé de l'agent"]
    )

    with onglet_resume:
        st.write(resultat.explication or "Aucune explication fournie.")

    with onglet_correction:
        nom_corrige, corrige = choisir_fichier_corrige(resultat, nom_fichier)
        if corrige is None:
            st.info("L'agent n'a proposé aucune modification.")
        else:
            st.caption(f"Modifications proposées dans {nom_corrige}")
            diff = construire_diff(original, corrige, nom_corrige)
            st.code(diff or "Aucune différence.", language="diff")
            with st.expander("Voir le fichier corrigé en entier"):
                st.code(corrige, language="python")
            st.download_button(
                "Télécharger le fichier corrigé",
                data=corrige,
                file_name=nom_corrige,
                mime="text/x-python",
                type="primary",
            )
            st.caption(
                "Rien n'est appliqué sans toi : relis la correction avant de "
                "remplacer ton fichier."
            )

    with onglet_deroule:
        if not resultat.etapes:
            st.info("Aucune étape enregistrée.")
        for numero, etape in enumerate(resultat.etapes, start=1):
            afficher_etape(numero, etape)


# ---------------------------------------------------------------------------
# 5. PROGRAMME PRINCIPAL
# ---------------------------------------------------------------------------
st.markdown(STYLE, unsafe_allow_html=True)
afficher_barre_laterale()

# st.session_state = la mémoire de l'application. Streamlit relance tout
# app.py à chaque clic ; sans cette mémoire, le résultat disparaîtrait.
if "empreinte" not in st.session_state:
    st.session_state["empreinte"] = None  # signature du fichier déposé
if "analyse" not in st.session_state:
    st.session_state["analyse"] = None    # (resultat, original, nom)

st.subheader("Dépose ton fichier")
fichier = st.file_uploader(
    "Fichier Python (.py)",
    type="py",
    help="Fichier texte Python encodé en UTF-8, 200 Ko maximum.",
)

if fichier is None:
    st.session_state["empreinte"] = None
    st.session_state["analyse"] = None
    st.info("Dépose un fichier .py pour que l'agent l'analyse.")
    st.stop()

octets = fichier.getvalue()

if len(octets) > TAILLE_MAX_OCTETS:
    st.error(
        f"Ce fichier fait {len(octets) // 1000} Ko, la limite est de "
        f"{TAILLE_MAX_OCTETS // 1000} Ko. Dépose un fichier plus petit."
    )
    st.stop()

# Empreinte (SHA-256) du CONTENU : si le fichier change, on efface l'ancien résultat.
empreinte = hashlib.sha256(octets).hexdigest()
if empreinte != st.session_state["empreinte"]:
    st.session_state["empreinte"] = empreinte
    st.session_state["analyse"] = None

contenu, erreur = decoder_fichier(octets)
if erreur:
    st.error(erreur)
    st.stop()

if contenu.strip() == "":
    st.warning("Ce fichier est vide : il n'y a aucun code à analyser.")
    st.stop()

col_nom, col_lignes, col_taille = st.columns([3, 1, 1])
col_nom.markdown(f"**Fichier :** `{fichier.name}`")
col_lignes.metric("Lignes", len(contenu.splitlines()))
col_taille.metric("Taille", f"{len(octets)} o")

with st.expander("Voir le code déposé"):
    st.code(contenu, language="python")

if st.button("Analyser le fichier", type="primary", use_container_width=True):
    with st.status("L'agent analyse ton code...", expanded=True) as statut:
        st.write("Préparation d'une copie de travail...")
        try:
            resultat, original = analyser(fichier.name, contenu)
            st.session_state["analyse"] = (resultat, original, fichier.name)
            statut.update(label="Analyse terminée", state="complete", expanded=False)
        except Exception as erreur_agent:  # on n'affiche jamais une trace brute
            st.session_state["analyse"] = None
            statut.update(label="L'analyse a échoué", state="error")
            st.error(
                "L'agent n'a pas pu terminer l'analyse. Vérifie ta connexion "
                "internet et la clé dans le fichier .env, puis réessaie."
            )
            with st.expander("Détails techniques (pour l'équipe)"):
                st.code(repr(erreur_agent), language=None)

if st.session_state["analyse"] is not None:
    st.divider()
    afficher_resultat(*st.session_state["analyse"])