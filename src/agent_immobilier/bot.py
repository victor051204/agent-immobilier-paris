"""Conversation Telegram : accès, critères, recherche, résumé journalier, analyse et ajout d'une annonce."""

import logging
import re
import secrets
from datetime import UTC, datetime, time

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, LinkPreviewOptions, Update
from telegram.constants import ChatType
from telegram.error import Forbidden
from telegram.ext import (
    Application,
    ApplicationHandlerStop,
    CallbackQueryHandler,
    CommandHandler,
    Defaults,
    MessageHandler,
    TypeHandler,
    filters,
)

from . import biens
from .config import PARIS
from .extraction.alertes import SOURCES
from .extraction.commun import extraire, extraire_lien
from .marche import analyser

journal = logging.getLogger(__name__)
TAILLE_MAX = 30_000
PAGE = 5

AIDE = """Je t'aide à chercher un bien à acheter à Paris.

/criteres : voir et régler tes critères
/recherche : voir les biens qui correspondent à tes critères
/resume : recevoir chaque jour les nouveautés, à l'heure de ton choix
/analyse : estimer le prix, le loyer et le rendement d'un bien, par exemple /analyse 12
/ajouter : coller une annonce pour l'enregistrer
/fin : terminer le collage
/sources : voir d'où viennent les annonces et si tout fonctionne
/annuler : abandonner la saisie en cours
/effacer : supprimer toutes tes données
/aide : revoir ce message

Chaque jour, je relève seul les annonces parisiennes de Hosman. Les autres sites l'interdisent ou me bloquent : colle leurs annonces avec /ajouter.

Je n'ouvre pas les liens que tu colles et je ne contacte personne.

Les autres utilisateurs ne voient ni tes critères ni tes annonces. La personne qui héberge ce bot peut techniquement y accéder."""

EXPIRE = "Ce bouton a expiré. Recommence avec /recherche, /ajouter ou /criteres."
AJOUT_EN_COURS = "Un ajout est en cours. Termine-le avec /fin, ou abandonne-le avec /annuler."
RECHERCHE_EN_COURS = "Une recherche est en cours. Attends ses résultats, puis relance /effacer."
CONFIRMER_EFFACER = """Supprimer toutes tes données ?

Seront supprimés : tes critères, ton résumé journalier, l'historique des biens vus et les annonces que tu as ajoutées.
C'est définitif. Les données des autres personnes ne changent pas."""
EFFACE = """Toutes tes données sont supprimées.

Les messages de cette conversation restent dans Telegram : tu peux les supprimer toi-même. Pour recommencer : /criteres"""
BUDGET = "budget maximum"
PAS_COMPRIS = "Je n'ai pas compris. "
REGLER_RESUME = "Pour choisir l'heure (de Paris) : /resume 08:00\nPour l'arrêter : /resume stop"
SANS_BUDGET = "Il me manque ton budget maximum pour trouver des biens. Indique-le avec /criteres."

EXEMPLES_CRITERES = {
    "budget maximum": "Exemple : 400 000",
    "surface minimale": "Exemple : 25 (en m²)",
    "arrondissements": "Exemple : 10, 11, 20",
    "pièces": "Nombre minimum. Exemple : 2",
    "étage": "Exemples : min 1, max 4, 1 à 4",
    "ascenseur": "Écris « oui », ou « 5e » pour l'exiger seulement à partir du 5e étage",
    "extérieur": "Écris « oui » pour un balcon, une terrasse ou un jardin",
    "classe énergétique": "La moins bonne classe acceptée. Exemple : D",
    "travaux": "Écris « sans » pour éviter les biens avec travaux",
}
CORRECTIONS = {
    "prix": ("Prix", "Exemple : 390 000"),
    "surface": ("Surface", "Exemple : 38,5"),
    "arrondissement": ("Arrondissement", "Exemple : 11"),
    "pieces": ("Pièces", "Exemple : 2"),
    "etage": ("Étage", "Exemple : 4, ou rdc"),
    "ascenseur": ("Ascenseur", "Écris oui ou non"),
    "dpe": ("DPE", "Une lettre de A à G"),
    "charges_annuelles": ("Charges", "Montant annuel, ou par exemple : 150 / mois"),
}


# --- Affichage ---


def _nombre(x):
    return f"{x:,.0f}".replace(",", " ")


def _surface(x):
    return f"{x:g}".replace(".", ",") + " m²"


def _ou_absent(valeur, forme=str):
    return "non précisé" if valeur is None else forme(valeur)


def _rang(n):
    return "1er" if n == 1 else f"{n}e"


def decrire(f, seuil_charges):
    lignes = [
        " · ".join(
            [
                _rang(f.arrondissement) if f.arrondissement else "arrondissement non précisé",
                _surface(f.surface) if f.surface else "surface non précisée",
                f"{f.pieces} pièce{'s' if f.pieces > 1 else ''}" if f.pieces else "pièces non précisées",
            ]
        ),
        f"Prix : {_ou_absent(f.prix, lambda p: _nombre(p) + ' €')}"
        + (f" ({_nombre(f.prix / f.surface)} €/m²)" if f.prix and f.surface else ""),
        f"Étage : {_ou_absent(f.etage, biens.nom_etage)}"
        f" · Ascenseur : {_ou_absent(f.ascenseur, lambda a: 'oui' if a else 'non')}"
        f" · DPE : {_ou_absent(f.dpe)}",
        "Charges : "
        + ("non précisées" if f.charges_annuelles is None else f"{_nombre(f.charges_annuelles)} € par an"),
        "Atouts : " + (", ".join(biens.atouts(f)) or "aucun repéré"),
        "Points de vigilance : " + (", ".join(biens.vigilances(f, seuil_charges)) or "aucun repéré"),
    ]
    if inhabituel := biens.anomalies(f):
        lignes.append(f"À contrôler : {', '.join(inhabituel)}")
    return "\n".join(lignes)


def _jour(date):
    return f"{date.astimezone(PARIS):%d/%m/%Y}"


def _moment(date):
    date = datetime.fromisoformat(date) if isinstance(date, str) else date
    return f"{date.astimezone(PARIS):%d/%m/%Y à %H:%M}"


def presenter(bien, criteres, seuil_charges):
    """Bien enregistré, avec son numéro, ses critères à vérifier, ses sources et ses liens."""
    avis = biens.evaluer(bien, criteres)
    lignes = [f"#{bien.id} · " + decrire(bien, seuil_charges)]
    if avis.ecarte_par:
        lignes.append(f"Hors de tes critères : {', '.join(avis.ecarte_par)}")
    if avis.a_verifier:
        lignes.append(f"À vérifier : {', '.join(avis.a_verifier)}")
    for a in bien.annonces:
        recue = {biens.SOURCE_MANUELLE: ""}.get(a.source, "vue " if a.source in biens.SOURCES_PUBLIQUES else "reçue ")
        lignes.append(f"Source : {a.source}, {recue}le {_jour(a.derniere_reception)}")
        if a.lien:
            lignes.append(a.lien)
    return "\n".join(lignes)


def _deja_vu(bien, precedente):
    if precedente is None:
        texte = "Nouveau pour toi"
    else:
        texte = f"Déjà présenté le {_jour(datetime.fromisoformat(precedente['date']))}"
    if biens.est_de_retour(bien, precedente):
        texte += " · retour en vente possible"
    if ancien := biens.prix_change(bien, precedente):
        texte += f" · prix passé de {_nombre(ancien)} € à {_nombre(bien.prix)} €"
    return texte


def lire_heure(texte):
    """« 08:00 », « 8h30 » ou « 19h »."""
    lu = re.fullmatch(r"([0-9]{1,2})(?::([0-9]{2})|h([0-9]{2})?)", texte.strip().lower())
    if not lu:
        raise ValueError(texte)
    return time(int(lu[1]), int(lu[2] or lu[3] or 0))


def _instant_du_resume(personne, maintenant):
    """Instant prévu pour le résumé d'aujourd'hui, ou None s'il est déjà parti."""
    jour = maintenant.astimezone(PARIS).date()
    if personne["dernier_resume"] == jour.isoformat():
        return None
    # En UTC : deux heures de Paris ne se comparent pas bien autour d'un changement d'heure.
    return datetime.combine(jour, time.fromisoformat(personne["resume_heure"]), PARIS).astimezone(UTC)


def resume_du(personne, maintenant):
    prevu = _instant_du_resume(personne, maintenant)
    if not personne["resume_actif"] or prevu is None or prevu > maintenant:
        return False
    depuis = personne["resume_depuis"]
    return depuis is None or prevu > datetime.fromisoformat(depuis)


def _afficher_critere(nom, valeur):
    match nom:
        case "budget maximum":
            return _nombre(int(valeur)) + " €"
        case "surface minimale":
            return _surface(float(valeur))
        case "arrondissements":
            return ", ".join(_rang(int(x)) for x in valeur.split(","))
        case "pièces":
            return f"{valeur} minimum"
        case "étage":
            bas, haut = valeur.split("-")
            return f"{bas} à {haut}" if bas and haut else f"{bas} minimum" if bas else f"{haut} maximum"
        case "classe énergétique":
            return f"{valeur} ou mieux"
    return valeur


def _clavier(boutons, colonnes=2):
    boutons = [InlineKeyboardButton(texte, callback_data=donnee) for texte, donnee in boutons]
    return InlineKeyboardMarkup([boutons[i : i + colonnes] for i in range(0, len(boutons), colonnes)])


# --- Commandes et boutons ---


class Conversation:
    def __init__(self, bot, reglages, stockage, horloge, releve, collecte=None):
        self.bot = bot
        self.reglages, self.stockage, self.horloge = reglages, stockage, horloge
        self.releve = releve  # renvoie les noms des sources en échec
        self.collecte = collecte  # ne fait rien si le site a déjà été relevé aujourd'hui
        self.en_recherche = set()
        self.suites = {}  # personne -> (jeton du bouton, numéros restant à montrer)

    async def controler_acces(self, update, context):
        """Ouvert à tous, mais en conversation privée seulement : le reste est ignoré en silence."""
        personne, chat = update.effective_user, update.effective_chat
        if (
            not (update.message or update.callback_query)
            or personne is None
            or chat is None
            or chat.type != ChatType.PRIVATE
        ):
            raise ApplicationHandlerStop

    async def aide(self, update, context):
        await self._dire(update, AIDE)

    async def annuler(self, update, context):
        en_cours = bool(context.user_data)
        context.user_data.clear()
        await self._dire(update, "C'est annulé, rien n'a été enregistré." if en_cours else "Aucune saisie en cours.")

    async def _dire(self, update, texte, clavier=None):
        await update.effective_chat.send_message(texte, reply_markup=clavier)

    async def _envoyer(self, uid, texte, clavier=None):
        """En privé, l'identifiant de la conversation est celui de la personne."""
        await self.bot.send_message(uid, texte, reply_markup=clavier)

    async def texte(self, update, context):
        ajout, critere = context.user_data.get("ajout"), context.user_data.get("critere")
        if ajout and ajout["fiche"] is None:
            await self._recevoir_annonce(update, ajout)
        elif ajout and ajout["champ"]:
            await self._corriger(update, ajout)
        elif ajout:
            await self._dire(update, "Utilise les boutons du récapitulatif, ou /annuler.")
        elif critere:
            await self._recevoir_critere(update, critere)
        else:
            await self._dire(update, "Pour coller une annonce, commence par /ajouter. Pour le reste : /aide")

    async def autre(self, update, context):
        await self._dire(update, "Je lis seulement le texte. Pour voir ce que je sais faire : /aide")

    # Critères

    async def criteres(self, update, context):
        if "ajout" in context.user_data:
            await self._dire(update, AJOUT_EN_COURS)
            return
        context.user_data.clear()
        await self._menu_criteres(update)

    async def _menu_criteres(self, update):
        actuels = self.stockage.criteres(update.effective_user.id)
        lignes = ["Tes critères", ""]
        for nom in biens.CRITERES:
            c = actuels.get(nom)
            etat = f"{_afficher_critere(nom, c.valeur)} ({c.niveau})" if c else "non réglé"
            lignes.append(f"{nom.capitalize()} : {etat}")
        boutons = [(nom.capitalize(), f"critere:{i}") for i, nom in enumerate(biens.CRITERES)]
        await self._dire(update, "\n".join([*lignes, "", "Touche un critère pour le modifier, ou lance /recherche."]), _clavier(boutons))

    async def _recevoir_critere(self, update, etat):
        nom = etat["nom"]
        try:
            etat["valeur"] = biens.lire_critere(nom, update.message.text)
        except ValueError:
            await self._dire(update, PAS_COMPRIS + EXEMPLES_CRITERES[nom])
            return
        i = biens.CRITERES.index(nom)
        boutons = [("Indispensable", f"niveau:{i}:indispensable"), ("Souhaité", f"niveau:{i}:souhaité")]
        await self._dire(
            update,
            f"{nom.capitalize()} : {_afficher_critere(nom, etat['valeur'])}\n\n"
            "Indispensable écarte les autres biens. Souhaité sert seulement à classer.",
            _clavier(boutons),
        )

    async def bouton_critere(self, update, context):
        await update.callback_query.answer()
        action, numero, *reste = update.callback_query.data.split(":")
        nom, uid = biens.CRITERES[int(numero)], update.effective_user.id
        if "ajout" in context.user_data:
            await self._dire(update, AJOUT_EN_COURS)
            return
        if action == "critere":
            context.user_data["critere"] = {"nom": nom, "valeur": None}
            existe = nom in self.stockage.criteres(uid)
            await self._dire(
                update,
                f"{nom.capitalize()} : quelle valeur ?\n{EXEMPLES_CRITERES[nom]}",
                _clavier([("Effacer ce critère", f"effacer:{numero}")]) if existe else None,
            )
            return
        if action == "effacer":
            self.stockage.effacer_critere(uid, nom)
        else:
            etat = context.user_data.get("critere")
            if not etat or etat["nom"] != nom or etat["valeur"] is None:
                await self._dire(update, EXPIRE)
                return
            self.stockage.definir_critere(uid, nom, etat["valeur"], reste[0])
        context.user_data.pop("critere", None)
        await self._menu_criteres(update)

    # Recherche

    async def recherche(self, update, context):
        uid = update.effective_user.id
        if "ajout" in context.user_data:
            await self._dire(update, AJOUT_EN_COURS)
            return
        if uid in self.en_recherche:
            await self._dire(update, "Une recherche est déjà en cours. Attends ses résultats.")
            return
        context.user_data.clear()
        if BUDGET not in self.stockage.criteres(uid):
            context.user_data["critere"] = {"nom": BUDGET, "valeur": None}
            await self._dire(update, f"Avant de chercher, quel est ton budget maximum ?\n{EXEMPLES_CRITERES[BUDGET]}")
            return
        self.en_recherche.add(uid)
        try:
            await self._chercher(update, uid)
        except Exception:
            await self._dire(update, "La recherche a rencontré un problème. Réessaie avec /recherche.")
            raise
        finally:
            self.en_recherche.discard(uid)

    async def _chercher(self, update, uid):
        self.suites.pop(uid, None)
        echecs = await self.releve() if self.releve and self.reglages.voit_alertes(uid) else []
        echecs = [*echecs, *self._collectes_en_echec()]
        if echecs:
            await self._dire(
                update, f"Relevé impossible pour : {', '.join(echecs)}. Je réponds avec les annonces déjà connues."
            )
        criteres = self.stockage.criteres(uid)
        connus = biens.visibles(self.stockage, uid, self.horloge(), self.reglages.voit_alertes(uid))
        trouves = biens.selectionner(connus, criteres)
        if not connus:
            await self._dire(
                update,
                "Je n'ai aucune annonce récente pour l'instant. Je relève les sites une fois par jour ; "
                "tu peux aussi en ajouter une avec /ajouter.",
            )
        elif not trouves:
            noms, nombre = biens.criteres_bloquants(connus, criteres)
            await self._dire(
                update,
                "Aucun bien ne correspond à tes critères indispensables.\n"
                f"Ce qui en écarte le plus : {', '.join(noms)} ({nombre} sur {len(connus)}).\n"
                "Pour l'assouplir : /criteres",
            )
        else:
            n = len(trouves)
            await self._dire(
                update,
                "1 bien correspond à tes critères."
                if n == 1
                else f"{n} biens correspondent à tes critères, les plus pertinents d'abord.",
            )
            await self._montrer(uid, trouves, criteres)

    async def _montrer(self, uid, trouves, criteres):
        for bien in trouves[:PAGE]:
            vu = _deja_vu(bien, self.stockage.derniere_presentation(uid, bien.id))
            await self._envoyer(uid, f"{presenter(bien, criteres, self.reglages.seuil_charges)}\n{vu}")
            self.stockage.noter_presentation(uid, bien.id, bien.prix, self.horloge())
        if reste := [b.id for b in trouves[PAGE:]]:
            jeton = secrets.token_hex(3)
            self.suites[uid] = (jeton, reste)
            pluriel = "s" if len(reste) > 1 else ""
            await self._envoyer(
                uid, f"Encore {len(reste)} bien{pluriel} à voir.", _clavier([("Voir la suite", f"suite:{jeton}")])
            )

    async def bouton_suite(self, update, context):
        await update.callback_query.answer()
        uid = update.effective_user.id
        jeton, reste = self.suites.get(uid, (None, []))
        if update.callback_query.data != f"suite:{jeton}":
            await self._dire(update, EXPIRE)
            return
        del self.suites[uid]
        # Les critères ou les annonces ont pu changer depuis la page précédente.
        criteres = self.stockage.criteres(uid)
        connus = biens.visibles(self.stockage, uid, self.horloge(), self.reglages.voit_alertes(uid))
        actuels = biens.selectionner(connus, criteres)
        trouves = [b for b in actuels if b.id in reste]
        if trouves:
            await self._montrer(uid, trouves, criteres)
        else:
            await self._dire(update, "Les biens restants ne correspondent plus. Relance /recherche.")

    # Résumé journalier

    async def analyse(self, update, context):
        uid, saisie = update.effective_user.id, " ".join(context.args).lstrip("# ")
        if not re.fullmatch(r"[0-9]{1,9}", saisie):
            await self._dire(update, "Indique le numéro du bien, par exemple /analyse 12.")
            return
        # Même réponse pour un bien absent et pour celui ajouté par quelqu'un d'autre.
        alertes = self.reglages.voit_alertes(uid)
        for bien in self.stockage.biens():
            if bien.id == int(saisie) and biens.accessible(bien, uid, alertes):
                texte = analyser(bien, self.stockage, self.horloge().astimezone(PARIS).date())
                await self._dire(update, texte)
                return
        await self._dire(update, f"Je ne trouve pas de bien #{saisie}. Les numéros sont dans /recherche.")

    async def sources(self, update, context):
        uid = update.effective_user.id
        lignes = ["Sites relevés chaque jour"]
        collectes = self.stockage.collectes()
        for source in biens.SOURCES_PUBLIQUES:
            etat = collectes.get(source)
            if etat and etat["reussi"]:
                lignes.append(f"{source} : {etat['nombre']} annonces à Paris, relevées le {_moment(etat['reussi'])}")
            else:
                lignes.append(f"{source} : pas encore relevé")
            if etat and etat["echoue"]:
                lignes.append(f"Dernier essai en échec : {_moment(etat['echoue'])}")
        await self._dire(update, "\n".join(lignes))
        if not self.reglages.voit_alertes(uid):
            await self._dire(
                update,
                "Les alertes e-mail ne sont pas actives pour toi : ajoute tes annonces avec /ajouter.\n"
                f"Ton identifiant Telegram : {uid}",
            )
            return
        etat, receptions = self.stockage.etat_courrier(), self.stockage.receptions()
        lignes = ["Alertes e-mail", f"Dernier relevé réussi : {_moment(etat['reussi']) if etat['reussi'] else 'aucun'}"]
        if etat["echoue"]:
            lignes.append(f"Dernier essai en échec : {_moment(etat['echoue'])}")
        lignes.append("")
        for source in SOURCES:
            if r := receptions.get(source):
                lignes.append(
                    f"{source} : dernier e-mail le {_moment(r['reception'])}, "
                    f"{r['lus']} lu(s), {r['illisibles']} non compris"
                )
            else:
                lignes.append(f"{source} : aucun e-mail reçu")
        await self._dire(update, "\n".join(lignes))

    async def resume(self, update, context):
        uid, saisie = update.effective_user.id, " ".join(context.args)
        if not saisie:
            personne = self.stockage.utilisateur(uid)
            etat = f"activé, chaque jour à {personne['resume_heure']}" if personne["resume_actif"] else "désactivé"
            await self._dire(update, f"Résumé journalier : {etat}.\n{REGLER_RESUME}")
            return
        if saisie.lower() == "stop":
            self.stockage.suspendre_resume(uid)
            await self._dire(update, "Résumé journalier suspendu. Pour le reprendre : /resume 08:00")
            return
        try:
            heure = f"{lire_heure(saisie):%H:%M}"
        except ValueError:
            await self._dire(update, PAS_COMPRIS + REGLER_RESUME)
            return
        maintenant = self.horloge()
        self.stockage.regler_resume(uid, heure, maintenant)
        prevu = _instant_du_resume(self.stockage.utilisateur(uid), maintenant)
        jour = "aujourd'hui" if prevu and prevu > maintenant else "demain"
        texte = f"Résumé journalier activé à {heure}, heure de Paris. Prochain envoi : {jour}."
        if BUDGET not in self.stockage.criteres(uid):
            texte += f"\n{SANS_BUDGET}"
        await self._dire(update, texte)

    async def envoyer_resumes(self):
        """Appelée chaque minute ; un résumé manqué part au démarrage suivant, le même jour."""

        def attendus():
            return [
                uid
                for uid in self.stockage.abonnes()
                if uid not in self.en_recherche and resume_du(self.stockage.utilisateur(uid), self.horloge())
            ]

        personnes = attendus()
        if not personnes:
            return
        if self.collecte:  # au démarrage du PC, le résumé attend les annonces du jour
            await self.collecte()
        echecs = await self.releve() if self.releve and any(map(self.reglages.voit_alertes, personnes)) else []
        for uid in attendus():  # relu : un réglage a pu changer pendant le relevé
            if uid in self.en_recherche:
                continue
            self.en_recherche.add(uid)
            try:
                des_alertes = echecs if self.reglages.voit_alertes(uid) else []
                await self._envoyer_resume(uid, [*des_alertes, *self._collectes_en_echec()])
            except Forbidden:  # bot bloqué par la personne : inutile d'insister aujourd'hui
                self._noter_resume(uid)
            except Exception as erreur:
                journal.error("Résumé non envoyé : %s", type(erreur).__name__)
            finally:
                self.en_recherche.discard(uid)

    def _collectes_en_echec(self):
        return [source for source, etat in self.stockage.collectes().items() if etat["echoue"]]

    def _noter_resume(self, uid):
        self.stockage.noter_resume(uid, self.horloge().astimezone(PARIS).date())

    async def _envoyer_resume(self, uid, echecs):
        criteres = self.stockage.criteres(uid)
        trouves = []
        if BUDGET not in criteres:
            texte = SANS_BUDGET
        elif trouves := biens.nouveautes(self.stockage, uid, self.horloge(), self.reglages.voit_alertes(uid)):
            n = len(trouves)
            texte = f"{n} nouveauté{'s' if n > 1 else ''} pour toi."
        else:
            texte = "rien de nouveau pour tes critères."
        if echecs:
            texte += f"\nRelevé impossible pour : {', '.join(echecs)}."
        await self._envoyer(uid, f"Résumé du jour : {texte}" if BUDGET in criteres else f"Résumé du jour\n{texte}")
        # Noté avant les biens : une coupure ne doit pas renvoyer tout le résumé chaque minute.
        self._noter_resume(uid)
        if trouves:
            await self._montrer(uid, trouves, criteres)

    # Suppression de ses données

    async def effacer(self, update, context):
        if "ajout" in context.user_data:
            await self._dire(update, AJOUT_EN_COURS)
            return
        if update.effective_user.id in self.en_recherche:
            await self._dire(update, RECHERCHE_EN_COURS)
            return
        context.user_data.clear()
        jeton = context.user_data["effacement"] = secrets.token_hex(3)
        boutons = [("🗑 Tout supprimer", f"tout_effacer:{jeton}:oui"), ("Annuler", f"tout_effacer:{jeton}:non")]
        await self._dire(update, CONFIRMER_EFFACER, _clavier(boutons))

    async def bouton_effacer(self, update, context):
        await update.callback_query.answer()
        uid = update.effective_user.id
        _, jeton, reponse = update.callback_query.data.split(":")
        if context.user_data.get("effacement") != jeton:
            await self._dire(update, "Ce bouton a expiré. Recommence avec /effacer.")
            return
        if reponse == "oui" and uid in self.en_recherche:  # elle réécrirait l'historique après coup
            await self._dire(update, RECHERCHE_EN_COURS)
            return
        context.user_data.clear()
        if reponse == "oui":
            self.stockage.effacer_utilisateur(uid)
            self.suites.pop(uid, None)
            await self._dire(update, EFFACE)
        else:
            await self._dire(update, "Rien n'a été supprimé.")

    # Ajout d'une annonce

    async def ajouter(self, update, context):
        if "ajout" in context.user_data:
            await self._dire(update, "Un ajout est déjà en cours. Continue, termine avec /fin ou abandonne avec /annuler.")
            return
        context.user_data.clear()
        context.user_data["ajout"] = {"textes": [], "fiche": None, "lien": None, "champ": None, "jeton": None}
        await self._dire(
            update,
            "Colle le texte de l'annonce, en plusieurs messages si besoin, et son lien si tu veux.\n"
            "Puis envoie /fin. Pour abandonner : /annuler",
        )

    async def _recevoir_annonce(self, update, ajout):
        if sum(map(len, ajout["textes"])) + len(update.message.text) > TAILLE_MAX:
            await self._dire(update, "C'est trop long : ce message n'est pas pris en compte. Envoie /fin ou /annuler.")
            return
        ajout["textes"].append(update.message.text)
        await self._dire(update, "Bien reçu. Continue, ou envoie /fin.")

    async def fin(self, update, context):
        ajout = context.user_data.get("ajout")
        if not ajout:
            await self._dire(update, "Aucun ajout en cours. Commence par /ajouter.")
            return
        if ajout["fiche"] is None:
            texte, lien = extraire_lien("\n".join(ajout["textes"]))
            if not texte.strip():
                await self._dire(update, "Colle d'abord le texte de l'annonce : je n'ouvre pas les liens.")
                return
            ajout.update(fiche=extraire(texte), lien=lien, textes=[])
        await self._recapituler(update, ajout)

    def _renouveler(self, ajout):
        """Rend caducs les boutons des messages précédents."""
        ajout["jeton"] = secrets.token_hex(3)
        ajout["champ"] = None
        return ajout["jeton"]

    async def _recapituler(self, update, ajout):
        fiche, jeton = ajout["fiche"], self._renouveler(ajout)
        manque = [nom for nom, v in (("prix", fiche.prix), ("arrondissement", fiche.arrondissement)) if v is None]
        lignes = ["Voici ce que j'ai compris :", "", decrire(fiche, self.reglages.seuil_charges)]
        if ajout["lien"]:
            lignes.append(ajout["lien"])
        lignes.append("")
        if manque:
            lignes.append(f"Pour enregistrer, il manque : {', '.join(manque)}. Le bien doit être à Paris.")
        else:
            lignes.append("Rien n'est encore enregistré. Vérifie, corrige si besoin, puis enregistre.")
        boutons = [] if manque else [("✅ Enregistrer", f"ajout:{jeton}:ok")]
        boutons.append(("❌ Annuler", f"ajout:{jeton}:non"))
        boutons += [(titre, f"ajout:{jeton}:champ:{c}") for c, (titre, _) in CORRECTIONS.items()]
        boutons.append(("Atouts et remarques", f"ajout:{jeton}:mentions"))
        await self._dire(update, "\n".join(lignes), _clavier(boutons))

    async def _corriger(self, update, ajout):
        champ = ajout["champ"]
        try:
            valeur = biens.lire_champ(champ, update.message.text)
        except ValueError:
            await self._dire(update, PAS_COMPRIS + CORRECTIONS[champ][1])
            return
        setattr(ajout["fiche"], champ, valeur)
        await self._recapituler(update, ajout)

    def _clavier_mentions(self, ajout):
        presentes, jeton = ajout["fiche"].mentions, ajout["jeton"]
        boutons = [
            (("✅ " if m in presentes else "▫️ ") + m, f"ajout:{jeton}:mention:{i}") for i, m in enumerate(biens.MENTIONS)
        ]
        return _clavier([*boutons, ("Terminé", f"ajout:{jeton}:recap")])

    async def bouton_ajout(self, update, context):
        await update.callback_query.answer()
        _, jeton, action, *reste = update.callback_query.data.split(":")
        ajout = context.user_data.get("ajout")
        if not ajout or ajout["fiche"] is None or ajout["jeton"] != jeton:
            await self._dire(update, EXPIRE)
        elif action == "ok":
            await self._enregistrer(update, context, ajout)
        elif action == "non":
            await self.annuler(update, context)
        elif action == "champ":
            ajout["champ"] = reste[0]
            titre, exemple = CORRECTIONS[reste[0]]
            await self._dire(update, f"{titre} : quelle valeur ?\n{exemple}\nÉcris « ? » si ce n'est pas précisé.")
        elif action == "mentions":
            self._renouveler(ajout)
            await self._dire(update, "Touche une ligne pour l'ajouter ou la retirer.", self._clavier_mentions(ajout))
        elif action == "mention":
            ajout["fiche"].mentions ^= {biens.MENTIONS[int(reste[0])]}
            await update.callback_query.edit_message_reply_markup(self._clavier_mentions(ajout))
        else:
            await self._recapituler(update, ajout)

    async def _enregistrer(self, update, context, ajout):
        uid, maintenant = update.effective_user.id, self.horloge()
        numero, nouveau = biens.enregistrer_ajout(self.stockage, uid, ajout["fiche"], ajout["lien"], maintenant)
        context.user_data.clear()
        bien = next(b for b in self.stockage.biens(ajoute_par=uid) if b.id == numero)
        self.stockage.noter_presentation(uid, numero, bien.prix, maintenant)
        titre = (
            "Bien enregistré. Toi seul peux le voir."
            if nouveau
            else "Tu avais déjà ajouté ce bien : il est mis à jour."
        )
        fiche = presenter(bien, self.stockage.criteres(uid), self.reglages.seuil_charges)
        await self._dire(update, f"{titre}\n\n{fiche}")


async def signaler_erreur(update, context):
    """Le journal ne reçoit que le type d'erreur, jamais le contenu échangé."""
    journal.error("Erreur pendant un échange : %s", type(context.error).__name__)


def creer_application(reglages, stockage, requete=None, horloge=None, releve=None, collecte=None):
    constructeur = (
        Application.builder()
        .token(reglages.jeton)
        .defaults(Defaults(link_preview_options=LinkPreviewOptions(is_disabled=True)))
    )
    if requete:
        constructeur = constructeur.request(requete).get_updates_request(requete)
    application = constructeur.build()
    c = Conversation(application.bot, reglages, stockage, horloge or (lambda: datetime.now(UTC)), releve, collecte)
    application.add_handler(TypeHandler(Update, c.controler_acces), group=-1)
    application.add_handlers(
        [
            CommandHandler(["start", "aide"], c.aide),
            CommandHandler("criteres", c.criteres),
            # En tâche de fond, pour que le bot réponde aux autres pendant le relevé.
            CommandHandler("recherche", c.recherche, block=False),
            CommandHandler("resume", c.resume),
            CommandHandler("analyse", c.analyse),
            CommandHandler("sources", c.sources),
            CommandHandler("ajouter", c.ajouter),
            CommandHandler("effacer", c.effacer),
            CommandHandler("fin", c.fin),
            CommandHandler("annuler", c.annuler),
            CallbackQueryHandler(c.bouton_critere, r"^(critere|niveau|effacer):"),
            CallbackQueryHandler(c.bouton_effacer, r"^tout_effacer:"),
            CallbackQueryHandler(c.bouton_suite, r"^suite:"),
            CallbackQueryHandler(c.bouton_ajout, r"^ajout:"),
            MessageHandler(filters.COMMAND, c.aide),
            MessageHandler(filters.TEXT, c.texte),
            MessageHandler(filters.ALL, c.autre),
        ]
    )
    application.add_error_handler(signaler_erreur)
    application.bot_data["envoyer_resumes"] = c.envoyer_resumes
    return application
