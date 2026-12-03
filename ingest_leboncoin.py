import random
import re
import time
from datetime import date
import duckdb
from parser_leboncoin import parse_nextdata_leboncoin

MODELES_MG_DIRECTS = {"ZS", "HS", "EHS", "MARVEL", "CYBERSTER"}

ALIAS_MARQUES = {
    "MERCEDES": "MERCEDES-BENZ",
    "MERCEDES BENZ": "MERCEDES-BENZ",
    "VW": "VOLKSWAGEN",
    "ALFA": "ALFA ROMEO",
    "LAND": "LAND ROVER",
    "ASTON": "ASTON MARTIN",
}


def normaliser_marque_modele(marque: str, modele: str) -> tuple[str, str]:
    """Uniformise les noms de marques et reclasse les modèles MG directement nommés."""
    m = str(marque).upper().strip()
    mod = str(modele).upper().strip()

    # Nettoyer une éventuelle année collée en fin de modèle (ex: "C3 2006" -> "C3")
    mod = re.sub(r"\s+(19|20)\d{2}$", "", mod).strip()

    if re.match(r"^MG[S0-9]", m) or m in MODELES_MG_DIRECTS:
        return "MG", m

    m = ALIAS_MARQUES.get(m, m)
    return m, mod


def analyser_et_inserer_lbc(raw_json: str) -> int:
    annonces = parse_nextdata_leboncoin(raw_json)
    if not annonces:
        print("⚠️ Aucune annonce extraite du JSON Leboncoin.")
        return 0

    con = None
    for _ in range(40):
        try:
            con = duckdb.connect("vehicules.duckdb")
            break
        except duckdb.IOException:
            time.sleep(random.uniform(0.2, 0.6))

    if con is None:
        print("⚠️ Base occupée, insertion ignorée pour cette page Leboncoin.")
        return 0

    con.execute("ALTER TABLE vehicules ADD COLUMN IF NOT EXISTS ville VARCHAR;")

    # Basculer en 'vendu' les annonces non revues depuis plus de 10 jours
    con.execute("""
        UPDATE annonces
        SET statut = 'vendu'
        WHERE statut = 'active'
          AND date_derniere_vue < CURRENT_DATE - INTERVAL '10 days';
    """)

    actuel_date = date.today().isoformat()
    inserees = 0

    for a in annonces:
        # Normalisation avant matching et insertion
        a["marque"], a["modele"] = normaliser_marque_modele(a["marque"], a["modele"])

        id_annonce = a["id_annonce"]
        raw_id = a["raw_id"]
        id_vehicule_nouveau = f"VEH_LBC_{raw_id}"
        ville = a.get("ville", "")

        # Recherche d'un véhicule identique déjà en base (La Centrale ou Leboncoin)
        matching = con.execute("""
            SELECT id_vehicule FROM vehicules
            WHERE marque = ? AND modele = ? AND annee_mise_circulation = ? 
              AND code_postal = ? AND (kilometrage_initial IS NULL OR ABS(kilometrage_initial - ?) <= 500)
            LIMIT 1
        """, [a["marque"], a["modele"], a["annee"], a["code_postal"], a["kilometrage"]]).fetchone()

        if matching:
            id_vehicule = matching[0]
            con.execute("""
                UPDATE vehicules 
                SET date_derniere_vue = ?,
                    ville = COALESCE(NULLIF(?, ''), ville),
                    code_postal = CASE WHEN code_postal = '00000' AND ? != '00000' THEN ? ELSE code_postal END
                WHERE id_vehicule = ?
            """, [actuel_date, ville, a["code_postal"], a["code_postal"], id_vehicule])
        else:
            id_vehicule = id_vehicule_nouveau
            con.execute("""
                INSERT INTO vehicules (id_vehicule, marque, modele, version_finition, energie, boite_vitesse, 
                                       puissance_ch, annee_mise_circulation, kilometrage_initial, couleur, type_vendeur, 
                                       code_postal, ville, date_premiere_vue, date_derniere_vue)
                VALUES (?, ?, ?, '', ?, ?, 0, ?, ?, '', ?, ?, ?, ?, ?)
                ON CONFLICT(id_vehicule) DO UPDATE SET 
                    date_derniere_vue = excluded.date_derniere_vue,
                    ville = COALESCE(NULLIF(excluded.ville, ''), vehicules.ville),
                    code_postal = CASE WHEN vehicules.code_postal = '00000' AND excluded.code_postal != '00000' THEN excluded.code_postal ELSE vehicules.code_postal END;
            """, [
                id_vehicule, a["marque"], a["modele"], a["energie"], a["boite"],
                a["annee"], a["kilometrage"], a["type_vendeur"], a["code_postal"],
                ville, actuel_date, actuel_date
            ])

        con.execute("""
            INSERT INTO annonces (id_annonce, id_vehicule, source, url_annonce, date_publication, date_derniere_vue, statut)
            VALUES (?, ?, 'leboncoin', ?, ?, ?, 'active')
            ON CONFLICT(id_annonce) DO UPDATE SET 
                date_derniere_vue = excluded.date_derniere_vue,
                statut = 'active';
        """, [id_annonce, id_vehicule, a["url_annonce"], actuel_date, actuel_date])

        con.execute("""
            INSERT INTO historique_prix (id_vehicule, id_annonce, prix_affiche, kilometrage)
            VALUES (?, ?, ?, ?);
        """, [id_vehicule, id_annonce, a["prix"], a["kilometrage"]])

        inserees += 1

    con.close()
    print(f"✔ {inserees} annonces Leboncoin enregistrées dans 'vehicules.duckdb'.")
    return inserees