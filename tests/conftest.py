import shutil
import subprocess

import pytest

from agent.outils import SANDBOXES_DOCKER


def _require_docker_sandboxes(*runtimes):
    docker = shutil.which("docker")
    if docker is None:
        pytest.skip("Docker Engine n'est pas installé.")

    for runtime in runtimes:
        image = SANDBOXES_DOCKER[runtime]["image"]
        try:
            resultat = subprocess.run(
                [docker, "image", "inspect", image],
                capture_output=True,
                text=True,
                timeout=5,
            )
        except (FileNotFoundError, subprocess.TimeoutExpired):
            pytest.skip("Le moteur Docker n'est pas disponible.")
        if resultat.returncode != 0:
            pytest.skip(f"L'image de test {image} n'est pas construite.")


@pytest.fixture
def require_python_sandbox():
    _require_docker_sandboxes("python")


@pytest.fixture
def require_node_sandbox():
    _require_docker_sandboxes("node")


@pytest.fixture
def require_all_sandboxes():
    _require_docker_sandboxes("python", "node")
