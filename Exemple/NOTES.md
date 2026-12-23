# Bugs et corrections

## 1. addition.py

**Bug :** `input()` renvoie des chaînes de caractères. L’opérateur `+` les colle au lieu de les additionner : avec 2 et 3, on obtient `23`.

```python
# Avant
x = input("Premier nombre : ")
y = input("Deuxième nombre : ")

# Après
x = float(input("Premier nombre : "))
y = float(input("Deuxième nombre : "))
```

**Résultat attendu :** `2.0 + 3.0 = 5.0` (utiliser `int()` pour des entiers uniquement).

## 2. maximum.py

**Bug :** `plus_grand` commence à 0. Si tous les éléments sont négatifs, la fonction renvoie 0, qui n’est pas dans la liste.

```python
# Avant
plus_grand = 0

# Après
plus_grand = liste[0]
```

**Résultat attendu :** `maximum([-8, -3, -15])` renvoie `-3`.

## 3. palindrome.py

**Bug :** `texte.lower()` renvoie une nouvelle chaîne, mais le résultat n’est pas conservé.

```python
# Avant
texte.lower()

# Après
texte = texte.lower()
```

**Résultat attendu :** `est_palindrome("Kayak")` renvoie `True`.

## 4. est_pair.py

**Bug :** la condition teste si le reste vaut 1, ce qui correspond à un nombre impair.

```python
# Avant
if nombre % 2 == 1:

# Après
if nombre % 2 == 0:
```

**Résultat attendu :** `True` pour 0, 2 et 10 ; `False` pour 1 et 7.

## 5. compter_voyelles.py

**Bug :** `return` est indenté dans la boucle `for`. La fonction s’arrête donc après la première lettre.

```python
# Avant
    for lettre in texte.lower():
        if lettre in voyelles:
            compteur += 1
        return compteur

# Après
    for lettre in texte.lower():
        if lettre in voyelles:
            compteur += 1
    return compteur
```

**Résultat attendu :** 2 pour « Python », 4 pour « algorithme », 3 pour « Bonjour ».