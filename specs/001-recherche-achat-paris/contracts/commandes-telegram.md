# Contract: commandes Telegram

Toute personne peut écrire au bot en conversation privée. Un groupe ne reçoit **aucune réponse**.

| Commande | Effet |
|---|---|
| `/start`, `/aide` | Liste les commandes en langage simple |
| `/criteres` | Affiche et modifie ses critères, avec leur niveau |
| `/recherche` | Relève les nouveaux e-mails puis présente les biens, 5 par 5 |
| `/ajouter` | Ajoute une annonce en collant son texte |
| `/analyse <numéro>` | Prix, loyer, rendement et règles de location |
| `/resume` | Affiche l'état du résumé |
| `/resume 08:00` | Active le résumé à cette heure |
| `/resume stop` | Suspend le résumé |
| `/sources` | Dernière collecte des sites, dernière réception et problèmes de chaque source |
| `/effacer` | Supprime ses données, après confirmation |

## Ajouter une annonce

1. `/ajouter` : l'agent demande le texte et, si possible, le lien.
2. L'utilisateur colle un ou plusieurs messages, puis envoie `/fin`. `/annuler` abandonne à tout moment.
3. L'agent affiche ce qu'il a reconnu, avec « non précisé » pour le reste.
4. L'utilisateur confirme, corrige un champ ou annule. Rien n'est enregistré avant sa confirmation.
5. Le bien reçoit un numéro, utilisable avec `/analyse`.

Le prix est obligatoire et le bien doit être à Paris. Le lien n'est jamais ouvert. Les noms, téléphones
et adresses e-mail d'annonceurs ne sont pas conservés. La source affichée est « Ajoutée à la main ».

## Cas particuliers

- `/recherche` sans budget : l'agent guide la saisie.
- `/recherche` déjà en cours : l'agent le dit et n'en lance pas une seconde.
- Aucun résultat : l'agent indique le critère qui écarte le plus de biens.
- Relevé en échec : l'agent répond avec les annonces connues et nomme la source concernée.
- `/analyse` sans prix, surface ou arrondissement : l'agent indique la donnée manquante.

## Présentation d'un bien

```text
#42 · 11e · 38 m² · 2 pièces
390 000 € (10 263 €/m²)
Étage : 6e · Ascenseur : non · DPE : non précisé
Atouts : terrasse
Points de vigilance : 6e étage sans ascenseur
À vérifier : classe énergétique
Source : Orpi, reçue le 28/12/2026
<lien>
```

Exemple fictif. Chaque analyse affiche méthode, sources, période, calcul du rendement et la mention
« Estimation indicative, pas un conseil financier ».
