"""BugDoc - Interface Streamlit.

Lancement : streamlit run app.py

BUGDOC_MODE_SIMULATION=true -> résultat factice, aucune IA n'est appelée.
Par défaut, l'application appelle la vraie boucle de l'agent (agent.boucle).

Le seul endroit qui change entre simulation et agent réel est la fonction
analyser(). Tout le reste de l'interface (affichage, mémoire, boutons)
reste identique.
"""

import difflib
import hashlib
import io
import os
import time
import zipfile
from collections.abc import Callable
from pathlib import Path

import streamlit as st

from agent.espace import Espace, TAILLE_MAX_ARCHIVE
from agent.langages import REGISTRE_LANGAGES, detecter_langage
from agent.modeles import Etape, Resultat

try:
    from agent.boucle import corriger_code
    ERREUR_IMPORT = None
except ValueError:  # le client Gemini refuse de démarrer sans clé API
    corriger_code = None
    ERREUR_IMPORT = (
        "La clé API Gemini est introuvable. Vérifie que le fichier .env existe "
        "à la racine du projet et contient GEMINI_API_KEY."
    )

# ---------------------------------------------------------------------------
# 1. RÉGLAGES
# ---------------------------------------------------------------------------
MODE_SIMULATION = os.getenv("BUGDOC_MODE_SIMULATION", "").lower() == "true"
TAILLE_MAX_OCTETS = TAILLE_MAX_ARCHIVE
TAILLE_MAX_FICHIER = 200_000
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
# 3. STYLE (sobre : on garde le thème Streamlit défini dans config.toml)
# ---------------------------------------------------------------------------
STYLE = """
<style>
#MainMenu, footer { visibility: hidden; }
.block-container { padding-top: 2.2rem; max-width: 860px; }
.bd-titre { font-size: clamp(3rem, 9vw, 4.8rem); font-weight: 800;
            letter-spacing: -0.03em; margin: 0; line-height: 1.05; }
.bd-sous-titre { color: #5b6574; font-size: 1.25rem; margin: 0.5rem 0 2rem 0;
                 max-width: 40rem; }
</style>
<p class="bd-titre">BugDoc AI</p>
<p class="bd-sous-titre">Un agent qui trouve les bugs de ton code Python ou JavaScript,
les corrige et le prouve par des tests.</p>
"""

st.set_page_config(
    page_title="BugDoc AI - Agent de correction de bugs Python et JavaScript",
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
            "1. Tu déposes un projet ZIP ou un fichier Python/JavaScript.\n"
            "2. L'agent lit le code, les tests et le contexte du projet.\n"
            "3. Il corrige, puis relance les tests pour vérifier.\n"
            "4. Tu relis la correction et tu décides de la garder."
        )
        st.divider()
        if MODE_SIMULATION:
            st.warning("Mode simulation : le résultat affiché est un exemple.")
        else:
            st.success("Mode agent : l'analyse est réalisée par l'IA.")
        st.caption("Tes fichiers ne sont jamais modifiés : l'agent travaille sur une copie.")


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


def analyser(
    nom: str,
    fichiers: dict[str, str],
    rappel: Callable[[Etape], None] | None = None,
) -> tuple[Resultat, dict[str, str]]:
    """Lance l'analyse. Retourne le résultat et la copie originale du projet.

    >>> POINT D INTÉGRATION <<<
    En simulation, on renvoie un exemple. Sinon, on appelle la boucle sur tous
    les fichiers sélectionnés.
    """
    if MODE_SIMULATION:
        premier_code = next(
            (
                chemin
                for chemin in fichiers
                if Path(chemin).suffix.lower()
                in (".py", ".js", ".mjs", ".cjs")
            ),
            nom,
        )
        langage = detecter_langage(premier_code)
        resultat_factice, _ = RESULTATS_FACTICES[langage.nom]
        for etape in resultat_factice.etapes:
            time.sleep(0.6)  # simule le temps de travail de l'agent
            if rappel is not None:
                rappel(etape)
        return resultat_factice, fichiers

    langage = None if nom.lower().endswith(".zip") else detecter_langage(nom)
    if corriger_code is None:
        raise RuntimeError(
            ERREUR_IMPORT or "L'agent est indisponible pour l'analyse réelle."
        )
    return corriger_code(fichiers, rappel=rappel, langage=langage), fichiers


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


def construire_archive(fichiers):
    """Crée une archive ZIP en mémoire à partir des fichiers du projet."""
    sortie = io.BytesIO()
    with zipfile.ZipFile(sortie, "w", zipfile.ZIP_DEFLATED) as archive:
        for nom, contenu in sorted(fichiers.items()):
            archive.writestr(nom, contenu.encode("utf-8"))
    return sortie.getvalue()


def afficher_resultat(resultat, originaux, nom_fichier):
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
        if not resultat.code_corrige:
            st.info("L'agent n'a proposé aucune modification.")
        else:
            for nom_corrige, corrige in resultat.code_corrige.items():
                st.caption(f"Modifications proposées dans {nom_corrige}")
                diff = construire_diff(
                    originaux.get(nom_corrige, ""), corrige, nom_corrige
                )
                st.code(diff or "Aucune différence.", language="diff")
                with st.expander(f"Voir {nom_corrige} en entier"):
                    langage = detecter_langage(nom_corrige)
                    st.code(corrige, language=langage.nom.lower())
                st.download_button(
                    f"Télécharger {Path(nom_corrige).name}",
                    data=corrige,
                    file_name=Path(nom_corrige).name,
                    mime=(
                        "text/x-python"
                        if detecter_langage(nom_corrige).nom == "Python"
                        else "text/javascript"
                    ),
                    key=f"download-{nom_corrige}",
                )
            if nom_fichier.lower().endswith(".zip"):
                projet_corrige = dict(originaux)
                projet_corrige.update(resultat.code_corrige)
                st.download_button(
                    "Télécharger le projet corrigé",
                    data=construire_archive(projet_corrige),
                    file_name="projet-corrige.zip",
                    mime="application/zip",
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

if ERREUR_IMPORT and not MODE_SIMULATION:
    st.error(ERREUR_IMPORT)
    st.stop()

# st.session_state = la mémoire de l'application. Streamlit relance tout
# app.py à chaque clic ; sans cette mémoire, le résultat disparaîtrait.
if "empreinte" not in st.session_state:
    st.session_state["empreinte"] = None  # signature du fichier déposé
if "analyse" not in st.session_state:
    st.session_state["analyse"] = None    # (resultat, original, nom)

st.subheader("Dépose ton projet ou un fichier")
fichier = st.file_uploader(
    "Archive ZIP du projet, ou fichier Python/JavaScript",
    type=EXTENSIONS_ACCEPTEES,
    help=(
        "ZIP : code Python/JavaScript, tests, configuration et documentation "
        "(200 Mo maximum). Ou un fichier de code seul."
    ),
)

if fichier is None:
    st.session_state["empreinte"] = None
    st.session_state["analyse"] = None
    st.info("Dépose un projet ZIP ou un fichier Python/JavaScript à analyser.")
    st.stop()

octets = fichier.getvalue()
if len(octets) > TAILLE_MAX_OCTETS:
    st.error(
        f"Cet envoi fait {len(octets) / 1_000_000:.1f} Mo, la limite est de "
        f"{TAILLE_MAX_OCTETS / 1_000_000:.0f} Mo. Dépose un fichier plus petit."
    )
    st.stop()

est_projet = fichier.name.lower().endswith(".zip")
if est_projet:
    try:
        originaux = Espace.depuis_archive(octets).fichiers
    except (ValueError, zipfile.BadZipFile) as erreur_archive:
        st.error(f"Impossible de lire ce projet ZIP : {erreur_archive}")
        st.stop()
    langage_fichier = None
else:
    try:
        langage_fichier = detecter_langage(fichier.name)
    except ValueError as erreur_langage:
        st.error(str(erreur_langage))
        st.stop()
    if len(octets) > TAILLE_MAX_FICHIER:
        st.error(
            f"Ce fichier dépasse la limite de "
            f"{TAILLE_MAX_FICHIER // 1000} Ko."
        )
        st.stop()
    contenu, erreur = decoder_fichier(octets)
    if erreur:
        st.error(erreur)
        st.stop()
    if contenu.strip() == "":
        st.warning("Ce fichier est vide : il n'y a aucun code à analyser.")
        st.stop()
    originaux = {Path(fichier.name).name: contenu}

# Empreinte (SHA-256) du CONTENU : si le fichier change, on efface l'ancien résultat.
empreinte = hashlib.sha256(
    fichier.name.encode("utf-8") + b"\0" + octets
).hexdigest()
if empreinte != st.session_state["empreinte"]:
    st.session_state["empreinte"] = empreinte
    st.session_state["analyse"] = None

taille_projet = sum(len(texte.encode("utf-8")) for texte in originaux.values())
col_nom, col_fichiers, col_taille = st.columns([3, 1, 1])
col_nom.markdown(f"**Envoi :** `{fichier.name}`")
col_fichiers.metric("Fichiers retenus", len(originaux))
col_taille.metric("Taille du projet", f"{taille_projet // 1000} Ko")

if est_projet:
    with st.expander("Fichiers inclus dans l'analyse"):
        st.code("\n".join(sorted(originaux)), language=None)
else:
    contenu = next(iter(originaux.values()))
    with st.expander("Voir le code déposé"):
        st.code(contenu, language=langage_fichier.nom.lower())

if st.button("Analyser le fichier", type="primary", use_container_width=True):
    with st.status("L'agent analyse ton code...", expanded=True) as statut:
        st.write("Préparation d'une copie isolée du projet...")
        try:
            resultat, originaux = analyser(
                fichier.name, originaux, rappel=afficher_etape_en_direct
            )
            st.session_state["analyse"] = (resultat, originaux, fichier.name)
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