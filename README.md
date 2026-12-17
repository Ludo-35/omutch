# 🚗 Omutch — Estimateur de prix pour véhicules d'occasion

**Omutch** est une application interactive conçue pour aider les vendeurs (particuliers et professionnels) à déterminer le juste prix de mise en vente d'un véhicule d'occasion à partir de données réelles du marché français.

---

## 🎯 Fonctionnalités principales

* **Estimation statistique multicritères :** calcul instantané d'une fourchette de prix recommandée (prix bas, prix médian du marché, prix haut) selon la marque, le modèle, l'année, le kilométrage, la motorisation et la boîte de vitesse.
* **Nettoyage automatique des valeurs aberrantes :** filtrage statistique (méthode interquartile IQR et seuils métier) pour éliminer les annonces biaisées ou erronées.
* **Analyse des annonces comparables :** visualisation dynamique de la décote kilométrique et consultation directe des véhicules similaires actuellement en ligne.
* **Vue macro du marché :** répartition des volumes par marque, par source et par tranche d'années sur plus de **80 000 annonces uniques** collectées sur les principales plateformes françaises.

---

## 🛠️ Stack technique

* **Interface & Visualisation :** [Streamlit](https://streamlit.io/) & [Altair](https://altair-viz.github.io/)
* **Base de données analytique :** [DuckDB](https://duckdb.org/) (stockage colonnaire embarqué haute performance)
* **Traitement de données :** Python, Pandas, NumPy

---

## 🚀 Lancer l'application en local

1. **Cloner le dépôt :**
   ```bash
   git clone [https://github.com/TON_PSEUDO/omutch-estimateur.git](https://github.com/TON_PSEUDO/omutch-estimateur.git)
   cd omutch-estimateur