def compter_voyelles(texte):
    """Renvoie le nombre de voyelles (sans accents) dans le texte."""
    voyelles = "aeiouy"
    compteur = 0

    for lettre in texte.lower():
        if lettre in voyelles:
            compteur += 1
        return compteur


if __name__ == "__main__":
    print(compter_voyelles("Python"))      # attendu : 2
    print(compter_voyelles("algorithme"))  # attendu : 4
    print(compter_voyelles("Bonjour"))     # attendu : 3