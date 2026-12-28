"""Lecture d'une annonce en français. Dans le doute, l'information reste absente."""

import re
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit

from ..biens import Fiche

MONTANT = re.compile(r"(?<![\d,.])(\d{1,3}(?:[ .]\d{3})+|\d+)(?:,\d{1,2})?[ ]*(?:€|euros?\b|eur\b)")
ORDINAL = r"(?:er|eme|e|nde?)"
CHIFFRES = {"un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6, "sept": 7, "huit": 8}
RANGS = {
    r: i
    for i, r in enumerate(
        "premier deuxieme troisieme quatrieme cinquieme sixieme septieme huitieme neuvieme dixieme".split(), 1
    )
}
ROMAINS = {
    r: i
    for i, r in enumerate(
        "i ii iii iv v vi vii viii ix x xi xii xiii xiv xv xvi xvii xviii xix xx".split(), 1
    )
}
PIECE_OU_ANNEXE = (
    r"terrasse|balcon|loggia|jardin|cour\b|patio|cave|parking|box|garage|sejour|salon|chambre|cuisine|salle"
    r"|piece a vivre|piece de vie|mezzanine|terrain|annexe|bureau|entree"
)


def extraire_lien(texte):
    """Sépare le premier lien du texte et retire ses paramètres de suivi. Le lien n'est jamais ouvert."""
    motif = r"(?:https?://|www\.)\S+"
    trouve = re.search(motif, texte, re.I)
    if not trouve:
        return texte, None
    brut = trouve[0].rstrip(".,;:!?)]}>»\"'")
    try:
        url = urlsplit(brut if "://" in brut else f"https://{brut}")
        suivi = re.compile(r"utm_|fbclid|gclid", re.I)
        requete = urlencode([(k, v) for k, v in parse_qsl(url.query, keep_blank_values=True) if not suivi.match(k)])
        lien = url._replace(netloc=url.netloc.lower(), query=requete, fragment="").geturl()
    except ValueError:
        lien = None
    return re.sub(motif, " ", texte, flags=re.I), lien


def _normaliser(texte):
    """Sans accents ni espaces spéciaux ; « m² » devient « m2 ». La casse est gardée."""
    texte = unicodedata.normalize("NFKD", texte.replace("’", "'"))
    texte = "".join(c for c in texte if not unicodedata.combining(c))
    return re.sub(r"[^\S\n]+", " ", texte)


def _unique(valeurs):
    valeurs = set(valeurs)
    return valeurs.pop() if len(valeurs) == 1 else None


def _avant(t, position):
    """Début de la phrase ; à défaut, la ligne précédente, qui sert souvent d'intitulé."""
    ligne = t[:position].rsplit("\n", 1)
    morceau = re.split(r"[.;](?=\s|$)|€", ligne[-1])[-1].strip(" :-")
    if morceau or len(ligne) == 1:
        return morceau
    return ligne[0].rstrip().rsplit("\n", 1)[-1].strip(" :-")


def _apres(t, position, longueur=40):
    return re.split(r"[\n;,]|\.(?:\s|$)", t[position : position + longueur])[0]


def _montants(t):
    for m in MONTANT.finditer(t):
        yield int(re.sub(r"[ .]", "", m[1])), _avant(t, m.start()), _apres(t, m.end())


def _prix(t):
    intitules, autres = [], []
    exclus = r"charge|loyer|taxe|frais|depot|rente|travaux|mensualite|ancien|baisse|(?:au|par|le|du|/) ?m2"
    for valeur, avant, apres in _montants(t):
        honoraires = re.search(r"honoraire|commission", avant) and not re.search(r"inclu|compris", avant)
        if (
            valeur < 10_000
            or honoraires
            or re.search(r"\bhors\b", avant)
            or re.search(exclus, re.sub(r"charge (?:de l'|du )?(?:acquereur|vendeur)", "", avant))
            or re.match(r"\s*(?:/|par |le m2|(?:de |d')(?:charges|honoraires|travaux|frais|loyer))", apres)
        ):
            continue
        (intitules if re.search(r"\bprix\b", avant) else autres).append(valeur)
    return _unique(intitules or autres)


def _charges(t):
    valeurs = []
    for valeur, avant, apres in _montants(t):
        if re.search(r"loyer|taxe|honoraire", avant):
            continue
        debut = re.search(r"\bcharges\b.*$", avant)
        suite = re.search(r"\bcharges\b(?! (?:comprises|incluses))", apres)
        if not debut and not suite:
            continue
        periode = (debut[0] if debut else "") + " " + apres
        facteurs = [
            f
            for motif, f in ((r"\bmois\b|mensuel", 12), (r"trimestr", 4), (r"/ ?an\b|\bpar an\b|annuel", 1))
            if re.search(motif, periode)
        ]
        if len(facteurs) == 1:
            valeurs.append(valeur * facteurs[0])
    return _unique(valeurs)


def _surface(t):
    niveaux = [], [], []
    for m in re.finditer(r"(?<![\d,.])(\d{1,4}(?:[.,]\d{1,2})?) ?(?:m2\b|metres? carres?\b)", t):
        avant = re.split(r",(?=\s)|\bm2\b", _avant(t, m.start()))[-1]
        apres = _apres(t, m.end())
        if (
            re.search(PIECE_OU_ANNEXE, avant[-35:])
            or re.match(rf" ?(?:de |d'|en )?(?:{PIECE_OU_ANNEXE})", apres)
            or re.search(r"\bau sol\b", avant + apres)
        ):
            continue
        valeur = float(m[1].replace(",", "."))
        if valeur <= 0:
            continue
        if "surface" in avant and "carrez" not in avant:
            niveaux[0].append(valeur)
        elif "carrez" in avant or re.match(r" ?(?:\(?loi )?(?:carrez|habitable)", apres):
            niveaux[1].append(valeur)
        else:
            niveaux[2].append(valeur)
    valeurs = next((n for n in niveaux if n), [])
    if valeurs and max(valeurs) - min(valeurs) < 1:  # 38 et 38,5 m² : simple arrondi
        return valeurs[0]
    return None


def _arrondissement(t):
    codes = re.findall(r"\b75(0(?:0[1-9]|1\d|20)|116)\b(?! ?(?:€|euros))", t)
    if codes:
        return _unique(int(c) % 100 for c in codes)
    if re.search(r"\b(?:77|78|91|92|93|94|95)\d{3} +(?!euros?\b|eur\b)[a-z]", t):
        return None  # la commune indiquée n'est pas Paris
    romain = "|".join(sorted(ROMAINS, key=len, reverse=True))
    pas_un_rang = r"(?!\s*(?:pieces?\b|p\b|m2\b|chambres?\b|min|etage|km\b|[,.]?\d|€|%))"
    motifs = (
        rf"\bparis[\s(,-]*(\d{{1,2}}) ?{ORDINAL}?\b{pas_un_rang}",
        rf"\bparis[\s(,-]*({romain}) ?{ORDINAL}\b(?! etage)",
        rf"\b(\d{{1,2}}) ?{ORDINAL} (?:arr\b|arrdt|arrondissement)",
        rf"\b({romain}) ?{ORDINAL} (?:arr\b|arrdt|arrondissement)",
    )
    valeurs = []
    for motif in motifs:
        for m in re.finditer(motif, t):
            if not re.search(r"(?:proche|pres|limite|porte)s?(?: de| du| d')?\s*$", t[max(0, m.start() - 15) : m.start()]):
                valeurs.append(ROMAINS.get(m[1]) or int(m[1]))
    valeur = _unique(valeurs)
    return valeur if valeur and valeur <= 20 else None


def _pieces(t):
    valeurs = [int(n) for n in re.findall(r"\bnombre de pieces\s*:?\s*(\d{1,2})\b", t)]
    mots = "|".join(CHIFFRES)
    for m in re.finditer(rf"(?<![\d/,.\w])(\d{{1,2}}|{mots}) ?pieces?\b(?! d'eau)", t):
        valeurs.append(CHIFFRES.get(m[1]) or int(m[1]))
    for m in re.finditer(r"\b[tf]([1-9])\b", t):
        if not re.search(r"\b(?:tram|tramway|lignes?|du|le|au)\s*$", t[: m.start()][-12:]):
            valeurs.append(int(m[1]))
    if re.search(r"\bstudio\b", t):
        valeurs.append(1)
    return _unique(v for v in valeurs if v)


def _etage(t):
    rdc = r"rdc\b|rez[- ]de[- ]chaussee"
    m = re.search(rf"^ ?etage(?: de votre bien| du bien)?\s*:?\s*(?:(\d{{1,2}})\b(?! etages)|{rdc})", t, re.M)
    if m:
        return int(m[1] or 0)
    valeurs = []
    rang = rf"(?:(\d{{1,2}}) ?{ORDINAL}|({'|'.join(RANGS)}))"
    for m in re.finditer(rf"\b{rang}(?: et dernier)?(?: etage\b| (?=(?:sans|avec) ascenseur))", t):
        if re.search(rf"\d ?{ORDINAL} ?(?:et|/|a|-) ?$", t[: m.start()][-12:]):
            return None  # plusieurs niveaux
        valeurs.append(int(m[1]) if m[1] else RANGS[m[2]])
    for m in re.finditer(rf"\b(?:{rdc})", t):
        if not re.search(r"local|velo|poussette|commerce|boutique|gardien|cave|parking|cour\b", _avant(t, m.start())):
            valeurs.append(0)
    return _unique(valeurs)


def _ascenseur(t):
    t = re.sub(
        r"(?:projet|possibilite|installation|creation|etude)(?: d'(?:un )?| de l')ascenseur"
        r"|ascenseur(?: est)? (?:possible|en projet|prevu|a l'etude|a venir)"
        r"|ascenseur\s*:?\s*(?:non (?:renseigne|precise|communique)|\?)",
        " ",
        t,
    )
    absent = r"(?:sans|pas d'|pas de|aucun|ni|ni d'|absence d')\s*(?:un )?ascenseur|ascenseur\s*:?\s*non\b"
    reste, negations = re.subn(absent, " ", t)
    present = re.search(r"\bascenseur\b", reste) is not None
    if negations and present:
        return None
    return False if negations else True if present else None


def _dpe(texte):
    intitule = r"(?i:\bdpe\b|classe energ\w+|etiquette energ\w+|performance energetique)"
    a_venir = r"(?! +(?i:venir|realiser|jour|completer|preciser|fournir|refaire|partir|definir)\b)"
    echelle = r"(?![\s,/]+[A-G][\s,/]+[A-G]\b)"
    motif = rf"{intitule}(?: ?/ ?(?i:ges))?(?: (?i:classe))?\s*[:=(-]?\s*([A-G])\b(?!'){a_venir}{echelle}"
    return _unique(re.findall(motif, texte))


NEGATION = r"(?:\bsans|\bni|\bpas|\bhors|\baucune?s?)(?: de| d'| un| une)?\s*$"
PROJET = r"(?:possibilite|creer|creation|amenager|projet|potentiel)[^.,;\n]{0,30}$"
VOISINAGE = r"(?:proche|pres|pas|proximite|face|vue|donnant|cote)\b[^.,;\n]{0,25}$"


def _mention(t, motif, apres_exclu=None, voisinage=False):
    for m in re.finditer(motif, t):
        avant, apres = t[max(0, m.start() - 60) : m.start()], t[m.end() :]
        if (
            re.search(NEGATION, avant)
            or re.search(PROJET, avant)
            or re.match(r"\s*:?\s*non\b", apres)
            or (apres_exclu and re.match(apres_exclu, apres))
            or (voisinage and re.search(VOISINAGE, avant))
        ):
            continue
        return True
    return False


def _mentions(t):
    public = r" (?:public|a proximite|proche|payant|a velo|velo)"
    trouvees = {
        "terrasse": _mention(t, r"\bterrasses?\b", r" (?:de |des )?(?:cafe|restaurant)"),
        "balcon": _mention(t, r"\bbalcons?\b"),
        "jardin": _mention(t, r"\bjardins?\b", r" (?:du|des|d'|de la|public|partage|commun)", True),
        "dernier étage": _mention(t, r"(?<!avant-)(?<!avant )\bdernier etage\b"),
        "vue dégagée": _mention(t, r"\bvue (?:tres |totalement |entierement )?degagee\b"),
        "cave": _mention(t, r"\bcaves?\b", r" a vin"),
        "stationnement": _mention(t, r"\b(?:parkings?|garage|box|(?:place|emplacement) de stationnement)\b", public, True),
        "travaux": _mention(
            t,
            r"\btravaux (?:a (?:prevoir|realiser|effectuer|faire)|de (?:renovation|rafraichissement)|necessaires)"
            r"|\ba (?:renover|rafraichir)\b|\bprevoir (?:des |quelques )?travaux\b|\bgros travaux\b",
            r" (?:recente?s?|votes|realises|effectues|termines)",
        ),
        "déjà loué": _mention(
            t, r"\b(?:vendue?|actuellement|deja) louee?\b|\blocataire en place\b|\bbail en cours\b"
        ),
        "viager": _mention(t, r"\bviager\b"),
    }
    trouvees["sans travaux"] = not trouvees["travaux"] and bool(
        re.search(r"\b(?:sans|aucuns?|pas de) travaux\b(?! (?:votes?|de copro|dans l'immeuble))", t)
    )
    return {nom for nom, presente in trouvees.items() if presente}


def extraire(texte):
    texte = _normaliser(texte)
    t = texte.lower()
    return Fiche(
        prix=_prix(t),
        surface=_surface(t),
        arrondissement=_arrondissement(t),
        pieces=_pieces(t),
        etage=_etage(t),
        ascenseur=_ascenseur(t),
        dpe=_dpe(texte),
        charges_annuelles=_charges(t),
        mentions=_mentions(t),
    )
