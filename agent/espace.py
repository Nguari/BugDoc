"""Espace de travail isolé de l'agent et exécution contrôlée des tests."""

import fnmatch
import os
import stat
import zipfile
from io import BytesIO
from pathlib import Path, PurePosixPath

from agent import outils
from agent.config import DELAI_TESTS
from agent.langages import EXTENSIONS_CODE, Langage, PYTHON, REGISTRE_LANGAGES

TAILLE_MAX_FICHIER = 100_000
TAILLE_MAX_ARCHIVE = 200_000_000
NB_MAX_ENTREES_ARCHIVE = 100_000
NB_MAX_FICHIERS = 200
TAILLE_MAX_PROJET = 1_500_000
TAILLE_MAX_LECTURE_PROJET = 120_000
SORTIE_MAX = 3000
EXTENSIONS_CONTEXTE = {
    ".cfg", ".gradle", ".ini", ".json", ".kts", ".md", ".properties",
    ".rst", ".toml", ".txt", ".xml", ".yaml", ".yml",
}
FICHIERS_CONTEXTE = {
    ".editorconfig",
    ".env.example",
    ".gitignore",
    ".python-version",
    "changelog",
    "contributing",
    "dockerfile",
    "license",
    "makefile",
    "readme",
}
DOSSIERS_IGNORES = {
    ".git", ".idea", ".pytest_cache", ".venv", "__pycache__", "build",
    "coverage", "dist", "node_modules", "target", "venv", "vendor",
}
FICHIERS_IGNORES = {
    "composer.lock", "package-lock.json", "pnpm-lock.yaml", "poetry.lock",
    "uv.lock", "yarn.lock",
}


def _en_texte(valeur):
    """subprocess peut renvoyer des octets quand le délai est dépassé."""
    if valeur is None:
        return ""
    if isinstance(valeur, bytes):
        return valeur.decode("utf-8", errors="replace")
    return str(valeur)


class Espace:
    def __init__(self, fichiers=None, langage: Langage | None = PYTHON):
        self.fichiers = {
            self._nom_valide(nom): contenu
            for nom, contenu in (fichiers or {}).items()
        }
        self.langage = langage

    @classmethod
    def depuis_dossier(cls, dossier, langage: Langage | None = PYTHON):
        """Charge les fichiers du langage choisi ou le contexte d'un projet mixte."""
        racine = Path(dossier)
        fichiers = {}
        chemins = []
        langages = (
            (langage,)
            if langage is not None
            else tuple(REGISTRE_LANGAGES.values())
        )
        extensions = {
            extension for courant in langages for extension in courant.extensions
        }
        total = 0
        for dossier_courant, dossiers, noms in os.walk(racine):
            dossiers[:] = sorted(
                nom for nom in dossiers
                if nom not in DOSSIERS_IGNORES
                and nom not in (langage.dossiers_ignores if langage else set())
            )
            chemins.extend(
                Path(dossier_courant) / nom
                for nom in noms
                if _fichier_pris_en_charge(nom, extensions, True)
            )

        for chemin in sorted(chemins):
            if len(fichiers) >= NB_MAX_FICHIERS:
                break
            relatif = chemin.relative_to(racine)
            if chemin.stat().st_size > TAILLE_MAX_FICHIER:
                continue
            try:
                contenu = outils.lire_fichier(str(chemin))
            except UnicodeDecodeError:
                continue
            taille = len(contenu.encode("utf-8"))
            if total + taille > TAILLE_MAX_PROJET:
                break
            fichiers[relatif.as_posix()] = contenu
            total += taille
        return cls(fichiers, langage=langage)

    @classmethod
    def depuis_archive(cls, donnees: bytes):
        """Charge en mémoire le code et le contexte utile d'une archive ZIP sûre."""
        if len(donnees) > TAILLE_MAX_ARCHIVE:
            raise ValueError(
                f"L'archive dépasse la limite de "
                f"{TAILLE_MAX_ARCHIVE // 1_000_000} Mo."
            )
        fichiers = {}
        total = 0
        with zipfile.ZipFile(BytesIO(donnees)) as archive:
            entrees = archive.infolist()
            if len(entrees) > NB_MAX_ENTREES_ARCHIVE:
                raise ValueError(
                    "L'archive contient trop d'entrées "
                    f"(maximum : {NB_MAX_ENTREES_ARCHIVE:,}).".replace(",", " ")
                )

            for entree in entrees:
                nom = _nom_archive_valide(entree.filename)
                if nom is None or entree.is_dir():
                    continue
                if stat.S_ISLNK(entree.external_attr >> 16):
                    continue
                if any(partie.lower() in DOSSIERS_IGNORES for partie in nom.split("/")):
                    continue
                if not _fichier_pris_en_charge(
                    Path(nom).name, EXTENSIONS_CODE, True
                ):
                    continue
                if Path(nom).name.lower() in FICHIERS_IGNORES:
                    continue
                if entree.file_size > TAILLE_MAX_FICHIER:
                    raise ValueError(
                        f"Le fichier {nom} dépasse la limite de "
                        f"{TAILLE_MAX_FICHIER // 1000} Ko."
                    )
                if len(fichiers) >= NB_MAX_FICHIERS:
                    raise ValueError(
                        f"Le projet dépasse la limite de {NB_MAX_FICHIERS} fichiers utiles."
                    )

                with archive.open(entree) as flux:
                    contenu = flux.read(TAILLE_MAX_FICHIER + 1)
                if len(contenu) > TAILLE_MAX_FICHIER:
                    raise ValueError(f"Le fichier {nom} est trop volumineux.")
                try:
                    texte = contenu.decode("utf-8-sig")
                except UnicodeDecodeError:
                    continue
                total += len(contenu)
                if total > TAILLE_MAX_PROJET:
                    raise ValueError(
                        "Le contenu du projet dépasse la limite de "
                        f"{TAILLE_MAX_PROJET // 1000} Ko."
                    )
                fichiers[nom] = texte

        if not any(
            Path(nom).suffix.lower() in EXTENSIONS_CODE
            for nom in fichiers
        ):
            raise ValueError(
                "L'archive ne contient aucun fichier de code pris en charge."
            )
        return cls(fichiers, langage=None)

    @staticmethod
    def _nom_valide(chemin):
        """Refuse les chemins absolus ou qui sortent de l'espace (par exemple ..)."""
        brut = str(chemin).strip().replace("\\", "/")
        p = PurePosixPath(brut)
        if (
            not brut
            or p.is_absolute()
            or ".." in p.parts
            or ":" in brut
            or p.as_posix() == "."
        ):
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
        extensions_autorisees = (
            self.langage.extensions
            if self.langage is not None
            else EXTENSIONS_CODE
        )
        if Path(nom).suffix.lower() not in extensions_autorisees:
            extensions = ", ".join(extensions_autorisees)
            noms_langages = [
                langage.nom for langage in REGISTRE_LANGAGES.values()
            ]
            tous_les_langages = (
                ", ".join(noms_langages[:-1]) + " et " + noms_langages[-1]
            )
            nom_langage = self.langage.nom if self.langage else tous_les_langages
            raise ValueError(
                f"Seules les extensions du langage {nom_langage} "
                f"peuvent être écrites : {extensions}."
            )
        if len(contenu) > TAILLE_MAX_FICHIER:
            raise ValueError("Fichier trop gros.")
        self.fichiers[nom] = contenu
        return f"Fichier écrit : {nom}"

    def lire_projet(self):
        """Renvoie tous les fichiers chargés si le contenu tient dans le contexte."""
        taille = sum(len(texte.encode("utf-8")) for texte in self.fichiers.values())
        if taille > TAILLE_MAX_LECTURE_PROJET:
            raise ValueError(
                "Le projet est trop volumineux pour être lu en une seule fois. "
                "Lis les fichiers nécessaires un par un avec lire_fichier."
            )
        return "\n\n".join(
            f"===== {nom} =====\n{self.fichiers[nom]}" for nom in self.lister()
        )

    def lancer_tests(self):
        """Lance les testeurs des langages présents et combine leurs résultats."""
        langages = (
            (self.langage,)
            if self.langage is not None
            else tuple(
                langage
                for langage in REGISTRE_LANGAGES.values()
                if any(Path(nom).suffix.lower() in langage.extensions for nom in self.fichiers)
            )
        )
        resultats = []
        for langage in langages:
            commande, runtime, erreur = self._commande_tests(langage)
            if erreur:
                resultats.append((False, erreur))
                continue
            brut = outils.lancer_tests(
                self.fichiers,
                commande=commande,
                delai_secondes=DELAI_TESTS,
                runtime=runtime,
            )
            texte = _en_texte(brut.get("stdout")) + _en_texte(brut.get("stderr"))
            if brut.get("delai_depasse"):
                texte += (
                    f"\n[Délai de {DELAI_TESTS} s dépassé : "
                    "le code boucle peut-être à l'infini.]"
                )
            if langage.testeur == "pytest" and brut.get("code_retour") == 5:
                texte += "\n[Aucun test trouvé : écris un fichier test_*.py.]"
            resultats.append((bool(brut.get("ok")), texte.strip()))

        if not resultats:
            return {"succes": False, "sortie": "Aucun fichier de code à tester."}
        texte = "\n\n".join(
            f"--- Tests {langage.nom} ---\n{sortie}"
            for langage, (_, sortie) in zip(langages, resultats)
        )
        if len(texte) > SORTIE_MAX:
            texte = texte[:SORTIE_MAX] + "\n[...suite coupée...]"
        return {
            "succes": all(succes for succes, _ in resultats),
            "sortie": texte.strip(),
        }

    def _commande_tests(self, langage):
        if langage.testeur == "pytest":
            return [
                "python",
                "-m",
                "pytest",
                "-q",
                "--tb=short",
                "-p",
                "no:cacheprovider",
            ], "python", None
        if langage.testeur == "node":
            fichiers_tests = [
                nom
                for nom in self.fichiers
                if any(
                    fnmatch.fnmatchcase(Path(nom).name, motif)
                    for motif in langage.motifs_tests
                )
            ]
            if not fichiers_tests:
                return (
                    None,
                    None,
                    "Aucun test JavaScript trouvé. Ajoute un fichier "
                    "*.test.js utilisant node:test.",
                )
            return ["node", "--test", *sorted(fichiers_tests)], "node", None
        if langage.testeur == "aucun":
            return None, None, (
                f"L'exécution automatique des tests {langage.nom} "
                "n'est pas prise en charge."
            )
        raise ValueError(f"Testeur inconnu : {langage.testeur}")


def _fichier_pris_en_charge(nom, extensions_code, inclure_contexte):
    nom_minuscule = nom.lower()
    extension = Path(nom).suffix.lower()
    if extension in extensions_code:
        return True
    return inclure_contexte and (
        extension in EXTENSIONS_CONTEXTE or nom_minuscule in FICHIERS_CONTEXTE
    ) and nom_minuscule not in FICHIERS_IGNORES and nom_minuscule != ".env"


def _nom_archive_valide(nom):
    brut = nom.replace("\\", "/")
    chemin = PurePosixPath(brut)
    if not brut or chemin.is_absolute() or ":" in brut or "\x00" in brut:
        return None
    if ".." in chemin.parts:
        return None
    return chemin.as_posix()