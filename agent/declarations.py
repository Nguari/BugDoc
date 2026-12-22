"""Description des outils pour Gemini : c'est ainsi qu'il sait quand les utiliser."""

DECLARATIONS = [
    {
        "name": "lister_fichiers",
        "description": "Liste les fichiers Python de l'espace de travail.",
    },
    {
        "name": "lire_fichier",
        "description": "Lit le contenu d'un fichier de l'espace de travail.",
        "parameters": {
            "type": "object",
            "properties": {
                "chemin": {
                    "type": "string",
                    "description": "Chemin relatif du fichier, par exemple maximum.py.",
                }
            },
            "required": ["chemin"],
        },
    },
    {
        "name": "ecrire_fichier",
        "description": (
            "Crée ou remplace un fichier .py de l'espace de travail (code corrigé ou "
            "fichier de tests). Donne toujours le contenu complet du fichier."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "chemin": {
                    "type": "string",
                    "description": "Chemin relatif du fichier, par exemple test_maximum.py.",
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
            "Exécute pytest sur tous les fichiers de l'espace de travail et renvoie "
            "si les tests passent, avec la sortie complète."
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