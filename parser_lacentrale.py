import json
import re
from typing import List, Dict, Any
from bs4 import BeautifulSoup

ALIAS_MARQUES = {
    "MERCEDES": "MERCEDES-BENZ",
    "MERCEDES BENZ": "MERCEDES-BENZ",
    "VW": "VOLKSWAGEN",
    "ALFA": "ALFA ROMEO",
    "LAND": "LAND ROVER",
    "ASTON": "ASTON MARTIN",
}

MARQUES_COMPOSEES = {
    "ALFA": "ALFA ROMEO",
    "LAND": "LAND ROVER",
    "MERCEDES": "MERCEDES-BENZ",
    "ASTON": "ASTON MARTIN",
}

# Modèles MG susceptibles d'apparaître en 1er mot du slug sans "MG-" devant
MODELES_MG_SANS_PREFIXE = {
    "MG3", "MG4", "MG5", "MGS5", "MGS6", "MGS9",
    "ZS", "HS", "EHS", "MARVEL", "CYBERSTER",
    "MGA", "MGB", "MGF",
}

# Préfixes suivis d'un espace (ex: CLASSE A, SERIE 3, MODEL Y, LAND CRUISER, C3 AIRCROSS)
PREFIXES_ESPACE = {
    "CLASSE", "SERIE", "MODEL", "GRAND", "RANGE", "LAND",
    "C3", "C4", "C5", "500", "DS", "ID", "RAV", "CR", "HR", "CX", "MX",
}

# Préfixes suivis d'un tiret à conserver collé (ex: T-ROC, F-PACE, C-HR, X-TRAIL, D-MAX, 9-3, E-TRON)
PREFIXES_TIRET = {
    "T", "F", "E", "I", "X", "D", "S", "C", "B", "9", "MU", "SX",
}


def normaliser_marque(marque_raw: str) -> str:
    m = str(marque_raw).upper().strip()
    return ALIAS_MARQUES.get(m, m)


def nettoyer_nombre(valeur_str: str) -> int:
    """Supprime tous les espaces et caractères non numériques."""
    chiffres = re.sub(r"\D", "", valeur_str)
    return int(chiffres) if chiffres else 0


def extraire_marque_et_modele(alt_text: str) -> tuple[str, str]:
    """Extrait proprement la marque et le modèle depuis le slug de l'attribut alt."""
    tokens = [t.upper() for t in alt_text.split("-") if t]
    if not tokens:
        return "INCONNU", "INCONNU"

    # 0. Cas spécial MG quand le modèle est directement en 1re position (ex: mg4-electric-..., zs-ev-...)
    if re.match(r"^MG[S0-9A-Z]", tokens[0]) or tokens[0] in MODELES_MG_SANS_PREFIXE:
        modele_mg = tokens[0]
        if modele_mg == "MARVEL" and len(tokens) > 1 and tokens[1] == "R":
            modele_mg = "MARVEL R"
        return "MG", modele_mg

    # 1. Traitement de la marque
    if tokens[0] in MARQUES_COMPOSEES and len(tokens) > 1:
        marque = MARQUES_COMPOSEES[tokens[0]]
        index_modele = 2 if tokens[0] in {"ALFA", "LAND", "ASTON"} else 1
    else:
        marque = normaliser_marque(tokens[0])
        index_modele = 1

    # 2. Cas spécial MG quand la marque est explicitement en 1re position (ex: mg-zs-..., mg-b-..., mg-marvel-r-...)
    if marque == "MG":
        if index_modele >= len(tokens):
            return "MG", "INCONNU"
        mot1 = tokens[index_modele]
        mot2 = tokens[index_modele + 1] if (index_modele + 1) < len(tokens) else ""
        if mot1 in {"A", "B", "F"}:
            return "MG", f"MG{mot1}"
        if mot1 == "MARVEL" and mot2 == "R":
            return "MG", "MARVEL R"
        return "MG", mot1

    # 3. Traitement général du modèle
    if index_modele < len(tokens):
        mot1 = tokens[index_modele]
        mot2 = tokens[index_modele + 1] if (index_modele + 1) < len(tokens) else ""
        est_annee = bool(re.match(r"^(19|20)\d{2}$", mot2))

        if mot1 in PREFIXES_TIRET and mot2 and not est_annee and mot2 != "PHASE":
            modele = f"{mot1}-{mot2}"
        elif mot1 in PREFIXES_ESPACE and mot2 and not est_annee and mot2 != "PHASE":
            modele = f"{mot1} {mot2}"
        else:
            modele = mot1
    else:
        modele = "INCONNU"

    # Nettoyage final des cas particuliers
    modele = re.sub(r"\s+(19|20)\d{2}$", "", modele).strip()
    if marque == "MERCEDES-BENZ" and modele == "V":
        modele = "CLASSE V"

    return marque, modele


def parse_html_lacentrale(raw_json_or_html: str) -> List[Dict[str, Any]]:
    """
    Parse le contenu HTML embarqué dans le JSON __NEXT_DATA__ et retourne
    une liste de dictionnaires représentant chaque annonce (avec ville et CP).
    """
    if raw_json_or_html.strip().startswith("{"):
        try:
            data = json.loads(raw_json_or_html)
            html_content = data.get("props", {}).get("pageProps", {}).get("data", {}).get("content", "")
        except Exception:
            html_content = raw_json_or_html
    else:
        html_content = raw_json_or_html

    soup = BeautifulSoup(html_content, "html.parser")
    cards = soup.find_all("a", href=re.compile(r"/auto-occasion-annonce-\d+\.html"))

    annonces_parsed = []
    ids_vus = set()

    for card in cards:
        href = card.get("href", "")
        match_id = re.search(r"annonce-(\d+)\.html", href)
        if not match_id:
            continue

        raw_id = match_id.group(1)
        if raw_id in ids_vus:
            continue
        ids_vus.add(raw_id)

        card_text = card.get_text(separator=" ")

        # 1. Identifiant & URL
        id_annonce = f"LAC_{raw_id}"
        url_annonce = f"https://www.lacentrale.fr{href}"

        # 2. Image et attribut ALT
        img = card.find("img")
        alt_text = img.get("alt", "").lower() if img else ""

        # 3. Marque & Modèle normalisés
        marque, modele = extraire_marque_et_modele(alt_text)

        # 4. Année de mise en circulation
        annee_match = re.search(r"\b(19\d{2}|20\d{2})\b", alt_text)
        annee = int(annee_match.group(1)) if annee_match else 0

        # 5. Kilométrage
        km_match = re.search(r"(\d+)\s*-\s*km", alt_text)
        if km_match:
            kilometrage = int(km_match.group(1))
        else:
            km_text_match = re.search(r"(\d[\d\s]*)\s*km", card_text, re.IGNORECASE)
            kilometrage = nettoyer_nombre(km_text_match.group(1)) if km_text_match else 0

        # 6. Prix
        prix_match = re.search(r"(\d[\d\s]*)\s*€", card_text)
        prix = float(nettoyer_nombre(prix_match.group(1))) if prix_match else 0.0

        # 7. Boîte de vitesse
        if "auto" in alt_text or "automatique" in card_text.lower():
            boite = "automatique"
        elif "manual" in alt_text or "manuelle" in card_text.lower():
            boite = "manuelle"
        else:
            boite = "inconnu"

        # 8. Énergie / Carburant
        energie = "inconnu"
        for e in ["diesel", "essence", "hybride", "electrique", "gpl"]:
            if e in alt_text or e in card_text.lower():
                energie = e
                break

        # 9. Localisation (Code postal 5 chiffres ou Département + Ville éventuelle)
        ville = ""
        cp_match = re.search(r"\b(\d{5})\b", card_text)
        if cp_match:
            code_postal = cp_match.group(1)
            ville_match = re.search(rf"([A-ZÀ-Ÿ][a-zà-ÿA-ZÀ-Ÿ\-\s]{{2,25}})\s*\(?{code_postal}\)?", card_text)
            if ville_match:
                ville = ville_match.group(1).strip().title()
        else:
            dept_match = re.search(r"(?:D[ée]pt\.?\s*|\()(\d{2}|2A|2B)\)?", card_text)
            if dept_match:
                dept = dept_match.group(1)
                code_postal = f"{dept}000" if dept.isdigit() else dept
            else:
                code_postal = "00000"

        annonces_parsed.append({
            "id_annonce": id_annonce,
            "raw_id": raw_id,
            "url_annonce": url_annonce,
            "marque": marque,
            "modele": modele,
            "annee": annee,
            "kilometrage": kilometrage,
            "prix": prix,
            "boite": boite,
            "energie": energie,
            "code_postal": code_postal,
            "ville": ville,
        })

    return annonces_parsed


if __name__ == "__main__":
    # Petit test unitaire rapide sur les cas sensibles (MG, Tesla, VW, Jaguar, Mercedes)
    exemples = [
        "mg4-electric-64kwh-2023-15000-km",
        "mg-zs-ev-2022-30000-km",
        "mg-b-1975-80000-km",
        "tesla-model-y-grande-autonomie-2023-25000-km",
        "volkswagen-t-roc-2021-45000-km",
        "jaguar-f-pace-2020-60000-km",
        "mercedes-classe-v-2022-40000-km",
    ]
    for ex in exemples:
        print(f"{ex:48} -> {extraire_marque_et_modele(ex)}")