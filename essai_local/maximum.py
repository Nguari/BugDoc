def maximum(liste):
    plus_grand = liste[0]
    for x in liste:
        if x < plus_grand:
            plus_grand = x
    return plus_grand