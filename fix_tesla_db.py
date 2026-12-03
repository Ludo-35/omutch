import re
import duckdb

con = duckdb.connect("vehicules.duckdb")

# Vérifier ce qu'on a actuellement pour TESLA
print("Avant nettoyage :")
print(con.execute("""
    SELECT v.modele, COUNT(*) 
    FROM vehicules v 
    WHERE UPPER(v.marque) = 'TESLA' 
    GROUP BY 1
""").fetchall())

# Essayer de déduire MODEL 3 / Y / S / X depuis l'URL de l'annonce si le slug y figure
rows = con.execute("""
    SELECT DISTINCT v.id_vehicule, v.modele, a.url_annonce
    FROM vehicules v
    JOIN annonces a ON v.id_vehicule = a.id_vehicule
    WHERE UPPER(v.marque) = 'TESLA'
""").fetchall()

maj = 0
for id_v, mod, url in rows:
    u = (url or "").lower()
    nouveau = None
    if "model-3" in u or "model3" in u:
        nouveau = "MODEL 3"
    elif "model-y" in u or "modely" in u:
        nouveau = "MODEL Y"
    elif "model-s" in u or "models" in u:
        nouveau = "MODEL S"
    elif "model-x" in u or "modelx" in u:
        nouveau = "MODEL X"
    elif "cybertruck" in u:
        nouveau = "CYBERTRUCK"
    elif "roadster" in u:
        nouveau = "ROADSTER"

    if nouveau and nouveau != mod:
        con.execute("UPDATE vehicules SET modele = ? WHERE id_vehicule = ?", [nouveau, id_v])
        maj += 1

print(f"✅ {maj} véhicules Tesla mis à jour depuis les URLs.")
print("Après nettoyage :")
print(con.execute("""
    SELECT v.modele, COUNT(*) 
    FROM vehicules v 
    WHERE UPPER(v.marque) = 'TESLA' 
    GROUP BY 1
""").fetchall())

con.close()