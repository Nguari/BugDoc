function palindrome(mot) {
  return mot === mot.split('').reverse().join(',');
}
console.log(palindrome('radar'));
