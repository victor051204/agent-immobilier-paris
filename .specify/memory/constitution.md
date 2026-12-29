# Agent Immobilier Paris Constitution

## Core Principles

### I. Accès par lien, données séparées

- Toute personne qui a le lien du bot peut l'utiliser, sans inscription ni liste d'accès.
- L'agent DOIT répondre seulement en conversation privée et ignorer les groupes.
- Les critères, annonces ajoutées, résumés et historiques d'une personne NE DOIVENT JAMAIS être
  montrés à une autre. Chacun DOIT pouvoir supprimer toutes ses données depuis Telegram.
- Chaque utilisateur DOIT pouvoir avoir ses propres critères de recherche et ses propres alertes.

**Raison** : le bot se transmet de bouche à oreille ; c'est la séparation des données qui protège chacun.

### II. Aucun contact extérieur (NON NÉGOCIABLE)

- L'agent NE DOIT PAS contacter un vendeur, un bailleur, une agence ou un autre tiers, ni remplir
  un formulaire de contact, ni prendre un rendez-vous.
- Il n'envoie de messages qu'aux personnes qui lui ont écrit, sur Telegram.
- Aucune fonction de prise de contact NE DOIT être développée sans amendement de ce principe.

**Raison** : l'agent cherche, analyse et alerte ; toute démarche reste humaine.

### III. Telegram comme seule interface

- Toute fonction destinée aux utilisateurs DOIT être utilisable depuis Telegram.
- Les messages DOIVENT être en français, lisibles sur téléphone et contenir le lien de l'annonce.
- Une même annonce NE DOIT PAS déclencher deux fois la même alerte pour un même utilisateur.
  Un changement, comme une baisse de prix, peut déclencher une nouvelle alerte.

**Raison** : des alertes répétées ou illisibles finissent par être ignorées.

### IV. Données et estimations vérifiables

- Chaque annonce DOIT indiquer sa source et sa date de collecte.
- Chaque estimation DOIT indiquer sa méthode, ses données de comparaison et leur période, et
  s'exprimer en fourchette.
- Une donnée absente DOIT être signalée comme absente, jamais inventée.
- Si les données sont insuffisantes, l'agent DOIT le dire au lieu de donner un prix.

**Raison** : un chiffre faux présenté avec assurance peut coûter très cher.

### V. Sources respectées, données protégées

- Avant d'intégrer une source, ses conditions d'utilisation et son `robots.txt` DOIVENT être
  vérifiés, et le résultat noté dans le plan. Les API et données ouvertes sont prioritaires.
- L'agent NE DOIT PAS contourner un CAPTCHA, un blocage ou une authentification.
- Le dépôt est public : jetons, identifiants Telegram, critères personnels et données collectées
  NE DOIVENT jamais y être commités. Ils viennent de variables d'environnement ou de fichiers
  exclus par `.gitignore`.
- Les données personnelles des annonceurs NE DOIVENT PAS être conservées.

**Raison** : une source bloquée ou un secret publié met tout le projet en danger.

### VI. Simplicité

- La solution la plus simple qui répond au besoin DOIT être choisie.
- Chaque dépendance ou service payant ajouté DOIT être justifié dans le plan, avec son coût.
- Aucune fonction NE DOIT être ajoutée « au cas où ».

**Raison** : un bot partagé entre proches et connaissances n'a pas besoin d'une infrastructure complexe.

## Contraintes techniques

- Langage : Python.
- Interface : bot Telegram.
- Périmètre fonctionnel : recherche d'annonces, estimation des prix, alertes.
- Périmètre géographique : Paris.
- La panne d'une source NE DOIT PAS arrêter les autres ; elle DOIT être journalisée, sans secret
  dans les journaux.

## Méthode de travail

- Chaque fonction suit les étapes spécification, plan, tâches, puis implémentation.
- Le filtrage, l'estimation, le dédoublonnage et la séparation des données DOIVENT avoir des tests
  automatisés, exécutables sans réseau ni vrai compte Telegram.
- Tous les tests DOIVENT passer avant un envoi sur `main`.

## Governance

- Cette constitution prévaut sur les autres pratiques du projet.
- Tout amendement DOIT être approuvé par le propriétaire du dépôt et expliqué dans le commit.
- Versions : MAJEURE pour un principe supprimé ou redéfini, MINEURE pour un ajout, CORRECTIF pour
  une clarification.
- Chaque plan DOIT vérifier sa conformité à ces principes ; tout écart DOIT y être justifié, sauf
  pour le principe II, qui n'admet aucun écart.

**Version**: 2.0.0 | **Ratified**: 2026-12-28 | **Last Amended**: 2026-12-29
