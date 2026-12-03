import json
import re
from typing import Any, Dict, List


def normaliser_energie(label: str) -> str:
    val = label.lower()
    if "diesel" in val:
        return "diesel"
    if "essence" in val:
        return "essence"
    if "hybride" in val:
        return "hybride"
    if "electrique" in val or "électrique" in val:
        return "electrique"
    if "gpl" in val:
        return "gpl"
    return "inconnu"


def normaliser_boite(label: str) -> str:
    val = label.lower()
    if "auto" in val:
        return "automatique"
    if "manuelle" in val:
        return "manuelle"
    return "inconnu"


def nettoyer_modele_lbc(marque: str, modele: str) -> str:
    m_up = marque.upper().strip()
    mod_up = re.sub(r"\s+", " ", modele.upper().strip())

    # Supprimer une éventuelle année collée à la fin (ex: "CLIO 2019")
    mod_up = re.sub(r"\s+(19\d{2}|20\d{2})$", "", mod_up).strip()

    # Normalisation spécifique Tesla
    if m_up == "TESLA":
        if re.search(r"\b(MODEL\s*3|MODEL3)\b", mod_up):
            return "MODEL 3"
        if re.search(r"\b(MODEL\s*Y|MODELY)\b", mod_up):
            return "MODEL Y"
        if re.search(r"\b(MODEL\s*S|MODELS)\b", mod_up):
            return "MODEL S"
        if re.search(r"\b(MODEL\s*X|MODELX)\b", mod_up):
            return "MODEL X"

    return mod_up or "INCONNU"


def parse_nextdata_leboncoin(raw_json: str) -> List[Dict[str, Any]]:
    """
    Extrait la liste des annonces automobiles depuis le JSON __NEXT_DATA__ de Leboncoin.
    """
    try:
        data = json.loads(raw_json)
    except Exception:
        return []

    page_props = data.get("props", {}).get("pageProps", {})
    ads = page_props.get("searchData", {}).get("ads", [])

    if not ads:
        ads = page_props.get("initialProps", {}).get("searchData", {}).get("ads", [])

    annonces_parsed = []

    for ad in ads:
        list_id = ad.get("list_id")
        if not list_id:
            continue

        raw_id = str(list_id)
        id_annonce = f"LBC_{raw_id}"
        url_annonce = ad.get("url", f"https://www.leboncoin.fr/ad/voitures/{raw_id}.htm")

        # Prix (souvent sous forme de liste [15900])
        price_list = ad.get("price", [])
        prix = float(price_list[0]) if isinstance(price_list, list) and price_list else 0.0

        # Localisation & Vendeur
        location = ad.get("location", {})
        code_postal = str(location.get("zipcode", "00000"))
        ville = str(location.get("city", "")).strip()

        owner = ad.get("owner", {})
        type_vendeur = "pro" if owner.get("type") == "pro" else "particulier"

        # Extraction des attributs techniques du véhicule
        attrs = {item.get("key"): item for item in ad.get("attributes", []) if isinstance(item, dict)}

        marque_raw = attrs.get("brand", {}).get("value_label") or attrs.get("brand", {}).get("value") or "INCONNU"
        modele_raw = attrs.get("model", {}).get("value_label") or attrs.get("model", {}).get("value") or "INCONNU"

        marque = str(marque_raw).upper().strip()
        if marque in {"MERCEDES", "MERCEDES BENZ"}:
            marque = "MERCEDES-BENZ"
        elif marque == "VW":
            marque = "VOLKSWAGEN"

        modele = nettoyer_modele_lbc(marque, str(modele_raw))

        # Année (regdate)
        regdate_str = str(attrs.get("regdate", {}).get("value", "0"))
        annee = int(re.sub(r"\D", "", regdate_str)) if re.search(r"\d", regdate_str) else 0

        # Kilométrage (mileage)
        mileage_str = str(attrs.get("mileage", {}).get("value", "0"))
        kilometrage = int(re.sub(r"\D", "", mileage_str)) if re.search(r"\d", mileage_str) else 0

        # Énergie & Boîte
        fuel_label = str(attrs.get("fuel", {}).get("value_label", ""))
        gearbox_label = str(attrs.get("gearbox", {}).get("value_label", ""))

        energie = normaliser_energie(fuel_label)
        boite = normaliser_boite(gearbox_label)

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
            "type_vendeur": type_vendeur,
        })

    return annonces_parsed