import random
import time
import urllib.parse
import duckdb
from playwright.sync_api import sync_playwright
from ingest_leboncoin import analyser_et_inserer_lbc
from parser_leboncoin import parse_nextdata_leboncoin

# Marques triées par priorité de représentativité sur le marché français
MARQUES = [
    # Priorité 1 : Généralistes & Premium majeurs à compléter en priorité
    "MERCEDES-BENZ", "FORD", "BMW", "TOYOTA", "OPEL", "NISSAN",
    "HYUNDAI", "KIA", "FIAT", "SEAT", "SKODA", "MINI", "VOLVO",
    "SUZUKI", "MAZDA",
    # Priorité 2 : Leaders français & allemands déjà bien fournis (complément)
    "RENAULT", "PEUGEOT", "CITROEN", "VOLKSWAGEN", "AUDI", "DACIA", "DS",
    # Priorité 3 : Constructeurs intermédiaires & électriques
    "PORSCHE", "CUPRA", "ALFA ROMEO", "JEEP", "TESLA", "LAND ROVER",
    "JAGUAR", "MG", "HONDA", "LEXUS", "MITSUBISHI", "SMART", "ABARTH",
    "ALPINE", "SUBARU", "LANCIA", "CHEVROLET", "INFINITI", "ISUZU", "SAAB",
    # Priorité 4 : Niche / Luxe (en fin de liste pour préserver le quota)
    "CHRYSLER", "DODGE", "MASERATI", "ASTON MARTIN", "BENTLEY",
    "FERRARI", "LAMBORGHINI", "ROLLS-ROYCE"
]

TRANCHES_ANNEES = [
    (2005, 2012),
    (2013, 2016),
    (2017, 2018),
    (2019, 2020),
    (2021, 2022),
    (2023, 2024),
    (2025, 2026)
]

PAGES_MAX_PAR_SEGMENT = 25


def connect_db_retry(read_only: bool = False, max_retries: int = 60):
    """Attend automatiquement que l'autre script libère le verrou DuckDB."""
    for _ in range(max_retries):
        try:
            return duckdb.connect("vehicules.duckdb", read_only=read_only)
        except duckdb.IOException:
            time.sleep(random.uniform(0.3, 0.8))
    raise RuntimeError("Impossible d'accéder à vehicules.duckdb après plusieurs tentatives.")


def init_et_charger_progression() -> set:
    """Crée la table si besoin et charge tous les segments LBC déjà faits en 1 seule requête."""
    con = connect_db_retry(read_only=False)
    con.execute("""
        CREATE TABLE IF NOT EXISTS scraping_progress (
            segment_id VARCHAR PRIMARY KEY,
            nb_annonces INTEGER,
            date_scrape TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """)
    rows = con.execute(
        "SELECT segment_id FROM scraping_progress WHERE segment_id LIKE 'LBC_%'"
    ).fetchall()
    con.close()
    return {r[0] for r in rows}


def marquer_fait(segment_id: str, nb: int, cache_faits: set):
    con = connect_db_retry(read_only=False)
    con.execute("""
        INSERT INTO scraping_progress (segment_id, nb_annonces)
        VALUES (?, ?)
        ON CONFLICT(segment_id) DO UPDATE SET nb_annonces = excluded.nb_annonces;
    """, [segment_id, nb])
    con.close()
    cache_faits.add(segment_id)


def page_bloquee_datadome(page) -> bool:
    try:
        texte = page.evaluate("() => document.body ? document.body.innerText : ''")
        mots_blocage = ["Accès temporairement restreint", "vitesse surhumaine", "captcha-delivery"]
        return any(mot.lower() in texte.lower() for mot in mots_blocage)
    except Exception:
        return False


def scraper_leboncoin_50_marques():
    segments_faits = init_et_charger_progression()
    print(f"📦 {len(segments_faits)} pages Leboncoin déjà enregistrées en mémoire.")

    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir="./user_data_dir_lbc",
            headless=False,
            permissions=[],
            args=[
                "--disable-blink-features=AutomationControlled",
                "--start-maximized",
                "--deny-permission-prompts"
            ],
            viewport=None,
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
        )

        page = context.pages[0] if context.pages else context.new_page()

        # Ouverture initiale pour valider les cookies / DataDome une première fois
        page.goto("https://www.leboncoin.fr/c/voitures", wait_until="domcontentloaded")
        print("⏳ Vérifiez la fenêtre Chrome (acceptez les cookies ou passez le puzzle si demandé)...")
        time.sleep(6)

        total_marques = len(MARQUES)
        pages_session = 0
        blocages_consecutifs = 0

        for idx, marque in enumerate(MARQUES, start=1):
            marque_enc = urllib.parse.quote(marque)

            for (annee_min, annee_max) in TRANCHES_ANNEES:
                print(f"\n=======================================================")
                print(f" 🟠 [{idx}/{total_marques}] LEBONCOIN : {marque} ({annee_min}-{annee_max})")
                print(f"=======================================================")

                for num_page in range(1, PAGES_MAX_PAR_SEGMENT + 1):
                    segment_id = f"LBC_{marque}_{annee_min}_{annee_max}_p{num_page}"

                    if segment_id in segments_faits:
                        continue

                    url = (
                        f"https://www.leboncoin.fr/recherche?category=2"
                        f"&u_car_brand={marque_enc}"
                        f"&regdate={annee_min}-{annee_max}"
                        f"&page={num_page}"
                    )
                    print(f"--> Page {num_page}/{PAGES_MAX_PAR_SEGMENT} [{marque} {annee_min}-{annee_max}]")

                    try:
                        page.goto(url, wait_until="domcontentloaded", timeout=25000)
                        time.sleep(random.uniform(3.8, 6.5))

                        if page_bloquee_datadome(page):
                            print("🛑 Blocage DataDome détecté ! Pause de 30s (passe le puzzle ou change d'IP)...")
                            time.sleep(30)
                            page.reload(wait_until="domcontentloaded")
                            time.sleep(4)
                            if page_bloquee_datadome(page):
                                blocages_consecutifs += 1
                                if blocages_consecutifs >= 2:
                                    print("⛔ IP bloquée par DataDome. Arrêt propre pour éviter d'aggraver le ban.")
                                    context.close()
                                    return
                                break

                        raw_json = page.evaluate("""() => {
                            const el = document.getElementById('__NEXT_DATA__');
                            return el ? el.textContent : null;
                        }""")

                        if raw_json:
                            annonces = parse_nextdata_leboncoin(raw_json)
                            nb = len(annonces)

                            if nb == 0:
                                print(f"🏁 Fin des résultats pour {marque} ({annee_min}-{annee_max}).")
                                marquer_fait(segment_id, 0, segments_faits)
                                break

                            blocages_consecutifs = 0
                            analyser_et_inserer_lbc(raw_json)
                            marquer_fait(segment_id, nb, segments_faits)
                            pages_session += 1

                            if pages_session % 20 == 0:
                                pause = random.randint(25, 40)
                                print(f"☕ Pause anti-ban de {pause}s ({pages_session} pages collectées sur cette session)...")
                                time.sleep(pause)

                            if nb < 30:
                                print(f"🏁 Dernière page atteinte ({nb} annonces). Passage à la tranche suivante.")
                                break
                        else:
                            print("⚠️ Captcha ou __NEXT_DATA__ absent ! Pause de 20s...")
                            time.sleep(20)
                            page.reload(wait_until="domcontentloaded")
                            time.sleep(4)
                            raw_retry = page.evaluate("() => document.getElementById('__NEXT_DATA__')?.textContent")
                            if raw_retry and len(parse_nextdata_leboncoin(raw_retry)) > 0:
                                analyser_et_inserer_lbc(raw_retry)
                                marquer_fait(segment_id, 35, segments_faits)
                            else:
                                print(f"✖ Saut temporaire de {marque} ({annee_min}-{annee_max}) (non marqué comme fait).")
                                break

                    except Exception as e:
                        print(f"⚠️ Erreur réseau : {e}")
                        time.sleep(5)

        context.close()
        print("\n✔ Collecte Leboncoin des 50 marques terminée !")


if __name__ == "__main__":
    scraper_leboncoin_50_marques()