# Implementation Plan: Recherche d'achat à Paris

**Branch**: `claude/001-recherche-achat-paris` | **Date**: 2026-12-28 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/001-recherche-achat-paris/spec.md`

## Summary

Un bot Telegram en Python, ouvert à toute personne qui a son lien. Il relève une boîte e-mail dédiée qui
reçoit les alertes officielles des sites d'annonces, en extrait les biens, les filtre selon les
critères de chacun et les présente à la demande ou dans un résumé journalier. Chacun peut aussi coller
une annonce dans Telegram avec `/ajouter`. L'analyse
d'investissement s'appuie sur des données ouvertes : ventes DVF et loyers de référence.

L'agent lit une fois par jour les pages publiques de Hosman, seul site vérifié qui ne l'interdit pas. Il
n'ouvre aucun autre site d'annonces, ni aucun lien reçu. Les raisons sont dans
[research.md](./research.md).

## Technical Context

**Language/Version**: Python 3.12 ou plus récent

**Primary Dependencies**: `python-telegram-bot` 22.x, seule dépendance d'exécution. Le reste vient de
la bibliothèque standard : `imaplib`, `email`, `html.parser`, `sqlite3`, `csv`, `zoneinfo`.

**Storage**: un fichier SQLite local, hors du dépôt

**Testing**: `pytest`, sans réseau, sans compte Telegram et sans boîte e-mail réelle

**Target Platform**: une machine Linux allumée en continu ; aucun port entrant à ouvrir

**Project Type**: service unique (bot)

**Performance Goals**: premiers résultats en moins de 2 minutes (SC-002) ; résumé dans les 10 minutes
suivant l'heure choisie (SC-003)

**Constraints**: données séparées par personne ; aucun contact avec des tiers ; secrets et données hors du dépôt public

**Scale/Scope**: bouche à oreille (quelques dizaines de personnes, hypothèse), 20 arrondissements, quelques milliers d'annonces conservées au plus

## Constitution Check

*GATE: vérifié avant la recherche, puis de nouveau après la conception.*

| Principe | Avant | Après | Application |
|---|---|---|---|
| I. Accès par lien, données séparées | OK | OK | Conversations privées seulement ; toute donnée personnelle est rattachée à un utilisateur |
| II. Aucun contact extérieur | OK | OK | Le code n'envoie aucun e-mail et n'écrit qu'aux personnes qui lui ont écrit |
| III. Telegram, en français | OK | OK | Seule interface ; lien de l'annonce toujours présent ; historique par utilisateur |
| IV. Données honnêtes | OK | OK | Source et date partout ; fourchettes ; « non précisé » ; refus d'estimer sous 20 ventes |
| V. Sources et secrets | OK | OK | Conditions vérifiées (voir research.md) ; alertes officielles, données ouvertes et pages publiques de Hosman, sans contournement |
| VI. Simplicité | OK | OK | Une dépendance d'exécution, un processus, un fichier SQLite |

Aucun écart à justifier.

## Project Structure

### Documentation (this feature)

```text
specs/001-recherche-achat-paris/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── commandes-telegram.md
│   └── alertes-email.md
└── tasks.md             # créé plus tard par /speckit-tasks
```

### Source Code (repository root)

```text
pyproject.toml
.env.example                 # noms des réglages, sans valeur
.gitignore                   # .env, donnees/, exemples d'e-mails réels
src/agent_immobilier/
├── __main__.py              # démarrage
├── config.py                # réglages, seuils et règles datées
├── stockage.py              # SQLite
├── courrier.py              # relevé IMAP
├── collecte.py              # lecture quotidienne de Hosman
├── extraction/
│   ├── commun.py            # prix, surface, étage, atouts, vigilance
│   └── <source>.py          # un module par site, ajouté avec un exemple réel
├── biens.py                 # dédoublonnage, filtrage, classement
├── marche.py                # DVF, loyers, rendement
└── bot.py                   # commandes, messages, résumé journalier
tests/
├── exemples/                # e-mails anonymisés
└── test_*.py
```

**Structure Decision**: un seul paquet Python. Un module par source permet d'en ajouter ou d'en
désactiver une sans toucher aux autres.

## Fonctionnement

1. **Relevé** : toutes les 15 minutes, au lancement d'une recherche et juste avant un résumé. Un seul
   relevé à la fois. S'il échoue, l'agent répond avec les annonces déjà connues et le signale.
   La collecte de Hosman a lieu une fois par jour, au premier démarrage ou après minuit, sans mélange avec
   les annonces reçues par e-mail, qui restent réservées à `ALERTES_VISIBLES_PAR`.
2. **Extraction** : l'e-mail est attribué à une source selon son expéditeur. Un e-mail illisible est
   compté et signalé, jamais ignoré en silence.
3. **Présentation** : filtrage par critères indispensables, classement par critères souhaités.
   Une annonce collée avec `/ajouter` suit la même extraction commune, sans module de source, et reste
   privée.
4. **Résumé** : une boucle vérifie chaque minute les heures choisies. La date du dernier envoi est
   conservée, pour éviter un doublon ou un oubli après un redémarrage.
5. **Données de marché** : une commande manuelle télécharge DVF (deux fois par an) et les loyers (une
   fois par an), garde Paris et remplace les tables en une seule opération.

## Ordre de réalisation

1. Socle : réglages, stockage, accès réservé.
2. P1 : critères, extraction commune et `/ajouter`, puis relevé, première source et recherche.
3. P2 : résumé journalier.
4. P3 : données de marché et analyse.
5. Autres sources, une par une.

## Risques

| Risque | Conséquence | Réponse |
|---|---|---|
| Contenu réel des alertes inconnu | Étage, ascenseur, DPE ou charges souvent absents | Lecture générique à l'essai, puis modules écrits sur de vrais exemples ; afficher « non précisé » ; compléter avec `/ajouter` |
| Un site n'offre pas d'alerte | Source absente | Commencer par leboncoin, Orpi et Guy Hoquet |
| Format d'e-mail modifié | Annonces manquées | Compter les échecs et prévenir dans Telegram |
| Alerte trop étroite sur un site | Biens jamais reçus | Créer des alertes plus larges que ses critères |

## Complexity Tracking

Sans objet : aucun écart à la constitution.
