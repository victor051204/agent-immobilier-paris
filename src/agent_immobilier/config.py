"""Réglages lus dans l'environnement ou dans le fichier privé `.env`."""

import math
import re
from dataclasses import dataclass, field
from pathlib import Path

ETAGE_ELEVE = 5  # à partir de cet étage, l'absence d'ascenseur est signalée
SEUIL_CHARGES_M2 = 60  # € par m² et par an
JOURS_ACTIVE = 30  # une annonce plus ancienne n'est plus présentée


class ErreurReglage(Exception):
    """Réglage absent ou invalide. Le message ne contient jamais la valeur."""


@dataclass(frozen=True)
class Reglages:
    jeton: str = field(repr=False)
    utilisateurs: frozenset
    seuil_charges: float = SEUIL_CHARGES_M2
    chemin_base: Path = Path("donnees/agent.sqlite3")


def _lire_env(chemin):
    valeurs = {}
    if not Path(chemin).is_file():
        return valeurs
    for ligne in Path(chemin).read_text(encoding="utf-8").splitlines():
        nom, egal, valeur = ligne.strip().partition("=")
        if egal and not nom.startswith("#"):
            valeur = valeur.strip()
            if len(valeur) > 1 and valeur[0] == valeur[-1] and valeur[0] in "'\"":
                valeur = valeur[1:-1]
            valeurs[nom.strip()] = valeur
    return valeurs


def lire_reglages(environnement, chemin_env=".env"):
    valeurs = {**_lire_env(chemin_env), **environnement}

    jeton = valeurs.get("TELEGRAM_JETON", "").strip()
    if not re.fullmatch(r"\d+:[\w-]+", jeton):
        raise ErreurReglage("TELEGRAM_JETON manque ou n'a pas la forme donnée par @BotFather.")

    morceaux = [m.strip() for m in valeurs.get("TELEGRAM_UTILISATEURS", "").split(",") if m.strip()]
    if not morceaux or not all(re.fullmatch(r"[1-9][0-9]*", m) for m in morceaux):
        raise ErreurReglage("TELEGRAM_UTILISATEURS doit contenir des identifiants numériques séparés par des virgules.")

    try:
        seuil = float(valeurs.get("SEUIL_CHARGES_M2", "").strip().replace(",", ".") or SEUIL_CHARGES_M2)
    except ValueError:
        seuil = math.nan
    if not (math.isfinite(seuil) and seuil > 0):
        raise ErreurReglage("SEUIL_CHARGES_M2 doit être un nombre positif.")

    chemin = valeurs.get("CHEMIN_BASE", "").strip() or "donnees/agent.sqlite3"
    return Reglages(jeton, frozenset(map(int, morceaux)), seuil, Path(chemin))
