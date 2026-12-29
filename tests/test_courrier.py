"""Alertes e-mail, avec une fausse boîte et des e-mails inventés (aucun vrai exemple à ce jour)."""

import asyncio
import imaplib
import time
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage

import pytest

from agent_immobilier import courrier
from agent_immobilier.biens import visibles
from agent_immobilier.config import Reglages
from agent_immobilier.extraction.alertes import lire_annonces, source_de
from agent_immobilier.stockage import Stockage

JOUR = datetime(2026, 12, 28, 12, tzinfo=UTC)
REGLAGES = Reglages(
    jeton="1:test",
    alertes_adresse="alertes@exemple.fr",
    alertes_mot_de_passe="motsecret",
    alertes_visibles_par=frozenset({1001}),
)
AUTHENTIFIE = "mx.google.com; dkim=pass header.i=@leboncoin.fr header.s=a; dmarc=pass (p=REJECT) header.from=leboncoin.fr"


def bloc(numero=2900000001, prix="450 000 €", surface="45 m²", lieu="Paris 75011"):
    return (
        f'<table><tr><td><a href="https://www.leboncoin.fr/ad/ventes_immobilieres/{numero}?jeton=abc"><img src="x"></a></td>'
        f"<td><p>Appartement 2 pièces {surface}</p><p>{prix}</p><p>{lieu}</p></td></tr></table>"
    )


def email(html, de="Leboncoin <alerte@leboncoin.fr>", authentification=AUTHENTIFIE):
    message = EmailMessage()
    if authentification:
        message["Authentication-Results"] = authentification
    message["From"] = de
    message.set_content("version texte")
    message.add_alternative(f"<html><body>{html}</body></html>", subtype="html")
    return message


class FausseBoite:
    """Sous-ensemble d'IMAP ; toute commande d'écriture est absente, donc échouerait."""

    def __init__(self, messages, validite=7):
        self.messages, self.validite, self.appels = messages, validite, []

    def __call__(self, serveur, timeout):
        self.appels.append(("connexion", serveur, timeout))
        return self

    def __enter__(self):
        return self

    def __exit__(self, *erreur):
        pass

    def login(self, adresse, mot_de_passe):
        self.appels.append(("login",))

    def select(self, dossier, readonly):
        assert readonly
        return "OK", [b"1"]

    def response(self, nom):
        return nom, [str(self.validite).encode()]

    def uid(self, commande, *arguments):
        self.appels.append((commande, *arguments))
        if commande == "SEARCH":
            return "OK", [" ".join(map(str, self.messages)).encode()]
        numero, champs = arguments
        contenu = self.messages[int(numero)]
        if "SIZE" in champs:
            taille = contenu if isinstance(contenu, int) else len(contenu)
            return "OK", [b'1 (UID 1 RFC822.SIZE %d INTERNALDATE "28-Dec-2026 10:00:00 +0000")' % taille]
        assert champs == "(BODY.PEEK[])"
        return "OK", [(b"1 (BODY[] {9}", contenu), b")"]


@pytest.fixture
def stockage(tmp_path):
    base = Stockage(tmp_path / "base.sqlite3")
    yield base
    base.fermer()


def relever(stockage, monkeypatch, messages, maintenant=JOUR, **options):
    contenus = {n: m if isinstance(m, (int, bytes)) else m.as_bytes() for n, m in messages.items()}
    boite = FausseBoite(contenus, **options)
    monkeypatch.setattr(imaplib, "IMAP4_SSL", boite)
    return asyncio.run(courrier.Releveur(REGLAGES, stockage, lambda: maintenant)()), boite


# --- Expéditeur ---


@pytest.mark.parametrize(
    "de, authentification, attendu",
    [
        ("alerte@leboncoin.fr", AUTHENTIFIE, "leboncoin"),
        ("a@mail.leboncoin.fr", "mx.google.com; dkim=pass header.d=leboncoin.fr", "leboncoin"),
        ("alerte@leboncoin.fr", None, None),
        ("alerte@leboncoin.fr", "mx.google.com; dkim=fail header.d=leboncoin.fr; dmarc=fail header.from=leboncoin.fr", None),
        ("alerte@leboncoin.fr", "mx.google.com; dkim=pass header.d=pirate.fr", None),
        ("alerte@leboncoin.fr", "mx.google.com; spf=pass smtp.mailfrom=leboncoin.fr", None),
        ("alerte@leboncoin.fr", "mx.google.com; dkim=fail (dkim=pass; header.d=leboncoin.fr) header.d=x.fr", None),
        ("alerte@leboncoin.fr", AUTHENTIFIE.replace("mx.google.com", "mx.pirate.fr"), None),
        ("alerte@fauxleboncoin.fr", "mx.google.com; dmarc=pass header.from=fauxleboncoin.fr", None),
        ("alerte@leboncoin.fr.pirate.fr", "mx.google.com; dmarc=pass header.from=leboncoin.fr.pirate.fr", None),
        ("a@leboncoin.fr, b@pirate.fr", AUTHENTIFIE, None),
    ],
)
def test_expediteur(de, authentification, attendu):
    assert source_de(email("", de, authentification), "mx.google.com") == attendu


def test_seule_l_authentification_du_haut_compte():
    message = email("", authentification="mx.google.com; dmarc=fail header.from=leboncoin.fr")
    message["Authentication-Results"] = AUTHENTIFIE  # ajoutée par l'expéditeur, donc plus bas
    assert source_de(message, "mx.google.com") is None


# --- Lecture ---


def test_chaque_annonce_garde_ses_valeurs():
    html = "<p>Votre recherche : maximum 900 000 €</p>" + bloc() + bloc(2900000002, "610 000 €", "62 m²", "Paris 75018")
    lues = lire_annonces(html, "leboncoin")
    assert [(r, f.prix, f.surface, f.arrondissement) for r, f, _ in lues] == [
        ("2900000001", 450000, 45, 11),
        ("2900000002", 610000, 62, 18),
    ]
    assert lues[0][2] == "https://www.leboncoin.fr/ad/ventes_immobilieres/2900000001"  # sans jeton


def test_annonce_sans_prix_ou_lien_etranger():
    assert lire_annonces(bloc(prix="Prix sur demande"), "leboncoin") == []
    assert lire_annonces(bloc().replace("www.leboncoin.fr", "leboncoin.fr.pirate.fr"), "leboncoin") == []
    assert lire_annonces(bloc(prix="Votre alerte : jusqu'à 900 000 €"), "leboncoin") == []


def test_html_casse_ou_tres_imbrique():
    casse = "</p></table><a href='http://[x'>"
    assert lire_annonces(casse + "<div>" * 100 + bloc(), "leboncoin")[0][1].prix == 450000
    # Imbrication absurde : rien n'est lu, mais le bot n'est ni bloqué ni arrêté.
    debut = time.monotonic()
    assert lire_annonces(casse + "<div>" * 20000 + bloc(), "leboncoin") == []
    assert time.monotonic() - debut < 5


# --- Relevé ---


def test_releve_enregistre_et_reprend_apres_le_dernier(stockage, monkeypatch):
    echecs, boite = relever(stockage, monkeypatch, {3: email(bloc()), 5: email("bonjour")})
    assert echecs == []
    assert ("SEARCH", "SINCE", "28-Nov-2026") in boite.appels
    (bien,) = visibles(stockage, 1001, JOUR, alertes=True)
    assert bien.annonces[0].source == "leboncoin"
    assert visibles(stockage, 1001, JOUR) == []
    recu = stockage.receptions()["leboncoin"]
    assert (recu["lus"], recu["illisibles"]) == (1, 1)
    # « 6:* » renvoie quand même le dernier message : il ne doit pas être relu.
    _, boite = relever(stockage, monkeypatch, {5: email(bloc(2900000009))})
    assert ("SEARCH", "UID", "6:*") in boite.appels
    assert len(stockage.biens()) == 1
    # Boîte recréée : les anciens numéros ne valent plus, et la même annonce n'est pas doublée.
    relever(stockage, monkeypatch, {1: email(bloc(prix="440 000 €"))}, validite=8)
    (bien,) = stockage.biens()
    assert bien.prix == 440000


def test_mauvais_messages_sans_effet_sur_les_autres(stockage, monkeypatch):
    messages = {
        1: b"\xff\xfe n'importe quoi",
        2: 6_000_000,
        3: email(bloc(2900000005), de="x@pirate.fr"),
        4: b"From: =?utf-8?q?=ff?= <<>>;\r\nAuthentication-Results: ;;;\r\n\r\n",
        5: email(bloc()),
    }
    echecs, boite = relever(stockage, monkeypatch, messages)
    assert echecs == [] and len(stockage.biens()) == 1
    assert ("FETCH", "2", "(BODY.PEEK[])") not in boite.appels


def test_panne_signalee_sans_secret(stockage, monkeypatch, caplog):
    def refuser(*args, **kwargs):
        raise imaplib.IMAP4.error("alertes@exemple.fr motsecret refusé")

    monkeypatch.setattr(imaplib, "IMAP4_SSL", refuser)
    assert asyncio.run(courrier.Releveur(REGLAGES, stockage, lambda: JOUR)()) == [courrier.NOM]
    assert stockage.etat_courrier()["echoue"]
    assert "motsecret" not in caplog.text and "exemple.fr" not in caplog.text
    relever(stockage, monkeypatch, {})
    assert stockage.etat_courrier()["echoue"] is None


def test_releves_simultanes_regroupes(stockage):
    appels, heure = [], [JOUR]

    def lire(*args):
        appels.append(1)
        return 7, 0, []

    async def essai():
        releveur = courrier.Releveur(REGLAGES, stockage, lambda: heure[0], lire)
        await asyncio.gather(releveur(), releveur(), releveur())
        assert len(appels) == 1
        heure[0] += timedelta(minutes=2)
        await releveur()

    asyncio.run(essai())
    assert len(appels) == 2
