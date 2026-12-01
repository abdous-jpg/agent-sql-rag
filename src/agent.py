"""Agent qui répond à une question en interrogeant la base SQLite.

À chaque étape, le modèle renvoie un JSON :
  {"action": "sql", "requete": "SELECT ..."}                    -> on exécute et on lui rend le résultat
  {"action": "reponse", "valeur": ..., "explication": "..."}    -> fin
"""
import sqlite3
from pathlib import Path

from llm import discuter, lire_json

BASE = Path(__file__).parent.parent / "data" / "ventes.db"
MAX_ETAPES = 5
MAX_LIGNES = 20

CONSIGNE = """Tu es un assistant d'analyse des ventes d'une chaîne de magasins de sport.
Tu as accès à une base SQLite. Tu réponds UNIQUEMENT avec un objet JSON, de l'une de ces deux formes :
{"action": "sql", "requete": "<une requête SELECT>"}
{"action": "reponse", "valeur": <un nombre ou un texte court>, "explication": "<une phrase>"}
Commence toujours par une requête SQL. Ne donne la réponse qu'après avoir vu le résultat.
Pour "valeur", donne seulement le nombre (sans unité) ou le nom demandé."""


# Version 2 : consignes ajoutées après l'analyse des erreurs de la version 1
CONSIGNE_V2 = CONSIGNE + """
Règles importantes :
- Si la question demande un nom (ville, produit, rayon), "valeur" est ce nom, jamais un nombre ou un identifiant.
- Utilise exactement les valeurs listées plus bas (minuscules et accents compris).
- Les dates sont du texte au format 'AAAA-MM-JJ'. Pour un mois : strftime('%m', date) = '07'.
- Si le résultat est une erreur ou paraît vide, corrige ta requête au lieu de répondre 0.
Exemple de déroulement :
question : "Quel rayon a le plus gros chiffre d'affaires ?"
toi : {"action": "sql", "requete": "SELECT p.sport, SUM(v.quantite * p.prix) AS ca FROM ventes v JOIN produits p ON v.produit_id = p.id GROUP BY p.sport ORDER BY ca DESC LIMIT 1"}
résultat : sport | ca, puis une ligne
toi : {"action": "reponse", "valeur": "<le sport de cette ligne>", "explication": "..."}"""


CONSIGNE_V3 = CONSIGNE_V2 + """
- En SQLite, une division entre deux entiers est entière : écris 1.0 * a / b pour un taux ou une moyenne."""


def valeurs(con):
    """Les valeurs possibles des colonnes texte, pour que le modèle écrive des filtres justes."""
    lignes = []
    for table, col in [("magasins", "ville"), ("magasins", "region"), ("produits", "sport"), ("produits", "nom")]:
        vals = [r[0] for r in con.execute(f"SELECT DISTINCT {col} FROM {table} ORDER BY {col}")]
        lignes.append(f"{table}.{col} : " + ", ".join(f"'{v}'" for v in vals))
    dmin, dmax = con.execute("SELECT MIN(date), MAX(date) FROM ventes").fetchone()
    lignes.append(f"ventes.date : du '{dmin}' au '{dmax}'")
    return "\n".join(lignes)


def schema(con):
    """Les tables et leurs colonnes, lues dans la base."""
    lignes = []
    for (table,) in con.execute("SELECT name FROM sqlite_master WHERE type='table'"):
        cols = [c[1] for c in con.execute(f"PRAGMA table_info({table})")]
        lignes.append(f"{table}({', '.join(cols)})")
    return "\n".join(lignes)


def executer(con, requete):
    """Exécute une requête en lecture seule. Renvoie (texte, statut).

    statut : "ok", "erreur", ou "vide" (aucune ligne, ou une seule valeur nulle ou égale à 0).
    """
    if not requete.strip().lower().startswith(("select", "with")):
        return "ERREUR : seules les requêtes SELECT sont autorisées.", "erreur"
    try:
        cur = con.execute(requete)
        noms = [d[0] for d in cur.description]
        lignes = cur.fetchmany(MAX_LIGNES)
    except sqlite3.Error as e:
        return f"ERREUR SQL : {e}", "erreur"
    texte = " | ".join(noms) + "\n" + "\n".join(" | ".join(map(str, l)) for l in lignes)
    vide = not lignes or (len(lignes) == 1 and len(lignes[0]) == 1 and lignes[0][0] in (None, 0))
    return texte, "vide" if vide else "ok"


def repondre(question, modele, index=None, k=3, version=1, appel=discuter):
    """Version 3 : garde-fous dans le code.
    - pas de réponse finale tant que la dernière requête a échoué ;
    - signal quand le modèle répète une requête déjà refusée ;
    - avertissement (une fois) quand le résultat est vide ou nul.
    """
    return _boucle(question, modele, index, k, version, appel)


def _boucle(question, modele, index, k, version, appel):
    """Fait tourner l'agent. Renvoie (valeur, trace des mesures)."""
    con = sqlite3.connect(f"file:{BASE}?mode=ro", uri=True)
    contexte = f"Schéma de la base :\n{schema(con)}"
    if version >= 2:
        contexte += f"\n\nValeurs possibles :\n{valeurs(con)}"
    if index is not None:
        contexte += "\n\nDocumentation utile :\n" + "\n\n".join(index.chercher(question, k))

    messages = [
        {"role": "system", "content": {1: CONSIGNE, 2: CONSIGNE_V2}.get(version, CONSIGNE_V3) + "\n\n" + contexte},
        {"role": "user", "content": question},
    ]
    trace = {"etapes": 0, "temps_s": 0.0, "tokens_entree": 0, "tokens_sortie": 0,
             "requetes": [], "garde_fous": 0}
    valeur = None
    dernier_statut = None          # statut de la dernière requête exécutée
    requetes_ratees = set()
    deja_averti_vide = False
    colonnes = schema(con)
    for _ in range(MAX_ETAPES + (2 if version >= 3 else 0)):
        texte, m = appel(modele, messages)
        trace["etapes"] += 1
        for cle in ("temps_s", "tokens_entree", "tokens_sortie"):
            trace[cle] += m[cle]
        messages.append({"role": "assistant", "content": texte})

        action = lire_json(texte)
        if action is None:
            messages.append({"role": "user", "content": "Réponse illisible. Renvoie uniquement un JSON valide."})
            continue
        if action.get("action") == "sql":
            requete = str(action.get("requete", "")).strip()
            trace["requetes"].append(requete)
            if version >= 3 and requete in requetes_ratees:
                trace["garde_fous"] += 1
                messages.append({"role": "user", "content":
                    "Tu as déjà envoyé cette requête et elle a échoué. Écris une requête différente."})
                continue
            resultat, statut = executer(con, requete)
            dernier_statut = statut
            message = f"Résultat :\n{resultat}"
            if version >= 3 and statut == "erreur":
                requetes_ratees.add(requete)
                trace["garde_fous"] += 1
                message += f"\nCorrige la requête. Colonnes qui existent :\n{colonnes}"
            elif version >= 3 and statut == "vide" and not deja_averti_vide:
                deja_averti_vide = True
                trace["garde_fous"] += 1
                message += ("\nLe résultat est vide ou nul. Vérifie tes filtres (valeurs exactes, format des dates). "
                            "Si tu es sûr de ta requête, tu peux répondre.")
            messages.append({"role": "user", "content": message})
        elif action.get("action") == "reponse":
            if version >= 3 and dernier_statut in (None, "erreur"):
                trace["garde_fous"] += 1
                messages.append({"role": "user", "content":
                    "Tu n'as pas encore de résultat valide : ta dernière requête a échoué ou tu n'en as pas lancé. "
                    "Exécute une requête correcte avant de répondre."})
                continue
            valeur = action.get("valeur")
            break
        else:
            messages.append({"role": "user", "content": "Action inconnue. Utilise \"sql\" ou \"reponse\"."})
    con.close()
    return valeur, trace
