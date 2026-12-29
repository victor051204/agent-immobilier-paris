# Tasks: Recherche d'achat à Paris

**Input**: documents de `specs/001-recherche-achat-paris/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/, quickstart.md

**Tests**: obligatoires pour le filtrage, les estimations, le rapprochement et la séparation des données
(constitution v1.2.0). Ils sont écrits avant le code et tournent sans réseau ni Telegram.

## Format : `[ID] [P?] [Story] Description`

- **[P]** : réalisable en parallèle (fichiers différents, aucune dépendance en attente)
- **[US1]**, **[US2]**, **[US3]** : récit utilisateur concerné
- **⛔** : attend un élément extérieur, indiqué dans la tâche

Le code est dans `src/agent_immobilier/`, les tests dans `tests/`.

## Phase 1: Setup

- [X] T001 Créer `pyproject.toml` (Python ≥ 3.12, `python-telegram-bot` 22.x seule dépendance d'exécution, pytest pour les tests), `src/agent_immobilier/__init__.py` et `src/agent_immobilier/extraction/__init__.py`
- [X] T002 [P] Exclure `.env`, `donnees/` et les e-mails originaux dans `.gitignore`
- [X] T003 [P] Créer `.env.example` avec les noms des réglages seulement, sans aucune valeur réelle
- [X] T004 [P] Bloquer tout accès réseau pendant les tests dans `tests/conftest.py`

## Phase 2: Foundational

**But** : un bot qui démarre et répond à toute personne, en conversation privée. Bloque tous les récits.

- [X] T005 [P] Tester les réglages manquants ou invalides, sans afficher de secret, dans `tests/test_config.py`
- [X] T006 [P] Tester la création de la base, l'unicité des critères et la séparation entre utilisateurs dans `tests/test_stockage.py`
- [X] T007 [P] Tester la réponse à toute personne en privé et l'absence totale de réponse aux groupes, pour messages, commandes et boutons, dans `tests/test_acces.py` (FR-001, SC-007)
- [X] T008 Lire et valider les réglages dans `src/agent_immobilier/config.py` ; la boîte e-mail reste facultative pour permettre `/ajouter` seul
- [X] T009 Créer la base SQLite et les tables Utilisateur et Critère dans `src/agent_immobilier/stockage.py`, selon `data-model.md` : `Utilisateur.telegram_id`, `Utilisateur.resume_actif`, `Utilisateur.resume_heure`, `Utilisateur.dernier_resume`, `Critère.nom`, `Critère.niveau`
- [X] T010 Créer le bot, le contrôle d'accès placé avant toute commande, `/start` et `/aide` dans `src/agent_immobilier/bot.py` (FR-001, FR-020) ; `/aide` ne liste que les commandes déjà disponibles
- [X] T011 Créer le démarrage et un journal sans secret ni contenu d'annonce dans `src/agent_immobilier/__main__.py`

**Point de contrôle** : `python -m pytest` passe ; le bot répond en conversation privée et ignore les groupes.

## Phase 3: User Story 1 - Rechercher à tout moment (Priority: P1) 🎯 MVP

**But** : enregistrer ses critères, ajouter une annonce à la main, puis rechercher parmi les biens connus.

**Test indépendant** : avec des critères et des annonces d'exemple, `/recherche` ne présente que les
biens conformes, avec atouts, vigilances et informations manquantes.

### Étape A : critères et `/ajouter`, sans boîte e-mail

- [X] T012 [P] [US1] Tester l'extraction sur des textes fictifs (étage, ascenseur, DPE, charges, négations, informations absentes) dans `tests/test_extraction_commun.py` (FR-008 à FR-011)
- [X] T013 [P] [US1] Tester filtrage, classement, seuils de vigilance (4e et 5e sans ascenseur, charges de 60 €/m² et au-delà), rapprochement et version privée dans `tests/test_biens.py` (FR-005, FR-007, FR-012, FR-023, SC-004)
- [X] T014 [P] [US1] Tester `/criteres`, `/ajouter`, `/fin`, `/annuler`, correction et confirmation dans `tests/test_bot_ajout.py` : rien d'enregistré avant confirmation, lien jamais ouvert, coordonnées non conservées (FR-003, FR-004, FR-022)
- [X] T015 [US1] Ajouter les tables Bien, Annonce, Prix observé et Présentation dans `src/agent_immobilier/stockage.py`, selon `data-model.md` : `Bien.id`, `Bien.prix`, `Bien.surface`, `Bien.arrondissement`, `Bien.ajoute_par`, `Bien.pieces`, `Bien.etage`, `Bien.ascenseur`, `Bien.dpe`, `Bien.charges_annuelles`, `Bien.mentions`, `Annonce.source`, `Annonce.reference`
- [X] T016 [US1] Extraire les informations, atouts et vigilances d'un texte dans `src/agent_immobilier/extraction/commun.py`, selon `Bien.mentions` de `data-model.md`
- [X] T017 [US1] Programmer filtrage, classement, rapprochement, état actif ou ancien et visibilité privée dans `src/agent_immobilier/biens.py`, selon `Bien.ajoute_par` et la section Annonce de `data-model.md`
- [X] T018 [US1] Programmer `/criteres` avec saisie guidée et niveau de chaque critère dans `src/agent_immobilier/bot.py` (FR-003 à FR-005)
- [X] T019 [US1] Programmer `/ajouter` dans `src/agent_immobilier/bot.py`, selon `contracts/commandes-telegram.md` (FR-022, FR-023)

**Point de contrôle A** : une vraie annonce leboncoin collée dans Telegram est lue, corrigée et enregistrée.

### Étape B : recherche

- [X] T020 [P] [US1] Tester `/recherche` dans `tests/test_bot_recherche.py` : budget absent, pages de 5, aucun résultat, recherche déjà en cours, source en échec, texte échappé (FR-006, FR-008)
- [X] T021 [US1] Programmer l'affichage d'un bien et `/recherche` sur les biens connus dans `src/agent_immobilier/bot.py`, selon `contracts/commandes-telegram.md`

**Point de contrôle B** : les biens ajoutés à la main sont retrouvés par `/recherche`.

### Étape C : e-mails et première source

- [X] T022 [P] [US1] Tester le relevé avec une fausse boîte dans `tests/test_courrier.py` : expéditeur inconnu, authentification absente ou négative, e-mail illisible, panne d'une source, relevés simultanés, aucune suppression
- [X] T023 [US1] Ajouter la table Relevé dans `src/agent_immobilier/stockage.py`, selon la section Relevé de `data-model.md`
- [X] T024 [US1] Lire la boîte en IMAP chiffré dans `src/agent_immobilier/courrier.py`, selon `contracts/alertes-email.md`
- [ ] T025 [US1] ⛔ Attend de vraies alertes leboncoin : créer un exemple anonymisé dans `tests/exemples/leboncoin.eml` et son test dans `tests/test_extraction_leboncoin.py` ; l'original reste hors du dépôt
- [ ] T026 [US1] Lire les alertes leboncoin dans `src/agent_immobilier/extraction/leboncoin.py` (après T025)
- [X] T027 [US1] Relever la boîte toutes les 15 minutes et avant chaque recherche, un seul relevé à la fois, dans `src/agent_immobilier/__main__.py` et `src/agent_immobilier/bot.py`
- [X] T028 [US1] Programmer `/sources` dans `src/agent_immobilier/bot.py`, avec son test dans `tests/test_bot_sources.py`

**Point de contrôle C** : une alerte reçue apparaît dans `/recherche` en moins de 2 minutes (SC-002).

## Phase 4: User Story 2 - Résumé journalier (Priority: P2)

**But** : recevoir chaque jour les nouveautés et changements utiles.

**Test indépendant** : avec des annonces d'exemple et une horloge simulée, un seul résumé part à l'heure
choisie et ne répète pas les biens inchangés.

- [X] T029 [P] [US2] Tester nouveautés, ancien et nouveau prix, retour après 30 jours et absence de nouveauté dans `tests/test_nouveautes.py` (FR-014)
- [X] T030 [P] [US2] Tester activation, heure invalide, suspension, changement d'heure légale, redémarrage et envoi unique dans `tests/test_resume.py` (FR-013, SC-003)
- [X] T031 [US2] Sélectionner les nouveautés de chaque utilisateur dans `src/agent_immobilier/biens.py`, selon la section Présentation de `data-model.md`
- [X] T032 [US2] Programmer `/resume`, `/resume HH:MM` et `/resume stop` dans `src/agent_immobilier/bot.py`, selon `Utilisateur.resume_actif` et `Utilisateur.resume_heure` de `data-model.md`
- [X] T033 [US2] Vérifier chaque minute les résumés à envoyer dans `src/agent_immobilier/__main__.py`, selon `Utilisateur.dernier_resume` de `data-model.md`

**Point de contrôle** : un seul résumé arrive dans les 10 minutes suivant l'heure choisie.

## Phase 5: User Story 3 - Analyse d'investissement (Priority: P3)

**But** : estimer prix, loyer et rendement d'un bien, avec méthode et limites.

**Test indépendant** : avec un petit jeu de ventes et de loyers fictifs, `/analyse` donne les
fourchettes attendues et refuse d'estimer si les données manquent.

- [X] T034 [P] [US3] Tester sélection des ventes, quartiles, refus sous 20 ventes, loyers, rendement avec 8 % de frais et dates DPE dans `tests/test_marche.py` (FR-016 à FR-018)
- [X] T035 [P] [US3] Tester `/analyse` dans `tests/test_bot_analyse.py` : donnée manquante, bien privé d'un autre, méthode, période et mention obligatoires (FR-015, FR-019, SC-006)
- [X] T036 [US3] Ajouter les tables Vente DVF et Loyer de référence dans `src/agent_immobilier/stockage.py`, selon ces deux sections de `data-model.md`
- [X] T037 [US3] Importer les ventes DVF, sans adresse ni identifiant et par remplacement complet, dans `src/agent_immobilier/marche.py`
- [X] T038 [US3] Confirmer les loyers 2026 et la date de fin de l'encadrement, puis noter le résultat dans `specs/001-recherche-achat-paris/research.md`
- [X] T039 [US3] Importer les loyers de référence vérifiés dans `src/agent_immobilier/marche.py` (après T038)
- [X] T040 [US3] Calculer fourchettes, rendement et règles DPE dans `src/agent_immobilier/marche.py`, selon `research.md`
- [X] T041 [US3] Ajouter la commande manuelle de mise à jour du marché dans `src/agent_immobilier/__main__.py`
- [X] T042 [US3] Programmer `/analyse <numéro>` dans `src/agent_immobilier/bot.py`, selon `contracts/commandes-telegram.md`

**Point de contrôle** : chaque estimation affiche fourchette, méthode, sources, période et calcul.

## Phase 6: Autres sources d'annonces (récit 1)

**But** : ajouter les agences une par une. Chaque source attend un vrai e-mail d'alerte ; si elle n'en
propose pas, elle est écartée et `/ajouter` la remplace. Chaque tâche comprend un exemple anonymisé et son test.

- [ ] T043 [P] [US1] ⛔ Attend une alerte Orpi : `src/agent_immobilier/extraction/orpi.py`, `tests/exemples/orpi.eml` et `tests/test_extraction_orpi.py`
- [ ] T044 [P] [US1] ⛔ Attend une alerte Guy Hoquet : `src/agent_immobilier/extraction/guy_hoquet.py`, `tests/exemples/guy_hoquet.eml` et `tests/test_extraction_guy_hoquet.py`
- [ ] T045 [P] [US1] ⛔ Existence des alertes Laforêt à confirmer : `src/agent_immobilier/extraction/laforet.py`, `tests/exemples/laforet.eml` et `tests/test_extraction_laforet.py`
- [ ] T046 [P] [US1] ⛔ Existence des alertes Century 21 à confirmer : `src/agent_immobilier/extraction/century21.py`, `tests/exemples/century21.eml` et `tests/test_extraction_century21.py`

## Phase 7: Polish & Cross-Cutting Concerns

- [X] T047 [P] Tester `/effacer` dans `tests/test_effacer.py` : confirmation, suppression complète, données des autres intactes (FR-002, FR-003)
- [X] T048 Programmer `/effacer` dans `src/agent_immobilier/stockage.py` et `src/agent_immobilier/bot.py`, selon la section Conservation de `data-model.md`
- [X] T049 [P] Expliquer installation, réglages et démarrage permanent sous Linux dans `README.md`
- [X] T050 Vérifier l'absence de contact extérieur, de lien ouvert et de secret dans `src/agent_immobilier/` (FR-021)
- [ ] T051 ⛔ Attend 50 annonces réelles : mesurer à la main atouts et vigilances (SC-005), sans publier les annonces, et noter seulement le résultat dans `specs/001-recherche-achat-paris/quickstart.md`
- [ ] T052 ⛔ Attend le bot, la boîte et la machine : dérouler la validation manuelle de `specs/001-recherche-achat-paris/quickstart.md`, dont SC-001 à SC-003

## Dependencies & Execution Order

```text
Phase 1 → Phase 2 → US1 étape A → US1 étape B ─┬→ US1 étape C → Phase 6
                                               ├→ US2
                                               └→ US3
```

- Les phases US2 et US3 utilisent les biens de l'étape A et l'affichage de l'étape B ; elles n'attendent pas les e-mails.
- T048 peut être avancée dès la fin de l'étape A et doit précéder tout usage par plusieurs personnes.
- T050 à T052 viennent en dernier. Dans chaque phase, les tests précèdent le code.

## Parallel Example

- Phase 2 : T005, T006 et T007.
- US1 : T012, T013 et T014, puis T020 et T022.
- US2 : T029 et T030. US3 : T034 et T035.
- Phase 6 : une source par personne, après l'étape C.

## Changement du 29 décembre 2026

- [X] T053 Ouvrir le bot à toute personne qui a son lien : retirer `TELEGRAM_UTILISATEURS`, envoyer le résumé à chaque abonné, tester la séparation des données (FR-001, SC-007)
- [X] T054 [US1] Vérifier les conditions et `robots.txt` des sites candidats, puis noter le résultat dans `research.md`
- [X] T055 [US1] Collecter Hosman une fois par jour : `src/agent_immobilier/collecte.py`, `src/agent_immobilier/extraction/hosman.py` et `tests/test_collecte.py` (FR-024)

## Implementation Strategy

1. **Premier essai** : T001 à T019, bot et `/ajouter`, sans boîte e-mail.
2. **MVP** : T020 à T028, recherche puis alertes leboncoin.
3. **Ensuite** : résumé journalier, analyse, autres sources, finitions.

S'arrêter à chaque point de contrôle pour essayer. Tous les tests passent avant tout envoi sur `main`.
