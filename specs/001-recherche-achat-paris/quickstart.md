# Quickstart: valider la première version

Commandes codées : `/start`, `/aide`, `/criteres`, `/recherche`, `/resume`, `/analyse`, `/ajouter`, `/fin`, `/sources`, `/effacer` et `/annuler`.
`/recherche` et `/resume` portent sur les annonces collées à la main et, si une boîte est réglée, sur les alertes reçues. Sans boîte, le jeton du
bot suffit ; tout est décrit dans le [README](../../README.md). La lecture des alertes reste à valider sur de vrais e-mails.

## Préparation

1. Créer le bot avec `@BotFather` dans Telegram.
2. Créer une boîte e-mail dédiée accessible en IMAP.
3. Sur chaque site, créer une alerte d'achat à Paris vers cette boîte, un peu plus large que ses
   critères.
4. Copier `.env.example` vers `.env` et y saisir le jeton du bot et l'accès à la boîte.
   Ne jamais publier ce fichier.

## Tests automatiques

```bash
python -m pytest
```

Attendu : tout passe, sans réseau.

## Validation manuelle

| Essai | Résultat attendu |
|---|---|
| Écrire au bot depuis un second compte | Il répond, sans montrer aucune donnée du premier |
| `/recherche` sans critères | Demande du budget maximum |
| `/recherche` avec critères | Biens conformes en moins de 2 minutes |
| Bien au 5e sans ascenseur | Signalé en point de vigilance |
| Bien au 4e sans ascenseur | Pas signalé pour l'étage |
| Bien sans DPE | « non précisé », bien conservé |
| `/ajouter`, texte collé, `/fin`, confirmation | Bien enregistré, atouts et vigilances affichés |
| `/ajouter` puis `/annuler` | Rien d'enregistré |
| Bien ajouté par un autre utilisateur | Invisible |
| `/resume` réglé quelques minutes plus tard | Un seul résumé, dans les 10 minutes |
| Second résumé sans nouveauté | Court message l'indiquant |
| `/analyse` d'un bien complet | Fourchettes, méthode, période et calcul visibles |
| `/effacer`, puis confirmation | Ses données supprimées, celles des autres intactes |
| Boîte e-mail inaccessible | Annonces connues et problème signalé |

Détails : [commandes](./contracts/commandes-telegram.md), [e-mails](./contracts/alertes-email.md),
[données](./data-model.md).
