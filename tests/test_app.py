import io
from pathlib import Path
import zipfile

from streamlit.testing.v1 import AppTest


def test_interface_analyse_un_fichier_javascript_en_mode_simulation(monkeypatch):
    monkeypatch.setenv("BUGDOC_MODE_SIMULATION", "true")
    chemin_app = Path(__file__).resolve().parents[1] / "app.py"
    app = AppTest.from_file(chemin_app, default_timeout=15).run()
    assert not app.exception

    app.file_uploader[0].upload("demo.js", b"console.log('bugdoc');").run()
    assert not app.exception
    assert any("demo.js" in element.value for element in app.markdown)

    app.button[0].click().run()

    assert not app.exception
    assert app.success
    assert any("nombres[0]" in element.value for element in app.code)


def test_interface_accepte_une_archive_de_projet(monkeypatch):
    monkeypatch.setenv("BUGDOC_MODE_SIMULATION", "true")
    chemin_app = Path(__file__).resolve().parents[1] / "app.py"
    sortie = io.BytesIO()
    with zipfile.ZipFile(sortie, "w") as archive:
        archive.writestr("demo/src/app.js", "module.exports = {};\n")
        archive.writestr("demo/README.md", "# Démo\n")

    app = AppTest.from_file(chemin_app, default_timeout=15).run()
    app.file_uploader[0].upload("demo.zip", sortie.getvalue()).run()

    assert not app.exception
    assert any("demo.zip" in element.value for element in app.markdown)
    assert any("demo/README.md" in element.value for element in app.code)

    app.button[0].click().run()

    assert not app.exception
    assert app.success
