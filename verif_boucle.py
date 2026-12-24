from agent.boucle import corriger_code

resultat = corriger_code("essai_local")

print("Succès :", resultat.succes)
print("Explication :", resultat.explication)
print("Fichiers corrigés :", list(resultat.code_corrige))
print()
for numero, etape in enumerate(resultat.etapes, start=1):
    resume = etape.sortie.replace("\n", " / ")[:100]
    print(f"{numero}. {etape.outil} | {resume}")