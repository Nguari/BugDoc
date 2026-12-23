def est_pair(nombre):
    """Renvoie True si le nombre entier est pair, False sinon."""
    if nombre % 2 == 1:
        return True
    return False


if __name__ == "__main__":
    for n in [0, 1, 2, 7, 10]:
        print(f"{n} est pair : {est_pair(n)}")