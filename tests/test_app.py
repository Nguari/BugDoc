import io
from pathlib import Path
import zipfile

from streamlit.testing.v1 import AppTest

from agent.uml import ResultatUML


def test_interface_analyse_un_fichier_javascript_en_mode_simulation(monkeypatch):
    monkeypatch.setenv("BUGDOC_MODE_SIMULATION", "true")
    chemin_app = Path(__file__).resolve().parents[1] / "app.py"
    app = AppTest.from_file(chemin_app, default_timeout=15).run()
    assert not app.exception

    app.file_uploader[0].upload("demo.js", b"console.log('bugdoc');").run()
    assert not app.exception
    assert any("demo.js" in element.value for element in app.markdown)

    app.button(key="analyser_fichier").click().run()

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

    app.button(key="analyser_fichier").click().run()

    assert not app.exception
    assert app.success


def test_interface_accepte_une_archive_java_et_php(monkeypatch):
    monkeypatch.setenv("BUGDOC_MODE_SIMULATION", "true")
    chemin_app = Path(__file__).resolve().parents[1] / "app.py"
    sortie = io.BytesIO()
    with zipfile.ZipFile(sortie, "w") as archive:
        archive.writestr("demo/src/Main.java", "class Main {}\n")
        archive.writestr("demo/public/index.php", "<?php echo 'ok';\n")
        archive.writestr("demo/pom.xml", "<project />\n")
        archive.writestr("demo/composer.json", "{}\n")

    app = AppTest.from_file(chemin_app, default_timeout=15).run()
    app.file_uploader[0].upload("demo.zip", sortie.getvalue()).run()

    assert not app.exception
    assert any("demo/src/Main.java" in element.value for element in app.code)
    assert any("demo/public/index.php" in element.value for element in app.code)
    assert any("demo/pom.xml" in element.value for element in app.code)

    app.button(key="analyser_fichier").click().run()

    assert not app.exception
    assert app.error


def test_interface_genere_un_diagramme_mermaid_sans_appel_reseau(monkeypatch):
    monkeypatch.setenv("BUGDOC_MODE_SIMULATION", "false")
    monkeypatch.setenv("GEMINI_API_KEY", "cle-de-test")
    appels = []

    def generer_factice(description, type_diagramme, code_precedent=""):
        appels.append((description, type_diagramme, code_precedent))
        return ResultatUML(
            True,
            type_diagramme,
            "classDiagram\n    class Livre",
        )

    monkeypatch.setattr("agent.uml.generer_diagramme", generer_factice)
    chemin_app = Path(__file__).resolve().parents[1] / "app.py"
    app = AppTest.from_file(chemin_app, default_timeout=15).run()
    assert not app.exception
    app.radio(key="mode_app").set_value("Diagramme UML").run()
    app.toggle(key="opt_mermaid").set_value(True).run()

    app.text_area(key="description_diagramme_uml").set_value(
        "Un membre emprunte un livre."
    )
    app.form_submit_button(key="generer_diagramme_uml").click().run()

    assert not app.exception
    assert appels == [
        ("Un membre emprunte un livre.", "Diagramme de classes", "")
    ]
    assert app.session_state["diagramme_uml"]["code"] == (
        "classDiagram\n    class Livre"
    )
    assert any("classDiagram" in element.value for element in app.code)

    app.text_area(key="description_modification_diagramme_uml").set_value(
        "Ajoute la classe Emprunt."
    )
    app.form_submit_button(key="modifier_diagramme_uml").click().run()

    assert not app.exception
    assert appels[1] == (
        "Ajoute la classe Emprunt.",
        "Diagramme de classes",
        "classDiagram\n    class Livre",
    )
