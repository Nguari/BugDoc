"""Langages pris en charge et détection à partir des extensions de fichiers."""

from dataclasses import dataclass
from pathlib import Path
from typing import Literal


_DOSSIERS_IGNORES = frozenset({
    ".venv",
    "venv",
    ".git",
    "__pycache__",
    ".idea",
    ".pytest_cache",
    "node_modules",
    "vendor",
})

# Le sandbox n'a pas de réseau : aucune dépendance ne peut y être installée.
_AVERTISSEMENT_DEPENDANCES = (
    " Les tests s'exécutent sans accès réseau : seule la bibliothèque standard "
    "est disponible, aucune dépendance externe ne peut être installée."
)


@dataclass(frozen=True)
class Langage:
    nom: str
    extensions: tuple[str, ...]
    dossiers_ignores: frozenset[str]
    consigne: str
    testeur: Literal["pytest", "node", "aucun"] = "pytest"
    motifs_tests: tuple[str, ...] = ()


PYTHON = Langage(
    nom="Python",
    extensions=(".py",),
    dossiers_ignores=_DOSSIERS_IGNORES,
    consigne=(
        "Écris les tests avec pytest dans des fichiers test_*.py et importe "
        "les modules de l'espace de travail."
        + _AVERTISSEMENT_DEPENDANCES
    ),
    testeur="pytest",
    motifs_tests=("test_*.py",),
)

JAVASCRIPT = Langage(
    nom="JavaScript",
    extensions=(".js", ".mjs", ".cjs"),
    dossiers_ignores=_DOSSIERS_IGNORES,
    consigne=(
        "Écris les tests avec le module intégré node:test dans des fichiers "
        "*.test.js, *.test.mjs ou *.test.cjs, puis importe les modules de "
        "l'espace de travail. Utilise CommonJS (require, module.exports), sauf "
        "si package.json contient \"type\": \"module\" ou si le fichier a "
        "l'extension .mjs."
        + _AVERTISSEMENT_DEPENDANCES
    ),
    testeur="node",
    motifs_tests=(
        "test.js",
        "test.mjs",
        "test.cjs",
        "test-*.js",
        "test-*.mjs",
        "test-*.cjs",
        "test_*.js",
        "test_*.mjs",
        "test_*.cjs",
        "*.test.js",
        "*.test.mjs",
        "*.test.cjs",
        "*.spec.js",
        "*.spec.mjs",
        "*.spec.cjs",
    ),
)

JAVA = Langage(
    nom="Java",
    extensions=(".java",),
    dossiers_ignores=_DOSSIERS_IGNORES,
    consigne=(
        "Lis les sources et tests Java ainsi que la configuration du projet. "
        "Les tests Java ne peuvent pas être exécutés automatiquement."
    ),
    testeur="aucun",
)

PHP = Langage(
    nom="PHP",
    extensions=(".php", ".phtml"),
    dossiers_ignores=_DOSSIERS_IGNORES,
    consigne=(
        "Lis les sources et tests PHP ainsi que la configuration du projet. "
        "Les tests PHP ne peuvent pas être exécutés automatiquement."
    ),
    testeur="aucun",
)

REGISTRE_LANGAGES = {
    "python": PYTHON,
    "javascript": JAVASCRIPT,
    "java": JAVA,
    "php": PHP,
}
EXTENSIONS_CODE = tuple(
    extension
    for langage in REGISTRE_LANGAGES.values()
    for extension in langage.extensions
)


def detecter_langage(chemin: str | Path) -> Langage:
    """Retourne le langage correspondant à l'extension du fichier."""
    extension = Path(chemin).suffix.lower()
    for langage in REGISTRE_LANGAGES.values():
        if extension in langage.extensions:
            return langage

    extensions_connues = ", ".join(
        extension
        for langage in REGISTRE_LANGAGES.values()
        for extension in langage.extensions
    )
    extension_affichee = extension or "(aucune)"
    raise ValueError(
        f"Langage inconnu pour l'extension {extension_affichee}. "
        f"Extensions prises en charge : {extensions_connues}."
    )