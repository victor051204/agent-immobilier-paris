# agent-immobilier-paris

Agent Telegram privé pour chercher un bien à acheter à Paris. Il ne contacte jamais personne.

Disponible : régler ses critères (`/criteres`), coller une annonce (`/ajouter`, puis `/fin`),
retrouver les biens qui correspondent (`/recherche`) et recevoir chaque jour les nouveautés
(`/resume 08:00`, heure de Paris). Pour l'instant, la recherche et le résumé portent seulement sur les
annonces collées à la main. La lecture des alertes e-mail et l'analyse ne sont pas encore codées.

## Démarrer

Il faut Python 3.12 ou plus récent, un jeton de bot créé avec `@BotFather` et son identifiant
Telegram (un nombre).

```bash
python3 -m venv .venv
.venv/bin/pip install -e . pytest
cp .env.example .env
```

Remplir `TELEGRAM_JETON` et `TELEGRAM_UTILISATEURS` dans `.env`, sans jamais publier ce fichier. Puis :

```bash
.venv/bin/python -m agent_immobilier
```

Le bot répond et envoie les résumés tant que ce programme tourne. S'il était arrêté à l'heure prévue,
le résumé part au redémarrage, le même jour. Les données restent dans `donnees/`, sur cette machine.

## Tests

```bash
.venv/bin/python -m pytest
```

Conception : [spécification](specs/001-recherche-achat-paris/spec.md),
[plan](specs/001-recherche-achat-paris/plan.md), [tâches](specs/001-recherche-achat-paris/tasks.md).
