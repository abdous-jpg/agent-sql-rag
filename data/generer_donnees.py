"""Génère une base de ventes fictive (SQLite) pour une chaîne de magasins de sport.

Les données sont synthétiques et reproductibles (graine fixe).
Tables :
  magasins(id, ville, region, surface_m2)
  produits(id, nom, sport, prix)
  ventes(date, magasin_id, produit_id, quantite)   quantite < 0 = retour
"""
import sqlite3
from pathlib import Path
import numpy as np
import pandas as pd

rng = np.random.default_rng(2026)
ICI = Path(__file__).parent

magasins = pd.DataFrame({
    "id": range(1, 9),
    "ville": ["Perpignan", "Montpellier", "Toulouse", "Marseille",
              "Lyon", "Lille", "Nantes", "Paris"],
    "region": ["Occitanie", "Occitanie", "Occitanie", "PACA",
               "Auvergne-Rhône-Alpes", "Hauts-de-France", "Pays de la Loire", "Île-de-France"],
    "surface_m2": [2500, 3200, 4100, 3800, 3600, 4400, 2900, 5200],
})

catalogue = {
    "running":   [("Chaussures trail", 89.0), ("Chaussures route", 69.0), ("Montre GPS", 149.0), ("Gourde souple", 12.0), ("Tee-shirt respirant", 15.0)],
    "vélo":      [("Vélo de ville", 299.0), ("VTT", 449.0), ("Casque vélo", 35.0), ("Antivol", 22.0), ("Lampe avant", 19.0)],
    "natation":  [("Maillot de bain", 25.0), ("Lunettes de natation", 12.0), ("Bonnet", 6.0), ("Palmes", 29.0), ("Planche", 10.0)],
    "ski":       [("Skis alpins", 349.0), ("Chaussures de ski", 199.0), ("Masque de ski", 45.0), ("Gants de ski", 29.0), ("Veste de ski", 129.0)],
    "randonnée": [("Chaussures de randonnée", 79.0), ("Sac à dos 30 L", 49.0), ("Bâtons", 25.0), ("Tente 2 places", 119.0), ("Polaire", 19.0)],
    "fitness":   [("Tapis de yoga", 20.0), ("Haltères 2 kg", 15.0), ("Élastiques", 10.0), ("Corde à sauter", 8.0), ("Kettlebell 8 kg", 30.0)],
}
lignes = []
for sport, articles in catalogue.items():
    for nom, prix in articles:
        lignes.append((len(lignes) + 1, nom, sport, prix))
produits = pd.DataFrame(lignes, columns=["id", "nom", "sport", "prix"])

# Saisonnalité : poids par mois (index 0 = janvier) pour chaque sport
saison = {
    "running":   [0.8, 0.8, 1.0, 1.2, 1.3, 1.2, 1.0, 0.9, 1.2, 1.1, 0.9, 1.0],
    "vélo":      [0.4, 0.5, 0.9, 1.3, 1.6, 1.7, 1.6, 1.3, 1.0, 0.7, 0.5, 0.8],
    "natation":  [0.3, 0.3, 0.5, 0.8, 1.3, 2.2, 2.6, 2.2, 0.8, 0.4, 0.3, 0.3],
    "ski":       [2.6, 2.4, 1.0, 0.2, 0.05, 0.05, 0.05, 0.05, 0.1, 0.4, 1.6, 2.8],
    "randonnée": [0.5, 0.6, 0.9, 1.2, 1.4, 1.5, 1.6, 1.5, 1.1, 0.9, 0.6, 0.7],
    "fitness":   [1.8, 1.4, 1.1, 0.9, 0.8, 0.7, 0.6, 0.7, 1.2, 1.1, 1.0, 1.0],
}

jours = pd.date_range("2026-01-01", "2026-12-31", freq="D")
enregistrements = []
for _, m in magasins.iterrows():
    taille = m.surface_m2 / 3500
    for _, p in produits.iterrows():
        base = 0.6 * taille * (60 / (p.prix + 20))
        lam = base * np.array([saison[p.sport][d.month - 1] for d in jours])
        q = rng.poisson(lam)
        for d, n in zip(jours, q):
            if n > 0:
                enregistrements.append((d.strftime("%Y-%m-%d"), int(m.id), int(p.id), int(n)))
        # Quelques retours (quantité négative), environ 2 % des jours de vente
        nb_retours = rng.binomial(int((q > 0).sum()), 0.02)
        for d in rng.choice(jours[q > 0], size=nb_retours, replace=False) if nb_retours else []:
            enregistrements.append((pd.Timestamp(d).strftime("%Y-%m-%d"), int(m.id), int(p.id), -1))

ventes = pd.DataFrame(enregistrements, columns=["date", "magasin_id", "produit_id", "quantite"])

base = ICI / "ventes.db"
base.unlink(missing_ok=True)
with sqlite3.connect(base) as con:
    magasins.to_sql("magasins", con, index=False)
    produits.to_sql("produits", con, index=False)
    ventes.to_sql("ventes", con, index=False)
print(f"{base} : {len(magasins)} magasins, {len(produits)} produits, {len(ventes)} lignes de ventes")
