def addition(a, b):
    """Renvoie la somme de deux nombres."""
    return a + b


if __name__ == "__main__":
    x = input("Premier nombre : ")
    y = input("Deuxième nombre : ")

    resultat = addition(x, y)
    print(f"{x} + {y} = {resultat}")