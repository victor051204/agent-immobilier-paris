from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from agent_immobilier.biens import (
    Bien,
    Critere,
    Fiche,
    anomalies,
    atouts,
    enregistrer_ajout,
    est_active,
    evaluer,
    lire_critere,
    meme_bien,
    selectionner,
    vigilances,
    visibles,
)

ALICE, BOB = 1, 2
JOUR = datetime(2026, 12, 28, tzinfo=UTC)


def fiche(**champs):
    base = dict(prix=390000, surface=38.0, arrondissement=11, pieces=2, etage=3)
    return Fiche(**{**base, **champs})


def critere(nom, valeur, niveau="indispensable"):
    return {nom: Critere(valeur, niveau)}


@pytest.mark.parametrize(
    "etage, ascenseur, signale", [(4, False, False), (5, False, True), (5, True, False), (5, None, False)]
)
def test_etage_eleve_a_partir_du_cinquieme(etage, ascenseur, signale):
    points = vigilances(fiche(etage=etage, ascenseur=ascenseur))
    assert any("sans ascenseur" in p for p in points) == signale


@pytest.mark.parametrize("charges, signale", [(2280, False), (2281, True), (None, False)])
def test_seuil_des_charges(charges, signale):
    assert any("charges" in p for p in vigilances(fiche(charges_annuelles=charges))) == signale


def test_autres_points():
    f = fiche(surface=8.5, etage=0, dpe="G", ascenseur=True, mentions={"travaux", "déjà loué", "viager", "terrasse"})
    assert len(vigilances(f)) == 6
    assert atouts(f) == ["terrasse", "ascenseur"]
    assert not any("DPE" in p for p in vigilances(fiche(dpe="D")))


def test_valeurs_anormales_signalees():
    assert anomalies(fiche()) == []
    assert anomalies(fiche(prix=39000))
    assert anomalies(fiche(surface=3800.0))


@pytest.mark.parametrize(
    "nom, valeur, conforme, contraire, inconnu",
    [
        ("budget maximum", "390000", {}, {"prix": 390001}, {"prix": None}),
        ("surface minimale", "38", {}, {"surface": 37.9}, {"surface": None}),
        ("arrondissements", "10,11", {}, {"arrondissement": 1}, {"arrondissement": None}),
        ("pièces", "2", {}, {"pieces": 1}, {"pieces": None}),
        ("étage", "1-4", {}, {"etage": 0}, {"etage": None}),
        ("ascenseur", "oui", {"ascenseur": True}, {"ascenseur": False}, {}),
        ("ascenseur", "dès le 5e", {"ascenseur": False}, {"etage": 5, "ascenseur": False}, {"etage": 6}),
        ("classe énergétique", "D", {"dpe": "D"}, {"dpe": "E"}, {}),
        ("travaux", "sans", {"mentions": {"sans travaux"}}, {"mentions": {"travaux"}}, {}),
    ],
)
def test_critere_indispensable(nom, valeur, conforme, contraire, inconnu):
    c = critere(nom, valeur)
    assert evaluer(fiche(**conforme), c).ecarte_par == []
    assert evaluer(fiche(**conforme), c).a_verifier == []
    assert evaluer(fiche(**contraire), c).ecarte_par == [nom]
    absent = evaluer(fiche(**inconnu), c)
    assert (absent.ecarte_par, absent.a_verifier) == ([], [nom])


def test_exterieur_non_mentionne_reste_a_verifier():
    c = critere("extérieur", "oui")
    assert evaluer(fiche(mentions={"balcon"}), c).remplis == 1
    assert evaluer(fiche(), c).a_verifier == ["extérieur"]


def test_souhait_classe_sans_ecarter():
    c = critere("budget maximum", "400000") | critere("classe énergétique", "C", "souhaité")
    mauvais, bon, cher = fiche(dpe="F"), fiche(dpe="B"), fiche(prix=500000, dpe="A")
    assert selectionner([mauvais, bon, cher], c) == [bon, mauvais]


@pytest.mark.parametrize(
    "nom, saisie, attendu",
    [
        ("budget maximum", "400 000 €", "400000"),
        ("budget maximum", "400k", "400000"),
        ("surface minimale", "25,5 m²", "25.5"),
        ("arrondissements", "11e, 10 et 20", "10,11,20"),
        ("pièces", "2", "2"),
        ("étage", "min 1", "1-"),
        ("étage", "max 4", "-4"),
        ("étage", "1 à 4", "1-4"),
        ("ascenseur", "Oui", "oui"),
        ("ascenseur", "5e", "dès le 5e"),
        ("classe énergétique", "d", "D"),
        ("extérieur", "oui", "oui"),
        ("travaux", "sans", "sans"),
    ],
)
def test_saisie_de_critere(nom, saisie, attendu):
    assert lire_critere(nom, saisie) == attendu


@pytest.mark.parametrize(
    "nom, saisie",
    [
        ("budget maximum", "beaucoup"),
        ("budget maximum", "-5"),
        ("arrondissements", "21"),
        ("arrondissements", "11, 93"),
        ("étage", "4 à 1"),
        ("classe énergétique", "H"),
        ("ascenseur", "peut-être"),
    ],
)
def test_saisie_refusee(nom, saisie):
    with pytest.raises(ValueError):
        lire_critere(nom, saisie)


def test_meme_bien_seulement_si_tout_est_connu():
    assert meme_bien(fiche(), fiche())
    assert not meme_bien(fiche(), fiche(prix=380000))
    assert not meme_bien(fiche(etage=None), fiche(etage=None))


def vue(jours, source="Orpi"):
    return SimpleNamespace(source=source, derniere_reception=JOUR - timedelta(days=jours))


def test_annonce_ancienne_apres_30_jours():
    assert est_active(vue(29), JOUR)
    assert not est_active(vue(30), JOUR)


def test_annonce_disparue_du_site_apres_7_jours():
    assert est_active(vue(6, "Hosman"), JOUR)
    assert not est_active(vue(7, "Hosman"), JOUR)


def test_ajout_prive(stockage):
    numero, nouveau = enregistrer_ajout(stockage, ALICE, fiche(), "https://exemple.fr/1", JOUR)
    assert nouveau
    assert [b.id for b in visibles(stockage, ALICE, JOUR, alertes=True)] == [numero]
    assert visibles(stockage, BOB, JOUR, alertes=True) == []
    assert visibles(stockage, ALICE, JOUR + timedelta(days=30), alertes=True) == []


def test_meme_lien_ajoute_par_deux_personnes(stockage):
    a, _ = enregistrer_ajout(stockage, ALICE, fiche(), "https://exemple.fr/1", JOUR)
    b, nouveau = enregistrer_ajout(stockage, BOB, fiche(), "https://exemple.fr/1", JOUR)
    assert nouveau and a != b


@pytest.mark.parametrize("lien", ["https://exemple.fr/1", None])
def test_annonce_connue_completee_sans_doublon(stockage, lien):
    premier, _ = enregistrer_ajout(stockage, ALICE, fiche(charges_annuelles=900), lien, JOUR)
    second, nouveau = enregistrer_ajout(stockage, ALICE, fiche(dpe="D"), lien, JOUR)
    assert (second, nouveau) == (premier, False)
    (bien,) = visibles(stockage, ALICE, JOUR, alertes=True)
    assert (bien.dpe, bien.charges_annuelles) == ("D", 900)


def test_changement_de_prix_conserve(stockage):
    numero, _ = enregistrer_ajout(stockage, ALICE, fiche(), "https://exemple.fr/1", JOUR)
    enregistrer_ajout(stockage, ALICE, fiche(), "https://exemple.fr/1", JOUR)
    enregistrer_ajout(stockage, ALICE, fiche(prix=370000), "https://exemple.fr/1", JOUR)
    assert [p for p, _ in stockage.prix_observes(numero)] == [390000, 370000]


def test_deux_sites_un_seul_bien_mais_deux_annonces_d_un_site_separees(stockage):
    a, _ = enregistrer_ajout(stockage, ALICE, fiche(), "https://un.fr/1", JOUR)
    b, nouveau = enregistrer_ajout(stockage, ALICE, fiche(), "https://deux.fr/9", JOUR)
    c, _ = enregistrer_ajout(stockage, ALICE, fiche(), "https://un.fr/2", JOUR)
    assert a == b and not nouveau and c != a
    bien = next(x for x in visibles(stockage, ALICE, JOUR, alertes=True) if x.id == a)
    assert [x.lien for x in bien.annonces] == ["https://un.fr/1", "https://deux.fr/9"]


def test_version_privee_remplace_le_bien_recu_pour_son_auteur(stockage):
    recu = stockage.ajouter_bien(fiche(), None, JOUR)
    stockage.ajouter_annonce("Orpi", "A1", recu, "https://un.fr/1", JOUR)
    prive, _ = enregistrer_ajout(stockage, ALICE, fiche(dpe="F"), None, JOUR)
    assert [b.id for b in visibles(stockage, ALICE, JOUR, alertes=True)] == [prive]
    assert [b.id for b in visibles(stockage, BOB, JOUR, alertes=True)] == [recu]
    assert isinstance(visibles(stockage, BOB, JOUR, alertes=True)[0], Bien)


def test_presentation_par_utilisateur(stockage):
    numero = stockage.ajouter_bien(fiche(), None, JOUR)
    stockage.noter_presentation(ALICE, numero, 390000, JOUR)
    assert stockage.derniere_presentation(ALICE, numero)["prix_presente"] == 390000
    assert stockage.derniere_presentation(BOB, numero) is None
