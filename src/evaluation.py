"""Évalue l'agent sur 15 questions dont la bonne réponse est calculée en SQL.

Pour chaque modèle, deux configurations : sans RAG (schéma seul) et avec RAG
(schéma + extraits de la documentation). On mesure : bonnes réponses, temps,
tokens et, si CodeCarbon est installé, une estimation de l'énergie.

Usage : python3 src/evaluation.py [--v2 | --v3] qwen2.5:1.5b qwen2.5:3b
  --v2 : version 2 de l'agent (valeurs des colonnes, consignes et exemple, RAG k = 4)
  --v3 : version 3 (v2 + garde-fous dans le code : erreurs SQL, requêtes répétées, résultats vides)
"""
import csv
import json
import sqlite3
import sys
import unicodedata
import warnings
from pathlib import Path

warnings.filterwarnings("ignore", category=FutureWarning)

from agent import BASE, repondre
from llm import vectoriser
from rag import Index

ICI = Path(__file__).parent
RESULTATS = ICI.parent / "results"


def normaliser(texte):
    texte = unicodedata.normalize("NFD", str(texte).lower())
    return "".join(c for c in texte if unicodedata.category(c) != "Mn").strip()


def correct(valeur, attendu):
    """Nombre : écart relatif < 0,5 %. Texte : la bonne réponse apparaît dans la valeur."""
    if valeur is None:
        return False
    if isinstance(attendu, (int, float)):
        try:
            v = float(str(valeur).replace(" ", "").replace(",", "."))
        except ValueError:
            return False
        return abs(v - attendu) <= 0.005 * max(abs(attendu), 1e-12)
    return normaliser(attendu) in normaliser(valeur)


def mesurer_energie():
    """Un tracker CodeCarbon si la bibliothèque est installée, sinon None."""
    try:
        from codecarbon import EmissionsTracker
        return EmissionsTracker(save_to_file=False, log_level="error")
    except ImportError:
        return None


def evaluer(modele, index, questions, attendus, version=1):
    lignes = []
    for avec_rag in (False, True):
        tracker = mesurer_energie()
        if tracker:
            tracker.start()
        for q in questions:
            valeur, trace = repondre(q["question"], modele, index if avec_rag else None,
                                     k=4 if version >= 2 else 3, version=version)
            ok = correct(valeur, attendus[q["id"]])
            lignes.append({
                "modele": modele, "rag": avec_rag, "id": q["id"],
                "attendu": attendus[q["id"]], "valeur": valeur, "correct": ok,
                "etapes": trace["etapes"], "temps_s": round(trace["temps_s"], 2),
                "tokens_entree": trace["tokens_entree"], "tokens_sortie": trace["tokens_sortie"],
                "garde_fous": trace.get("garde_fous", 0),
                "requetes": " ;; ".join(trace["requetes"]),
            })
            print(f"  {modele:14s} rag={str(avec_rag):5s} Q{q['id']:2d}  {'OK ' if ok else 'NON'}  "
                  f"{trace['temps_s']:6.1f} s  attendu={attendus[q['id']]!s:.20}  obtenu={valeur!s:.20}")
        energie = tracker.stop() if tracker else None
        if tracker:
            kwh = tracker.final_emissions_data.energy_consumed
            for l in lignes:
                if l["modele"] == modele and l["rag"] == avec_rag:
                    l["energie_wh"] = round(1000 * kwh / len(questions), 4)
    return lignes


def main():
    args = sys.argv[1:]
    version = 3 if "--v3" in args else 2 if "--v2" in args else 1
    modeles = [a for a in args if not a.startswith("--")] or ["qwen2.5:1.5b"]
    questions = json.loads((ICI / "questions.json").read_text(encoding="utf-8"))
    with sqlite3.connect(BASE) as con:
        attendus = {q["id"]: con.execute(q["sql"]).fetchone()[0] for q in questions}

    index = Index(vectoriser)
    toutes = []
    for m in modeles:
        print(f"Modèle {m}")
        toutes += evaluer(m, index, questions, attendus, version)

    RESULTATS.mkdir(exist_ok=True)
    champs = ["modele", "rag", "id", "attendu", "valeur", "correct", "etapes",
              "temps_s", "tokens_entree", "tokens_sortie", "energie_wh", "garde_fous", "requetes"]
    sortie = RESULTATS / f"evaluation_v{version}.csv"
    with open(sortie, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=champs, extrasaction="ignore")
        w.writeheader()
        w.writerows(toutes)

    print(f"\n{'modèle':14s} {'RAG':5s} {'justes':>7s} {'temps moyen':>12s} {'tokens moyens':>14s} {'énergie/question':>17s}")
    for m in modeles:
        for avec_rag in (False, True):
            sel = [l for l in toutes if l["modele"] == m and l["rag"] == avec_rag]
            justes = sum(l["correct"] for l in sel)
            t = sum(l["temps_s"] for l in sel) / len(sel)
            tok = sum(l["tokens_entree"] + l["tokens_sortie"] for l in sel) / len(sel)
            e = sel[0].get("energie_wh")
            e_txt = f"{e:.3f} Wh" if e is not None else "-"
            print(f"{m:14s} {str(avec_rag):5s} {justes:>3d}/{len(sel):<3d} {t:>10.1f} s {tok:>14.0f} {e_txt:>17s}")
    print(f"\nVersion {version}. Détail, avec les requêtes SQL du modèle : {sortie}")


if __name__ == "__main__":
    main()
