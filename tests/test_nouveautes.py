import sqlite3
from datetime import UTC, datetime, timedelta

import pytest
from conftest import ALICE, BOB

from agent_immobilier.biens import Fiche, nouveautes
from agent_immobilier.stockage import Stockage

J0 = datetime(2026, 12, 1, 8, tzinfo=UTC)


@pytest.fixture
def base(stockage):
    for qui in (ALICE, BOB):
        stockage.definir_critere(qui, "budget maximum", "400000", "indispensable")
    return stockage


def recevoir(base, date=J0, reference="a", numero=None, prix=390000):
    if numero is None:
        numero = base.ajouter_bien(Fiche(prix=prix, surface=38.0, arrondissement=11), None, date)
    base.ajouter_annonce("Exemple", reference, numero, None, date)
    return numero


def neufs(base, date=J0, qui=ALICE):
    return [b.id for b in nouveautes(base, qui, date, alertes=True)]


def test_nouveau_puis_deja_presente_pour_chacun(base):
    n = recevoir(base)
    assert neufs(base) == [n]
    base.noter_presentation(ALICE, n, 390000, J0)
    assert neufs(base) == []
    assert neufs(base, qui=BOB) == [n]


def test_prix_modifie(base):
    n = recevoir(base)
    base.noter_presentation(ALICE, n, 390000, J0)
    base.completer_bien(n, Fiche(prix=370000), J0)
    assert neufs(base) == [n]
    base.noter_presentation(ALICE, n, 370000, J0)
    assert neufs(base) == []


def test_hors_criteres_puis_prix_qui_y_entre(base):
    n = recevoir(base, prix=450000)
    assert neufs(base) == []
    base.completer_bien(n, Fiche(prix=395000), J0)
    assert neufs(base) == [n]


@pytest.mark.parametrize("jours, attendu", [(29, False), (30, True)])
def test_retour_apres_30_jours_d_absence(base, jours, attendu):
    n = recevoir(base)
    base.noter_presentation(ALICE, n, 390000, J0)
    retour = J0 + timedelta(days=jours)
    recevoir(base, retour, numero=n)
    assert (neufs(base, retour) == [n]) is attendu
    base.noter_presentation(ALICE, n, 390000, retour)
    assert neufs(base, retour) == []


def test_pas_de_retour_si_une_autre_source_l_a_garde_en_ligne(base):
    n = recevoir(base)
    base.noter_presentation(ALICE, n, 390000, J0)
    recevoir(base, J0 + timedelta(days=20), reference="b", numero=n)
    recevoir(base, J0 + timedelta(days=35), numero=n)
    assert neufs(base, J0 + timedelta(days=35)) == []


def test_base_creee_par_une_version_precedente(tmp_path):
    chemin = tmp_path / "ancienne.sqlite3"
    ancienne = Stockage(chemin)
    n = recevoir(ancienne)
    ancienne.fermer()
    with sqlite3.connect(chemin) as c:
        c.execute("ALTER TABLE bien DROP COLUMN retour")
        c.execute("ALTER TABLE utilisateur DROP COLUMN resume_depuis")
    c.close()
    base = Stockage(chemin)
    assert base.biens()[0].id == n and base.biens()[0].retour is None
    assert base.utilisateur(ALICE)["resume_depuis"] is None
    base.fermer()
