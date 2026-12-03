import json
import random
import time
from datetime import date
import duckdb
from parser_lacentrale import parse_html_lacentrale

def analyser_et_inserer(raw_json_or_html: str):
    con = None
    for _ in range(40):
        try:
            con = duckdb.connect("vehicules.duckdb")
            break
        except duckdb.IOException:
            time.sleep(random.uniform(0.2, 0.6))
    # Basculer automatiquement en 'vendu' les annonces non revues depuis plus de 10 jours
    con.execute("""
        UPDATE annonces
        SET statut = 'vendu'
        WHERE statut = 'active'
          AND date_derniere_vue < CURRENT_DATE - INTERVAL '10 days';
    """)

    if con is None:
        print("⚠️ Base occupée, insertion ignorée pour cette page.")
        return

    # Initialisation et mise à niveau douce des tables
    con.execute("""
        CREATE TABLE IF NOT EXISTS vehicules (
            id_vehicule VARCHAR PRIMARY KEY,
            marque VARCHAR,
            modele VARCHAR,
            version_finition VARCHAR,
            energie VARCHAR,
            boite_vitesse VARCHAR,
            puissance_ch INTEGER,
            annee_mise_circulation INTEGER,
            kilometrage_initial INTEGER,
            couleur VARCHAR,
            type_vendeur VARCHAR,
            code_postal VARCHAR,
            ville VARCHAR,
            date_premiere_vue DATE,
            date_derniere_vue DATE
        );
    """)
    con.execute("ALTER TABLE vehicules ADD COLUMN IF NOT EXISTS ville VARCHAR;")

    con.execute("""
        CREATE TABLE IF NOT EXISTS annonces (
            id_annonce VARCHAR PRIMARY KEY,
            id_vehicule VARCHAR,
            source VARCHAR,
            url_annonce VARCHAR,
            date_publication DATE,
            date_derniere_vue DATE,
            statut VARCHAR
        );
    """)

    con.execute("""
        CREATE TABLE IF NOT EXISTS historique_prix (
            id_vehicule VARCHAR,
            id_annonce VARCHAR,
            prix_affiche DOUBLE,
            kilometrage INTEGER,
            date_releve TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """)

    annonces = parse_html_lacentrale(raw_json_or_html)
    actuel_date = date.today().isoformat()
    inserees = 0

    for a in annonces:
        id_annonce = a["id_annonce"]
        raw_id = a["raw_id"]
        id_vehicule = f"VEH_{raw_id}"
        ville = a.get("ville", "")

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
            con.execute("""
                INSERT INTO vehicules (id_vehicule, marque, modele, version_finition, energie, boite_vitesse, 
                                       puissance_ch, annee_mise_circulation, kilometrage_initial, couleur, type_vendeur, 
                                       code_postal, ville, date_premiere_vue, date_derniere_vue)
                VALUES (?, ?, ?, '', ?, ?, 0, ?, ?, '', 'pro', ?, ?, ?, ?)
                ON CONFLICT(id_vehicule) DO UPDATE SET 
                    date_derniere_vue = excluded.date_derniere_vue,
                    ville = COALESCE(NULLIF(excluded.ville, ''), vehicules.ville),
                    code_postal = CASE WHEN vehicules.code_postal = '00000' AND excluded.code_postal != '00000' THEN excluded.code_postal ELSE vehicules.code_postal END;
            """, [id_vehicule, a["marque"], a["modele"], a["energie"], a["boite"], a["annee"], a["kilometrage"], a["code_postal"], ville, actuel_date, actuel_date])

        con.execute("""
            INSERT INTO annonces (id_annonce, id_vehicule, source, url_annonce, date_publication, date_derniere_vue, statut)
            VALUES (?, ?, 'lacentrale', ?, ?, ?, 'active')
            ON CONFLICT(id_annonce) DO UPDATE SET date_derniere_vue = excluded.date_derniere_vue;
        """, [id_annonce, id_vehicule, a["url_annonce"], actuel_date, actuel_date])

        con.execute("""
            INSERT INTO historique_prix (id_vehicule, id_annonce, prix_affiche, kilometrage)
            VALUES (?, ?, ?, ?);
        """, [id_vehicule, id_annonce, a["prix"], a["kilometrage"]])

        inserees += 1

    con.close()
    print(f"✔ {inserees} annonces traitées et enregistrées dans 'vehicules.duckdb'.")

if __name__ == "__main__":
    with open("api_sample.json", "r", encoding="utf-8") as f:
        analyser_et_inserer(f.read())