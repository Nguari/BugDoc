# BugDoc

**Un agent IA qui lit, analyse et corrige les projets Python, JavaScript, Java et PHP.**

Projet réalisé pour le Hackathon Agents IA ISI 2026 (Tech Galsen avec l'AMEA).

## Le problème

Les étudiants en informatique perdent des heures sur un bug, faute d'encadrement disponible au bon moment. Une erreur d'une seule ligne peut bloquer un exercice ou un projet pendant une soirée entière, et les explications qu'on trouve en ligne ne sont ni en français ni adaptées à un débutant.

## Ce que fait BugDoc

L'étudiant dépose un projet ZIP (ou un fichier de code seul). L'agent :

1. explore le projet et lit son code, ses tests et son contexte utile ;
2. écrit des tests adaptés aux langages pris en charge pour les tests (`pytest` ou `node:test`) ou utilise ceux qui existent ;
3. lance les tests et lit les erreurs ;
4. corrige le code, puis relance les tests pour vérifier ;
5. explique le bug **en français, simplement**, avec un diff avant/après.

L'étudiant relit la correction et décide de la garder : rien n'est appliqué sans lui.

### Pourquoi c'est un agent

Ce n'est pas un enchaînement fixe d'étapes. Le modèle (Gemini) choisit lui-même quel outil utiliser et dans quel ordre : lister les fichiers, lire, écrire, lancer les tests, puis décider qu'il a terminé. Notre code exécute les outils et applique les garde-fous.

### Ce qui le rend fiable

**C'est le testeur du langage qui décide si la correction a réussi, pas l'IA.** Le statut « Corrigé » correspond au dernier lancement de `pytest` ou de `node:test`. Une IA peut se tromper avec assurance ; les tests, eux, le disent. Java et PHP sont lisibles et modifiables, mais leurs tests ne sont pas encore exécutés automatiquement.

## Fonctionnement

```mermaid
flowchart TD
    E["Étudiant : dépose un projet ZIP ou un fichier .py/.js"] --> UI["Interface Streamlit (app.py)"]
    UI --> B["Boucle de l'agent (boucle.py)"]
    B <--> G["Gemini : choisit l'outil suivant"]
    B --> S["Espace de travail : copie des fichiers en mémoire"]
    S --> T["Outils : lire, écrire, lancer les tests"]
    T --> P["pytest ou node --test en conteneur Docker sans réseau, délai de 10 s"]
    B --> R["Résultat : statut, diff, explication, déroulé"]
    R --> UI
```

Les outils que l'agent peut utiliser :

| Outil | Rôle |
|---|---|
| `lister_fichiers` | Découvrir le code, les tests et les fichiers de contexte |
| `lire_projet` | Lire en une fois le projet si sa taille le permet |
| `lire_fichier` | Lire un fichier |
| `ecrire_fichier` | Écrire une correction ou un fichier de tests dans le langage analysé |
| `lancer_tests` | Exécuter `pytest` ou `node --test` et lire le résultat |
| `terminer` | Conclure avec une explication |

## Garde-fous

- **Copie de travail** : l'agent ne touche jamais aux fichiers de l'étudiant. Il travaille sur une copie en mémoire.
- **Validation humaine** : la correction est proposée, l'étudiant décide.
- **Chemins interdits** : un chemin absolu ou contenant `..` est refusé.
- **Sandbox Docker** : les tests tournent sans réseau, avec un système de fichiers en lecture seule, sans privilèges, et des limites mémoire, CPU et processus.
- **Délai maximum** : chaque exécution de tests est coupée au bout de 10 secondes ; le conteneur est supprimé à l'expiration du délai.
- **Limite d'étapes** : 30 appels d'outils au maximum par analyse.
- **Pas de commande libre** : l'agent ne peut pas lancer de commande système, seulement le testeur du langage via notre outil.
- **Limites de taille** : ZIP de 200 Mo et 100 000 entrées au plus ; dans une archive, fichiers utiles de 100 Ko au plus, 200 fichiers et 1,5 Mo de contenu décompressé. Un fichier seul est limité à 200 Ko.
- **Archives filtrées** : dépendances, caches, fichiers binaires, secrets `.env` et fichiers de verrouillage ne sont pas chargés.
- **Contexte de lecture** : `lire_projet` lit jusqu'à 120 Ko en une fois ; au-delà, l'agent peut lire les fichiers pertinents séparément.
- **Dépendances des projets** : les images contiennent Python 3.11 avec pytest et Node.js 22 ; les dépendances propres aux projets ne sont pas installées dans le conteneur.

## Installation

Prérequis : Python 3.10 ou plus, Git, Docker Desktop (avec le moteur démarré) et une clé API Gemini (gratuite sur [Google AI Studio](https://aistudio.google.com)).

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

Construire une fois les images des sandboxes Docker depuis la racine du dépôt :

Windows PowerShell :

```powershell
docker build -f docker\python.Dockerfile -t bugdoc/python-sandbox:1 docker
docker build -f docker\node.Dockerfile -t bugdoc/node-sandbox:1 docker
```

macOS / Linux :

```bash
docker build -f docker/python.Dockerfile -t bugdoc/python-sandbox:1 docker
docker build -f docker/node.Dockerfile -t bugdoc/node-sandbox:1 docker
```

L'application refuse d'exécuter les tests si Docker ou l'image correspondante est indisponible ; elle ne bascule jamais sur l'exécution locale.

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
MODELE=gemini-4-hydrogen
```

Le fichier `.env` est ignoré par Git : **ne jamais publier la clé**. Le nom du modèle peut être changé dans ce fichier sans toucher au code.

## Lancement

```bash
streamlit run app.py
```

Une page s'ouvre dans le navigateur : déposer un projet `.zip` ou un fichier `.py`, `.js`, `.mjs`, `.cjs`, `.java`, `.php` ou `.phtml`, cliquer sur « Analyser le fichier », puis consulter l'explication, les corrections et le déroulé de l'agent. Les archives peuvent contenir un projet mixte Python/JavaScript/Java/PHP ainsi que ses tests, sa configuration et sa documentation.

La section « Modéliser un système en diagramme UML » permet de choisir un diagramme de classes, de séquence, d'états ou entité-relation. Décris les acteurs, les données, les actions et leurs relations ; Gemini affiche le diagramme Mermaid et permet de télécharger son code `.mmd`. Tu peux aussi demander une modification du diagramme précédent. Cette fonction nécessite Gemini et n'est pas disponible en mode simulation.

Par défaut, l'analyse réelle par Gemini est activée. Pour afficher les résultats de démonstration sans appeler l'IA, ajouter `BUGDOC_MODE_SIMULATION=true` au fichier `.env`.

Pour tester la boucle sans interface, placer un petit projet dans un dossier et appeler `corriger_code("mon_dossier")` depuis `agent.boucle`.

## Structure du dépôt

```
BugDoc/
├── app.py                # interface Streamlit
├── agent/
│   ├── boucle.py         # boucle de l'agent autonome
│   ├── langages.py       # registre des langages et détection par extension
│   ├── declarations.py   # description des outils pour Gemini
│   ├── prompts.py        # consignes données à Gemini
│   ├── espace.py         # espace de travail isolé et garde-fous
│   ├── outils.py         # lecture de fichiers et exécution des tests
│   ├── llm.py            # client Gemini
│   ├── modeles.py        # types Resultat et Etape
│   └── config.py         # réglages (modèle, étapes, délai)
├── Exemple/              # fonctions avec bugs et notes pédagogiques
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

- **Python**, **JavaScript**, **Java** et **PHP** peuvent être lus et corrigés. L'exécution automatique des tests est disponible pour Python (`pytest`) et JavaScript (`node:test`) seulement.
- Les tests écrits par l'IA peuvent être incomplets ou faux : c'est pourquoi l'étudiant relit toujours la correction et la liste des tests.
- Le code s'exécute sur la machine, avec un délai maximum mais sans conteneur.
- Le service gratuit de Gemini impose un quota de requêtes.

## Suite prévue

- Exécution dans un conteneur Docker pour une isolation complète.
- Mesure de la couverture de code avant et après correction.
- À plus long terme : partir d'un cahier des charges pour générer le code et ses tests avec la même boucle.

## Équipe

| Membre | Rôle |
|---|---|
| Alioune (L3) | Capitaine, architecture et boucle de l'agent |
| Mouhamed (L2) | Outils : lecture de fichiers et exécution des tests |
| Jules (L2) | Interface Streamlit |
| Hawo (L1) | Exemples, mesures et documentation |