"""Description des outils pour Gemini : c'est ainsi qu'il sait quand les utiliser."""

DECLARATIONS = [
    {
        "name": "lister_fichiers",
        "description": "Liste les fichiers de code, de test et de contexte du projet.",
    },
    {
        "name": "lire_projet",
        "description": (
            "Lit en une fois tous les fichiers du projet (code, tests, configuration "
            "et documentation). Si le projet est trop volumineux, lis les fichiers "
            "nécessaires séparément avec lire_fichier."
        ),
    },
    {
        "name": "lire_fichier",
        "description": "Lit le contenu d'un fichier de l'espace de travail.",
        "parameters": {
            "type": "object",
            "properties": {
                "chemin": {
                    "type": "string",
                    "description": "Chemin relatif d'un fichier de l'espace de travail.",
                }
            },
            "required": ["chemin"],
        },
    },
    {
        "name": "ecrire_fichier",
        "description": (
            "Crée ou remplace un fichier de code du langage analysé dans le "
            "projet (code corrigé ou fichier de tests). Donne toujours le contenu "
            "complet du fichier."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "chemin": {
                    "type": "string",
                    "description": (
                        "Chemin relatif d'un fichier de code Python, JavaScript, "
                        "Java ou PHP."
                    ),
                },
                "contenu": {
                    "type": "string",
                    "description": "Contenu complet du fichier.",
                },
            },
            "required": ["chemin", "contenu"],
        },
    },
    {
        "name": "lancer_tests",
        "description": (
            "Exécute le testeur du langage analysé et renvoie le résultat avec "
            "la sortie complète."
        ),
    },
    {
        "name": "terminer",
        "description": "Termine le travail. À appeler une seule fois, à la toute fin.",
        "parameters": {
            "type": "object",
            "properties": {
                "explication": {
                    "type": "string",
                    "description": (
                        "Explication en français, simple, pour un étudiant débutant : "
                        "le bug, sa cause, la correction."
                    ),
                }
            },
            "required": ["explication"],
        },
    },
]