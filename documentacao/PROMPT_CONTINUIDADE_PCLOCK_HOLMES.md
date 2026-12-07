# Prompt de continuidade para outra IA

Você assume o desenvolvimento do PClock Holmes, assistente local de hardware de Amanda Cardoso Lopes. Trabalhe dentro da pasta PC_Advisor. Leia primeiro MEMORIA_PCLOCK_HOLMES.md, docs/ALGORITMOS_TREINAMENTO_RESULTADOS.md e o relatório acadêmico mais recente em docs/. Confirme os caminhos no repositório antes de alterar arquivos.

## Resultado esperado

- Manter a aplicação local funcional, com fontes verificáveis, carrinho por conversa e português natural.
- Fazer um único candidato neural atingir 74/74 nos roteiros originais. A resposta integral deve ser gerada pelo modelo. Não conte texto do agente atual como geração neural.
- Somente após atingir 74/74, triplicar o volume de treino e aplicar três provas divergentes. Reserve exemplos por produto, fonte, autor ou diálogo antes de criar as novas partições. Exija acerto integral em cada prova e revisão humana das respostas e fontes antes da ativação.
- Atualizar a memória com a mudança, versão dos dados, hashes, checkpoints, comandos, resultados e limitações.

## O que já foi feito

- Flask serve a interface local em 127.0.0.1:5000. SQLite mantém separação de casos, conversas, avaliações e carrinho. O perfil de teste funciona sem login.
- Pesquisa e sugestões levam em conta variantes verificadas. O carrinho suporta fotos, links, subtotal, remoção e verificação. A sugestão de GPU foi testada com limite de 240 mm, excluindo a variante de 300 mm e mantendo a de 200 mm. A busca online pode inferir DDR de uma única placa-mãe verificada no carrinho.
- Teste real de ibyte e KaBuM! verificou páginas HTTP 200 e fotos JPEG HTTP 206. A oferta permaneceu no carrinho. Fotos de RAM cujo caminho declara outra geração são descartadas.
- OCR do Windows avaliado com três imagens públicas. A tela azul foi reconhecida como CRITICAL_PROCESS_DIED. Na placa Arduino, o OCR leu a marca e pediu o modelo. O celular com tela trincada permaneceu sem classificação visual confirmada.
- O chat ativo usa regras, dados e leitor neural restrito de fichas. O leitor obteve 90/90 com atributo explícito e produto conhecido. O agente ativo obteve 74/74 nos roteiros originais. O melhor gerador isolado fez 10/74. O melhor conjunto neural com ferramentas fez 43/74, 5/8 na ativação e 4/6 nas conversas novas. Isso ainda não autoriza ativação.
- Foram testados BPE, Transformer causal, AdamW, aumento de largura e profundidade, roteamento de especialistas, dados de ferramentas, cópia de referências, busca em feixe e auditoria de citações. Use os pesos locais já existentes. A competição avalia e seleciona candidatos, sem atualizar pesos por recompensa.
- Open Repair Alliance e CompCat geraram exemplos de sintomas. FACTO entrou por contagens dos relatos de pesquisa, sem copiar texto de origem mista. Backblaze forneceu um recorte histórico com 21.195 observações e uma falha indicada. Dell orientou triagem de energia, POST, boot e vídeo. O ajuste mais variado acrescentou 64 exemplos e executou 400 passos.
- A suíte mais recente registrou 57 testes aprovados. A placa usada nos ensaios foi RTX 4070 Laptop GPU com 8 GiB. O benchmark de varejo usa simulação, separada das consultas reais.

## Artefatos para iniciar

- artifacts/expert_ensemble_reparos_diversos_20261206.json — manifesto do melhor conjunto, com cinco pesos.
- artifacts/agent_competition_20261206_162707.json e .md — métricas e respostas completas do 43/74.
- artifacts/expert_ensemble_reparos_diversos_20261206_release_dialogue_check.json e _release_dialogue_fresh.json — provas adicionais.
- artifacts/fontes_reparo/preparo_variado.json, teste_ofertas_refinado.json e teste_imagens_refinado.json — origem, testes reais e OCR.
- scripts/preparar_fontes_reparo.py, scripts/train_human_dialogue.py, scripts/compete_agents.py e scripts/check_release_dialogue.py — cadeia de preparo, ajuste e avaliação.
- pcadvisor/field_reader.pt — peso do leitor usado pelo chat. Preserve-o na versão de uso.
- data/pcadvisor.sqlite3 — histórico local. Use banco temporário no teste ou na demonstração compartilhada.

## Próximas etapas

1. Reproduza os números a partir dos artefatos existentes e confirme o manifesto. Execute pytest e a prova de 74 com as transcrições completas.
2. Classifique as falhas por domínio e turno. Priorize variantes sem ficha, atributos ausentes, fonte do produto incorreto, triagem sem evidência e referências perdidas após mudanças de assunto.
3. Prepare novos diálogos variados e anotados com dados verificáveis, sem copiar falas ou respostas da prova. Separe a validação da seleção e a avaliação final.
4. Treine candidatos reais e compare no mesmo conjunto. Se usar ferramentas, registre o dado entregue ao modelo e separe texto do modelo de cartões ou ações da aplicação. Nenhuma geração vazia ou resposta reaproveitada deve passar como acerto.
5. Treine e avalie visão separadamente quando houver uma base licenciada com exemplos de placa, hardware danificado, celular, tela de erro e imagens ambíguas. Não afirme que o OCR identifica defeitos pelo aspecto visual.
6. Depois de 74/74, triplique o treino e rode três conjuntos novos, diferentes entre si. A classificação como pronto depende dos resultados e da revisão de segurança, referências e respostas completas.
7. Separe um pacote de uso de um pacote de pesquisa. Antes de arquivar, verifique dependências, manifestos e hashes. Não apague conversas nem pesos de referência sem uma cópia disponível e autorização para o descarte específico.

## Regras de continuidade

Use português nos nomes internos quando isso for compatível com o código. Preserve rotas, formato de dados persistidos e chaves de pesos. Não exija API externa de LLM. Identifique quando uma base é humana, sintética ou derivada. Não esconda regressões nem apresente 74/74 do agente ativo como pontuação do Transformer.


## Rodada adicional de catálogo e laboratório de replicação

A rodada de 500 passos com data/treino_catalogo_lacunas.jsonl acrescentou 30 pares sobre fichas incompletas. O manifesto artifacts/expert_ensemble_catalogo_lacunas_20261206.json fez 42/74, 5/8 e 4/6, abaixo da referência neural de 43/74. Analise a transcrição em artifacts/agent_competition_20261206_170510.json para separar erros de recuperação, de seleção de atributo e de geração. Antes de uma nova rodada, dê uma prova inédita específica a cada etapa.

Para reconstruir um protótipo a partir de uma pasta vazia, consulte o capítulo 6 do relatório revisado e docs/Laboratorio_PClock_Holmes_do_Zero.zip. O laboratório mostra SQLite, carrinho, Flask, testes e treino local a partir de pesos aleatórios. As duas perguntas reservadas do Transformer didático ficaram incorretas. Esse resultado ilustra a diferença entre reduzir perda de treino e generalizar.
