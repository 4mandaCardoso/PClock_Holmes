# Algoritmos, escolha e ligação à disciplina

Baseado no guia anexado, revisto em 05/12/2026. As páginas 11-20 detalham respectivamente o estado, CSP, busca, decisão, BM25, baseline, Transformer, treino e extensões.

| Algoritmo | Guia | Escolha | Uso no projeto |
|---|---|---|---|
| Agente com estado | pp. 1, 7, 11 | contexto explícito e auditável resolve referências | SQLite por conversa, `selected_id`, carrinho e ação validada |
| CSP | pp. 2, 12 | expressa variáveis, domínios e restrições | socket, RAM e comprimento de GPU; peças existentes têm custo zero quando houver esse estado |
| DFS/backtracking/poda | pp. 3, 8, 13 | elimina ramos inviáveis cedo e registra motivo | `search_builds`, com comparação contra enumeração exaustiva nos testes |
| Busca de custo uniforme | p. 13 | adequada para o menor preço acumulado com custos não negativos | explicada como alternativa; a DFS não afirma que a primeira solução é a mais barata |
| Ordenação por utilidade | pp. 4, 14 | separa viabilidade de preferência | pronto para ordenar os conjuntos válidos por preço ou métrica Blender comparável |
| BM25 | pp. 4, 15 | recupera evidência por modelo e seção | `BM25.retrieve`, com título, seção, página e URL |
| TF-IDF + regressão logística | pp. 6, 16 | baseline treinável em CPU e interpretável | `scripts/evaluate.py`, usando o mesmo split reservado |
| Transformer causal | pp. 5, 17-18 | interpreta e pode gerar saída, com pesos aleatórios | BPE próprio e `TransformerCausal` com máscara causal |
| Apriori / K-Means | pp. 6, 19 | extensões dependentes de histórico e atributos comparáveis | deliberadamente não habilitados no catálogo mínimo |
