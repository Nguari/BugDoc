def est_palindrome(texte):
    """Indique si le texte est un palindrome, sans tenir compte
    des majuscules ni des espaces."""
    texte.lower()
    texte = texte.replace(" ", "")

    return texte == texte[::-1]


if __name__ == "__main__":
    print(est_palindrome("radar"))
    print(est_palindrome("esope reste ici et se repose"))
    print(est_palindrome("Kayak"))