"""Génération de diagrammes UML (format Mermaid) à partir d'une description.

Un seul appel à Gemini : pas de boucle d'agent ici. Contrairement au code, un
diagramme n'a pas de test automatique : l'utilisateur le relit et le corrige.
"""

import re
import time
from dataclasses import dataclass

from agent.config import MODELE

LIMITE_DESCRIPTION = 2000
LIMITE_CODE = 8000

# type affiché -> (mot-clé Mermaid, consigne de syntaxe)
TYPES = {
    "Diagramme de classes": (
        "classDiagram",
        "Déclare chaque classe avec ses attributs et méthodes, un élément par ligne :\n"
        "class Livre {\n  +String titre\n  +emprunter()\n}\n"
        "Puis les relations : association `Membre \"1\" --> \"*\" Emprunt : effectue`, "
        "héritage `Animal <|-- Chien`, composition `Maison *-- Piece`, "
        "agrégation `Equipe o-- Joueur`.",
    ),
    "Diagramme de séquence": (
        "sequenceDiagram",
        "Déclare les participants (`participant Client`), puis les messages "
        "(`Client->>Serveur: demande`) et les réponses (`Serveur-->>Client: reponse`). "
        "N'utilise alt/else/end que si la description contient une condition.",
    ),
    "Diagramme d'états": (
        "stateDiagram-v2",
        "Écris l'état initial `[*] --> Attente`, les transitions "
        "`Attente --> EnCours : demarrer` et l'état final `Termine --> [*]`.",
    ),
    "Modèle de données (entité-relation)": (
        "erDiagram",
        "Déclare les entités avec un attribut par ligne (type puis nom) :\n"
        "CLIENT {\n  int id\n  string nom\n}\n"
        "Puis les relations : `CLIENT ||--o{ COMMANDE : passe`.",
    ),
}

PROMPT_SYSTEME_UML = """Tu transformes la description d'un système en diagramme UML au format Mermaid.

Règles :
- Réponds UNIQUEMENT avec le code Mermaid, sans explication et sans balises de code.
- Le diagramme commence par le mot-clé : {mot_cle}.
- Les libellés sont en français, mais les identifiants (classes, entités, états, \
participants) n'ont ni accents ni espaces.
- N'invente pas de fonctionnalités absentes de la description. Si une information \
manque, fais l'hypothèse la plus simple.
- Reste lisible : entre 3 et 12 éléments principaux.

Syntaxe attendue :
{consigne}"""


@dataclass
class ResultatUML:
    succes: bool
    type_diagramme: str
    code: str = ""
    erreur: str = ""


def nettoyer_code(texte, mot_cle):
    """Retire les balises ``` éventuelles et vérifie le mot-clé du diagramme."""
    code = (texte or "").strip()
    bloc = re.search(r"```(?:mermaid)?[ \t]*\n(.*?)```", code, re.S)
    if bloc:
        code = bloc.group(1).strip()
    premiere = next((l.strip() for l in code.splitlines() if l.strip()), "")
    if not premiere.startswith(mot_cle):
        raise ValueError(f"Le modèle n'a pas renvoyé un diagramme {mot_cle}.")
    if len(code) > LIMITE_CODE:
        raise ValueError("Le diagramme obtenu est trop long. Simplifie la description.")
    return code


def _appeler(client, contenu, systeme):
    """Appelle Gemini ; réessaie 2 fois si le quota ou le service sont saturés."""
    from google.genai import errors, types

    config = types.GenerateContentConfig(system_instruction=systeme)
    for essai in range(3):
        try:
            return client.models.generate_content(
                model=MODELE, contents=contenu, config=config
            )
        except errors.APIError as erreur:
            if getattr(erreur, "code", None) in (429, 500, 503) and essai < 2:
                time.sleep(5 * (essai + 1))
                continue
            raise


def generer_diagramme(description, type_diagramme, code_precedent="", client=None):
    """Génère (ou modifie) un diagramme. Ne lève jamais d'exception."""
    if type_diagramme not in TYPES:
        return ResultatUML(False, type_diagramme, erreur="Type de diagramme inconnu.")
    description = (description or "").strip()
    if not description:
        return ResultatUML(False, type_diagramme, erreur="Écris d'abord une description.")
    if len(description) > LIMITE_DESCRIPTION:
        return ResultatUML(
            False, type_diagramme,
            erreur=f"La description est trop longue ({LIMITE_DESCRIPTION} caractères au maximum).",
        )

    mot_cle, consigne = TYPES[type_diagramme]
    systeme = PROMPT_SYSTEME_UML.format(mot_cle=mot_cle, consigne=consigne)
    if code_precedent:
        contenu = (f"Diagramme actuel :\n{code_precedent}\n\n"
                   f"Modification demandée : {description}\n\n"
                   "Renvoie le diagramme complet, modifié.")
    else:
        contenu = f"Description du système :\n{description}"

    try:
        if client is None:
            from agent.llm import client as client_gemini
            client = client_gemini
        reponse = _appeler(client, contenu, systeme)
        code = nettoyer_code(reponse.text, mot_cle)
    except ValueError as erreur:
        return ResultatUML(False, type_diagramme, erreur=str(erreur))
    except Exception:  # noqa: BLE001 - clé absente, réseau, quota : message simple
        return ResultatUML(
            False, type_diagramme,
            erreur="Impossible de joindre Gemini. Vérifie ta connexion, ta clé dans .env et le quota.",
        )
    return ResultatUML(True, type_diagramme, code=code)