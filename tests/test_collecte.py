"""Collecte quotidienne : lecture des pages, prudence envers le site, visibilité."""

import asyncio
import sqlite3
from datetime import UTC, datetime, timedelta

import pytest
from conftest import ALICE, NOUVEAU, FauxTelegram

from agent_immobilier import biens
from agent_immobilier.collecte import Collecteur, interdits
from agent_immobilier.extraction.commun import extraire
from agent_immobilier.extraction.hosman import PAGES, lire_page
from agent_immobilier.stockage import Stockage


def carte(ref="abc123", code="75011", ville="paris", prix="450 000 €", etage="6e ét.", plus=""):
    return (
        f'<a href="/a/vente-appartement-45m2-{code}-{ville}-{ref}" class="x"> <p>Paris</p> <p>DPE C</p>{plus}'
        f'<img alt="profil agent" src="https://exemple.fr/camille_exemple.png"/> <p>Rue de l&#39;Essai, {code}</p>'
        f"<p>45,5 m²</p> <p class=pl-3>2p</p> <p>1c</p> <p>{etage}</p> <p>{prix}</p> </a>"
    )


def test_lecture_d_une_carte():
    ((reference, fiche, lien),) = lire_page(carte())
    assert (reference, lien) == ("abc123", "https://www.hosman.co/a/vente-appartement-45m2-75011-paris-abc123")
    assert (fiche.prix, fiche.surface, fiche.pieces) == (450000, 45.5, 2)
    assert (fiche.arrondissement, fiche.etage, fiche.dpe) == (11, 6, "C")
    assert "camille" not in repr(fiche)


def test_rez_de_chaussee_et_16e_nord():
    ((_, fiche, _),) = lire_page(carte(etage="Rdc", code="75116"))
    assert (fiche.etage, fiche.arrondissement) == (0, 16)


@pytest.mark.parametrize(
    "ecartee",
    [carte(plus="<p>Vendu</p>"), carte(code="92100", ville="boulogne-billancourt"), carte(prix="Prix sur demande")],
)
def test_cartes_ecartees(ecartee):
    assert lire_page(ecartee) == []


def test_robots():
    robots = "User-agent: *\nDisallow: /api/*\nDisallow: /fin$\n\nUser-agent: Autre\nDisallow: /b/\n"
    refuse = lambda chemin: any(m.match(chemin) for m in interdits(robots))  # noqa: E731
    assert refuse("/api/x") and refuse("/fin") and not refuse("/fin/x") and not refuse(PAGES[0])


class Site:
    def __init__(self):
        self.robots, self.pages, self.panne, self.lus = "User-agent: *\nDisallow: /api/*", {}, None, []
        self.pages[PAGES[0]] = carte("aaa111") + carte("bbb222", prix="300 000 €")
        self.pages[PAGES[1]] = carte("aaa111")

    def __call__(self, adresse):
        chemin = adresse.removeprefix("https://www.hosman.co")
        self.lus.append(chemin)
        if chemin == self.panne:
            raise OSError("HTTP Error 403: Forbidden")
        return self.robots if chemin == "/robots.txt" else self.pages.get(chemin, "")


@pytest.fixture
def base(tmp_path):
    stockage = Stockage(tmp_path / "base.sqlite3")
    yield stockage
    stockage.fermer()


@pytest.fixture
def collecte(base):
    async def pause(_):
        pass

    site = Site()
    collecteur = Collecteur(base, horloge=lambda: site.maintenant, lire=site, pause=pause)
    site.maintenant = datetime(2026, 12, 28, 12, tzinfo=UTC)
    site.passer = lambda: asyncio.run(collecteur())
    return site


def test_une_fois_par_jour(base, collecte):
    collecte.passer()
    assert collecte.lus == ["/robots.txt", *PAGES]
    assert base.collectes()["Hosman"]["nombre"] == 2  # le doublon ne compte qu'une fois
    collecte.passer()
    assert len(collecte.lus) == 21
    collecte.maintenant += timedelta(hours=11)  # minuit à Paris
    collecte.passer()
    assert len(collecte.lus) == 42


def test_refus_du_site(base, collecte):
    collecte.panne = PAGES[1]
    collecte.passer()
    assert collecte.lus == ["/robots.txt", *PAGES[:2]]  # arrêt immédiat
    assert base.collectes()["Hosman"]["echoue"]
    assert len(biens.visibles(base, NOUVEAU, collecte.maintenant, False)) == 2  # ce qui a été lu reste
    collecte.maintenant += timedelta(hours=5)
    collecte.passer()
    assert len(collecte.lus) == 3
    collecte.panne = None
    collecte.maintenant += timedelta(hours=1)
    collecte.passer()
    assert not base.collectes()["Hosman"]["echoue"]


def test_robots_devenu_restrictif(base, collecte):
    collecte.robots = "User-agent: *\nDisallow: /b/"
    collecte.passer()
    assert collecte.lus == ["/robots.txt"] and base.collectes()["Hosman"]["echoue"]


def test_site_devenu_illisible(base, collecte):
    collecte.pages = {}
    collecte.passer()
    assert base.collectes()["Hosman"]["echoue"]


def test_visible_par_tous_sans_melange_avec_les_alertes(base, collecte):
    fiche = extraire("Appartement 45,5 m² 2 pièces Paris 75011 6e étage 450 000 €")
    lien = "https://www.leboncoin.fr/ad/2900000001"
    biens.enregistrer_alerte(base, "leboncoin", "2900000001", fiche, lien, collecte.maintenant)
    collecte.passer()
    publics = biens.visibles(base, NOUVEAU, collecte.maintenant, False)
    assert len(publics) == 2 and "leboncoin" not in repr(publics)
    assert len(biens.visibles(base, ALICE, collecte.maintenant, True)) == 2  # même bien montré une seule fois


def test_bot(base, collecte):
    telegram = FauxTelegram(base)
    try:
        assert "Hosman : pas encore relevé" in telegram.ecrire("/sources", qui=NOUVEAU)
        collecte.passer()
        assert "Hosman : 2 annonces à Paris, relevées le 28/12/2026" in telegram.ecrire("/sources", qui=NOUVEAU)
        telegram.ecrire("/start", qui=NOUVEAU)
        numero = biens.visibles(base, NOUVEAU, collecte.maintenant, False)[0].id
        assert "Analyse du bien" in telegram.ecrire(f"/analyse {numero}", qui=NOUVEAU)
        base.noter_echec_collecte("Hosman", collecte.maintenant)
        assert "Dernier essai en échec" in telegram.ecrire("/sources", qui=NOUVEAU)
    finally:
        telegram.fermer()


def test_ancienne_base_completee(tmp_path):
    chemin = tmp_path / "base.sqlite3"
    Stockage(chemin).fermer()
    with sqlite3.connect(chemin) as ancienne:
        ancienne.execute("DROP TABLE collecte")
    base = Stockage(chemin)
    assert base.collectes() == {}
    base.fermer()
