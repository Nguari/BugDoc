# BugDoc

**Un agent IA qui trouve les bugs de ton code Python, les corrige et le prouve par des tests.**

Projet réalisé pour le Hackathon Agents IA ISI 2026 (Tech Galsen avec l'AMEA).

## Le problème

Les étudiants en informatique perdent des heures sur un bug, faute d'encadrement disponible au bon moment. Une erreur d'une seule ligne peut bloquer un exercice ou un projet pendant une soirée entière, et les explications qu'on trouve en ligne ne sont ni en français ni adaptées à un débutant.

## Ce que fait BugDoc

L'étudiant dépose un fichier Python. L'agent :

1. explore le code et le lit ;
2. écrit des tests `pytest` qui révèlent les bugs (ou utilise ceux qui existent) ;
3. lance les tests et lit les erreurs ;
4. corrige le code, puis relance les tests pour vérifier ;
5. explique le bug **en français, simplement**, avec un diff avant/après.

L'étudiant relit la correction et décide de la garder : rien n'est appliqué sans lui.

### Pourquoi c'est un agent

Ce n'est pas un enchaînement fixe d'étapes. Le modèle (Gemini) choisit lui-même quel outil utiliser et dans quel ordre : lister les fichiers, lire, écrire, lancer les tests, puis décider qu'il a terminé. Notre code exécute les outils et applique les garde-fous.

### Ce qui le rend fiable

**C'est `pytest` qui décide si la correction a réussi, pas l'IA.** Le statut « Corrigé » correspond au résultat du dernier lancement des tests. Une IA peut se tromper avec assurance ; les tests, eux, le disent.

## Fonctionnement

```mermaid
flowchart TD
    E["Étudiant : dépose un fichier .py"] --> UI["Interface Streamlit (app.py)"]
    UI --> B["Boucle de l'agent (boucle.py)"]
    B <--> G["Gemini : choisit l'outil suivant"]
    B --> S["Espace de travail : copie des fichiers en mémoire"]
    S --> T["Outils : lire, écrire, lancer les tests"]
    T --> P["pytest dans un dossier temporaire, délai de 10 s"]
    B --> R["Résultat : statut, diff, explication, déroulé"]
    R --> UI
```

Les outils que l'agent peut utiliser :

| Outil | Rôle |
|---|---|
| `lister_fichiers` | Découvrir les fichiers du projet |
| `lire_fichier` | Lire un fichier |
| `ecrire_fichier` | Écrire une correction ou un fichier de tests (`.py` uniquement) |
| `lancer_tests` | Exécuter `pytest` et lire le résultat |
| `terminer` | Conclure avec une explication |

## Garde-fous

- **Copie de travail** : l'agent ne touche jamais aux fichiers de l'étudiant. Il travaille sur une copie en mémoire.
- **Validation humaine** : la correction est proposée, l'étudiant décide.
- **Chemins interdits** : un chemin absolu ou contenant `..` est refusé.
- **Délai maximum** : chaque exécution de tests est coupée au bout de 10 secondes (protection contre les boucles infinies).
- **Limite d'étapes** : 12 appels d'outils au maximum par analyse.
- **Pas de commande libre** : l'agent ne peut pas lancer de commande système, seulement `pytest` via notre outil.
- **Limites de taille** : 200 Ko par fichier déposé, 30 fichiers au plus dans l'espace de travail.

## Installation

Prérequis : Python 3.10 ou plus, Git, et une clé API Gemini (gratuite sur [Google AI Studio](https://aistudio.google.com)).

```bash
git clone https://github.com/Nguari/BugDoc.git
cd BugDoc
python -m venv .venv
```

Activer l'environnement :

```bash
# Windows (PowerShell)
.venv\Scripts\Activate.ps1

# macOS / Linux
source .venv/bin/activate
```

Installer les dépendances :

```bash
pip install -r requirements.txt
```

## Configuration

Copier le modèle de configuration, puis y mettre sa clé :

```bash
# Windows
copy .env.example .env

# macOS / Linux
cp .env.example .env
```

Contenu du fichier `.env` :

```
GEMINI_API_KEY=ta_cle_ici
MODELE=gemini-3.5-flash-lite
```

Le fichier `.env` est ignoré par Git : **ne jamais publier la clé**. Le nom du modèle peut être changé dans ce fichier sans toucher au code.

## Lancement

```bash
streamlit run app.py
```

Une page s'ouvre dans le navigateur : déposer un fichier `.py`, cliquer sur « Analyser le fichier », puis consulter l'explication, la correction et le déroulé de l'agent.

Pour tester la boucle sans interface, placer un petit projet dans un dossier et appeler `corriger_code("mon_dossier")` depuis `agent.boucle`.

## Structure du dépôt

```
BugDoc/
├── app.py                # interface Streamlit
├── agent/
│   ├── boucle.py         # boucle de l'agent autonome
│   ├── declarations.py   # description des outils pour Gemini
│   ├── prompts.py        # consignes données à Gemini
│   ├── espace.py         # espace de travail isolé et garde-fous
│   ├── outils.py         # lecture de fichier et exécution de pytest
│   ├── llm.py            # client Gemini
│   ├── modeles.py        # types Resultat et Etape
│   └── config.py         # réglages (modèle, étapes, délai)
├── exemples/             # fonctions avec bugs pour les essais
├── tests/                # tests du projet
├── .streamlit/config.toml
├── requirements.txt
└── .env.example
```

## Résultats

Essais réalisés sur des fonctions Python simples avec un bug volontaire.

| Fichier | Bug trouvé | Corrigé | Étapes |
|---|---|---|---|
| `maximum.py` | Oui | Oui | 8 |
| _à compléter_ | | | |

_Ce tableau est à compléter avec les essais de l'équipe avant la présentation._

## Limites actuelles

- Seul **Python** est pris en charge (les tests s'appuient sur `pytest`).
- Les tests écrits par l'IA peuvent être incomplets ou faux : c'est pourquoi l'étudiant relit toujours la correction et la liste des tests.
- Le code s'exécute sur la machine, avec un délai maximum mais sans conteneur.
- Le service gratuit de Gemini impose un quota de requêtes.

## Suite prévue

- Exécution dans un conteneur Docker pour une isolation complète.
- Mesure de la couverture de code avant et après correction.
- Analyse de projets de plusieurs fichiers.
- À plus long terme : partir d'un cahier des charges pour générer le code et ses tests avec la même boucle.

## Équipe

| Membre | Rôle |
|---|---|
| Alioune (L3) | Capitaine, architecture et boucle de l'agent |
| Mouhamed (L2) | Outils : lecture de fichiers et exécution des tests |
| Jules (L2) | Interface Streamlit |
| Hawo (L1) | Exemples, mesures et documentation |