# agent-immobilier-paris

Agent Telegram pour chercher un bien à acheter à Paris, ouvert à toute personne qui a son lien. Il ne contacte jamais personne.

Disponible : régler ses critères (`/criteres`), coller une annonce (`/ajouter`, puis `/fin`),
retrouver les biens qui correspondent (`/recherche`) et recevoir chaque jour les nouveautés
(`/resume 08:00`, heure de Paris), comparer un bien au marché et estimer son rendement locatif brut
(`/analyse 12`). `/effacer` supprime toutes ses données, après confirmation. Pour l'instant, tout repose sur les annonces collées à la main. La lecture des alertes
e-mail n'est pas encore codée.

## Démarrer

Il faut Python 3.12 ou plus récent et un jeton de bot créé avec `@BotFather`.

```bash
python3 -m venv .venv
.venv/bin/pip install -e . pytest
cp .env.example .env
```

Remplir `TELEGRAM_JETON` dans `.env`, sans jamais publier ce fichier. Puis :

```bash
.venv/bin/python -m agent_immobilier
```

Sous Windows, dans PowerShell, les commandes équivalentes sont :

```powershell
py -m venv .venv
.venv\Scripts\python -m pip install -e .
copy .env.example .env
notepad .env
.venv\Scripts\python -m agent_immobilier
```

Le bot répond et envoie les résumés tant que ce programme tourne. S'il était arrêté à l'heure prévue,
le résumé part au redémarrage, le même jour. Les données restent dans `donnees/`, sur cette machine.

## Partager le bot

Envoyer le lien `https://t.me/<nom_du_bot>`, où `<nom_du_bot>` est le nom en « bot » choisi avec `@BotFather`.
Aucune inscription n'est nécessaire. Toute personne qui trouve ce nom dans Telegram peut aussi écrire au bot.
Chacun a ses critères, ses annonces et son résumé, invisibles des autres utilisateurs. La personne qui héberge
le bot peut techniquement les lire dans `donnees/`.

## Données de marché

`/analyse` a besoin des ventes publiques (DVF) et des loyers de référence. Cette commande les télécharge
(environ 200 Mo, quelques minutes) et n'en garde que Paris, sans adresse :

```bash
.venv/bin/python -m agent_immobilier marche
```

À relancer en mai et en novembre, après la publication des nouvelles ventes. En cas d'échec, les
anciennes données sont gardées. Les loyers enregistrés valent jusqu'au 30 juin 2027. Sources :
[ventes DVF](https://www.data.gouv.fr/datasets/demandes-de-valeurs-foncieres-geolocalisees) et
[loyers de référence](https://www.data.gouv.fr/datasets/encadrement-des-loyers-loyers-de-reference-de-toutes-les-villes-encadrees-depuis-2019)
(ODbL, loyerconforme.com).

## Tests

```bash
.venv/bin/python -m pytest
```

Conception : [spécification](specs/001-recherche-achat-paris/spec.md),
[plan](specs/001-recherche-achat-paris/plan.md), [tâches](specs/001-recherche-achat-paris/tasks.md).
