import time
import duckdb

def afficher_bilan():
    con = None
    # Tente de se connecter pendant 5 secondes (attend que le scraper finisse sa page en cours)
    for _ in range(10):
        try:
            con = duckdb.connect("vehicules.duckdb", read_only=True)
            break
        except duckdb.IOException:
            time.sleep(0.5)

    if con is None:
        print("⚠️ La base est toujours verrouillée par un autre processus (vérifie si un script est bloqué).")
        return

    total_annonces = con.execute("SELECT COUNT(*) FROM annonces").fetchone()[0]
    total_vehicules = con.execute("SELECT COUNT(*) FROM vehicules").fetchone()[0]

    print("=" * 45)
    print("📊 BILAN DE LA BASE DUCKDB")
    print("=" * 45)
    print(f"• Nombre d'annonces enregistrées : {total_annonces:,}")
    print(f"• Nombre de véhicules uniques    : {total_vehicules:,}\n")

    print("--- RÉPARTITION PAR SOURCE ---")
    sources = con.execute("""
        SELECT source, COUNT(*) AS nb_annonces
        FROM annonces
        GROUP BY source
        ORDER BY nb_annonces DESC
    """).df()
    print(sources.to_string(index=False), "\n")

    print("--- TOP 50 DES MARQUES EN BASE ---")
    top_marques = con.execute("""
        SELECT marque, COUNT(*) AS nb_annonces
        FROM vehicules
        WHERE marque IS NOT NULL AND marque != 'INCONNU'
        GROUP BY marque
        ORDER BY nb_annonces DESC
        LIMIT 50
    """).df()
    print(top_marques.to_string(index=False))

    con.close()

if __name__ == "__main__":
    afficher_bilan()