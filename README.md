# agent-immobilier-paris

Agent Telegram pour chercher un bien à acheter à Paris, ouvert à toute personne qui a son lien. Il ne contacte jamais personne.

Disponible : régler ses critères (`/criteres`), coller une annonce (`/ajouter`, puis `/fin`),
retrouver les biens qui correspondent (`/recherche`) et recevoir chaque jour les nouveautés
(`/resume 08:00`, heure de Paris), comparer un bien au marché et estimer son rendement locatif brut
(`/analyse 12`). `/effacer` supprime toutes ses données, après confirmation.

Les annonces arrivent de trois façons : relevées chaque jour sur Hosman, reçues par des alertes e-mail, ou
collées à la main avec `/ajouter` (`/sources` montre l'état des deux premières). La lecture des alertes est à l'essai : elle n'a encore été vérifiée sur aucun
vrai e-mail. Le bot ne parcourt aucun
autre site : les autres sites vérifiés l'interdisent, le bloquent ou ne l'autorisent pas clairement.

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

## Recevoir les annonces automatiquement

Sans aucun réglage, le bot relève chaque jour les annonces parisiennes de Hosman (une soixantaine fin 2026),
visibles par tous. Pour les autres sites, il faut des alertes e-mail :

Le bot relève une boîte e-mail toutes les 15 minutes, et avant chaque recherche. Il ne supprime rien, n'envoie
rien et n'ouvre aucun lien. Il reconnaît leboncoin, Orpi, Guy Hoquet, Laforêt et Century 21.

1. Créer une boîte réservée au bot. Avec Gmail, activer la validation en deux étapes, puis créer un
   « mot de passe d'application ».
2. Sur chaque site qui propose des alertes **par e-mail**, enregistrer une recherche d'achat à Paris avec
   cette adresse, plus large que ses critères. Un e-mail transféré depuis une autre boîte peut être refusé.
3. Envoyer `/sources` au bot : il donne son identifiant Telegram.
4. Dans `.env`, remplir `ALERTES_ADRESSE`, `ALERTES_MOT_DE_PASSE` et `ALERTES_VISIBLES_PAR` (cet identifiant),
   puis redémarrer le bot.
5. Après la première alerte, vérifier `/sources`, puis comparer chaque bien avec l'annonce d'origine.

Seules les personnes de `ALERTES_VISIBLES_PAR` voient ces annonces. Avant d'en ajouter, vérifier que les
conditions de chaque site permettent de les partager.

## Faire tourner le bot en permanence

Il faut un ordinateur toujours allumé, par exemple un petit serveur loué (« VPS ») sous Ubuntu 24.04.
Une seule copie du bot peut tourner à la fois : arrêter celle du PC (`Ctrl + C`) avant de démarrer celle du serveur.

Depuis PowerShell, se connecter avec l'adresse et l'utilisateur donnés par l'hébergeur :

```powershell
ssh ubuntu@ADRESSE_DU_SERVEUR
```

Installer le bot sous un utilisateur à part :

```bash
sudo apt update && sudo apt install -y git python3-venv nano
sudo useradd --system --create-home --home-dir /opt/agent-immobilier --shell /usr/sbin/nologin agent
cd /
sudo -u agent git clone -b claude/001-recherche-achat-paris https://github.com/victor051204/agent-immobilier-paris.git /opt/agent-immobilier/bot
sudo -u agent python3 -m venv /opt/agent-immobilier/bot/.venv
sudo -u agent /opt/agent-immobilier/bot/.venv/bin/pip install -e /opt/agent-immobilier/bot
sudo -u agent mkdir -p /opt/agent-immobilier/bot/donnees
sudo install -o agent -g agent -m 600 /opt/agent-immobilier/bot/.env.example /opt/agent-immobilier/bot/.env
```

Remplir le jeton et, si besoin, les alertes (`Ctrl + O`, `Entrée`, `Ctrl + X` pour enregistrer et quitter) :

```bash
sudo nano /opt/agent-immobilier/bot/.env
```

Pour garder les données du PC, une fois son bot arrêté, lancer dans le dossier du projet sur le PC :

```powershell
scp donnees/agent.sqlite3 ubuntu@ADRESSE_DU_SERVEUR:
```

puis sur le serveur :

```bash
sudo install -o agent -g agent -m 600 ~/agent.sqlite3 /opt/agent-immobilier/bot/donnees/agent.sqlite3 && rm ~/agent.sqlite3
```

Télécharger les données de marché, puis démarrer le bot, qui repartira seul après une panne ou un redémarrage :

```bash
sudo -u agent sh -c 'cd /opt/agent-immobilier/bot && .venv/bin/python -m agent_immobilier marche'
sudo cp /opt/agent-immobilier/bot/deploiement/agent-immobilier.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now agent-immobilier
```

Voir s'il tourne et lire ses messages :

```bash
sudo systemctl status agent-immobilier --no-pager
sudo journalctl -u agent-immobilier -n 50 --no-pager
```

Le mettre à jour :

```bash
sudo -u agent git -C /opt/agent-immobilier/bot pull
sudo -u agent /opt/agent-immobilier/bot/.venv/bin/pip install -e /opt/agent-immobilier/bot
sudo systemctl restart agent-immobilier
```

Penser à copier `donnees/agent.sqlite3` ailleurs de temps en temps, ou à activer la sauvegarde de l'hébergeur.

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
