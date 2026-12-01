# Modèles évalués (à changer en ligne de commande : make eval MODELES="qwen2.5:3b")
MODELES ?= qwen2.5:1.5b qwen2.5:3b

all: donnees eval

donnees:
	python3 data/generer_donnees.py

modeles:
	ollama pull nomic-embed-text
	for m in $(MODELES); do ollama pull $$m; done

eval:
	python3 src/evaluation.py $(MODELES)

eval2:
	python3 src/evaluation.py --v2 $(MODELES)

eval3:
	python3 src/evaluation.py --v3 $(MODELES)

.PHONY: all donnees modeles eval eval2 eval3
