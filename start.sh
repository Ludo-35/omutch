#!/bin/sh
set -e

if [ ! -f /app/vehicules.duckdb ] && [ -n "$DB_URL" ]; then
    echo "Téléchargement de vehicules.duckdb..."
    if [ -n "$HF_TOKEN" ]; then
        curl -fL -H "Authorization: Bearer $HF_TOKEN" "$DB_URL" -o /app/vehicules.duckdb
    else
        curl -fL "$DB_URL" -o /app/vehicules.duckdb
    fi
fi

if [ ! -f /app/modele_prix_vo.joblib ] && [ -n "$MODEL_URL" ]; then
    echo "Téléchargement de modele_prix_vo.joblib..."
    if [ -n "$HF_TOKEN" ]; then
        curl -fL -H "Authorization: Bearer $HF_TOKEN" "$MODEL_URL" -o /app/modele_prix_vo.joblib
    else
        curl -fL "$MODEL_URL" -o /app/modele_prix_vo.joblib
    fi
fi

exec uvicorn api:app --host 0.0.0.0 --port "${PORT:-8000}"