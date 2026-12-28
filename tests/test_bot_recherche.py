from datetime import timedelta

import pytest
from conftest import ALICE, BOB
from test_bot_ajout import ANNONCE, coller

from agent_immobilier.biens import Fiche


def ajouter(telegram, nombre=1, source="Exemple", lien="https://exemple.fr/{}", **champs):
    """Enregistre des biens reçus par tous, sans passer par la conversation."""
    base = dict(prix=390000, surface=38.0, arrondissement=11, pieces=2, etage=3)
    for _ in range(nombre):
        numero = telegram.stockage.ajouter_bien(Fiche(**{**base, **champs}), None, telegram.maintenant)
        telegram.stockage.ajouter_annonce(source, str(numero), numero, lien.format(numero), telegram.maintenant)
    return numero


@pytest.fixture
def budget(telegram):
    for qui in (ALICE, BOB):
        telegram.stockage.definir_critere(qui, "budget maximum", "400000", "indispensable")


def test_sans_budget_la_saisie_est_guidee(telegram):
    ajouter(telegram)
    texte = telegram.ecrire("/recherche")
    assert "budget maximum" in texte and "#1" not in texte and telegram.releves == 0
    telegram.ecrire("400 000")
    assert "/recherche" in telegram.appuyer("Indispensable")
    assert "#1" in telegram.ecrire("/recherche")


def test_presentation_complete(telegram, budget):
    ajouter(telegram, etage=6, ascenseur=False, mentions={"terrasse"})
    telegram.stockage.definir_critere(ALICE, "classe énergétique", "D", "indispensable")
    texte = telegram.ecrire("/recherche")
    for attendu in (
        "1 bien correspond",
        "#1 · 11e · 38 m² · 2 pièces",
        "390 000 € (10 263 €/m²)",
        "Étage : 6e · Ascenseur : non · DPE : non précisé",
        "Atouts : terrasse",
        "Points de vigilance : 6e étage sans ascenseur",
        "À vérifier : classe énergétique",
        "Source : Exemple, reçue le 28/12/2026",
        "https://exemple.fr/1",
    ):
        assert attendu in texte


def test_du_plus_pertinent_au_moins_pertinent_sans_les_biens_ecartes(telegram, budget):
    telegram.stockage.definir_critere(ALICE, "pièces", "3", "souhaité")
    ajouter(telegram, prix=500000)
    ajouter(telegram, pieces=2)
    ajouter(telegram, pieces=3)
    texte = telegram.ecrire("/recherche")
    assert "#1 " not in texte and texte.index("#3 ") < texte.index("#2 ")


def test_pages_de_cinq(telegram, budget):
    ajouter(telegram, 12)
    vus = [telegram.ecrire("/recherche")]
    ancien = next(iter(telegram.boutons().values()))
    vus += [telegram.appuyer("Voir la suite"), telegram.appuyer("Voir la suite")]
    assert [t.count("€/m²") for t in vus] == [5, 5, 2]
    assert all(f"#{n} · " in "\n".join(vus) for n in range(1, 13))
    assert telegram.boutons() == {}
    assert "expiré" in telegram.toucher(ancien)


def test_la_suite_respecte_les_criteres_modifies(telegram, budget):
    ajouter(telegram, 6)
    ajouter(telegram, prix=300000)
    telegram.ecrire("/recherche")
    suite = next(iter(telegram.boutons().values()))
    telegram.stockage.definir_critere(ALICE, "budget maximum", "350000", "indispensable")
    texte = telegram.toucher(suite)
    assert "#7 " in texte and "#6 " not in texte


def test_la_suite_reste_personnelle(telegram, budget):
    ajouter(telegram, 6)
    telegram.ecrire("/recherche")
    suite = next(iter(telegram.boutons().values()))
    assert "expiré" in telegram.toucher(suite, BOB)
    assert "#6 " in telegram.toucher(suite, ALICE)


def test_aucun_resultat_nomme_le_critere_le_plus_bloquant(telegram, budget):
    telegram.stockage.definir_critere(ALICE, "pièces", "3", "indispensable")
    ajouter(telegram, 2, prix=500000, pieces=3)
    ajouter(telegram, prix=500000, pieces=2)
    texte = telegram.ecrire("/recherche")
    assert "Aucun" in texte and "budget maximum (3 sur 3)" in texte and "pièces" not in texte


def test_aucune_annonce_connue_ou_recente(telegram, budget):
    assert "/ajouter" in telegram.ecrire("/recherche")
    ajouter(telegram)
    telegram.maintenant += timedelta(days=31)
    assert "/ajouter" in telegram.ecrire("/recherche")


def test_une_seule_recherche_a_la_fois_par_personne(telegram, budget):
    ajouter(telegram)
    texte = telegram.ecrire_ensemble(("/recherche", ALICE), ("/recherche", ALICE))
    assert "déjà en cours" in texte and texte.count("#1 ") == 1 and telegram.releves == 1
    assert "#1 " in telegram.ecrire("/recherche")
    assert telegram.ecrire_ensemble(("/recherche", ALICE), ("/recherche", BOB)).count("#1 ") == 2


def test_recherche_possible_apres_une_erreur(telegram, budget, monkeypatch):
    ajouter(telegram)
    with monkeypatch.context() as m:
        m.setattr(telegram.stockage, "biens", lambda: 1 / 0)
        assert "problème" in telegram.ecrire("/recherche")
    assert "#1 " in telegram.ecrire("/recherche")


def test_source_en_echec_signalee_avec_les_annonces_connues(telegram, budget):
    ajouter(telegram)
    telegram.sources_en_echec = ["leboncoin"]
    texte = telegram.ecrire("/recherche")
    assert "leboncoin" in texte and "#1 " in texte


def test_texte_envoye_sans_mise_en_forme(telegram, budget):
    ajouter(telegram, source="<b>A & B_*", lien="https://exemple.fr/?a=1&b=<i>_*")
    texte = telegram.ecrire("/recherche")
    assert "<b>A & B_*" in texte and "https://exemple.fr/?a=1&b=<i>_*" in texte
    assert not any("parse_mode" in donnees for _, donnees in telegram.envois)


def test_annonce_deja_presentee_et_changement_de_prix(telegram, budget):
    numero = ajouter(telegram)
    assert "Nouveau pour toi" in telegram.ecrire("/recherche")
    texte = telegram.ecrire("/recherche")
    assert "Déjà présenté le 28/12/2026" in texte and "Nouveau" not in texte
    assert "Nouveau pour toi" in telegram.ecrire("/recherche", BOB)
    telegram.stockage.completer_bien(numero, Fiche(prix=370000), telegram.maintenant)
    assert "prix passé de 390 000 € à 370 000 €" in telegram.ecrire("/recherche")


def test_bien_ajoute_a_la_main_retrouve_par_son_auteur_seulement(telegram, budget):
    coller(telegram, ANNONCE)
    enregistrer = next(d for t, d in telegram.boutons().items() if "Enregistrer" in t)
    assert "ajout est en cours" in telegram.ecrire("/recherche")
    telegram.toucher(enregistrer)
    texte = telegram.ecrire("/recherche")
    assert "#1 · 11e" in texte and "Source : Ajoutée à la main, le 28/12/2026" in texte
    assert "#1" not in telegram.ecrire("/recherche", BOB)


def test_aide_mentionne_la_recherche(telegram):
    assert "/recherche" in telegram.ecrire("/aide")
