# Contract: alertes e-mail

## Entrée

- Boîte dédiée, lue en IMAP sur connexion chiffrée. L'agent ne supprime et n'envoie aucun message.
- Seuls les domaines des sources connues, inscrits dans le code, sont traités. Le contrôle ajouté par
  notre messagerie (premier `Authentication-Results`, au nom du serveur réglé) doit être positif :
  DMARC, ou DKIM signé par le domaine de la source.
- Le contenu est une donnée non fiable : aucun lien ouvert, aucune image chargée, aucune pièce jointe
  lue. Tout texte est échappé avant l'envoi dans Telegram.

## Sortie d'un module de source

Chaque module reçoit un e-mail et rend une liste d'annonces :

| Champ | Obligatoire |
|---|---|
| `reference` (numéro d'annonce lu dans le lien) | Oui |
| `lien` (domaine attendu de la source), `prix` | Oui |
| `surface`, `arrondissement`, `pieces`, `etage`, `ascenseur`, `dpe`, `charges_annuelles` | Non |
| `texte`, utilisé pour les atouts et vigilances puis oublié | Non |

Un e-mail d'alerte sans annonce lisible est un échec comptabilisé. L'échec d'une source n'arrête pas
les autres.

## Exemples de test

Une lecture générique, commune à toutes les sources, est en service **à l'essai**, testée seulement
sur des e-mails inventés. Elle ne retient pas une annonce sans numéro ni prix lisibles.

Un module n'est accepté qu'avec au moins un e-mail réel anonymisé : adresses, noms, téléphones,
identifiants de compte, jetons de liens et critères retirés. Les originaux restent hors du dépôt.
