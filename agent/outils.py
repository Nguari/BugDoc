from pathlib import Path
import shutil
import subprocess
import tempfile
import uuid


SANDBOXES_DOCKER = {
    "python": {
        "image": "bugdoc/python-sandbox:1",
        "dockerfile": "python.Dockerfile",
    },
    "node": {
        "image": "bugdoc/node-sandbox:1",
        "dockerfile": "node.Dockerfile",
    },
}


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
    runtime: str = "python",
) -> dict[str, object]:
    """
    Écrit les fichiers dans un dossier temporaire monté en lecture seule et exécute
    le testeur dans un conteneur Docker sans réseau, avec des limites de ressources.

    :param fichiers_tests: mapping {nom_relatif: contenu}
    :param commande: commande à lancer dans le conteneur
    :param delai_secondes: délai maximum en secondes
    :param runtime: image de sandbox ("python" ou "node")
    """
    if runtime not in SANDBOXES_DOCKER:
        raise ValueError(f"Runtime Docker inconnu : {runtime}")
    if commande is None:
        commande = ["python", "-m", "pytest", "-q", "--tb=short"]

    docker = shutil.which("docker")
    if docker is None:
        return {
            "ok": False,
            "code_retour": None,
            "delai_depasse": False,
            "stdout": "",
            "stderr": (
                "Docker est requis pour exécuter les tests. "
                "Installe Docker Desktop et démarre le moteur Docker."
            ),
        }

    sandbox = SANDBOXES_DOCKER[runtime]
    image = sandbox["image"]
    try:
        verification_image = subprocess.run(
            [docker, "image", "inspect", image],
            capture_output=True,
            text=True,
            timeout=10,
        )
    except subprocess.TimeoutExpired as exc:
        return {
            "ok": False,
            "code_retour": None,
            "delai_depasse": False,
            "stdout": _texte(exc.stdout),
            "stderr": _texte(exc.stderr)
            or "Délai dépassé lors de la vérification de l'image Docker.",
        }
    if verification_image.returncode != 0:
        details = verification_image.stderr.strip() or verification_image.stdout.strip()
        dockerfile = Path("docker") / sandbox["dockerfile"]
        return {
            "ok": False,
            "code_retour": verification_image.returncode,
            "delai_depasse": False,
            "stdout": verification_image.stdout,
            "stderr": (
                f"Image Docker {image} indisponible. Vérifie que Docker est démarré "
                f"et construis l'image avec : docker build -f {dockerfile} "
                f"-t {image} docker"
                + (f"\n{details}" if details else "")
            ),
        }

    with tempfile.TemporaryDirectory(prefix="tests_") as dossier_tmp:
        racine = Path(dossier_tmp)

        for nom_relatif, contenu in fichiers_tests.items():
            chemin = nom_relatif.replace("\\", "/")
            parties = Path(chemin)
            if (
                not chemin
                or parties.is_absolute()
                or ".." in parties.parts
                or ":" in chemin
            ):
                raise ValueError(f"Chemin de test interdit : {nom_relatif}")
            cible = racine.joinpath(*parties.parts)
            cible.parent.mkdir(parents=True, exist_ok=True)
            cible.write_text(contenu, encoding="utf-8")

        nom_conteneur = f"bugdoc-tests-{uuid.uuid4().hex}"
        commande_docker = [
            docker,
            "run",
            "--rm",
            "--name",
            nom_conteneur,
            "--network",
            "none",
            "--read-only",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges",
            "--memory",
            "512m",
            "--memory-swap",
            "512m",
            "--cpus",
            "1",
            "--pids-limit",
            "64",
            "--tmpfs",
            "/tmp:rw,noexec,nosuid,size=64m",
            "--env",
            "HOME=/tmp",
            "--env",
            "TMPDIR=/tmp",
            "--mount",
            f"type=bind,source={racine.resolve()},target=/workspace,readonly",
            "--workdir",
            "/workspace",
            image,
            *commande,
        ]
        try:
            resultat = subprocess.run(
                commande_docker,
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
            sortie = _texte(exc.stdout)
            erreur = _texte(exc.stderr) or f"Délai dépassé ({delai_secondes} s)."
            try:
                nettoyage = subprocess.run(
                    [docker, "rm", "--force", nom_conteneur],
                    capture_output=True,
                    text=True,
                    timeout=10,
                )
                if nettoyage.returncode != 0:
                    details = nettoyage.stderr.strip() or nettoyage.stdout.strip()
                    erreur += (
                        "\nImpossible de confirmer l'arrêt du conteneur."
                        + (f" {details}" if details else "")
                    )
            except subprocess.TimeoutExpired:
                erreur += "\nImpossible de confirmer l'arrêt du conteneur Docker."
            return {
                "ok": False,
                "code_retour": None,
                "delai_depasse": True,
                "stdout": sortie,
                "stderr": erreur,
            }


def _texte(valeur: str | bytes | None) -> str:
    if valeur is None:
        return ""
    if isinstance(valeur, bytes):
        return valeur.decode("utf-8", errors="replace")
    return valeur