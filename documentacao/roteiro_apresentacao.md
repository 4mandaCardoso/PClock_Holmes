# Roteiro de demonstração

1. Comece pelo fluxo das páginas 1 e 20 do guia: mensagem/carrinho → ação → catálogo/manual → regra/busca → resposta. Rode validação e abra o chat. Mostre estados (“Analisando” para regras; “Consultando fontes” para BM25; “Treinando” apenas no processo `train.py`).
2. Em conversas diferentes, selecione GPUs diferentes e pergunte “Ela cabe?”; o ID selecionado é o referente.
3. Rode `pytest -q`: o teste de GPU 320 mm versus gabinete 300 mm explica a incompatibilidade; o teste DFS compara a enumeração exaustiva.
4. Rode treino mínimo, reinicie o chat e mostre que o checkpoint foi carregado sem alterar regras.
5. Apresente `artifacts/run.json`, checkpoint e relatório. Explique que nenhuma loja está operante sem credenciais.
