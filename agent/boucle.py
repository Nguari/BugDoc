from agent.modeles import Resultat, Etape


def corriger_code(dossier: str) -> Resultat:
    """VERSION FACTICE : sera remplacée par la vraie boucle."""
    return Resultat(
        succes=True,
        explication="Exemple : l'opérateur + devait être un -.",
        code_corrige={"exemple.py": "def f(a, b):\n    return a - b\n"},
        etapes=[
            Etape("lire_fichier", {"chemin": "exemple.py"}, "contenu du fichier"),
            Etape("lancer_tests", {}, "1 failed"),
            Etape("ecrire_fichier", {"chemin": "exemple.py"}, "fichier écrit"),
            Etape("lancer_tests", {}, "1 passed"),
        ],
    )