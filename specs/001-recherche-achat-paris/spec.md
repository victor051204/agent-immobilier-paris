# Feature Specification: Recherche de biens à acheter à Paris

**Feature Branch**: `claude/001-recherche-achat-paris`

**Created**: 2026-12-28

**Status**: Draft

**Input**: User description (résumé) : « Achat, essentiellement pour investir, avec la possibilité d'y
habiter plus tard. Chaque utilisateur cherche son propre bien. Bien préciser les points importants,
comme une terrasse ou un 6e étage sans ascenseur. Différentes commandes : un résumé journalier et
un mode que l'on peut déclencher à tout moment. »

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Définir ma recherche et la lancer à tout moment (Priority: P1)

Un utilisateur enregistre ses critères depuis Telegram, puis demande une recherche quand il
le souhaite. Il reçoit les biens correspondants, avec leurs atouts et leurs points de vigilance.

**Why this priority**: c'est le cœur du besoin ; à elle seule, cette histoire rend l'agent utile.

**Independent Test**: avec un jeu d'annonces connu, enregistrer des critères, lancer la recherche et
vérifier que seuls les biens attendus sont présentés, avec les bons points clés.

**Acceptance Scenarios**:

1. **Given** un utilisateur sans critères, **When** il lance une recherche, **Then** l'agent
   le guide pour saisir au moins un budget maximum avant de chercher.
2. **Given** des critères enregistrés, **When** l'utilisateur lance une recherche, **Then** il reçoit
   les biens correspondants, du plus pertinent au moins pertinent, avec le lien de chaque annonce.
3. **Given** un bien au 6e étage sans ascenseur avec terrasse, **When** il est présenté, **Then** la
   terrasse figure dans les atouts et l'étage sans ascenseur dans les points de vigilance.
4. **Given** aucun bien correspondant, **When** la recherche se termine, **Then** l'agent le dit et
   indique quel critère écarte le plus de biens.
5. **Given** une personne qui découvre le bot, **When** elle lui écrit en privé, **Then** elle peut
   l'utiliser sans inscription et ne voit aucune donnée d'une autre personne.
6. **Given** le texte d'une annonce copié par l'utilisateur, **When** il l'ajoute, **Then** l'agent
   montre les informations reconnues, les atouts et les points de vigilance, puis enregistre le bien
   après confirmation.

---

### User Story 2 - Recevoir un résumé journalier (Priority: P2)

Chaque jour, à l'heure choisie, l'utilisateur reçoit les nouveaux biens correspondant à ses critères
et les changements importants sur les biens déjà présentés.

**Why this priority**: il permet de suivre le marché sans devoir y penser.

**Independent Test**: simuler deux journées d'annonces et vérifier que le second résumé ne contient
que les nouveautés et les changements.

**Acceptance Scenarios**:

1. **Given** un résumé activé, **When** l'heure choisie arrive, **Then** l'utilisateur reçoit un seul
   résumé fondé sur ses propres critères.
2. **Given** un bien déjà présenté et inchangé, **When** le résumé suivant est envoyé, **Then** ce
   bien n'y figure pas.
3. **Given** un bien déjà présenté dont le prix a baissé, **When** le résumé suivant est envoyé,
   **Then** il y figure avec l'ancien et le nouveau prix.
4. **Given** aucune nouveauté, **When** l'heure arrive, **Then** un court message l'indique.
5. **Given** un résumé activé, **When** l'utilisateur le suspend, **Then** il n'en reçoit plus jusqu'à
   sa réactivation, et la recherche à la demande reste disponible.

---

### User Story 3 - Évaluer l'intérêt d'un investissement (Priority: P3)

Pour un bien présenté, l'utilisateur consulte une analyse : position du prix par rapport au marché,
loyer possible, rendement brut et obstacles éventuels à la location.

**Why this priority**: l'achat vise surtout l'investissement, mais l'analyse suppose que la recherche
fonctionne déjà.

**Independent Test**: demander l'analyse d'un bien dont les données de comparaison sont connues et
vérifier les fourchettes, les calculs et les sources affichés.

**Acceptance Scenarios**:

1. **Given** assez de ventes comparables, **When** l'utilisateur demande l'analyse, **Then** il
   reçoit une fourchette de prix, l'écart avec le prix demandé, la méthode et la période des données.
2. **Given** un loyer estimable, **When** l'analyse est affichée, **Then** elle donne une fourchette
   de loyer et de rendement brut, en précisant ce que le calcul n'inclut pas.
3. **Given** trop peu de données comparables, **When** l'analyse est demandée, **Then** l'agent
   indique qu'il ne peut pas estimer, sans donner de chiffre.
4. **Given** une classe énergétique limitant la location, **When** le bien est analysé, **Then** cette
   limite est signalée clairement.

---

### Edge Cases

- **Information absente** (étage, ascenseur, DPE, charges) : afficher « non précisé ». Un bien n'est
  pas écarté pour une information absente, mais le critère non vérifié est signalé.
- **Même bien publié plusieurs fois** : le présenter une seule fois, avec ses différents liens, si le
  rapprochement est fiable ; sinon, garder les annonces séparées.
- **Source indisponible** : présenter les résultats des autres sources et nommer celle qui manque.
- **Annonce retirée** : l'agent ne peut pas toujours le savoir. Il MUST afficher la date de dernière
  réception et ne plus présenter une annonce qui n'a pas été reçue de nouveau depuis 30 jours.
- **Texte collé illisible ou incomplet** : indiquer ce qui manque et demander au moins le prix.
- **Annonce collée déjà connue** : compléter les informations absentes pour cet utilisateur, sans créer
  de doublon.
- **Trop de résultats** : présenter les plus pertinents et permettre d'afficher la suite.
- **Recherche relancée pendant une recherche en cours** : ne pas la lancer deux fois.
- **Modification des critères** : l'appliquer dès la recherche ou le résumé suivant.
- **Prix ou surface manifestement erronés** : signaler l'anomalie et ne pas faire d'estimation.

## Requirements *(mandatory)*

### Functional Requirements

**Accès et critères**

- **FR-001**: L'agent MUST répondre à toute personne qui lui écrit en conversation privée, sans inscription, et ignorer les groupes.
- **FR-002**: Chaque utilisateur MUST avoir ses propres critères, réglages et historique, invisibles
  pour les autres.
- **FR-003**: Les utilisateurs MUST pouvoir créer, consulter, modifier et effacer leurs critères
  depuis Telegram.
- **FR-004**: Les critères MUST couvrir au minimum : budget maximum, surface minimale,
  arrondissements, nombre de pièces, étage, ascenseur, extérieur, classe énergétique et travaux.
- **FR-005**: Les utilisateurs MUST pouvoir marquer chaque critère comme « indispensable » ou
  « souhaité » ; seuls les critères indispensables écartent un bien.

**Recherche et présentation**

- **FR-006**: Les utilisateurs MUST pouvoir lancer une recherche à tout moment par une commande. Elle
  porte sur les annonces déjà reçues des sources, y compris celles arrivées depuis le dernier relevé.
- **FR-024**: L'agent MUST relever chaque jour les annonces des sites dont les conditions et `robots.txt` ne
  l'interdisent pas, et les montrer à tous. Il MUST s'arrêter en cas de refus et le signaler.
- **FR-022**: Les utilisateurs MUST pouvoir ajouter une annonce en collant son texte et, s'ils le
  souhaitent, son lien. L'agent MUST NOT ouvrir ce lien. Il MUST présenter les informations reconnues
  et permettre de les corriger ou d'annuler avant l'enregistrement.
- **FR-023**: Un bien ajouté à la main MUST être visible seulement par la personne qui l'a ajouté, et
  MUST pouvoir être analysé même s'il ne respecte pas ses critères.
- **FR-007**: L'agent MUST limiter les résultats aux biens à vendre situés dans Paris.
- **FR-008**: Chaque bien MUST afficher prix, surface, prix au m², arrondissement, pièces, étage,
  ascenseur, classe énergétique, source, date de collecte et lien.
- **FR-009**: Chaque bien MUST comporter une rubrique « Atouts » signalant notamment : terrasse,
  balcon, jardin, dernier étage, ascenseur, vue dégagée, cave et stationnement.
- **FR-010**: Chaque bien MUST comporter une rubrique « Points de vigilance » signalant notamment :
  étage élevé (à partir du 5e) sans ascenseur, rez-de-chaussée, travaux, mauvaise classe énergétique
  (E, F ou G), charges élevées (plus de 60 €/m² par an, seuil modifiable), bien déjà loué, viager et surface inférieure à 9 m².
- **FR-011**: Les atouts et points de vigilance MUST provenir d'informations présentes dans
  l'annonce ; l'agent MUST NOT les supposer.
- **FR-012**: L'agent MUST reconnaître les annonces déjà présentées à chaque utilisateur.

**Résumé journalier**

- **FR-013**: Les utilisateurs MUST pouvoir activer, suspendre et programmer l'heure de leur résumé.
- **FR-014**: Le résumé MUST contenir uniquement les nouveautés et les changements importants :
  modification de prix, ou annonce reçue de nouveau après au moins 30 jours d'absence (retour en vente
  possible, à présenter comme tel).

**Analyse**

- **FR-015**: Les utilisateurs MUST pouvoir demander l'analyse de tout bien présenté.
- **FR-016**: Les estimations de prix et de loyer MUST être des fourchettes accompagnées de leur
  méthode, de leurs sources et de leur période.
- **FR-017**: Le rendement brut MUST être le loyer annuel estimé divisé par le prix d'achat, frais
  d'acquisition estimés inclus, et le calcul MUST être visible.
- **FR-018**: L'analyse MUST signaler les règles connues limitant la location ou le loyer, avec leur
  source et leur date de vérification.
- **FR-019**: L'agent MUST NOT présenter ses analyses comme un conseil financier ou une garantie.

**Aide et limites**

- **FR-020**: Une commande d'aide MUST lister toutes les commandes en langage simple.
- **FR-021**: L'agent MUST NOT contacter de tiers ni proposer de le faire.

### Key Entities

- **Utilisateur** : toute personne qui écrit au bot ; possède ses critères, ses réglages et son historique.
- **Critère** : exigence de recherche, indispensable ou souhaitée.
- **Annonce** : publication d'une source, avec son lien, sa date de collecte et ses informations.
- **Bien** : logement à vendre, regroupant une ou plusieurs annonces, ses atouts et ses points de
  vigilance.
- **Analyse** : estimations d'un bien à une date donnée, avec méthode, données et limites.
- **Résumé** : sélection journalière envoyée à un utilisateur.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Un nouvel utilisateur enregistre ses critères et lance sa première recherche en moins de
  3 minutes.
- **SC-002**: 95 % des recherches à la demande donnent leurs premiers résultats en moins de 2 minutes.
- **SC-003**: 95 % des résumés arrivent dans les 10 minutes suivant l'heure choisie.
- **SC-004**: Aucun bien présenté ne contredit un critère indispensable lorsque l'information figure
  dans l'annonce.
- **SC-005**: Sur un échantillon de 50 annonces vérifiées à la main, au moins 90 % des atouts et points
  de vigilance mentionnés dans l'annonce sont signalés, et aucun n'est inventé.
- **SC-006**: 100 % des estimations affichent une fourchette, une méthode et une période.
- **SC-007**: Une personne qui découvre le bot peut l'utiliser aussitôt, et ne voit aucune donnée d'une autre.

## Assumptions

- Le « mode que l'on peut déclencher à tout moment » est une recherche immédiate et ponctuelle. Les
  alertes en temps réel, dès la parution d'une annonce, sont hors périmètre de cette version.
- Le résumé est désactivé au départ ; l'heure proposée par défaut est 8 h, heure de Paris.
- Chaque utilisateur a un seul ensemble de critères actif dans cette version.
- L'occupation future du bien est prise en compte par les atouts et points de vigilance, sans analyse
  distincte.
- Le rendement net, la fiscalité et le financement sont hors périmètre de cette version.
- « Paris » désigne les 20 arrondissements ; la petite couronne est hors périmètre.
- La couverture du marché dépend des alertes e-mail officielles que les utilisateurs créent sur chaque
  site. L'agent ne lit aucun site d'annonces directement : les conditions vérifiées pendant le plan
  l'interdisent ou ne l'autorisent pas clairement.
- Les règles de location (classe énergétique, encadrement des loyers) évoluent et MUST être vérifiées
  auprès de sources officielles pendant le plan.
