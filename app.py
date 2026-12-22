"""BugDoc - Interface Streamlit (étape 1 : maquette avec résultat factice).

Lancement : streamlit run app.py

IMPORTANT : cette version N'appelle PAS l'agent. Le résultat affiché après
le clic sur « Analyser » est une SIMULATION (constante RESULTAT_FACTICE).
Aucune IA (Gemini ou autre) n'analyse le fichier déposé.
"""

import hashlib

import streamlit as st

# ---------------------------------------------------------------------------
# 1. DONNÉES FACTICES (à remplacer lundi par le vrai résultat de l'agent)
# ---------------------------------------------------------------------------
# Les clés de ce dictionnaire (bug, ligne, explication...) sont celles de
# l'interface. Lundi, quand Alioune aura confirmé le format réel du résultat
# de l'agent, on adaptera soit ce dictionnaire, soit l'affichage.
RESULTAT_FACTICE = {
    "bug": "La fonction renvoie le premier élément au lieu du maximum.",
    "ligne": "Ligne 4 : if x < maximum:",
    "explication": (
        "Le signe de comparaison est inversé. Avec « < », le programme "
        "garde toujours le plus petit élément rencontré. Il faut utiliser "
        "« > » pour garder le plus grand."
    ),
    "code_corrige": (
        "def maximum(liste):\n"
        "    maximum = liste[0]\n"
        "    for x in liste:\n"
        "        if x > maximum:\n"
        "            maximum = x\n"
        "    return maximum\n"
    ),
    "tests": "1 test échoué avant la correction, 1 test réussi après.",
}

# Un peu de style pour l'en-tête (le reste utilise le style par défaut).
STYLE_ENTETE = """
<style>
.bd-entete {
    background: #1f2a44;
    padding: 1.6rem 1.8rem;
    border-radius: 12px;
    margin-bottom: 1.2rem;
}
.bd-entete h1 { color: #ffffff; margin: 0; padding: 0; }
.bd-entete p  { color: #c9d1e3; margin: 0.4rem 0 0 0; font-size: 1.05rem; }
</style>
<div class="bd-entete">
    <h1>🐞 BugDoc IA</h1>
    <p>L'agent IA qui trouve les bugs, les corrige et le prouve par les tests.</p>
</div>
"""


# ---------------------------------------------------------------------------
# 2. CONFIGURATION DE LA PAGE
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="BugDoc - Agent de correction de bugs",
    page_icon="🐞",
    layout="centered",
)


# ---------------------------------------------------------------------------
# 3. FONCTIONS (une fonction = un rôle précis)
# ---------------------------------------------------------------------------
def afficher_entete():
    """En-tête avec le nom BugDoc et l'objectif de l'application."""
    st.markdown(STYLE_ENTETE, unsafe_allow_html=True)
    st.markdown(
        "**Comment ça marche :** 1) tu déposes un fichier Python, "
        "2) BugDoc cherche les bugs, 3) il propose une correction, "
        "4) il la vérifie avec des tests. Rien n'est appliqué sans ta validation."
    )


def decoder_fichier(donnees_fichier):
    """Transforme les octets du fichier en texte.

    Retourne un couple (contenu, erreur) :
    - si tout va bien : (texte, None)
    - sinon           : (None, message d'erreur clair)
    """
    try:
        # « utf-8-sig » accepte aussi les fichiers enregistrés avec un BOM
        # (fréquent sous Windows) en plus de l'UTF-8 normal.
        return donnees_fichier.decode("utf-8-sig"), None
    except UnicodeDecodeError:
        return None, (
            "Ce fichier ne peut pas être lu : il doit être un fichier texte "
            "encodé en UTF-8. Réenregistre-le en UTF-8 dans ton éditeur "
            "(VS Code : barre du bas > Encodage > Enregistrer avec encodage)."
        )


def afficher_infos_fichier(nom, texte_contenu, taille_octets):
    """Nom, nombre de lignes et taille du fichier importé."""
    colonne_nom, colonne_lignes, colonne_taille = st.columns([3, 1, 1])
    colonne_nom.markdown(f"**Fichier importé :** `{nom}`")
    colonne_lignes.metric("Lignes", len(texte_contenu.splitlines()))
    colonne_taille.metric("Taille", f"{len(taille_octets)} o")


def obtenir_resultat_simule(_code_source) -> dict[str, str]:
    """Retourne le résultat SIMULÉ de l'analyse.

    >>> POINT D'INTÉGRATION DE LUNDI <<<
    C'est le SEUL endroit à modifier pour brancher la vraie boucle de
    l'agent : on remplacera le contenu de cette fonction par l'appel fourni
    par Alioune, une fois sa signature confirmée. Le reste de l'interface
    (affichage, mémorisation, bouton) n'aura pas besoin de changer.
    Pour l'instant, le contenu du fichier n'est pas utilisé.
    """
    return RESULTAT_FACTICE


def afficher_resultat(resultat, est_simulation=True):
    """Affiche le résultat dans des sections séparées."""
    st.header("Résultat de l'analyse")

    if est_simulation:
        st.warning(
            "⚠️ **Simulation** : ce résultat est factice. Aucune IA n'a "
            "analysé ton fichier. Il sert uniquement à présenter l'interface."
        )

    with st.container(border=True):
        st.subheader("🔎 Bug détecté")
        st.error(resultat["bug"])
        st.caption(resultat["ligne"])

    with st.container(border=True):
        st.subheader("💡 Explication")
        st.write(resultat["explication"])

    with st.container(border=True):
        st.subheader("✅ Correction proposée")
        st.code(resultat["code_corrige"], language="python")

    with st.container(border=True):
        st.subheader("🧪 Résultat des tests")
        st.info(resultat["tests"])


# ---------------------------------------------------------------------------
# 4. PROGRAMME PRINCIPAL
# ---------------------------------------------------------------------------
afficher_entete()

# st.session_state = la mémoire de l'application. Streamlit relance tout
# app.py à chaque clic ; sans cette mémoire, le résultat disparaîtrait.
if "empreinte" not in st.session_state:
    st.session_state["empreinte"] = None  # identifiant du contenu du fichier
if "resultat" not in st.session_state:
    st.session_state["resultat"] = None  # résultat de la dernière analyse

st.divider()
st.header("1. Dépose ton fichier")
fichier = st.file_uploader(
    "Choisis ou glisse un fichier Python (.py)",
    type="py",
    help="Le fichier doit être un fichier texte Python encodé en UTF-8.",
)

# Aucun fichier : on efface la mémoire, on affiche une consigne et on s'arrête.
if fichier is None:
    st.session_state["empreinte"] = None
    st.session_state["resultat"] = None
    st.info("Dépose un fichier .py pour commencer.")
    st.stop()

# Un fichier est présent. On calcule son « empreinte » (SHA-256) : c'est une
# signature de son CONTENU. Deux fichiers au même nom mais au contenu différent
# ont des empreintes différentes, donc on détecte bien le nouveau dépôt.
octets = fichier.getvalue()
empreinte = hashlib.sha256(octets).hexdigest()

if empreinte != st.session_state["empreinte"]:
    st.session_state["empreinte"] = empreinte
    st.session_state["resultat"] = None  # on efface l'ancien résultat

# Lecture du fichier avec messages d'erreur clairs.
contenu, erreur = decoder_fichier(octets)

if erreur:
    st.error(erreur)
    st.stop()

# Fichier vide (ou contenant seulement des espaces / sauts de ligne).
if contenu.strip() == "":
    st.warning("Ce fichier est vide : il n'y a aucun code à analyser.")
    st.stop()

# Affichage du fichier.
afficher_infos_fichier(fichier.name, contenu, octets)
with st.expander("Voir le code importé", expanded=True):
    st.code(contenu, language="python")

# Bouton d'analyse.
st.header("2. Lance l'analyse")
if st.button("🔍 Analyser", type="primary", use_container_width=True):
    st.session_state["resultat"] = obtenir_resultat_simule(contenu)

# Affichage du résultat s'il existe.
if st.session_state["resultat"] is not None:
    st.divider()
    afficher_resultat(st.session_state["resultat"], est_simulation=True)
