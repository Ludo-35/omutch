import random
import time
import urllib.parse
import duckdb
from playwright.sync_api import sync_playwright
from ingest_lacentrale import analyser_et_inserer

MARQUES = [
    "RENAULT", "PEUGEOT", "CITROEN", "DACIA", "DS",
    "VOLKSWAGEN", "AUDI", "BMW", "MERCEDES-BENZ", "OPEL",
    "TOYOTA", "NISSAN", "HYUNDAI", "KIA", "SUZUKI", "MAZDA", "HONDA",
    "FIAT", "SEAT", "SKODA", "CUPRA", "ALFA ROMEO", "MINI", "VOLVO",
    "FORD", "JEEP", "TESLA", "LAND ROVER", "JAGUAR", "MG",
    "PORSCHE", "SMART", "LEXUS", "MITSUBISHI", "SUBARU",
    "ABARTH", "LANCIA", "CHEVROLET", "INFINITI", "ISUZU", "SAAB",
    "MASERATI", "FERRARI", "LAMBORGHINI", "BENTLEY", "ASTON MARTIN", "ROLLS-ROYCE"
]

TRANCHES_ANNEES = [
    (2005, 2012),
    (2013, 2016),
    (2017, 2018),
    (2019, 2020),
    (2021, 2022),
    (2023, 2024),
    (2025, 2026),
]

PAGES_PAR_SEGMENT = 25


def connect_db_retry(read_only: bool = False, max_retries: int = 60):
    for _ in range(max_retries):
        try:
            return duckdb.connect("vehicules.duckdb", read_only=read_only)
        except duckdb.IOException:
            time.sleep(random.uniform(0.3, 0.8))
    raise RuntimeError("Impossible d'accéder à vehicules.duckdb après plusieurs tentatives.")


def init_et_charger_progression() -> set:
    con = connect_db_retry(read_only=False)
    con.execute("""
        CREATE TABLE IF NOT EXISTS scraping_progress (
            segment_id VARCHAR PRIMARY KEY,
            nb_annonces INTEGER,
            date_scrape TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """)
    rows = con.execute("SELECT segment_id FROM scraping_progress WHERE segment_id NOT LIKE 'LBC_%'").fetchall()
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


def simuler_lecture_humaine(page):
    """Simule un scroll progressif et un mouvement de souris naturel."""
    try:
        page.mouse.move(random.randint(200, 900), random.randint(200, 600), steps=random.randint(8, 18))
        for _ in range(random.randint(2, 4)):
            page.mouse.wheel(0, random.randint(350, 750))
            time.sleep(random.uniform(0.5, 1.2))
    except Exception:
        pass


def est_bloque_datadome(page) -> bool:
    try:
        contenu = page.content().lower()
        return (
            "accès temporairement restreint" in contenu
            or "acces temporairement restreint" in contenu
            or "captcha-delivery.com" in contenu
            or "geo.captcha-delivery" in contenu
        )
    except Exception:
        return False


def creer_contexte(p):
    """Lance un contexte Chrome persistant avec empreinte furtive (sans bloquer les ressources)."""
    context = p.chromium.launch_persistent_context(
        user_data_dir="./user_data_dir_lc",
        headless=False,
        permissions=[],
        args=[
            "--disable-blink-features=AutomationControlled",
            "--disable-dev-shm-usage",
            "--no-sandbox",
            "--start-maximized",
            "--deny-permission-prompts",
        ],
        viewport=None,
        locale="fr-FR",
        timezone_id="Europe/Paris",
        user_agent=(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
        ),
    )
    context.add_init_script("""
        Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
        window.chrome = { runtime: {} };
    """)
    page = context.pages[0] if context.pages else context.new_page()
    return context, page


def lancer_collecte_furtive():
    segments_faits = init_et_charger_progression()
    print(f"📦 {len(segments_faits)} pages La Centrale déjà en mémoire.")
    pages_session = 0

    with sync_playwright() as p:
        context, page = creer_contexte(p)
        total_marques = len(MARQUES)

        # Ouverture de l'accueil pour réchauffer les cookies DataDome
        page.goto("https://www.lacentrale.fr/", wait_until="domcontentloaded", timeout=30000)
        time.sleep(random.uniform(3.0, 5.0))

        for idx, marque in enumerate(MARQUES, start=1):
            marque_enc = urllib.parse.quote(marque)

            for (annee_min, annee_max) in TRANCHES_ANNEES:
                # Vérifier s'il reste au moins une page non faite dans ce segment
                pages_a_faire = [
                    p_num for p_num in range(1, PAGES_PAR_SEGMENT + 1)
                    if f"{marque}_{annee_min}_{annee_max}_p{p_num}" not in segments_faits
                ]
                if not pages_a_faire:
                    continue

                print(f"\n=======================================================")
                print(f" 🚀 [{idx}/{total_marques}] SEGMENT : {marque} ({annee_min} - {annee_max})")
                print(f"=======================================================")

                premiere_page = pages_a_faire[0]
                url_depart = (
                    f"https://www.lacentrale.fr/listing?"
                    f"makesModelsCommercialNames={marque_enc}"
                    f"&yearMin={annee_min}&yearMax={annee_max}"
                    f"&page={premiere_page}"
                )

                try:
                    page.goto(url_depart, wait_until="domcontentloaded", timeout=30000)
                    time.sleep(random.uniform(4.5, 7.5))
                except Exception as e:
                    print(f"⚠️ Erreur chargement initial ({marque}) : {e}")
                    time.sleep(5)
                    continue

                for num_page in range(premiere_page, PAGES_PAR_SEGMENT + 1):
                    segment_id = f"{marque}_{annee_min}_{annee_max}_p{num_page}"

                    if num_page > premiere_page:
                        # Navigation par clic sur le bouton "Page suivante" plutôt que page.goto()
                        bouton_suivant = page.locator(
                            "a[aria-label*='suivante' i], a[title*='suivante' i], "
                            "button[aria-label*='suivante' i], a[rel='next']"
                        ).first
                        if bouton_suivant.count() == 0:
                            print(f"🏁 Fin de pagination atteinte pour {marque} ({annee_min}-{annee_max}).")
                            break
                        try:
                            bouton_suivant.scroll_into_view_if_needed(timeout=5000)
                            time.sleep(random.uniform(1.0, 2.2))
                            bouton_suivant.click(timeout=8000)
                            time.sleep(random.uniform(5.0, 8.5))
                        except Exception:
                            # Fallback URL uniquement si le bouton est masqué
                            url_fallback = (
                                f"https://www.lacentrale.fr/listing?"
                                f"makesModelsCommercialNames={marque_enc}"
                                f"&yearMin={annee_min}&yearMax={annee_max}&page={num_page}"
                            )
                            page.goto(url_fallback, wait_until="domcontentloaded", timeout=30000)
                            time.sleep(random.uniform(5.5, 9.0))

                    if est_bloque_datadome(page):
                        print("🛑 Blocage DataDome détecté ! Pause de 45s (résous le Captcha ou change d'IP)...")
                        time.sleep(45)
                        if est_bloque_datadome(page):
                            print("❌ IP toujours restreinte. Arrêt propre pour préserver l'IP.")
                            context.close()
                            return

                    simuler_lecture_humaine(page)

                    if segment_id in segments_faits:
                        print(f"⏭️  Déjà en base : {segment_id}")
                        continue

                    raw_json = page.evaluate("""() => {
                        const el = document.getElementById('__NEXT_DATA__');
                        return el ? el.textContent : null;
                    }""")

                    if raw_json:
                        nb_inserees = analyser_et_inserer(raw_json)
                        marquer_fait(segment_id, nb_inserees or 0, segments_faits)
                        pages_session += 1
                        print(f"✔ [{segment_id}] {nb_inserees or 0} annonces enregistrées (session: {pages_session} pages)")

                        if not nb_inserees or nb_inserees < 20:
                            print(f"🏁 Fin des résultats pour {marque} ({annee_min}-{annee_max}).")
                            break
                    else:
                        print(f"⚠️ __NEXT_DATA__ absent sur {segment_id} (non marqué comme fait).")
                        break

                    # Pause respiratoire toutes les 12 pages pour casser la régularité
                    if pages_session > 0 and pages_session % 12 == 0:
                        pause_resp = random.randint(25, 45)
                        print(f"☕ Pause respiratoire de {pause_resp}s...")
                        time.sleep(pause_resp)

        try:
            context.close()
        except Exception:
            pass
        print("\n✔ Collecte furtive La Centrale terminée !")


if __name__ == "__main__":
    lancer_collecte_furtive()