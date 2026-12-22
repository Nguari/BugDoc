"""Espace de travail de l'agent : une copie des fichiers, gardée en mémoire.

L'agent ne touche jamais aux vrais fichiers de l'étudiant. Les tests sont lancés
avec lancer_tests() de outils.py (Mouhamed), qui écrit tout dans un dossier
temporaire et applique un délai maximum.
"""

import sys
from pathlib import Path, PurePosixPath

from agent import outils
from agent.config import DELAI_TESTS

DOSSIERS_IGNORES = {".venv", "venv", ".git", "__pycache__", ".idea", ".pytest_cache"}
TAILLE_MAX_FICHIER = 100_000
NB_MAX_FICHIERS = 30
SORTIE_MAX = 3000


def _en_texte(valeur):
    """subprocess peut renvoyer des octets quand le délai est dépassé."""
    if valeur is None:
        return ""
    if isinstance(valeur, bytes):
        return valeur.decode("utf-8", errors="replace")
    return str(valeur)


class Espace:
    def __init__(self, fichiers=None):
        self.fichiers = dict(fichiers or {})

    @classmethod
    def depuis_dossier(cls, dossier):
        """Charge les fichiers .py d'un dossier (sans les dossiers techniques)."""
        racine = Path(dossier)
        fichiers = {}
        for chemin in sorted(racine.rglob("*.py")):
            relatif = chemin.relative_to(racine)
            if any(partie in DOSSIERS_IGNORES for partie in relatif.parts):
                continue
            if chemin.stat().st_size > TAILLE_MAX_FICHIER:
                continue
            try:
                fichiers[relatif.as_posix()] = outils.lire_fichier(str(chemin))
            except UnicodeDecodeError:
                continue
            if len(fichiers) >= NB_MAX_FICHIERS:
                break
        return cls(fichiers)

    @staticmethod
    def _nom_valide(chemin):
        """Refuse les chemins absolus ou qui sortent de l'espace (par exemple ..)."""
        brut = str(chemin).strip().replace("\\", "/")
        p = PurePosixPath(brut)
        if not brut or p.is_absolute() or ".." in p.parts or ":" in brut:
            raise ValueError(
                f"Chemin interdit : « {chemin} ». Utilise un chemin relatif "
                "simple, par exemple maximum.py."
            )
        return p.as_posix()

    def lister(self):
        return sorted(self.fichiers)

    def lire(self, chemin):
        nom = self._nom_valide(chemin)
        if nom not in self.fichiers:
            dispo = ", ".join(self.lister()) or "aucun"
            raise FileNotFoundError(f"Fichier introuvable : {nom}. Fichiers disponibles : {dispo}")
        return self.fichiers[nom]

    def ecrire(self, chemin, contenu):
        nom = self._nom_valide(chemin)
        if not nom.endswith(".py"):
            raise ValueError("Seuls les fichiers .py peuvent être écrits.")
        if len(contenu) > TAILLE_MAX_FICHIER:
            raise ValueError("Fichier trop gros.")
        self.fichiers[nom] = contenu
        return f"Fichier écrit : {nom}"

    def lancer_tests(self):
        """Lance pytest via l'outil de Mouhamed et normalise la réponse."""
        brut = outils.lancer_tests(
            self.fichiers,
            commande=[sys.executable, "-m", "pytest", "-q", "--tb=short",
                      "-p", "no:cacheprovider"],
            delai_secondes=DELAI_TESTS,
        )
        texte = _en_texte(brut.get("stdout")) + _en_texte(brut.get("stderr"))
        if brut.get("delai_depasse"):
            texte += f"\n[Délai de {DELAI_TESTS} s dépassé : le code boucle peut-être à l'infini.]"
        if brut.get("code_retour") == 5:
            texte += "\n[Aucun test trouvé : écris un fichier test_*.py.]"
        if len(texte) > SORTIE_MAX:
            texte = texte[:SORTIE_MAX] + "\n[...suite coupée...]"
        return {"succes": bool(brut.get("ok")), "sortie": texte.strip()}