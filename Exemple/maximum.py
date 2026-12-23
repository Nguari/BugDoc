def maximum(liste):
    """Renvoie le plus grand élément d'une liste non vide."""
    plus_grand = 0

    for element in liste:
        if element > plus_grand:
            plus_grand = element

    return plus_grand


if __name__ == "__main__":
    print(maximum([3, 9, 4]))
    print(maximum([12, 7, 1]))
    print(maximum([-8, -3, -15]))