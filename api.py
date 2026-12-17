import duckdb
import joblib
import pandas as pd
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

DB_PATH = "vehicules.duckdb"
MODEL_PATH = "modele_prix_vo.joblib"

app = FastAPI(title="Omutch API - Cote IA")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- Chargement du modèle LightGBM ---
try:
    artefact_ia = joblib.load(MODEL_PATH)
    model_q15 = artefact_ia["model_q15"]
    model_q50 = artefact_ia["model_q50"]
    model_q85 = artefact_ia["model_q85"]
    FEATURES = artefact_ia.get("feature_cols", [])
    CAT_COLS = artefact_ia.get("cat_cols", [])
    CATEGORIES_REF = artefact_ia.get("categories_ref", {})
    ANNEE_REF = artefact_ia.get("annee_ref", 2026)
    print(f"✔ Modèle IA chargé depuis {MODEL_PATH}")
except Exception as e:
    artefact_ia = None
    model_q15 = model_q50 = model_q85 = None
    FEATURES = []
    CAT_COLS = []
    CATEGORIES_REF = {}
    ANNEE_REF = 2026
    print(f"⚠ Impossible de charger {MODEL_PATH} : {e}")


# --- Schémas Pydantic ---
class EstimationRequest(BaseModel):
    marque: str
    modele: str
    energie: str = "INCONNU"
    boite: str = "INCONNU"
    annee: int
    kilometrage: int
    code_postal: str = "00000"
    puissance_ch: int = 110
    cylindree_l: float = 1.2
    famille_moteur: str = "INCONNU"


class AnnonceRequest(BaseModel):
    marque: str
    modele: str
    annee: int
    kilometrage: int
    energie: str
    boite: str
    puissance_ch: int = 110
    cylindree_l: float = 1.2
    famille_moteur: str = ""
    code_postal: str = ""
    prix_estime: int
    prix_bas: int
    prix_haut: int
    nb_annonces_marche: int = 0
    etat: str = "Très bon état"
    options_cles: str = ""


class ConseilAchatRequest(BaseModel):
    budget_max: int = 12000
    usage: str = "polyvalent"  # ville, route, famille, polyvalent, outsider
    boite: str = "INDIFFERENT"  # MANUELLE, AUTOMATIQUE, INDIFFERENT
    energie: str = "INDIFFERENT"  # ESSENCE, DIESEL, HYBRIDE, ELECTRIQUE, INDIFFERENT
    km_max: int = 150000
    annee_min: int = 2016


# --- Préparation d'une ligne pour LightGBM ---
def preparer_ligne(
    req: EstimationRequest,
    annee_delta: int = 0,
    km_delta: int = 0,
    type_vendeur: str = "particulier",
) -> pd.DataFrame:
    annee_eff = max(1995, min(2026, req.annee - annee_delta))
    km_eff = max(0, req.kilometrage + km_delta)
    age = max(0, ANNEE_REF - annee_eff)
    km_par_an = km_eff / (age + 0.5)
    dept = req.code_postal.strip()[:2] if req.code_postal.strip() else "00"

    row = {
        "marque": req.marque.upper().strip(),
        "modele": req.modele.upper().strip(),
        "energie": req.energie.upper().strip(),
        "boite_vitesse": req.boite.upper().strip(),
        "famille_moteur": req.famille_moteur.upper().strip(),
        "type_vendeur": type_vendeur,
        "source": "leboncoin" if type_vendeur == "particulier" else "lacentrale",
        "dept": dept,
        "zone_atypique": "non",
        "annee": annee_eff,
        "age_vehicule": age,
        "kilometrage": km_eff,
        "km_par_an": km_par_an,
        "puissance_ch": req.puissance_ch,
        "cylindree_l": req.cylindree_l,
        "capacite_kwh": 0.0,
        "is_quasi_neuf": 1 if (age <= 1 and km_eff <= 10000) else 0,
    }

    df = pd.DataFrame([row])

    for f in FEATURES:
        if f not in df.columns:
            df[f] = 0
    df = df[FEATURES]

    for c in CAT_COLS:
        if c in df.columns:
            cats = CATEGORIES_REF.get(c, [])
            val = df[c].astype(str).fillna("INCONNU")
            df[c] = pd.Categorical(val, categories=cats) if cats else val.astype("category")

    return df


# --- Endpoints ---
@app.get("/marques")
def get_marques():
    try:
        con = duckdb.connect(DB_PATH, read_only=True)
        rows = con.execute(
            "SELECT DISTINCT UPPER(marque) FROM vehicules WHERE marque IS NOT NULL ORDER BY 1"
        ).fetchall()
        con.close()
        return [r[0] for r in rows]
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur DuckDB : {e}")


@app.get("/options/{marque}")
def get_options(marque: str):
    m = marque.upper().strip()
    try:
        con = duckdb.connect(DB_PATH, read_only=True)
        modeles = [
            r[0]
            for r in con.execute(
                "SELECT DISTINCT UPPER(modele) FROM vehicules WHERE UPPER(marque) = ? AND modele IS NOT NULL ORDER BY 1",
                [m],
            ).fetchall()
        ]
        energies = [
            r[0]
            for r in con.execute(
                "SELECT DISTINCT UPPER(energie) FROM vehicules WHERE UPPER(marque) = ? AND energie IS NOT NULL ORDER BY 1",
                [m],
            ).fetchall()
        ]
        boites = [
            r[0]
            for r in con.execute(
                "SELECT DISTINCT UPPER(boite_vitesse) FROM vehicules WHERE UPPER(marque) = ? AND boite_vitesse IS NOT NULL ORDER BY 1",
                [m],
            ).fetchall()
        ]
        con.close()
        return {
            "modeles": modeles,
            "energies": energies,
            "boites": boites,
            "familles_moteur": [],
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur DuckDB : {e}")


@app.post("/estimer")
def estimer(req: EstimationRequest):
    if artefact_ia is None:
        raise HTTPException(status_code=503, detail="Modèle IA non chargé.")

    df_part = preparer_ligne(req, type_vendeur="particulier")
    df_pro = preparer_ligne(req, type_vendeur="pro")
    df_3ans = preparer_ligne(req, annee_delta=3, km_delta=45000, type_vendeur="particulier")

    q15 = round(float(model_q15.predict(df_part)[0]), -1)
    q50 = round(float(model_q50.predict(df_part)[0]), -1)
    q85 = round(float(model_q85.predict(df_part)[0]), -1)
    pro_q50 = round(float(model_q50.predict(df_pro)[0]), -1)
    prix_3ans = round(float(model_q50.predict(df_3ans)[0]), -1)

    nb_comparables = 0
    try:
        con = duckdb.connect(DB_PATH, read_only=True)
        res = con.execute(
            """
            SELECT COUNT(*) FROM vehicules
            WHERE UPPER(marque) = ?
              AND UPPER(modele) = ?
              AND annee_mise_circulation BETWEEN ? AND ?
            """,
            [req.marque.upper().strip(), req.modele.upper().strip(), req.annee - 1, req.annee + 1],
        ).fetchone()
        con.close()
        if res:
            nb_comparables = int(res[0])
    except Exception:
        pass

    return {
        "vehicule": req.model_dump(),
        "particulier": {
            "q15_rapide": int(q15),
            "q50_ideal": int(q50),
            "q85_patient": int(q85),
        },
        "pro": {
            "q50_affiche": int(pro_q50),
        },
        "projection_3ans": {
            "prix_estime_dans_3ans": int(prix_3ans),
            "decote_estimee_euros": int(q50 - prix_3ans),
        },
        "marche_local": {
            "nb_comparables_nationaux": nb_comparables,
        },
    }


@app.post("/pro/reprise")
def reprise_pro(req: EstimationRequest):
    if artefact_ia is None:
        raise HTTPException(status_code=503, detail="Modèle IA non chargé.")

    df_pro = preparer_ligne(req, type_vendeur="pro")
    pro_q50 = float(model_q50.predict(df_pro)[0])
    frais_remise_en_etat = 800
    marge_cible = max(1200, pro_q50 * 0.12)
    reprise = max(500, pro_q50 - frais_remise_en_etat - marge_cible)

    return {
        "prix_revente_cible": int(round(pro_q50, -1)),
        "frais_remise_en_etat": frais_remise_en_etat,
        "marge_estimee": int(round(marge_cible, -1)),
        "reprise_conseillee": int(round(reprise, -1)),
    }


@app.post("/pro/departements")
def ecarts_departements(req: EstimationRequest):
    try:
        con = duckdb.connect(DB_PATH, read_only=True)
        query = """
            WITH dernier_prix AS (
                SELECT
                    id_annonce,
                    prix_affiche,
                    ROW_NUMBER() OVER (PARTITION BY id_annonce ORDER BY date_releve DESC) AS rn
                FROM historique_prix
            )
            SELECT
                LEFT(COALESCE(v.code_postal, '00'), 2) AS dept,
                COUNT(*) AS nb_annonces,
                ROUND(MEDIAN(dp.prix_affiche)) AS prix_median
            FROM vehicules v
            JOIN annonces a ON a.id_vehicule = v.id_vehicule
            JOIN dernier_prix dp ON dp.id_annonce = a.id_annonce AND dp.rn = 1
            WHERE UPPER(v.marque) = ?
              AND UPPER(v.modele) = ?
              AND v.annee_mise_circulation BETWEEN ? AND ?
              AND dp.prix_affiche > 500
              AND v.code_postal IS NOT NULL
            GROUP BY 1
            HAVING COUNT(*) >= 2
            ORDER BY prix_median ASC
        """
        df = con.execute(
            query,
            [req.marque.upper().strip(), req.modele.upper().strip(), req.annee - 2, req.annee + 2],
        ).fetchdf()
        con.close()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur DuckDB : {e}")

    if df.empty:
        return {"moins_chers": [], "plus_chers": [], "total_depts": 0}

    records = df.to_dict(orient="records")
    return {
        "total_depts": len(records),
        "moins_chers": records[:5],
        "plus_chers": list(reversed(records[-5:])),
    }


@app.post("/generer-annonce")
def generer_annonce(req: AnnonceRequest):
    marque = req.marque.strip().title()
    modele = req.modele.strip().title()
    energie = req.energie.strip().capitalize()
    boite = req.boite.strip().lower()
    km_fmt = f"{req.kilometrage:,}".replace(",", " ")
    prix_fmt = f"{req.prix_estime:,}".replace(",", " ")

    moteur_txt = f"{req.cylindree_l}L " if req.cylindree_l > 0 else ""
    if req.famille_moteur.strip():
        moteur_txt += f"{req.famille_moteur.strip()} "
    moteur_txt += f"{req.puissance_ch}ch"

    titre = f"{marque} {modele} {req.annee} - {moteur_txt} - {km_fmt} km"

    options_bloc = ""
    if req.options_cles.strip():
        options_bloc = "\n\nÉquipements notables :\n- " + "\n- ".join(
            [o.strip() for o in req.options_cles.split(",") if o.strip()]
        )

    ref_marche = (
        f"Prix positionné au juste niveau du marché ({prix_fmt} €), cohérent avec les "
        f"{req.nb_annonces_marche} véhicules similaires actuellement en vente."
        if req.nb_annonces_marche > 0
        else f"Prix positionné au juste niveau du marché ({prix_fmt} €) selon la cote IA actuelle."
    )

    corps = (
        f"Vends {marque} {modele} de {req.annee}, {energie.lower()}, boîte {boite}, "
        f"totalisant {km_fmt} km.\n"
        f"Motorisation : {moteur_txt}.\n"
        f"État général : {req.etat}."
        f"{options_bloc}\n\n"
        f"{ref_marche}\n\n"
        f"Visible sur le secteur {req.code_postal.strip() or '(à préciser)'}.\n"
        f"Véhicule sérieux, disponible rapidement. Premier contact par message."
    )

    return {
        "titre": titre,
        "corps": corps,
        "prix_affiche": req.prix_estime,
        "fourchette_nego": f"{req.prix_bas:,} € – {req.prix_haut:,} €".replace(",", " "),
    }


@app.post("/acheteur/pepites")
def radar_pepites(req: EstimationRequest, limit: int = 10):
    if artefact_ia is None:
        raise HTTPException(status_code=503, detail="Modèle IA non chargé.")

    try:
        con = duckdb.connect(DB_PATH, read_only=True)
        query = """
            WITH dernier_prix AS (
                SELECT
                    id_annonce,
                    prix_affiche,
                    kilometrage,
                    ROW_NUMBER() OVER (PARTITION BY id_annonce ORDER BY date_releve DESC) AS rn
                FROM historique_prix
            )
            SELECT
                v.marque,
                v.modele,
                v.annee_mise_circulation AS annee,
                COALESCE(dp.kilometrage, v.kilometrage_initial) AS kilometrage,
                v.energie,
                v.boite_vitesse,
                dp.prix_affiche AS prix,
                LEFT(COALESCE(v.code_postal, '00'), 2) AS dept,
                a.source,
                a.url_annonce AS url
            FROM vehicules v
            JOIN annonces a ON a.id_vehicule = v.id_vehicule
            JOIN dernier_prix dp ON dp.id_annonce = a.id_annonce AND dp.rn = 1
            WHERE UPPER(v.marque) = ?
              AND UPPER(v.modele) = ?
              AND v.annee_mise_circulation BETWEEN ? AND ?
              AND dp.prix_affiche > 500
            ORDER BY dp.prix_affiche ASC
            LIMIT 50
        """
        df = con.execute(
            query,
            [req.marque.upper().strip(), req.modele.upper().strip(), req.annee - 2, req.annee + 2],
        ).fetchdf()
        con.close()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur DuckDB : {e}")

    if df.empty:
        return {"pepites": [], "total_analyse": 0}

    df_ref = preparer_ligne(req, type_vendeur="particulier")
    q15_ref = float(model_q15.predict(df_ref)[0])

    df["ecart_euros"] = (q15_ref - df["prix"]).round(0)
    df["ecart_pct"] = ((q15_ref - df["prix"]) / q15_ref * 100).round(1)
    pepites = df[df["prix"] <= q15_ref * 1.05].sort_values("ecart_euros", ascending=False).head(limit)

    return {
        "q15_reference": round(q15_ref),
        "total_analyse": len(df),
        "pepites": pepites.to_dict(orient="records"),
    }


@app.post("/acheteur/conseiller")
def conseiller_achat(req: ConseilAchatRequest):
    budget_min = max(1000, int(req.budget_max * 0.70))
    conditions = [
        "dp.prix_affiche BETWEEN ? AND ?",
        "COALESCE(dp.kilometrage, v.kilometrage_initial) <= ?",
        "v.annee_mise_circulation >= ?",
    ]
    params = [budget_min, req.budget_max, req.km_max, req.annee_min]

    if req.boite.upper() != "INDIFFERENT":
        conditions.append("UPPER(v.boite_vitesse) = ?")
        params.append(req.boite.upper())

    if req.energie.upper() != "INDIFFERENT":
        conditions.append("UPPER(v.energie) = ?")
        params.append(req.energie.upper())

    where_sql = " AND ".join(conditions)
    usage_key = req.usage.lower()

    # Tri SQL dynamique : pour "outsider", on remonte les modèles les plus rares en premier
    if usage_key == "outsider":
        having_sql = "HAVING COUNT(*) >= 1"
        order_sql = "ORDER BY COUNT(*) ASC, prix_median ASC"
    else:
        having_sql = "HAVING COUNT(*) >= 3"
        order_sql = "ORDER BY COUNT(*) DESC, prix_median ASC"

    try:
        con = duckdb.connect(DB_PATH, read_only=True)
        query = f"""
            WITH dernier_prix AS (
                SELECT
                    id_annonce,
                    prix_affiche,
                    kilometrage,
                    ROW_NUMBER() OVER (PARTITION BY id_annonce ORDER BY date_releve DESC) AS rn
                FROM historique_prix
            )
            SELECT
                UPPER(v.marque) AS marque,
                UPPER(v.modele) AS modele,
                COUNT(*) AS nb_annonces,
                ROUND(MEDIAN(dp.prix_affiche)) AS prix_median,
                ROUND(MEDIAN(COALESCE(dp.kilometrage, v.kilometrage_initial))) AS km_median,
                ROUND(AVG(v.annee_mise_circulation)) AS annee_moyenne,
                MIN(dp.prix_affiche) AS prix_min
            FROM vehicules v
            JOIN annonces a ON a.id_vehicule = v.id_vehicule
            JOIN dernier_prix dp ON dp.id_annonce = a.id_annonce AND dp.rn = 1
            WHERE {where_sql}
            GROUP BY 1, 2
            {having_sql}
            {order_sql}
            LIMIT 200
        """
        df = con.execute(query, params).fetchdf()
        con.close()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur DuckDB : {e}")

    if df.empty:
        return {
            "recommendations": [],
            "message": "Aucun modèle trouvé avec ces critères. Essayez d'élargir le budget ou le kilométrage.",
        }

    mots_usage = {
        "ville": [
            "CLIO", "208", "C3", "YARIS", "POLO", "TWINGO", "SANDERO",
            "FIESTA", "SWIFT", "500", "CORSA", "IBIZA", "FABIA", "PICANTO", "I20", "C1", "108", "AYGO",
        ],
        "route": [
            "308", "MEGANE", "GOLF", "OCTAVIA", "PASSAT", "3008", "C4",
            "A3", "SERIE 1", "SERIE 3", "FOCUS", "LEON", "CIVIC", "COROLLA", "TALISMAN", "508", "SUPERB", "A4",
        ],
        "famille": [
            "SCENIC", "GRAND SCENIC", "3008", "5008", "C4 SPACETOURER", "C4 PICASSO",
            "TOURAN", "KANGOO", "BERLINGO", "RIFTER", "PARTNER", "TIGUAN", "DUSTER",
            "CAPTUR", "2008", "C3 AIRCROSS", "KADJAR", "AUSTRAL", "C5 AIRCROSS",
            "JOGGER", "LODGY", "ZAFIRA", "COMBO", "DOBLO", "PROACE", "SHARAN", "ALHAMBRA",
            "SW", "BREAK", "ESTATE", "TOURING", "AVANT",
        ],
    }

    if usage_key == "outsider":
        df_rare = df[df["nb_annonces"] <= 25]
        if df_rare.empty:
            df_rare = df
        top = df_rare.sort_values(["nb_annonces", "prix_median"], ascending=[True, True]).head(5)
    else:
        if usage_key in mots_usage:
            cibles = mots_usage[usage_key]
            df_filtre = df[df["modele"].apply(lambda m: any(c in str(m).upper() for c in cibles))]
            if not df_filtre.empty:
                df = df_filtre
        top = df.sort_values(["nb_annonces", "prix_median"], ascending=[False, True]).head(5)

    recs = []
    for _, r in top.iterrows():
        raison = {
            "ville": "Format compact, très présent sur le marché et facile à revendre.",
            "route": "Confort et disponibilité idéale pour avaler les kilomètres sereinement.",
            "famille": "Bon volume et forte offre d'occasion dans votre budget.",
            "polyvalent": "Valeur sûre, très diffusée et bien placée dans votre budget.",
            "outsider": "Modèle plus rare sur le marché : original et souvent sous-coté face aux best-sellers.",
        }.get(usage_key, "Valeur sûre dans votre budget.")

        recs.append({
            "marque": r["marque"],
            "modele": r["modele"],
            "nb_annonces": int(r["nb_annonces"]),
            "prix_median": int(r["prix_median"]),
            "prix_min": int(r["prix_min"]),
            "km_median": int(r["km_median"]),
            "annee_moyenne": int(r["annee_moyenne"]),
            "pourquoi": raison,
        })

    return {"recommendations": recs}
@app.post("/pro/departements/{dept}/annonces")
def annonces_departement(dept: str, req: EstimationRequest):
    try:
        con = duckdb.connect(DB_PATH, read_only=True)
        query = """
            WITH dernier_prix AS (
                SELECT
                    id_annonce,
                    prix_affiche,
                    kilometrage,
                    ROW_NUMBER() OVER (PARTITION BY id_annonce ORDER BY date_releve DESC) AS rn
                FROM historique_prix
            )
            SELECT
                UPPER(v.marque) AS marque,
                UPPER(v.modele) AS modele,
                v.annee_mise_circulation AS annee,
                COALESCE(dp.kilometrage, v.kilometrage_initial) AS kilometrage,
                v.energie,
                v.boite_vitesse,
                dp.prix_affiche AS prix,
                LEFT(COALESCE(v.code_postal, '00'), 2) AS dept,
                a.source,
                a.url_annonce AS url
            FROM vehicules v
            JOIN annonces a ON a.id_vehicule = v.id_vehicule
            JOIN dernier_prix dp ON dp.id_annonce = a.id_annonce AND dp.rn = 1
            WHERE UPPER(v.marque) = ?
              AND UPPER(v.modele) = ?
              AND v.annee_mise_circulation BETWEEN ? AND ?
              AND dp.prix_affiche > 500
              AND LEFT(COALESCE(v.code_postal, '00'), 2) = ?
            ORDER BY dp.prix_affiche ASC
            LIMIT 30
        """
        df = con.execute(
            query,
            [
                req.marque.upper().strip(),
                req.modele.upper().strip(),
                req.annee - 2,
                req.annee + 2,
                dept.strip()[:2],
            ],
        ).fetchdf()
        con.close()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur DuckDB : {e}")

    return {"dept": dept, "annonces": df.to_dict(orient="records")}