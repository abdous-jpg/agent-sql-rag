# Agent SQL + RAG : un assistant d'analyse de ventes avec un LLM local

Un assistant répond en français à des questions sur les ventes d'une chaîne de magasins de sport. Il écrit lui-même ses requêtes SQL, lit le résultat, puis donne sa réponse. Il peut aussi chercher les définitions métier dans une documentation (RAG).

Le projet mesure aussi **ce que l'assistant vaut et ce qu'il coûte** : taux de bonnes réponses, temps, tokens et énergie, selon la taille du modèle et avec ou sans RAG.

Tout tourne en local avec [Ollama](https://ollama.com), sans API payante.

## Fonctionnement

```
question ──► agent ──► LLM ──► {"action": "sql", "requete": "SELECT ..."}
               ▲                          │
               │                     base SQLite
               │                          │
               └──── résultat ◄───────────┘
                         ...
              LLM ──► {"action": "reponse", "valeur": ...}
```

- **Les données** (`data/generer_donnees.py`) : une base SQLite fictive, générée avec une graine fixe. 8 magasins, 30 produits répartis en 6 rayons, une année de ventes jour par jour, avec une saisonnalité par rayon et environ 2 % de retours.
- **La documentation** (`docs/`) : le dictionnaire des données et les règles métier. Par exemple : le chiffre d'affaires est net des retours, la « zone Sud » regroupe l'Occitanie et PACA, la saison d'hiver va de décembre à février.
- **Le RAG** (`src/rag.py`) : la documentation est découpée par section, chaque section est transformée en vecteur (modèle `nomic-embed-text`), puis on donne au LLM les 3 sections les plus proches de la question (similarité cosinus).
- **L'agent** (`src/agent.py`) : le LLM répond uniquement en JSON. Soit il demande une requête SQL, que l'on exécute en lecture seule, soit il donne sa réponse. Au plus 5 étapes.

## Évaluation

`src/questions.json` contient 15 questions. Pour chacune, la bonne réponse est calculée par une requête SQL de référence. On ne l'écrit donc jamais à la main.

Plusieurs questions ne peuvent être bien traitées qu'avec la documentation : chiffre d'affaires net ou brut, zone Sud, saisons, productivité par m², taux de retour.

Pour chaque modèle, deux configurations :
- **sans RAG** : le LLM ne connaît que le schéma de la base (tables et colonnes) ;
- **avec RAG** : il reçoit en plus les extraits utiles de la documentation.

Une réponse est juste si l'écart relatif est inférieur à 0,5 % (nombres), ou si le nom attendu apparaît dans la réponse (textes).

On mesure aussi le nombre d'étapes, le temps, les tokens d'entrée et de sortie, et une estimation de l'énergie avec [CodeCarbon](https://codecarbon.io).

## Utilisation

Sous Ubuntu :

```bash
curl -fsSL https://ollama.com/install.sh | sh     # installe Ollama
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

make donnees          # crée data/ventes.db
make modeles          # télécharge nomic-embed-text, qwen2.5:1.5b et qwen2.5:3b
make eval             # version 1  → results/evaluation_v1.csv
make eval2            # version 2  → results/evaluation_v2.csv
make eval3            # version 3  → results/evaluation_v3.csv
```

Pour un seul modèle : `make eval3 MODELES="qwen2.5:1.5b"`.

## Trois versions de l'agent

Chaque version corrige les erreurs observées dans la précédente, en lisant les requêtes SQL écrites par le modèle (colonne `requetes` du CSV).

- **v1** : consigne courte, schéma de la base, RAG sur 3 extraits.
- **v2** : on donne au modèle les **valeurs exactes** des colonnes texte (villes, rayons avec accents, noms de produits) et la plage des dates, des règles de forme (« donner un nom, pas un identifiant », format des mois) et un exemple de déroulement. RAG sur 4 extraits.
- **v3** : v2 + **garde-fous dans le code**. Une réponse est refusée tant que la dernière requête a échoué ; une requête déjà refusée est bloquée ; un résultat vide ou nul déclenche un avertissement ; règle de la division en SQLite (`1.0 *`). Chaque réponse du modèle est limitée à 512 tokens.

## Résultats

Machine : Mac Apple Silicon, VM Ubuntu 24.04 ARM (UTM), 4 cœurs, CPU seul. Modèles Qwen 2.5 quantifiés (Ollama). Température 0.

Bonnes réponses sur 15 :

| modèle | RAG | v1 | v2 | v3 |
|---|---|---|---|---|
| qwen2.5:1.5b | non | 1 | 4 | 4 |
| qwen2.5:1.5b | oui | 2 | 4 | 4 |
| qwen2.5:3b | non | 1 | 4 | 3 |
| qwen2.5:3b | oui | **6** | 4 | 5 |

Temps moyen par question et énergie estimée :

| modèle | RAG | v1 | v2 | v3 |
|---|---|---|---|---|
| qwen2.5:1.5b | non | 16 s · 0,078 Wh | 8 s · 0,035 Wh | 7 s · 0,030 Wh |
| qwen2.5:1.5b | oui | 20 s · 0,105 Wh | 5 s · 0,027 Wh | 6 s · 0,033 Wh |
| qwen2.5:3b | non | 43 s · 0,214 Wh | 18 s · 0,080 Wh | 42 s · 0,216 Wh |
| qwen2.5:3b | oui | 29 s · 0,154 Wh | 13 s · 0,067 Wh | 28 s · 0,149 Wh |

Les temps varient d'un passage à l'autre selon la charge de la machine (jusqu'à un facteur 1,5 observé pour les mêmes réponses). Les réponses, elles, sont identiques d'un passage à l'autre : l'évaluation est reproductible.

### Ce que montrent ces mesures

**1. Le RAG ne sert qu'au modèle 3b.** En v1, il fait passer le 3b de 1 à 6 bonnes réponses. Le 1,5b ne sait pas exploiter les règles qu'on lui donne.

**2. La v2 rend l'agent 2 à 4 fois plus rapide et plus sobre.** Avec les valeurs exactes et l'exemple, le modèle tourne beaucoup moins en rond : moins d'étapes, moins de requêtes fausses. Les configurations faibles passent de 1 ou 2 bonnes réponses à 4.

**3. Les garde-fous de la v3 corrigent la forme, pas le fond.** Ils suppriment les réponses données après une erreur SQL. Mais la justesse plafonne autour d'un tiers. Les mêmes erreurs résistent aux trois versions :
- les retours comptés comme des ventes (Q2, Q11), malgré la règle fournie par le RAG ;
- l'identifiant d'un produit renvoyé à la place de son nom (Q8) ;
- la productivité ou le taux de retour mal calculés (Q9, Q10, Q13).

Ce sont des erreurs de compréhension. Ni les consignes ni le code ne les corrigent : avec 1,5 à 3 milliards de paramètres, on atteint la limite du modèle.

**4. Une seule réponse peut coûter 50 fois plus.** Sans limite de longueur, une question (Q6, 3b sans RAG) a généré **41 033 tokens** de sortie, des espaces sans fin en mode JSON, pendant 1 h 20. Elle faisait monter l'énergie moyenne de la configuration à 1,8 Wh par question, contre 0,2 après correction. La limite `num_predict = 512` règle le problème sans changer les autres réponses. Un agent en production doit toujours borner la sortie du modèle.

**5. Une bonne réponse peut être un hasard.** En v2, le 3b avec RAG a répondu « Paris » à Q3 alors que ses deux requêtes avaient échoué. Il a deviné. C'est ce qui a motivé le garde-fou de la v3 : pas de réponse sans résultat valide.

## Limites

- Données fictives et questions peu nombreuses : 15 questions donnent une tendance, pas une mesure précise.
- L'énergie est estimée par CodeCarbon à partir du processeur. Dans une machine virtuelle, cette estimation est grossière.
- Les modèles tournent sur CPU. Sur GPU, les temps seraient très différents.
- Étape suivante : la même v3 avec des modèles de 7 et 14 milliards de paramètres sur GPU, pour voir si la justesse dépasse le plafond observé ici.

## Auteur

Salifou Abdou Sakirou, Master CHPS (Calcul Haute Performance et Simulation), Université de Perpignan Via Domitia
