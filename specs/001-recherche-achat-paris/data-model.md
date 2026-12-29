# Data Model: Recherche d'achat à Paris

Stockage SQLite, dates en UTC, affichage à l'heure de Paris. Montants en euros entiers.

## Utilisateur

| Champ | Règle |
|---|---|
| `telegram_id` | Clé ; créé au premier usage |
| `resume_actif` | Faux par défaut |
| `resume_heure` | 08:00 par défaut |
| `dernier_resume` | Date locale du dernier envoi ; au plus un par jour |
| `resume_depuis` | Instant du dernier réglage ; aucun envoi pour une heure déjà passée à ce moment |

## Critère

`telegram_id`, `nom`, `valeur`, `niveau` (`indispensable` ou `souhaité`). Un seul par nom et par
utilisateur.

Noms : budget maximum, surface minimale, arrondissements, pièces, étage, ascenseur, extérieur, classe
énergétique, travaux. Le budget maximum est requis avant toute recherche.

## Bien

| Champ | Règle |
|---|---|
| `id` | Numéro court utilisé dans les commandes |
| `prix`, `surface` | Positifs ; valeur anormale signalée et exclue des estimations |
| `arrondissement` | 1 à 20, sinon bien ignoré |
| `ajoute_par` | Vide si reçu par e-mail, visible des seules personnes de `ALERTES_VISIBLES_PAR` ; sinon `telegram_id`, seul à voir ce bien |
| `retour` | Date où le bien est réapparu après 30 jours sans annonce active |
| `pieces`, `etage`, `ascenseur`, `dpe`, `charges_annuelles` | Vide = « non précisé » |
| `mentions` | Particularités citées par l'annonce (balcon, travaux…). Atouts et vigilances en sont déduits à l'affichage, jamais enregistrés |

## Annonce

`source`, `reference`, `bien_id`, `lien`, `premiere_reception`, `derniere_reception`. Le couple
(`source`, `reference`) est unique. Un bien a une ou plusieurs annonces.

**Rapprochement** : même référence d'une même source, ou bien, entre sources, mêmes arrondissement,
surface, pièces, étage et prix, tous renseignés. Dans le doute, les biens restent séparés.

Une annonce collée qui correspond à un bien reçu par e-mail crée une version privée, qui remplace ce
bien pour son auteur seulement. Sans lien, sa référence est une empreinte des champs connus. Elle est toujours précédée de l'identifiant de son auteur.

**État** : *active* si reçue depuis moins de 30 jours (7 jours depuis la dernière lecture pour Hosman), sinon *ancienne* et non présentée. Une annonce
ancienne reçue de nouveau est signalée comme « retour en vente possible ».

## Prix observé

`bien_id`, `prix`, `date`. Une ligne à chaque changement.

## Présentation

`telegram_id`, `bien_id`, `prix_presente`, `date`. Sert à repérer nouveautés et changements, pour
chaque utilisateur.

## Relevé

Par source : `source`, `reception` (dernier e-mail), `lus`, `illisibles`. Pour la boîte : dernier message
traité (`validite`, `uid`), dernier relevé `reussi`, dernier échec (`echoue`). Sans contenu ni secret.

## Collecte

Par site lu directement : `source`, `nombre` d'annonces, `reussi` et `echoue` (dates du dernier succès et de l'échec en cours).

## Vente DVF

`date`, `prix`, `surface`, `pieces`, `arrondissement`. Ni adresse ni identifiant conservé.

## Loyer de référence

`debut`, `fin`, `quartier`, `arrondissement`, `pieces`, `epoque`, `meuble`, `reference`, `majore`.

## Conservation

Le texte des e-mails, celui des annonces collées et les coordonnées d'annonceurs ne sont jamais enregistrés dans la base.
`/effacer` supprime critères, réglages, historique et biens ajoutés de l'utilisateur.
