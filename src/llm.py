"""Appels au LLM local (Ollama), avec mesure du temps et des tokens."""
import json
import time

import ollama


def discuter(modele, messages, json_attendu=True):
    """Envoie la conversation au modèle et renvoie (texte, mesures)."""
    t0 = time.perf_counter()
    r = ollama.chat(
        model=modele,
        messages=messages,
        format="json" if json_attendu else "",
        # num_predict : au plus 512 tokens par réponse. En mode JSON, un modèle peut
        # générer des espaces sans fin (41 033 tokens observés sur une question).
        options={"temperature": 0, "num_ctx": 4096, "num_predict": 512},
    )
    mesures = {
        "temps_s": time.perf_counter() - t0,
        "tokens_entree": r.get("prompt_eval_count", 0) or 0,
        "tokens_sortie": r.get("eval_count", 0) or 0,
    }
    return r["message"]["content"], mesures


def vectoriser(textes, modele="nomic-embed-text"):
    """Plongements (embeddings) d'une liste de textes."""
    return ollama.embed(model=modele, input=textes)["embeddings"]


def lire_json(texte):
    """Lit la réponse JSON du modèle. Renvoie None si elle est illisible."""
    try:
        return json.loads(texte)
    except json.JSONDecodeError:
        debut, fin = texte.find("{"), texte.rfind("}")
        if debut >= 0 and fin > debut:
            try:
                return json.loads(texte[debut:fin + 1])
            except json.JSONDecodeError:
                return None
        return None
