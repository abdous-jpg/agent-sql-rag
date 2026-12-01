# Dictionnaire des données

## Table magasins
Une ligne par magasin.
- id : identifiant du magasin.
- ville : ville du magasin.
- region : région administrative du magasin (Occitanie, PACA, Île-de-France, ...).
- surface_m2 : surface de vente en mètres carrés.

## Table produits
Une ligne par produit du catalogue.
- id : identifiant du produit.
- nom : nom du produit.
- sport : rayon du produit. Valeurs possibles : running, vélo, natation, ski, randonnée, fitness.
- prix : prix de vente unitaire en euros TTC.

## Table ventes
Une ligne par produit vendu, par magasin et par jour.
- date : jour de la vente, au format texte AAAA-MM-JJ (année 2026 uniquement).
- magasin_id : identifiant du magasin, relié à magasins.id.
- produit_id : identifiant du produit, relié à produits.id.
- quantite : nombre d'articles. Une quantité négative est un retour client.

## Jointures utiles
- ventes.magasin_id = magasins.id
- ventes.produit_id = produits.id
- Pour filtrer un mois en SQLite : strftime('%m', date) = '03' pour mars.
