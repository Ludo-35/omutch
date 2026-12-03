import json
import duckdb

try:
    import ollama
    OLLAMA_DISPONIBLE = True
except ImportError:
    ollama = None
    OLLAMA_DISPONIBLE = False

DB_PATH = "vehicules.duckdb"
MODELE_OLLAMA = "qwen2.5-coder:7b"

ZONES_DEPT = {
    "montagne": {"04", "05", "09", "15", "25", "38", "39", "43", "48", "63", "64", "65", "66", "73", "74"},
    "metropole": {"75", "92", "93", "94", "69", "13", "31", "06", "44", "34", "67", "33", "59", "35"},
    "atlantique": {"14", "17", "22", "29", "33", "40", "44", "50", "56", "64", "76", "85"},
    "mediterranee": {"06", "11", "13", "2A", "2B", "30", "34", "66", "83"},
    "frontalier": {"01", "08", "25", "39", "54", "57", "59", "62", "64", "65", "66", "67", "68", "74", "90"},
    "domtom": {"971", "972", "973", "974", "976"},
}

SCHEMA_EXTRACTION = {
    "type": "object",
    "properties": {
        "marque": {"type": ["string", "null"]},
        "modele": {"type": ["string", "null"]},
        "energie": {"type": ["string", "null"]},
        "boite": {"type": ["string", "null"]},
        "annee_min": {"type": ["integer", "null"]},
        "annee_max": {"type": ["integer", "null"]},
        "prix_max": {"type": ["integer", "null"]},
        "kilometrage_cible": {"type": ["integer", "null"]},
        "departement": {"type": ["string", "null"]},
        "zone": {
            "type": ["string", "null"],
            "enum": ["montagne", "metropole", "atlantique", "mediterranee", "frontalier", "domtom", None],
        },
    },
    "required": [
        "marque", "modele", "energie", "boite", "annee_min",
        "annee_max", "prix_max", "kilometrage_cible", "departement", "zone"
    ],
}


def _fmt(val) -> str:
    return f"{int(round(val)):,}".replace(",", " ")


def rechercher_dans_duckdb(criteres: dict) -> dict:
    """Exécute la recherche dans DuckDB selon les critères extraits."""
    marque = str(criteres.get("marque") or "").strip()
    modele = str(criteres.get("modele") or "").strip()
    energie = str(criteres.get("energie") or "").strip()
    boite = str(criteres.get("boite") or "").strip()
    departement = str(criteres.get("departement") or "").strip()
    zone = str(criteres.get("zone") or "").strip().lower()
    annee_min = criteres.get("annee_min")
    annee_max = criteres.get("annee_max")
    prix_max = criteres.get("prix_max")
    kilometrage_cible = criteres.get("kilometrage_cible")

    for val_name in ("marque", "modele", "energie", "boite", "departement"):
        if locals()[val_name].lower() in ("null", "none"):
            locals()[val_name] = ""
    if zone not in ZONES_DEPT:
        zone = ""

    con = duckdb.connect(DB_PATH, read_only=True)
    query = """
        WITH stats_prix AS (
            SELECT 
                id_annonce,
                FIRST_VALUE(prix_affiche) OVER (PARTITION BY id_annonce ORDER BY date_releve DESC) AS prix,
                FIRST_VALUE(kilometrage) OVER (PARTITION BY id_annonce ORDER BY date_releve DESC) AS km,
                MAX(prix_affiche) OVER (PARTITION BY id_annonce) AS prix_initial,
                ROW_NUMBER() OVER (PARTITION BY id_annonce ORDER BY date_releve DESC) AS rn
            FROM historique_prix
        )
        SELECT 
            a.source,
            a.url_annonce,
            v.marque,
            v.modele,
            v.annee_mise_circulation AS annee,
            v.energie,
            v.boite_vitesse AS boite,
            v.code_postal,
            sp.km,
            sp.prix,
            (sp.prix_initial - sp.prix) AS baisse
        FROM annonces a
        JOIN vehicules v ON a.id_vehicule = v.id_vehicule
        JOIN stats_prix sp ON a.id_annonce = sp.id_annonce AND sp.rn = 1
        WHERE sp.prix BETWEEN 500 AND 300000
          AND sp.km BETWEEN 0 AND 450000
          AND COALESCE(a.statut, 'active') = 'active'
    """
    params = []

    if marque and marque.lower() not in ("null", "none"):
        query += " AND UPPER(v.marque) LIKE UPPER(?)"
        params.append(f"%{marque}%")
    if modele and modele.lower() not in ("null", "none"):
        query += " AND UPPER(v.modele) LIKE UPPER(?)"
        params.append(f"%{modele}%")
    if energie and energie.lower() not in ("null", "none"):
        en_norm = energie.lower().replace("é", "e").replace("è", "e")
        query += " AND REPLACE(REPLACE(LOWER(v.energie), 'é', 'e'), 'è', 'e') LIKE ?"
        params.append(f"%{en_norm}%")
    if boite and boite.lower() not in ("null", "none"):
        query += " AND LOWER(v.boite_vitesse) LIKE LOWER(?)"
        params.append(f"%{boite}%")
    if annee_min is not None:
        query += " AND v.annee_mise_circulation >= ?"
        params.append(int(annee_min))
    if annee_max is not None:
        query += " AND v.annee_mise_circulation <= ?"
        params.append(int(annee_max))
    if prix_max is not None:
        query += " AND sp.prix <= ?"
        params.append(float(prix_max))
    if departement and departement.lower() not in ("null", "none"):
        query += " AND v.code_postal LIKE ?"
        params.append(f"{departement}%")

    df = con.execute(query, params).df()
    con.close()

    if zone and not df.empty:
        depts_cibles = ZONES_DEPT[zone]
        df = df[df["code_postal"].astype(str).str[:2].isin(depts_cibles)]

    if df.empty:
        return {
            "nb_annonces_analysees": 0,
            "criteres_appliques": criteres,
        }

    modeles_trouves = []
    if not modele or modele.lower() in ("null", "none"):
        g_mod = (
            df.groupby(["marque", "modele"], as_index=False)
            .agg(
                nb_annonces=("prix", "count"),
                prix_median=("prix", "median"),
                prix_min=("prix", "min"),
                km_median=("km", "median"),
                annee_mediane=("annee", "median"),
            )
            .sort_values("nb_annonces", ascending=False)
            .head(8)
        )
        for _, r in g_mod.iterrows():
            modeles_trouves.append(
                {
                    "vehicule": f"{r['marque']} {r['modele']}",
                    "nb_annonces": int(r["nb_annonces"]),
                    "prix_median_eur": int(round(r["prix_median"])),
                    "prix_min_eur": int(round(r["prix_min"])),
                    "km_median": int(round(r["km_median"])),
                    "annee_mediane": int(round(r["annee_mediane"])) if r["annee_mediane"] == r["annee_mediane"] else None,
                }
            )

    prix_med = float(df["prix"].median())
    q1 = float(df["prix"].quantile(0.25))
    q3 = float(df["prix"].quantile(0.75))
    km_med = float(df["km"].median())
    km_moy = float(df["km"].mean())

    prix_ajuste_km = None
    if kilometrage_cible is not None and float(kilometrage_cible) > 0:
        prix_ajuste_km = max(500.0, round(prix_med - (float(kilometrage_cible) - km_moy) * 0.08))

    if prix_max is not None:
        echantillon = df.sort_values("prix", ascending=True).head(6)
    else:
        df["ecart_med"] = (df["prix"] - prix_med).abs()
        echantillon = df.sort_values("ecart_med").head(6)

    annonces_exemples = [
        {
            "vehicule": f"{r['marque']} {r['modele']} ({int(r['annee']) if r['annee'] == r['annee'] else 'N/A'})",
            "prix_eur": int(r["prix"]),
            "km": int(r["km"]),
            "energie": str(r["energie"]),
            "cp": str(r["code_postal"]),
            "source": str(r["source"]),
            "url": str(r["url_annonce"]),
        }
        for _, r in echantillon.iterrows()
    ]

    return {
        "nb_annonces_analysees": int(len(df)),
        "prix_median_eur": round(prix_med),
        "fourchette_basse_Q1_eur": round(q1),
        "fourchette_haute_Q3_eur": round(q3),
        "kilometrage_median_km": round(km_med),
        "prix_estime_pour_km_cible_eur": prix_ajuste_km,
        "modeles_disponibles": modeles_trouves,
        "annonces_exemples": annonces_exemples,
    }


def _construire_synthese_factuelle_python(res: dict, criteres: dict) -> str:
    if res.get("nb_annonces_analysees", 0) == 0:
        return "Résultat de la base Omutch : **0 annonce active** trouvée pour ces critères."

    lignes = [
        f"### 📊 Analyse Omutch ({_fmt(res['nb_annonces_analysees'])} annonces actives correspondantes)",
        f"- **Prix médian constaté :** **{_fmt(res['prix_median_eur'])} €** (fourchette Q1–Q3 : {_fmt(res['fourchette_basse_Q1_eur'])} € à {_fmt(res['fourchette_haute_Q3_eur'])} €)",
        f"- **Kilométrage médian :** {_fmt(res['kilometrage_median_km'])} km",
    ]
    if res.get("prix_estime_pour_km_cible_eur"):
        lignes.append(
            f"- **Cote ajustée à {_fmt(criteres['kilometrage_cible'])} km :** **{_fmt(res['prix_estime_pour_km_cible_eur'])} €**"
        )

    if res.get("modeles_disponibles"):
        lignes.append("\n**Modèles trouvés dans vos critères :**")
        for m in res["modeles_disponibles"]:
            lignes.append(
                f"- **{m['vehicule']}** : {m['nb_annonces']} annonce(s) • Prix médian **{_fmt(m['prix_median_eur'])} €** "
                f"(à partir de {_fmt(m['prix_min_eur'])} €) • Année médiane {m['annee_mediane']} • {_fmt(m['km_median'])} km"
            )

    if res.get("annonces_exemples"):
        lignes.append("\n**Exemples d'annonces réelles en base :**")
        for a in res["annonces_exemples"]:
            lignes.append(
                f"- **{a['vehicule']}** — **{_fmt(a['prix_eur'])} €** • {_fmt(a['km'])} km • "
                f"CP {a['cp']} ({a['source']}) — [Voir l'annonce]({a['url']})"
            )

    return "\n".join(lignes)


def _extraire_criteres_utilisateur(historique_messages: list[dict], modele_llm: str) -> dict:
    if not OLLAMA_DISPONIBLE:
        return {}
    prompt_extraction = (
        "Extrais les critères de recherche automobile de la conversation en respectant strictement le schéma JSON. "
        "Mets null pour tout critère non mentionné explicitement par l'utilisateur."
    )
    messages = [{"role": "system", "content": prompt_extraction}] + historique_messages[-4:]
    rep = ollama.chat(
        model=modele_llm,
        messages=messages,
        format=SCHEMA_EXTRACTION,
        options={"temperature": 0.0},
    )
    try:
        data = json.loads(rep.message.content)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def poser_question_agent(historique_messages: list[dict], modele_llm: str = MODELE_OLLAMA) -> tuple[str, list[dict]]:
    if not OLLAMA_DISPONIBLE:
        return (
            "ℹ️ **Mode Cloud détecté :** Le moteur IA local **Ollama** tourne uniquement sur ton poste Windows "
            "(il n'est pas hébergé sur Streamlit Cloud). Utilise les onglets **Simulateur de prix** et "
            "**Analyse du marché** ci-dessus pour explorer les données en ligne, ou lance `streamlit run app.py` "
            "en local pour discuter avec l'assistant Ollama.",
            [],
        )

    criteres = _extraire_criteres_utilisateur(historique_messages, modele_llm)
    criteres_actifs = {k: v for k, v in criteres.items() if v not in (None, "", 0, "null")}

    journal_outils = []

    if criteres_actifs:
        resultat_db = rechercher_dans_duckdb(criteres_actifs)
        journal_outils.append(
            {
                "outil": "rechercher_dans_duckdb",
                "parametres": criteres_actifs,
                "resultat": resultat_db,
            }
        )
        bloc_chiffres = _construire_synthese_factuelle_python(resultat_db, criteres_actifs)

        system_conseil = (
            "Tu es un conseiller automobile français expert. "
            "Les chiffres et annonces exacts ont déjà été calculés et seront affichés juste au-dessus de ton commentaire :\n"
            f"{bloc_chiffres}\n\n"
            "Rédige uniquement un bref commentaire de conseil (3 à 4 lignes maximum) cohérent avec ces chiffres. "
            "Si des annonces sont trouvées sous le budget demandé, confirme qu'il y a bien des offres dans le budget."
        )
        rep = ollama.chat(
            model=modele_llm,
            messages=[{"role": "system", "content": system_conseil}] + historique_messages[-2:],
            options={"temperature": 0.1},
        )
        reponse_finale = f"{bloc_chiffres}\n\n---\n💡 **Avis du copilote :** {rep.message.content}"
        return reponse_finale, journal_outils

    rep = ollama.chat(
        model=modele_llm,
        messages=[
            {
                "role": "system",
                "content": "Tu es l'assistant automobile Omutch. Demande brièvement à l'utilisateur la marque, le modèle, l'année ou le budget recherché pour interroger la base de données.",
            }
        ]
        + historique_messages[-4:],
        options={"temperature": 0.2},
    )
    return rep.message.content, journal_outils