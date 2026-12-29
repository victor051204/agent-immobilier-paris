"""Réglages lus dans l'environnement ou dans le fichier privé `.env`."""

import math
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from zoneinfo import ZoneInfo

PARIS = ZoneInfo("Europe/Paris")
ETAGE_ELEVE = 5  # à partir de cet étage, l'absence d'ascenseur est signalée
SEUIL_CHARGES_M2 = 60  # € par m² et par an
JOURS_ACTIVE = 30  # une annonce plus ancienne n'est plus présentée
JOURS_VUE = 7  # annonce d'un site relevé chaque jour : absente depuis ce délai, elle a disparu

# --- Analyse d'un bien ---

FRAIS_ACQUISITION = 0.08  # part du prix, hypothèse à vérifier auprès d'un notaire
VENTES_MINIMUM = 20  # en dessous, aucune estimation

# Un logement de cette classe n'est plus décent à la location à compter de cette date (métropole).
INTERDICTION_DPE = {"E": date(2034, 1, 1), "F": date(2028, 1, 1), "G": date(2025, 1, 1)}
LOYER_GELE = ("F", "G")
SOURCE_DPE = "service-public.gouv.fr, vérifié le 28/12/2026"
# À retirer ou à corriger dès que le Parlement a tranché (research.md, section 6).
DEBAT_DPE = "Au 28/12/2026, le Parlement débattait d'un assouplissement de ces interdictions : à revérifier avant d'acheter."

# Loyers comparés un à un à la carte officielle de la DRIHL le 28/12/2026. L'import refuse toute
# valeur différente. Chaque année : refaire la comparaison (research.md, section 4), puis changer
# ces trois lignes.
LOYERS_MILLESIME = "2026"
LOYERS_EMPREINTE = "f251e46697cd5b903cd2919ee5093e73e0ae2f346e81802467cf5edb347f2447"
SOURCE_LOYERS = "encadrement des loyers, comparé à la carte officielle de l'État (DRIHL) le 28/12/2026"


class ErreurReglage(Exception):
    """Réglage absent ou invalide. Le message ne contient jamais la valeur."""


@dataclass(frozen=True)
class Reglages:
    jeton: str = field(repr=False)
    seuil_charges: float = SEUIL_CHARGES_M2
    chemin_base: Path = Path("donnees/agent.sqlite3")
    # Boîte e-mail des alertes, facultative.
    alertes_adresse: str = field(default="", repr=False)
    alertes_mot_de_passe: str = field(default="", repr=False)
    alertes_serveur: str = "imap.gmail.com"
    alertes_authentification: str = "mx.google.com"
    alertes_visibles_par: frozenset = field(default=frozenset(), repr=False)

    def voit_alertes(self, uid):
        """Les annonces reçues par e-mail ne sont pas rediffusées aux autres utilisateurs."""
        return uid in self.alertes_visibles_par


def _lire_env(chemin):
    valeurs = {}
    if not Path(chemin).is_file():
        return valeurs
    for ligne in Path(chemin).read_text(encoding="utf-8-sig").splitlines():
        nom, egal, valeur = ligne.strip().partition("=")
        if egal and not nom.startswith("#"):
            valeur = valeur.strip()
            if len(valeur) > 1 and valeur[0] == valeur[-1] and valeur[0] in "'\"":
                valeur = valeur[1:-1]
            valeurs[nom.strip()] = valeur
    return valeurs


def _lire_alertes(valeurs):
    def lire(nom, defaut=""):
        return valeurs.get(nom, "").strip() or defaut

    adresse = lire("ALERTES_ADRESSE")
    mot_de_passe = lire("ALERTES_MOT_DE_PASSE")
    if not adresse and not mot_de_passe:
        return {}
    if "@" not in adresse or not mot_de_passe:
        raise ErreurReglage("ALERTES_ADRESSE et ALERTES_MOT_DE_PASSE vont ensemble : remplis les deux, ou aucun.")
    serveur = lire("ALERTES_SERVEUR", "imap.gmail.com")
    if serveur == "imap.gmail.com":
        mot_de_passe = re.sub(r"\s", "", mot_de_passe)  # Google l'affiche en quatre groupes
    if not mot_de_passe.isascii():
        raise ErreurReglage("ALERTES_MOT_DE_PASSE contient un caractère accentué, non accepté.")
    personnes = lire("ALERTES_VISIBLES_PAR")
    if not re.fullmatch(r"[0-9]+(\s*,\s*[0-9]+)*", personnes):
        raise ErreurReglage(
            "ALERTES_VISIBLES_PAR doit contenir ton identifiant Telegram, donné par /sources (plusieurs : 12, 34)."
        )
    return {
        "alertes_adresse": adresse,
        "alertes_mot_de_passe": mot_de_passe,
        "alertes_serveur": serveur,
        "alertes_authentification": lire("ALERTES_AUTHENTIFICATION", "mx.google.com"),
        "alertes_visibles_par": frozenset(int(x) for x in personnes.split(",")),
    }


def lire_reglages(environnement, chemin_env=".env"):
    valeurs = {**_lire_env(chemin_env), **environnement}

    jeton = valeurs.get("TELEGRAM_JETON", "").strip()
    if not re.fullmatch(r"\d+:[\w-]+", jeton):
        raise ErreurReglage("TELEGRAM_JETON manque ou n'a pas la forme donnée par @BotFather.")

    try:
        seuil = float(valeurs.get("SEUIL_CHARGES_M2", "").strip().replace(",", ".") or SEUIL_CHARGES_M2)
    except ValueError:
        seuil = math.nan
    if not (math.isfinite(seuil) and seuil > 0):
        raise ErreurReglage("SEUIL_CHARGES_M2 doit être un nombre positif.")

    chemin = valeurs.get("CHEMIN_BASE", "").strip() or "donnees/agent.sqlite3"
    return Reglages(jeton, seuil, Path(chemin), **_lire_alertes(valeurs))
