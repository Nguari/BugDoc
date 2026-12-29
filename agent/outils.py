from pathlib import Path
import os
import shutil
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


def _construire_env_securise(env: dict[str, str] | None) -> dict[str, str]:
    """
    Construit l'environnement du sous-processus :
    - Si `env` est fourni, part de cette copie explicite (ou d'un environnement filtré).
    - Masque toujours `GEMINI_API_KEY` pour le code exécuté.
    """
    base = dict(os.environ) if env is None else dict(env)
    base.pop("GEMINI_API_KEY", None)
    return base


def lancer_tests(
    fichiers_tests: dict[str, str],
    commande: list[str] | None = None,
    delai_secondes: float = 10.0,
    env: dict[str, str] | None = None,
) -> dict[str, object]:
    """
    Écrit des fichiers de test dans un dossier temporaire et exécute la suite de tests
    avec un délai maximal (10 s par défaut) et un environnement filtré.
    """
    if commande is None:
        commande = ["pytest", "-q"]

    if commande and commande[0] == "node" and shutil.which("node") is None:
        return {
            "ok": False,
            "code_retour": None,
            "delai_depasse": False,
            "stdout": "",
            "stderr": "Node.js n'est pas installé",
        }

    env_filtre = _construire_env_securise(env)

    with tempfile.TemporaryDirectory(prefix="tests_") as dossier_tmp:
        racine = Path(dossier_tmp)

        for nom_relatif, contenu in fichiers_tests.items():
            cible = (racine / nom_relatif).resolve()
            if not cible.is_relative_to(racine.resolve()):
                raise ValueError(f"Chemin interdit hors du dossier temporaire : {nom_relatif}")
            cible.parent.mkdir(parents=True, exist_ok=True)
            cible.write_text(contenu, encoding="utf-8")

        try:
            resultat = subprocess.run(
                commande,
                cwd=racine,
                env=env_filtre,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=delai_secondes,
            )
            return {
                "ok": resultat.returncode == 0,
                "code_retour": resultat.returncode,
                "delai_depasse": False,
                "stdout": resultat.stdout,
                "stderr": resultat.stderr,
            }
        except FileNotFoundError:
            return {
                "ok": False,
                "code_retour": None,
                "delai_depasse": False,
                "stdout": "",
                "stderr": f"Commande introuvable : {commande[0]}",
            }
        except subprocess.TimeoutExpired as exc:
            return {
                "ok": False,
                "code_retour": None,
                "delai_depasse": True,
                "stdout": exc.stdout or "",
                "stderr": exc.stderr or f"Délai dépassé ({delai_secondes} s).",
            }


def lancer_tests_docker(
    fichiers_tests: dict[str, str],
    image: str = "python:3.12-slim",
    commande: list[str] | None = None,
    delai_secondes: float = 10.0,
    env: dict[str, str] | None = None,
) -> dict[str, object]:
    """
    Prototype Docker : exécute les tests dans un conteneur éphémère isolé
    (--rm --network none -m 256m) avec le dossier temporaire monté en /workspace.
    Repli automatique sur `lancer_tests` si Docker est absent.
    """
    if commande is None:
        commande = ["pytest", "-q"]

    if shutil.which("docker") is None:
        resultat_local = lancer_tests(
            fichiers_tests=fichiers_tests,
            commande=commande,
            delai_secondes=delai_secondes,
            env=env,
        )
        resultat_local["mode"] = "repli_local"
        return resultat_local

    env_filtre = _construire_env_securise(env)

    with tempfile.TemporaryDirectory(prefix="tests_docker_") as dossier_tmp:
        racine = Path(dossier_tmp)

        for nom_relatif, contenu in fichiers_tests.items():
            cible = (racine / nom_relatif).resolve()
            if not cible.is_relative_to(racine.resolve()):
                raise ValueError(f"Chemin interdit hors du dossier temporaire : {nom_relatif}")
            cible.parent.mkdir(parents=True, exist_ok=True)
            cible.write_text(contenu, encoding="utf-8")

        docker_cmd = [
            "docker",
            "run",
            "--rm",
            "--network",
            "none",
            "-m",
            "256m",
            "-v",
            f"{racine}:/workspace",
            "-w",
            "/workspace",
            "-e",
            "GEMINI_API_KEY=",
            image,
            *commande,
        ]

        try:
            resultat = subprocess.run(
                docker_cmd,
                env=env_filtre,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=delai_secondes,
            )
            return {
                "ok": resultat.returncode == 0,
                "code_retour": resultat.returncode,
                "delai_depasse": False,
                "stdout": resultat.stdout,
                "stderr": resultat.stderr,
                "mode": "docker",
            }
        except subprocess.TimeoutExpired as exc:
            return {
                "ok": False,
                "code_retour": None,
                "delai_depasse": True,
                "stdout": exc.stdout or "",
                "stderr": exc.stderr or f"Délai dépassé ({delai_secondes} s).",
                "mode": "docker",
            }