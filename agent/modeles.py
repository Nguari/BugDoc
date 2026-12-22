from dataclasses import dataclass, field


@dataclass
class Etape:
    """Une action de l'agent : l'outil utilisé, ses arguments, le résultat."""
    outil: str
    arguments: dict
    sortie: str


@dataclass
class Resultat:
    """Ce que corriger_code renvoie à l'interface."""
    succes: bool
    explication: str
    code_corrige: dict = field(default_factory=dict)   # {nom_fichier: contenu}
    etapes: list = field(default_factory=list)         # liste d'Etape

