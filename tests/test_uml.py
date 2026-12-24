"""Tests de la génération de diagrammes UML avec un faux Gemini (aucun appel réseau)."""
import pytest

from agent.uml import LIMITE_DESCRIPTION, TYPES, generer_diagramme, nettoyer_code

CLASSES = "classDiagram\n    class Livre {\n        +String titre\n    }\n    Membre --> Livre : emprunte"


class FauxClient:
    def __init__(self, texte=None, erreur=None):
        self.texte, self.erreur, self.models, self.vu = texte, erreur, self, []

    def generate_content(self, model, contents, config):
        self.vu.append((contents, config))
        if self.erreur:
            raise self.erreur
        return type("Reponse", (), {"text": self.texte})()


def test_les_balises_de_code_sont_retirees():
    brut = "Voici :\n```mermaid\n" + CLASSES + "\n```"
    assert nettoyer_code(brut, "classDiagram") == CLASSES


def test_un_mauvais_type_de_diagramme_est_refuse():
    with pytest.raises(ValueError):
        nettoyer_code("graph TD\nA-->B", "classDiagram")


def test_generation_reussie_et_consigne_envoyee():
    faux = FauxClient(CLASSES)
    resultat = generer_diagramme("Un membre emprunte des livres.", "Diagramme de classes", client=faux)
    assert resultat.succes and resultat.code == CLASSES
    contenu, config = faux.vu[0]
    assert "membre emprunte" in contenu
    assert "classDiagram" in config.system_instruction


def test_description_vide_ou_trop_longue():
    faux = FauxClient(CLASSES)
    assert not generer_diagramme("   ", "Diagramme de classes", client=faux).succes
    longue = "x" * (LIMITE_DESCRIPTION + 1)
    assert not generer_diagramme(longue, "Diagramme de classes", client=faux).succes
    assert faux.vu == []  # aucun appel inutile à l'API


def test_une_panne_de_l_api_ne_fait_pas_planter():
    faux = FauxClient(erreur=RuntimeError("réseau coupé"))
    resultat = generer_diagramme("Une école.", "Diagramme de classes", client=faux)
    assert not resultat.succes and "Impossible de joindre Gemini" in resultat.erreur


def test_la_modification_envoie_le_diagramme_precedent():
    faux = FauxClient(CLASSES)
    generer_diagramme("Ajoute Paiement", "Diagramme de classes", code_precedent=CLASSES, client=faux)
    assert CLASSES in faux.vu[0][0] and "Ajoute Paiement" in faux.vu[0][0]


@pytest.mark.parametrize("type_diagramme", list(TYPES))
def test_chaque_type_a_un_mot_cle_et_une_consigne(type_diagramme):
    mot_cle, consigne = TYPES[type_diagramme]
    assert mot_cle and consigne