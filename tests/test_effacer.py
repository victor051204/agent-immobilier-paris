"""/effacer : tout supprimer pour une personne, et seulement pour elle."""

from conftest import ALICE, BOB
from telegram import Update
from test_bot_ajout import ANNONCE, coller
from test_bot_recherche import ajouter

CONFIRMER = "Tout supprimer"


def contenu(telegram):
    """Toutes les lignes de la base, table par table."""
    base = telegram.stockage.connexion
    tables = [x[0] for x in base.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
    return {t: [tuple(x) for x in base.execute(f"SELECT * FROM {t}")] for t in tables if t != "sqlite_sequence"}


def remplir(telegram, qui):
    telegram.stockage.definir_critere(qui, "budget maximum", "400000", "indispensable")
    coller(telegram, ANNONCE, qui=qui)
    telegram.appuyer("Enregistrer", qui)
    telegram.ecrire("/resume 08:00", qui)
    telegram.ecrire("/recherche", qui)


def test_rien_n_est_supprime_sans_confirmation(telegram):
    remplir(telegram, ALICE)
    avant = contenu(telegram)
    texte = telegram.ecrire("/effacer")
    assert "définitif" in texte and "critères" in texte
    assert contenu(telegram) == avant
    assert "Rien n'a été supprimé" in telegram.appuyer("Annuler")
    assert contenu(telegram) == avant


def test_supprime_tout_pour_la_personne_et_rien_pour_les_autres(telegram):
    partage = ajouter(telegram)
    telegram.stockage.connexion.execute("INSERT INTO vente VALUES ('2026-01-01', 400000, 40, 2, 11)")
    remplir(telegram, BOB)
    avant = contenu(telegram)
    remplir(telegram, ALICE)
    assert contenu(telegram) != avant
    telegram.ecrire("/effacer")
    assert "supprimé" in telegram.appuyer(CONFIRMER)
    assert contenu(telegram) == avant
    assert partage in {b.id for b in telegram.stockage.biens()}


def test_les_donnees_ne_restent_pas_dans_le_fichier(telegram, tmp_path):
    fichier = tmp_path / "donnees" / "test.sqlite3"
    remplir(telegram, ALICE)
    assert b"exemple.fr/ad/42" in fichier.read_bytes()
    telegram.ecrire("/effacer")
    telegram.appuyer(CONFIRMER)
    assert b"exemple.fr/ad/42" not in fichier.read_bytes()


def test_bouton_perime_reutilise_ou_d_une_autre_personne(telegram):
    remplir(telegram, ALICE)
    telegram.ecrire("/effacer")
    ancien = telegram.boutons()["🗑 " + CONFIRMER]
    avant = contenu(telegram)
    assert "expiré" in telegram.toucher(ancien, BOB)
    telegram.ecrire("/effacer")
    assert "expiré" in telegram.toucher(ancien)
    assert contenu(telegram) == avant
    telegram.ecrire("/effacer")
    actuel = telegram.boutons()["🗑 " + CONFIRMER]
    telegram.toucher(actuel)
    telegram.stockage.definir_critere(ALICE, "pièces", "2", "souhaité")
    assert "expiré" in telegram.toucher(actuel)
    assert "pièces" in telegram.stockage.criteres(ALICE)


def test_une_autre_commande_annule_la_demande(telegram):
    remplir(telegram, ALICE)
    telegram.ecrire("/effacer")
    bouton = telegram.boutons()["🗑 " + CONFIRMER]
    telegram.ecrire("/annuler")
    assert "expiré" in telegram.toucher(bouton)
    assert telegram.stockage.criteres(ALICE)


def test_attend_la_fin_d_une_recherche_ou_d_un_resume(telegram):
    """Sinon, la recherche réécrirait l'historique après la suppression."""
    ajouter(telegram)
    remplir(telegram, ALICE)
    message = {"update_id": 998, "message": telegram._message("/effacer", ALICE, None)}
    telegram.pendant_releve = Update.de_json(message, telegram.application.bot)
    assert "Une recherche est en cours" in telegram.ecrire("/recherche")

    # Demande faite avant le résumé journalier, confirmée pendant sa préparation.
    telegram.pendant_releve = None
    telegram.ecrire("/effacer")
    bouton = telegram.boutons()["🗑 " + CONFIRMER]
    conversation = next(
        h.callback.__self__ for g in telegram.application.handlers.values() for h in g if hasattr(h.callback, "__self__")
    )
    conversation.en_recherche.add(ALICE)
    assert "Une recherche est en cours" in telegram.toucher(bouton)
    assert telegram.stockage.criteres(ALICE)
    conversation.en_recherche.clear()
    telegram.toucher(bouton)
    assert contenu(telegram)["critere"] == [] and contenu(telegram)["presentation"] == []


def test_refuse_pendant_un_ajout(telegram):
    telegram.ecrire("/ajouter")
    assert "ajout est en cours" in telegram.ecrire("/effacer")


def test_apres_suppression_plus_de_resume_ni_de_suite_et_on_peut_recommencer(telegram):
    ajouter(telegram, 7)
    remplir(telegram, ALICE)
    suite = telegram.boutons()["Voir la suite"]
    telegram.ecrire("/effacer")
    telegram.appuyer(CONFIRMER)
    assert "expiré" in telegram.toucher(suite)
    telegram.maintenant = telegram.maintenant.replace(day=29)
    assert telegram.minute() == []
    assert "désactivé" in telegram.ecrire("/resume")
    assert "budget maximum" in telegram.ecrire("/recherche")
    telegram.ecrire("400 000")
    telegram.appuyer("Indispensable")
    assert "7 biens" in telegram.ecrire("/recherche")
