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

Corrections des cinq fichiers JavaScript

## addition.js

Erreur : la fonction soustrait les nombres au lieu de les additionner.

Correction :
```js
function addition(a, b) {
  return a + b;
}
```
Résultat attendu pour `addition(5, 3)` : `8`.

## maximum.js

Erreur : la fonction renvoie le plus petit nombre.

Correction :
```js
function maximum(a, b) {
  if (a > b) return a;
  return b;
}
```
Résultat attendu pour `maximum(4, 9)` : `9`.

## est_pair.js

Erreur : le reste est comparé à 1, ce qui teste si le nombre est impair pour les entiers positifs.

Correction :
```js
function estPair(n) {
  return n % 2 === 0;
}
```
Résultat attendu pour `estPair(4)` : `true`.

## palindrome.js

Erreur : `join(',')` ajoute des virgules entre les lettres du mot inversé.

Correction :
```js
function palindrome(mot) {
  return mot === mot.split('').reverse().join('');
}
```
Résultat attendu pour `palindrome('radar')` : `true`.

## compter_voyelles.js

Erreur : `return total + 1` ajoute une voyelle de trop au résultat.

Correction :
```js
function compterVoyelles(texte) {
  let total = 0;
  for (const lettre of texte.toLowerCase()) {
    if ('aeiou'.includes(lettre)) total++;
  }
  return total;
}
```
Résultat attendu pour `compterVoyelles('bonjour')` : `3`.
