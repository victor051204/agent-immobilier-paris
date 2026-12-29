# Research: Recherche d'achat à Paris

Vérifications faites le 28 décembre 2026. Il s'agit d'une lecture des conditions, pas d'un avis
juridique.

## 1. Accès aux annonces

**Decision**: une boîte e-mail dédiée reçoit les alertes officielles créées par chaque utilisateur.
L'agent la lit en IMAP et n'ouvre aucun lien reçu. Depuis le 29 décembre 2026, il lit aussi une fois par
jour les pages publiques « achat Paris » de Hosman, seul site vérifié qui ne l'interdit pas.

**Rationale**: les autres sites vérifiés interdisent, bloquent ou n'autorisent pas clairement une lecture automatique.

| Source | Constat | Lecture directe | Alerte e-mail |
|---|---|---|---|
| leboncoin | `robots.txt` interdit l'accès automatique sans autorisation ; une requête d'essai a reçu une erreur 403 et un CAPTCHA | Non | Existe ; fréquence à confirmer |
| [Guy Hoquet](https://www.guy-hoquet.com) | Conditions, art. 4.1 et 8 : robots et moyens automatiques interdits | Non | Prévue à l'art. 5.5 |
| [Laforêt](https://www.laforet.com) | Extraction et réutilisation interdites sans accord écrit | Non | À confirmer |
| [Orpi](https://www.orpi.com/informations-legales/) | Usage personnel permis, mais toute reproduction exige un accord écrit ; `/recherche/*` interdit aux robots | Non, ambigu | Proposée sur le site |
| [Century 21](https://www.century21.fr/fiches/mentions/) | Reproduction des pages et données interdite sans autorisation ; `/annonces/achat-*` interdit aux robots | Non | À confirmer |
| Foncia | Accès refusé (403) lors de la vérification | Non | Non vérifiée |
| [Hosman](https://www.hosman.co) | `robots.txt` laisse libres `/b/achat-paris-*` et `/a/*` ; conditions et mentions légales lues le 29/12/2026 : aucune clause sur les robots ou l'extraction ; textes et photos lui appartiennent | **Oui** | Inutile |

Sites écartés le 29 décembre 2026 :

| Site | Motif |
|---|---|
| Stéphane Plaza | Robots et extraction interdits par les conditions |
| Nestenn, Consultants Immobilier, Liberkeys, immobilier.notaires.fr, Agorastore | Reproduction ou usage des données interdits sans accord |
| Citya, efficity, iad, Paru Vendu, Nexity | Pages d'annonces, ou site entier, interdits aux robots |
| PAP, Safti, encheres-publiques.com | Accès refusé (403) |
| Licitor, Barnes, Lafo | Conditions introuvables, donc non confirmés |
| Capifrance, Optimhome, Bien'ici | Conditions non lues |
| ERA, cessions de l'État | Sites injoignables lors de la vérification |

**Lecture de Hosman**: `robots.txt` relu avant chaque collecte ; 20 pages, 4 secondes entre deux ; arrêt au
premier refus et nouvel essai 6 heures plus tard. Seuls les faits et le lien sont gardés : ni texte, ni photo,
ni nom d'agent. Essai réel du 29/12/2026 : 63 annonces à Paris. Une page montre au plus 9 biens, la liste
peut donc être incomplète dans les arrondissements les plus fournis.

**Complément**: avec `/ajouter`, l'utilisateur colle lui-même le texte d'une annonce qu'il consulte.
L'agent n'accède pas au site. Cela pallie les e-mails incomplets et les sites sans alerte.

**Conséquences**: la recherche porte seulement sur les annonces reçues, collectées ou ajoutées ; un retrait de vente n'est pas
toujours détectable ; certains détails peuvent manquer.

**Alternatives considered**: lecture des autres sites (conditions défavorables) ; outil non officiel
leboncoin (bloqué, contraire au principe V) ; accord écrit des réseaux (possible plus tard, à demander
par les utilisateurs eux-mêmes).

## 2. Telegram

**Decision**: [`python-telegram-bot`](https://pypi.org/project/python-telegram-bot/) 22.x, en
interrogation régulière (*polling*).

**Rationale**: dépendance directe unique (`httpx`), et aucun port à exposer. Une boucle interne
remplace son module de planification optionnel.

**Alternatives considered**: [`aiogram`](https://pypi.org/project/aiogram/), qui a plus de dépendances.

## 3. Prix du marché

**Decision**: [DVF géolocalisé](https://www.data.gouv.fr/datasets/demandes-de-valeurs-foncieres-geolocalisees/),
Licence Ouverte 2.0, fichiers nationaux annuels filtrés sur Paris.

**Rationale**: gratuit et officiel. Sur Paris en 2025, 29 502 ventes simples d'un seul appartement, de
273 (1er arrondissement) à 3 078 (15e). Les fichiers par département sont annoncés comme bientôt
supprimés : l'agent n'en dépend pas.

**Méthode**: ventes d'un seul appartement, même arrondissement, surface à ±25 %, 24 derniers mois
disponibles. La fourchette va du premier au troisième quartile du prix au m². Sous 20 ventes,
l'agent répond que les données sont insuffisantes.

**Limites à afficher**: DVF paraît deux fois par an et n'indique ni étage, ni ascenseur, ni DPE, ni
état. Les données ne servent jamais à identifier un vendeur ou un acheteur.

**Alternatives considered**: estimateurs commerciaux (conditions et méthode non maîtrisées).

## 4. Loyers

**Decision**: loyers de référence de l'encadrement, de la valeur de référence à la valeur majorée.

**Sources**:
- [Ville de Paris](https://opendata.paris.fr/explore/dataset/logement-encadrement-des-loyers/), ODbL,
  années 2019 à 2025 ;
- [fichier de loyerconforme.com](https://www.data.gouv.fr/datasets/encadrement-des-loyers-loyers-de-reference-de-toutes-les-villes-encadrees-depuis-2019),
  ODbL, tiers, valeurs du 1er juillet 2026 au 30 juin 2027. Ses valeurs 2026 doivent être comparées à
  [l'arrêté publié par la DRIHL](https://www.drihl.ile-de-france.developpement-durable.gouv.fr/renouvellement-2026-de-l-arrete-annuel-d-a1512.html)
  avant usage. **Contrôle fait le 28 décembre 2026** : les 2 560 loyers (référence et majoré) sont
  identiques à ceux des 32 fichiers de la
  [carte officielle de l'État](http://www.referenceloyer.drihl.ile-de-france.developpement-durable.gouv.fr/paris/).
  L'import refuse toute valeur différente grâce à une empreinte. À refaire chaque année.

**Méthode**: selon le nombre de pièces, vide ou meublé. Si le quartier ou l'époque de construction
manque, la fourchette couvre toutes les valeurs possibles de l'arrondissement. L'agent précise que
c'est une référence réglementaire, pas un loyer garanti.

## 5. Rendement brut

**Decision**: loyer annuel estimé ÷ (prix affiché + frais d'acquisition estimés).

**Hypothèse**: frais de 8 % du prix dans l'ancien, modifiables et affichés dans le calcul. Ce taux est
un choix de conception, à vérifier auprès d'un notaire.

## 6. Classe énergétique et location

**Decision**: une table datée dans `config.py`, affichée avec sa source et sa date de vérification.

| Classe | Non décente à compter du (métropole) |
|---|---|
| G | 1er janvier 2025 |
| F | 1er janvier 2028 |
| E | 1er janvier 2034 |

Source : [Service-public](https://www.service-public.gouv.fr/particuliers/actualites/A17975?lang=fr).
Le [ministère](https://www.ecologie.gouv.fr/politiques-publiques/interdiction-location-gel-loyers-passoires-energetiques)
donne le même calendrier et indique le gel des loyers des classes F et G.

**À surveiller** (28 décembre 2026) : le calendrier reste en vigueur, mais sa suppression ou son
assouplissement est débattu au Parlement, avec un examen annoncé au Sénat en janvier 2027
([MeilleursAgents](https://edito.meilleursagents.com/conseils-d-experts/louer/interdiction-de-louer-passoires-thermiques-dpe-reste-t-obligatoire-article),
[PAP](https://www.pap.fr/actualites/interdiction-de-louer-cest-fini-les-passoires-thermiques-de-retour-sur-le-marche/a32630) ;
sources de presse). L'analyse l'indique. Mettre à jour `INTERDICTION_DPE` et `DEBAT_DPE` après le vote.

**Encadrement des loyers à Paris** : prolongé de deux ans par la loi n° 2026-1072 du 21 novembre 2026.
Les loyers de référence actuels valent jusqu'au 30 juin 2027, montants inchangés
([communiqué de la DRIHL du 26 novembre 2026](https://www.drihl.ile-de-france.developpement-durable.gouv.fr/IMG/pdf/20261126_-_cp_prolongation_encadrement_loyers_paris.pdf)).
La date de fin exacte du dispositif n'est donnée que par la presse : elle n'est pas affichée.

## 7. Charges élevées

**Decision**: signaler au-delà de **60 €/m² par an**, seuil modifiable.

**Rationale**: choix de conception, au-dessus des moyennes trouvées :
[32,90 €](https://www.moneyvox.fr/actu/41436/immobilier-les-charges-de-copropriete-a-32,90-euros-par-an-par-m2-assure-a-paris)
(FNAIM, non daté) et
[45 à 55 €](https://homeselect.paris/blog/charges-copropriete-guide-acheteur/) (professionnel). Ces
chiffres proviennent d'extraits de recherche et servent seulement d'ordre de grandeur.

## 8. Hébergement

**Decision**: tout ordinateur Linux allumé en continu convient, chez un utilisateur ou loué. Le choix
se fait au moment de l'installation. Le bot y tourne comme service systemd (`deploiement/`), sans port ouvert.

**Coût**: données et bibliothèques gratuites. Le prix d'une machine louée est à vérifier chez
l'hébergeur au moment de la commande. Aucun
service payant n'est requis par la conception.
