"""Recherche dans la documentation (RAG) : découpage, plongements, similarité cosinus."""
from pathlib import Path

import numpy as np

DOCS = Path(__file__).parent.parent / "docs"


def decouper():
    """Un morceau par section (titre ## ...) de chaque fichier Markdown."""
    morceaux = []
    for f in sorted(DOCS.glob("*.md")):
        section = []
        for ligne in f.read_text(encoding="utf-8").splitlines():
            if ligne.startswith("## ") and section:
                morceaux.append("\n".join(section).strip())
                section = []
            if not ligne.startswith("# "):
                section.append(ligne)
        if section:
            morceaux.append("\n".join(section).strip())
    return [m for m in morceaux if m]


class Index:
    def __init__(self, vectoriser):
        self.vectoriser = vectoriser
        self.morceaux = decouper()
        self.vecteurs = self._normaliser(np.array(vectoriser(self.morceaux)))

    @staticmethod
    def _normaliser(v):
        return v / np.linalg.norm(v, axis=-1, keepdims=True)

    def chercher(self, question, k=3):
        """Les k morceaux les plus proches de la question (similarité cosinus)."""
        q = self._normaliser(np.array(self.vectoriser([question]))[0])
        scores = self.vecteurs @ q
        meilleurs = np.argsort(-scores)[:k]
        return [self.morceaux[i] for i in meilleurs]
