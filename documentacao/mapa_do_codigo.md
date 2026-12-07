# Mapa do código

Este documento acompanha os comentários no código e mostra o caminho dos dados.

## Interface e conversas

- `interface/index.php`: estrutura HTML do cabeçalho, lista de casos, chat e carrinho; o Flask serve o arquivo como HTML.
- `interface/style.css` e `interface/navigation.css`: cores, modos claro e escuro, layout responsivo, animação da lupa e rolagem.
- `interface/app.js`: carrega o catálogo, filtra produtos, abre casos, envia mensagens, exibe cartões e administra o menu de exclusão.
- `app.py`: recebe requisições HTTP locais e chama o agente e a persistência. O feedback não treina o modelo.
- `pcadvisor/db.py`: armazena cada conversa e seu feedback no SQLite local.

## Decisão e evidências

- `data/catalog_real.json` contém produtos; `data/catalog_test.json` contém somente peças fictícias para testes. Preço ausente não é zero.
- `data/evidence.json` registra campos e fontes. `data/cpu_board_support.json` registra a condição de BIOS verificada para uma combinação específica.
- `pcadvisor/catalog.py` carrega produtos e verifica campos básicos.
- `pcadvisor/agent.py` escolhe uma ação por regras e chama compatibilidade ou busca documental. O Transformer ainda não é usado no chat.
- `pcadvisor/compatibility.py` testa socket, memória e comprimento; DFS registra ramos visitados e podados. Sucesso em uma regra não comprova a montagem inteira.
- `pcadvisor/search.py` pontua trechos com BM25; `data/manual_chunks.json` contém os trechos disponíveis, com fonte.

## Treino e avaliação

- `pcadvisor/tokenizer.py` treina BPE com o texto de treino.
- `pcadvisor/model.py` define embeddings de token e posição, blocos de atenção com máscara causal e projeção de saída.
- `scripts/train.py` verifica revisão e vazamento, treina e salva estado do modelo, otimizador e tokenizador. O treino principal aguarda exemplos revisados.
- `scripts/smoke_gpu.py` usa apenas sequências numéricas artificiais para verificar execução, gradientes e recarga na GPU. Seu checkpoint não é o modelo do chat.
- `scripts/evaluate.py` calcula o baseline TF-IDF com regressão logística quando houver dados revisados; comparação com o Transformer ainda precisa ser implementada.
- `tests/` contém testes isolados de regras, carrinhos, exclusão e evidências. Os testes usam um SQLite temporário.

Os módulos estão indentados e blocos principais contêm comentários. Os experimentos e conectores ainda em desenvolvimento devem receber comentários adicionais conforme forem implementados.
