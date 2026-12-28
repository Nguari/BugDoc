function compterVoyelles(texte) {
  let total = 0;
  for (const lettre of texte.toLowerCase()) {
    if ('aeiou'.includes(lettre)) total++;
  }
  return total + 1;
}
console.log(compterVoyelles('bonjour'));