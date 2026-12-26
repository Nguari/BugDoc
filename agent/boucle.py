"""Boucle de l'agent autonome : Gemini choisit les outils, notre code les exécute."""

import time
from collections.abc import Callable
from pathlib import Path

from google.genai import errors, types

from agent.config import MAX_ETAPES, MODELE
from agent.declarations import DECLARATIONS
from agent.espace import Espace
from agent.langages import Langage, PYTHON, REGISTRE_LANGAGES
from agent.llm import client
from agent.modeles import Etape, Resultat
from agent.prompts import construire_prompt_systeme, PROMPT_UTILISATEUR


def _config(langage: Langage = PYTHON):
    return types.GenerateContentConfig(
        system_instruction=construire_prompt_systeme(langage),
        tools=[types.Tool(function_declarations=DECLARATIONS)],
        # On pilote la boucle nous-mêmes (pour compter les étapes et les afficher).
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
    )


def _appeler_modele(messages, config):
    """Appelle Gemini ; réessaie 2 fois si le service est surchargé ou le quota atteint."""
    for essai in range(3):
        try:
            return client.models.generate_content(
                model=MODELE, contents=messages, config=config
            )
        except errors.APIError as erreur:
            if getattr(erreur, "code", None) in (429, 500, 503) and essai < 2:
                time.sleep(5 * (essai + 1))
                continue
            raise


def _executer_outil(espace, nom, args):
    """Exécute un outil. Les erreurs sont renvoyées à l'agent, qui peut s'en servir."""
    try:
        if nom == "lister_fichiers":
            return {"fichiers": espace.lister()}
        if nom == "lire_projet":
            return {"contenu": espace.lire_projet()}
        if nom == "lire_fichier":
            return {"contenu": espace.lire(args["chemin"])}
        if nom == "ecrire_fichier":
            return {"message": espace.ecrire(args["chemin"], args["contenu"])}
        if nom == "lancer_tests":
            return espace.lancer_tests()
        return {"erreur": f"Outil inconnu : {nom}"}
    except KeyError as manquant:
        return {"erreur": f"Paramètre manquant : {manquant}"}
    except Exception as erreur:  # noqa: BLE001 - on veut tout renvoyer à l'agent
        return {"erreur": str(erreur)}


def _noter(etapes, etape, rappel):
    """Enregistre une étape et la signale à l'interface (affichage en direct)."""
    etapes.append(etape)
    if rappel is not None:
        try:
            rappel(etape)
        except Exception:  # noqa: BLE001 - l'affichage ne doit jamais casser l'agent
            pass


def _texte_pour_trace(sortie):
    """Texte lisible affiché dans l'interface pour une étape."""
    if "erreur" in sortie:
        return "Erreur : " + sortie["erreur"]
    if "fichiers" in sortie:
        return "\n".join(sortie["fichiers"]) or "(aucun fichier)"
    if "contenu" in sortie:
        return sortie["contenu"]
    if "message" in sortie:
        return sortie["message"]
    if "sortie" in sortie:
        entete = "Tests réussis" if sortie["succes"] else "Tests échoués"
        return f"{entete}\n{sortie['sortie']}"
    return str(sortie)


def corriger_code(
    dossier: str | Path | dict[str, str],
    rappel: Callable[[Etape], None] | None = None,
    langage: Langage | None = PYTHON,
) -> Resultat:
    """Analyse et corrige un dossier ou un ensemble de fichiers. Retourne un Resultat.

    rappel : fonction facultative appelée avec chaque Etape dès qu'elle est faite
    (sert à afficher la progression en direct dans l'interface).

    Le succès est décidé par les TESTS (dernier lancer_tests), pas par ce que
    l'agent affirme.
    """
    espace = (
        Espace(dossier, langage=langage)
        if isinstance(dossier, dict)
        else Espace.depuis_dossier(dossier, langage=langage)
    )
    langages = (
        (langage,)
        if langage is not None
        else tuple(REGISTRE_LANGAGES.values())
    )
    extensions_code = {
        extension for courant in langages for extension in courant.extensions
    }
    if not any(
        Path(nom).suffix.lower() in extensions_code
        for nom in espace.fichiers
    ):
        noms_langages = [courant.nom for courant in REGISTRE_LANGAGES.values()]
        tous_les_langages = (
            ", ".join(noms_langages[:-1]) + " et " + noms_langages[-1]
        )
        nom_langage = langage.nom if langage is not None else tous_les_langages
        return Resultat(
            False, f"Aucun fichier {nom_langage} trouvé dans ce projet."
        )

    originaux = dict(espace.fichiers)
    config = _config(langage)
    messages = [types.Content(role="user", parts=[types.Part(text=PROMPT_UTILISATEUR)])]
    etapes = []
    explication = ""
    tests_ok = False
    termine = False
    texte_libre = ""

    for _ in range(MAX_ETAPES):
        reponse = _appeler_modele(messages, config)
        if not reponse.candidates or reponse.candidates[0].content is None:
            explication = "Le modèle n'a pas renvoyé de réponse exploitable."
            break

        contenu = reponse.candidates[0].content
        messages.append(contenu)  # on garde le tour complet (nécessaire pour Gemini 3)
        parties = contenu.parts or []
        appels = [p.function_call for p in parties if p.function_call]

        if not appels:  # l'agent répond par du texte sans appeler terminer
            texte_libre = "".join(p.text for p in parties if p.text)
            break

        retours = []
        for appel in appels:
            args = dict(appel.args or {})
            if appel.name == "terminer":
                explication = str(args.get("explication", ""))
                _noter(etapes, Etape("terminer", args, explication), rappel)
                termine = True
                continue
            sortie = _executer_outil(espace, appel.name, args)
            if appel.name == "lancer_tests" and "succes" in sortie:
                tests_ok = sortie["succes"]
            _noter(etapes, Etape(appel.name, args, _texte_pour_trace(sortie)), rappel)
            retours.append(types.Part.from_function_response(
                name=appel.name, response={"result": sortie}, id=appel.id))

        if termine:
            break
        messages.append(types.Content(role="user", parts=retours))
    else:
        explication = (f"L'agent a atteint la limite de {MAX_ETAPES} étapes "
                       "sans conclure.")

    if not explication:
        explication = texte_libre or "L'agent n'a pas fourni d'explication."

    # Seuls les fichiers de l'étudiant qui ont changé sont proposés comme correction.
    code_corrige = {nom: texte for nom, texte in espace.fichiers.items()
                    if nom in originaux and texte != originaux[nom]}

    return Resultat(succes=tests_ok, explication=explication,
                    code_corrige=code_corrige, etapes=etapes)