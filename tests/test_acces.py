import pytest
from conftest import ALICE, NOUVEAU

GROUPE = {"id": -5, "type": "group", "title": "G"}
MESSAGES = ["/start", "/aide", "/criteres", "/recherche", "/resume", "/analyse 1", "/ajouter", "/fin", "/annuler", "bonjour"]


@pytest.mark.parametrize("texte", MESSAGES)
def test_toute_personne_recoit_une_reponse(telegram, texte):
    telegram.ecrire(texte, qui=NOUVEAU)
    assert telegram.envois


def test_les_criteres_d_un_nouveau_restent_separes(telegram):
    telegram.stockage.definir_critere(ALICE, "budget maximum", "300000", "indispensable")
    assert telegram.stockage.criteres(NOUVEAU) == {}
    assert "budget maximum" in telegram.ecrire("/recherche", qui=NOUVEAU)


@pytest.mark.parametrize("texte", MESSAGES)
def test_groupe_sans_aucune_reponse(telegram, texte):
    telegram.ecrire(texte, qui=ALICE, chat=GROUPE)
    assert telegram.envois == []


def test_boutons_ignores_dans_un_groupe(telegram):
    telegram.toucher("critere:0", qui=ALICE, chat=GROUPE)
    assert telegram.envois == []


def test_message_modifie_ignore(telegram):
    telegram.ecrire("/start", genre="edited_message")
    assert telegram.envois == []


def test_aide_des_commandes_disponibles(telegram):
    texte = telegram.ecrire("/start")
    assert all(c in texte for c in ("/criteres", "/recherche", "/resume", "/analyse", "/ajouter"))
    assert telegram.ecrire("/aide") == texte
