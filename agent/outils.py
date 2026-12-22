from pathlib import Path
import subprocess
import tempfile


def lire_fichier(chemin: str, encodage: str = "utf-8") -> str:
    """Lit et retourne le contenu texte d'un fichier."""
    fichier = Path(chemin)

    if not fichier.exists():
        raise FileNotFoundError(f"Fichier introuvable : {fichier}")
    if not fichier.is_file():
        raise IsADirectoryError(f"Le chemin n'est pas un fichier : {fichier}")

    return fichier.read_text(encoding=encodage)


def lancer_tests(
    fichiers_tests: dict[str, str],
    commande: list[str] | None = None,
    delai_secondes: float = 10.0,
) -> dict[str, object]:
    """
    Écrit des fichiers de test dans un dossier temporaire et exécute la suite de tests
    avec un délai maximal (10 s par défaut).

    :param fichiers_tests: mapping {nom_relatif: contenu}
    :param commande: commande à lancer (par défaut: pytest -q)
    :param delai_secondes: délai maximum en secondes
    """
    if commande is None:
        commande = ["pytest", "-q"]

    with tempfile.TemporaryDirectory(prefix="tests_") as dossier_tmp:
        racine = Path(dossier_tmp)

        for nom_relatif, contenu in fichiers_tests.items():
            cible = racine / nom_relatif
            cible.parent.mkdir(parents=True, exist_ok=True)
            cible.write_text(contenu, encoding="utf-8")

        try:
            resultat = subprocess.run(
                commande,
                cwd=racine,
                capture_output=True,
                text=True,
                timeout=delai_secondes,
            )
            return {
                "ok": resultat.returncode == 0,
                "code_retour": resultat.returncode,
                "delai_depasse": False,
                "stdout": resultat.stdout,
                "stderr": resultat.stderr,
            }
        except subprocess.TimeoutExpired as exc:
            return {
                "ok": False,
                "code_retour": None,
                "delai_depasse": True,
                "stdout": exc.stdout or "",
                "stderr": exc.stderr or f"Délai dépassé ({delai_secondes} s).",
            }