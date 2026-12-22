from agent.boucle import corriger_code


def test_la_fausse_boucle_renvoie_un_resultat():
    resultat = corriger_code("exemples")
    assert resultat.succes is True
    assert len(resultat.etapes) == 4