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
import html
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
from agent.uml import LIMITE_DESCRIPTION, TYPES, generer_diagramme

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
        '<div class="bd-sous-titre">Corrige ton code et prouve-le par des tests, '
        "ou modélise ton système en diagramme UML.</div>"
        "</div>"
    )


MARQUE_HTML = (
    '<div class="bd-marque"><span class="bd-marque-logo">🐞</span>'
    '<div><div class="bd-marque-nom">BugDoc AI</div>'
    '<div class="bd-marque-leg">Agent de correction de bugs</div></div></div>'
)

st.set_page_config(
    page_title="BugDoc AI - Agent de correction de bugs",
    page_icon="🐞",
    layout="centered",
    initial_sidebar_state="expanded",
)


# ---------------------------------------------------------------------------
# 4. FONCTIONS (une fonction = un rôle précis)
# ---------------------------------------------------------------------------
def reinitialiser():
    """Efface l'analyse en cours et vide la zone de dépôt (nouvelle clé d'envoi)."""
    st.session_state["analyse"] = None
    st.session_state["empreinte"] = None
    st.session_state["cle_envoi"] = st.session_state.get("cle_envoi", 0) + 1


def afficher_resume_analyse(emplacement):
    """Résumé de la dernière analyse, affiché dans la barre latérale."""
    analyse = st.session_state.get("analyse")
    with emplacement.container():
        st.markdown('<div class="bd-section">Dernière analyse</div>', unsafe_allow_html=True)
        if analyse is None:
            st.caption("Aucune analyse pour le moment.")
            return
        resultat, _, nom = analyse
        nb_tests = sum(1 for e in resultat.etapes if e.outil == "lancer_tests")
        st.markdown(
            ("✅ **Corrigé**" if resultat.succes else "❌ **Non corrigé**")
            + f"  \n`{Path(nom).name}`"
            + f"  \n{len(resultat.etapes)} étapes · {nb_tests} exécutions de tests"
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
            st.success("Mode agent : l'analyse est réalisée par l'IA.")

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
                "- Les tests décident du succès, pas l'IA\n"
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
        extensions_simulation = tuple(
            extension
            for cle in ("python", "javascript")
            for extension in REGISTRE_LANGAGES[cle].extensions
        )
        premier_code = (
            next(
                (
                    chemin
                    for chemin in fichiers
                    if Path(chemin).suffix.lower() in extensions_simulation
                ),
                None,
            )
            if nom.lower().endswith(".zip")
            else nom
        )
        if (
            premier_code is None
            or detecter_langage(premier_code).nom not in RESULTATS_FACTICES
        ):
            return Resultat(
                succes=False,
                explication=(
                    "Le mode simulation ne propose des exemples que pour "
                    "Python et JavaScript. Aucun test n'a été exécuté."
                ),
            ), fichiers
        langage = detecter_langage(premier_code)
        resultat_factice, _ = RESULTATS_FACTICES[langage.nom]
        for etape in resultat_factice.etapes:
            time.sleep(0.6)  # simule le temps de travail de l'agent
            if rappel is not None:
                rappel(etape)
        return resultat_factice, fichiers

    if nom.lower().endswith(".zip"):
        choix = st.session_state.get("opt_langage_zip", "Automatique")
        langage = next(
            (l for l in REGISTRE_LANGAGES.values() if l.nom == choix), None
        )
    else:
        langage = detecter_langage(nom)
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


def construire_archive(fichiers):
    """Crée une archive ZIP en mémoire à partir des fichiers du projet."""
    sortie = io.BytesIO()
    with zipfile.ZipFile(sortie, "w", zipfile.ZIP_DEFLATED) as archive:
        for nom, contenu in sorted(fichiers.items()):
            archive.writestr(nom, contenu.encode("utf-8"))
    return sortie.getvalue()


def afficher_resultat(resultat, originaux, nom_fichier):
    """Affiche le résultat : un bandeau de statut, puis trois onglets."""
    nb_tests = sum(1 for e in resultat.etapes if e.outil == "lancer_tests")

    st.header("Résultat de l'analyse")
    if resultat.succes:
        st.success("Les tests passent avec la correction proposée.")
    else:
        st.error(
            "L'agent n'a pas réussi à corriger ce code. Consulte le déroulé "
            "pour voir où il s'est arrêté."
        )
    st.caption(
        f"{len(resultat.etapes)} étapes de l'agent · {nb_tests} exécutions de tests"
    )

    onglet_resume, onglet_correction, onglet_deroule = st.tabs(
        ["Explication", "Correction", "Déroulé de l'agent"]
    )

    with onglet_resume:
        st.write(resultat.explication or "Aucune explication fournie.")

    with onglet_correction:
        vue = st.session_state.get("opt_vue", "Différences")
        if not resultat.code_corrige:
            st.info("L'agent n'a proposé aucune modification.")
        else:
            for nom_corrige, corrige in resultat.code_corrige.items():
                st.caption(f"Modifications proposées dans {nom_corrige}")
                if vue == "Fichier complet":
                    langage = detecter_langage(nom_corrige)
                    st.code(corrige, language=langage.nom.lower())
                else:
                    diff = construire_diff(
                        originaux.get(nom_corrige, ""), corrige, nom_corrige
                    )
                    st.code(diff or "Aucune différence.", language="diff")
                st.download_button(
                    f"Télécharger {Path(nom_corrige).name}",
                    data=corrige,
                    file_name=Path(nom_corrige).name,
                    mime=MIMES_LANGAGES.get(
                        detecter_langage(nom_corrige).nom, "text/plain"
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
st.markdown(STYLE_CSS, unsafe_allow_html=True)
mode, emplacement_fichier, emplacement_resume = afficher_barre_laterale()
st.markdown(construire_en_tete(), unsafe_allow_html=True)

if ERREUR_IMPORT and not MODE_SIMULATION:
    st.error(ERREUR_IMPORT)
    st.stop()

if mode == MODE_UML:
    afficher_infos_fichier(emplacement_fichier)
    afficher_generation_diagramme(emplacement_resume)
    st.stop()

# st.session_state = la mémoire de l'application. Streamlit relance tout
# app.py à chaque clic ; sans cette mémoire, le résultat disparaîtrait.
if "empreinte" not in st.session_state:
    st.session_state["empreinte"] = None  # signature du fichier déposé
if "analyse" not in st.session_state:
    st.session_state["analyse"] = None    # (resultat, original, nom)

fichier = st.file_uploader(
    "Dépose un projet ZIP ou un fichier de code",
    type=EXTENSIONS_ACCEPTEES,
    key=f"envoi-{st.session_state.get('cle_envoi', 0)}",
    help=(
        "ZIP : code Python, JavaScript, Java ou PHP, tests, configuration et "
        "documentation (200 Mo maximum). Ou un fichier de code seul."
    ),
)

if fichier is None:
    st.session_state["empreinte"] = None
    st.session_state["analyse"] = None
    afficher_infos_fichier(emplacement_fichier)
    afficher_resume_analyse(emplacement_resume)
    st.info("Dépose un projet ZIP ou un fichier de code à analyser.")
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
    afficher_resume_analyse(emplacement_resume)

taille_projet = sum(len(texte.encode("utf-8")) for texte in originaux.values())
afficher_infos_fichier(emplacement_fichier, fichier.name, len(originaux), taille_projet)

if st.session_state.get("opt_apercu", False):
    if est_projet:
        with st.expander("Fichiers inclus dans l'analyse"):
            st.code("\n".join(sorted(originaux)), language=None)
    else:
        contenu = next(iter(originaux.values()))
        with st.expander("Voir le code déposé"):
            st.code(contenu, language=langage_fichier.nom.lower())

if st.button(
    "Analyser le fichier",
    key="analyser_fichier",
    type="primary",
    width="stretch",
):
    with st.status("L'agent analyse ton code...", expanded=True) as statut:
        st.write("Préparation d'une copie isolée du projet...")
        try:
            resultat, originaux = analyser(
                fichier.name,
                originaux,
                rappel=(
                    afficher_etape_en_direct
                    if st.session_state.get("opt_direct", True)
                    else None
                ),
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
    afficher_resume_analyse(emplacement_resume)

if st.session_state["analyse"] is not None:
    st.divider()
    afficher_resultat(*st.session_state["analyse"])