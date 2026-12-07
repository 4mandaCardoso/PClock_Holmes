# PClock Holmes | Algoritmos, treinamento e resultados

Este guia técnico pode ser compartilhado com outro assistente para revisão. Ele descreve a aplicação local e os experimentos, com comandos para reproduzi-los.

## Como o chat funciona hoje

1. O Flask recebe a mensagem e lê o estado do caso no SQLite. O estado inclui mensagens, seleção, carrinho, assunto recente e detalhes de compra ou montagem que a pessoa informou.
2. O agente detecta a operação e extrai dados explícitos. Um orçamento de 6000 reais e uma menção a jogar viram dois campos separados. Depois, “1440p, só o PC” completa o mesmo plano sem apagar os campos anteriores.
3. Consultas sobre um produto procuram uma variante pelo nome ou código. Um turno curto como “E a VRAM?” pode recuperar a variante da pergunta anterior. Os valores vêm de campos verificados do catálogo e a fonte acompanha a resposta.
4. A compatibilidade é avaliada com regras explícitas. Por exemplo, 320 mm excedem um limite de 300 mm. Quando o comprimento passa, outras verificações ainda podem estar pendentes. O projeto tem uma busca em profundidade para combinar categorias. A poda elimina ramos cujo custo já ultrapassa o teto ou cuja incompatibilidade já foi demonstrada.
5. A busca em manuais usa BM25. O algoritmo dá mais peso aos termos raros no conjunto, limita o ganho por repetição e ajusta por comprimento do documento. A implementação pré-calcula os pesos e monta uma lista de trechos por termo. O filtro por produto restringe os trechos antes do ranking.

O texto entregue pela aplicação ainda é montado pelo agente. O Transformer experimental roda separadamente. TF-IDF e regressão logística existem como referência para classificação de intenções com dados revisados. Essa comparação mede escolha de ações em um conjunto anotado, uma tarefa diferente de gerar uma conversa.

## Como o Transformer aprende

O tokenizador BPE reúne pares frequentes de símbolos para representar palavras e fragmentos. O Transformer causal recebe tokens anteriores e calcula a distribuição do próximo token. Sua máscara causal impede acesso a tokens futuros. O modelo tem embeddings de tokens e posições, blocos de atenção e uma camada final de classificação sobre o vocabulário.

No pré-treino, o alvo é o próximo token do texto técnico. Na etapa supervisionada, pergunta, evidência ou histórico vão antes da resposta. O cálculo da entropia cruzada ignora a parte anterior e usa apenas a resposta final, incluindo o token de fim. AdamW atualiza os pesos. O script seleciona o checkpoint pela perda de validação e pode parar antecipadamente. A partição de teste fica fora da seleção.

Para perguntas com evidência, os pares vieram dos campos originais em inglês do Pirá 1.0. Os trechos publicados acompanharam as perguntas. O agrupamento por hash do trecho impede que cópias textuais normalizadas atravessem partições. Trechos diferentes que compartilham assunto ainda podem estar relacionados. O corpus experimental é sobre oceanos. [Pirá 1.0](https://github.com/C4AI/Pira)

## Resultados e reprodução

| Experimento | Resultado observado |
| --- | --- |
| Pré-treino técnico misto | Passo selecionado 3820. Perda de validação 4,207. Amostras com repetições. |
| Diálogo com histórico OpenAssistant | Passo 500. 103 exemplos aproveitáveis no treino. Saídas incoerentes nos testes de saudação e retomada de RAM. |
| Treino com evidência Pirá | Passo 900. 310 pares de treino, 26 de validação e 18 elegíveis no teste. |
| Avaliação com três condições no Pirá | 16 casos comparáveis. Perda média de 3,423 com trecho correto, 3,311 sem trecho, 3,353 com trecho alheio. Zero correspondências após normalização. |

Perda menor significa que o modelo deu maior probabilidade ao texto de referência quando recebeu os tokens precedentes. A comparação pode ser influenciada pela posição dos tokens. As amostras em geração livre, como “the the of”, mostram por que esse checkpoint não atende aos requisitos de conversa. O teste com evidência fica registrado em `artifacts/runs/human_dialogue_20261206_013408/grounding_evaluation.json`.

```powershell
.\.venv\Scripts\python.exe scripts\prepare_pira_evidence.py
.\.venv\Scripts\python.exe scripts\train_human_dialogue.py --evidence --context 2048 --steps 900
.\.venv\Scripts\python.exe scripts\evaluate_grounding.py artifacts\runs\human_dialogue_20261206_013408\best.pt
.\.venv\Scripts\python.exe -m pytest -q
```

O treino cria uma nova pasta por execução. Passe o novo `best.pt` ao avaliador para reproduzir o procedimento. O avaliador preserva relatórios anteriores. A preparação usa `artifacts/pira_source.zip` e imprime a impressão digital do arquivo. Consulte a [memória do projeto](../MEMORIA_PCLOCK_HOLMES.md) para acompanhar mudanças.

## Pré-treino técnico em português com fichas de peças

`scripts/train_hardware_sources.py` retoma os pesos locais e usa oito janelas de 256 tokens por lote. O sorteio dá aos documentos longos mais chances de fornecer uma janela. A validação usa 16 posições fixas em um capítulo reservado. O teste usa outro capítulo somente para comparação exploratória entre os pesos iniciais e os selecionados. O relatório separa a perda do resultado qualitativo de geração.

O treino usa `artifacts/ifrn_hardware.zip` e `artifacts/techfuel_parts.json` como entradas. O livro é de João Paulo Ferreira Guimarães, CC BY-NC-SA 4.0, e este ensaio é local e não comercial. As fichas são um recorte adaptado de campos do TechFuelHQ PC Builder Parts Dataset, CC BY 4.0. A composição e as exclusões dos outros conjuntos estão na memória. [Livro](https://jp-guimaraes.github.io/livro-organizacao-e-manutencao-de-computadores/) · [TechFuel HQ](https://techfuelhq.com/tools/pc-builder/)

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts\train_hardware_sources.py --steps 1200
.\.venv\Scripts\python.exe -X utf8 scripts\train_human_dialogue.py --history --base artifacts\runs\hardware_sources_20261206_014549\best.pt --context 1024 --steps 1000
```

O primeiro experimento selecionou o passo 1200 com perda 3,683 na validação e 3,405 no capítulo de teste, contra 4,654 e 4,811 nos pesos iniciais. A geração ainda repetiu sequências como “e a memória ram”. A etapa supervisionada seguinte encerrou no passo 600 e selecionou o passo 400. A perda ficou em 4,203 nos oito pares de teste exploratórios do OpenAssistant, contra 4,352 no ensaio anterior. As cinco gerações ainda eram incoerentes e o checkpoint não foi conectado ao chat.

## Diálogo com OpenAssistant 2 e Aya

O OpenAssistant 2 foi reconstruído em ramificações pela relação entre mensagem e pai. O Aya acrescentou pares anotados em português. Os prompts do Aya foram deduplicados e os autores separados entre treino, validação e teste. O treino supervisionado embaralha os exemplos a cada época para reduzir o efeito da ordem original.

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts\prepare_oasst1.py --history --oasst2
.\.venv\Scripts\python.exe -X utf8 scripts\prepare_aya_pt.py
.\.venv\Scripts\python.exe -X utf8 scripts\train_human_dialogue.py --aya --base artifacts\runs\hardware_sources_20261206_014549\best.pt --context 1024 --steps 4000
```

O diagnóstico compara geração gulosa simples e geração gulosa com bloqueio de trigramas repetidos. Repetir menos tokens não comprova compreensão. A aprovação de conversa exige avaliar as respostas em sequência e verificar se respeitam as fontes, reconhecem dados ausentes e preservam referências entre turnos. A perda em exemplos gerais é uma medida auxiliar.

## Mais texto em português

O corpus literário acrescenta português escrito por autores de obras de época. Sua função é melhorar a previsão de texto durante o pré-treino. A mistura inclui material técnico nas mesmas atualizações para reduzir a perda de vocabulário de hardware. O treinamento sorteia janelas de 256 tokens por trecho e seleciona o melhor checkpoint pela média da perda dos dois conjuntos de validação.

O parâmetro `--expand-vocab` cria vetores novos apenas para caracteres frequentes no treino que estavam ausentes no vocabulário. Os pesos anteriores são copiados. As posições cujo alvo ainda seria desconhecido deixam de contribuir para a perda. Como os alvos mudam, compare versões inicial e final dessa execução dentro do próprio relatório.

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts\train_hardware_sources.py --books --base artifacts\runs\hardware_sources_20261206_014549\best.pt --steps 4000
.\.venv\Scripts\python.exe -X utf8 scripts\train_hardware_sources.py --books --expand-vocab --base artifacts\runs\hardware_sources_20261206_015620\best.pt --steps 2400
```

## Contextos e comparação entre agentes

`prepare_hardware_contexts.py` constrói registros com entradas e resultados estruturados. As especificações vêm do catálogo verificado e mantêm a referência oficial. Os cenários de orçamento são aritméticos e rotulados como simulação. Eles não representam ofertas de lojas.

`compete_agents.py` compara o agente atual e checkpoints em modo de avaliação. Cada roteiro começa com um estado vazio. No agente atual, o estado passa de turno para turno. No Transformer, o texto das respostas anteriores faz parte do próximo prompt. Os resultados são comparados a verificações de conteúdo e guardados em JSON. Aprovar a prova torna o candidato elegível à revisão de fluência e fidelidade. A substituição continua separada da execução do teste.

A competição atual tem 17 roteiros e soma até 430 pontos. Casos gerais valem 10, compras e orçamento valem 25, e especificações e compatibilidade valem 30. Um erro crítico desconta o valor do caso. Algumas verificações exigem a referência oficial e rejeitam afirmações incompatíveis com a variante. Essa recompensa é uma métrica de seleção, não um treino por reforço.

## Controle com mais neurônios e lojas

`train_human_dialogue.py --ff-dim 2048` aumenta a camada interna dos blocos preservando suas saídas iniciais. Os neurônios novos recebem pesos de entrada inicializados normalmente e peso de contribuição final igual a zero. Isso permite aprender sem alterar a resposta no instante em que os pesos são transferidos. O experimento usou a mesma base, amostra, ordem de exemplos e critério de parada no controle e no modelo maior. A competição atual tem 40 casos, com testes de seleção de loja, geração de memória e tratamento de fornecedores sem preço confirmado.

## Composição guiada por evidências

O agente identifica cada ocorrência de nome ou SKU no texto. Quando nomes se sobrepõem, a variante mais longa prevalece naquela ocorrência. O estado conserva os identificadores dos modelos comparados para perguntas subsequentes. O compositor usa somente campos verificados com referência oficial, exibe o que está em comum, calcula diferenças de quantidades na mesma unidade e identifica o atributo que falta confirmar. Ele não infere uma vantagem de desempenho a partir de uma especificação isolada.

Seis novos casos ampliaram a competição de 40 para 46 roteiros. O agente local passou nos 46. O Transformer ampliado permaneceu em 0/46. A prova cobre as operações avaliadas, e gerar texto a partir dos campos do catálogo não é o mesmo que aprovar geração livre.

## Aprendizado de máquina para geração livre

O Transformer causal aprende a prever o próximo token. No pré-treino, o alvo é o texto técnico. No ajuste supervisionado, a entrada inclui histórico e pergunta, e a perda incide sobre os tokens da resposta humana. O candidato expandido reutiliza pesos aprendidos pelo próprio projeto e inicia as novas contribuições residuais em zero. Assim, a profundidade cresce sem mudar a previsão no instante da transferência.

O experimento de recuperação usa TF-IDF de palavras e caracteres, BM25 e medidas de sobreposição. Na versão pontual, a regressão logística estima a relevância de cada trecho. Na versão por pares, ela aprende com as diferenças entre trechos relevantes e distratores. A avaliação separa as perguntas de teste das de treino e compara oito passagens por pergunta. A média do inverso da posição da resposta correta foi 0,703 para BM25, 0,659 para a regressão pontual e 0,683 para a versão por pares. São resultados de recuperação em português geral.

Para medir a utilidade na geração, a mesma pergunta é apresentada ao Transformer em três condições: sem trecho, com o primeiro trecho do BM25 e com o primeiro trecho do modelo por pares. A prova de seis perguntas usa fichas oficiais e diagnósticos com referência e verifica requisitos mínimos como números, unidades e identificadores. Essa medição precisa de revisão do conteúdo para avaliar a correção completa e a naturalidade.

### Resultados de recuperação e geração

O agente em uso somou 1.570 de 1.570 pontos em 56 roteiros de regressão. O candidato de 19,72 milhões de parâmetros, ajustado com a mistura de diálogos humanos, teve 0 acertos na prova e 0 de 6 na amostra de geração com evidências. A perda média em 377 pares reservados de diálogo foi 3,58. Menor perda mede a capacidade de prever os tokens de textos de referência. A prova de geração mede se o modelo chega aos fatos sem receber a resposta.

O segundo ajuste incluiu o trecho antes da pergunta no próprio treino, usando 125 pares humanos em inglês do Pirá após o filtro de janela, com seis pares de validação e cinco de teste. Na avaliação de hardware, a condição extra priorizou o nome completo do modelo ou o código de erro. A fonte pertinente apareceu nas seis perguntas e nenhuma geração atingiu os requisitos mínimos. O resultado de recuperação nessa amostra depende de identificadores explícitos. O recorte inglês é pequeno e de outro domínio, o que limita o que o teste permite concluir sobre ajuste contextual em português.
O candidato ajustado com Pirá também ficou em 0/56 e -1.540 pontos. A competição manteve o agente atual em primeiro lugar.

## Competição com linguagem informal

A prova inclui 74 conversas, com 18 roteiros novos de orçamento falado, erros de digitação, retomada de contexto, segurança, compra e manutenção. Cada roteiro roda com o estado inicial limpo. As verificações automáticas medem fatos, omissões, repetições e alegações proibidas. A classificação usa primeiro a recompensa e depois a quantidade de verificações satisfeitas. A avaliação de fluência e de utilidade para um usuário comum ainda exige revisar as respostas completas.

A competição agora restaura os pesos com `load_state_dict` antes de gerar. Os relatórios anteriores da competição avaliavam inicializações aleatórias dos candidatos. Esse erro não estava presente na avaliação dos pares reservados nem na prova de geração condicionada por evidências. Um teste automatizado executa um candidato com pesos conhecidos para verificar o carregamento.

Foram treinados dois candidatos adicionais a partir do mesmo Transformer local. O modelo com 6.144 neurônios internos por bloco tem 28,13 milhões de parâmetros e usa a mistura humana. O de 8.192 tem 36,53 milhões e usa diálogos do OpenAssistant 2. As duas execuções mudam largura e dados, o que impede atribuir diferenças à largura isoladamente.

O agente em uso ficou com 64 de 74 casos e 1.500 de 2.030 pontos. Os cinco modelos ficaram com zero roteiros completos e -1.970 pontos. As verificações parciais satisfeitas pelos modelos eram ausências de alegações proibidas. Em uma pergunta sobre RAM, apareceram respostas sobre campeonatos e palíndromos. A expansão medida nesta rodada não melhorou a geração ao ponto de passar a prova. A regressão já demonstra falhas de cobertura. A avaliação humana de excelência continua pendente.

## Ajuste para leitura de fichas e verificação de regressão

O agente em uso cobre agora os 74 roteiros, incluindo as dez falhas observadas antes. Como os roteiros orientaram a correção da interpretação e do estado da conversa, essa nota é uma verificação de regressão. Os testes de compra continuam usando ofertas simuladas.

Para o Transformer, foram criados exemplos de leitura de atributo com a ficha inteira no contexto. Dos 1.215 exemplos de treino, 1.200 são fichas fictícias e 15 vêm de fatos oficiais. O conjunto de teste oficial tem 90 paráfrases e mantém os IDs dos produtos citados na competição fora do treino. O modelo selecionado após 650 passos atendeu ao requisito de valor em 10 de 90 perguntas. Quando avaliado em conversas completas, terminou em 0/74 tanto no modo sem busca quanto com fichas verificadas no contexto.
O controle de escolha restrita calcula a perda média de todas as continuações admissíveis da ficha e seleciona a de menor perda. O valor correto apareceu em 31 de 90 escolhas. O teste dá evidência de que restringir a saída reduz parte dos erros, mas o modelo também escolhe atributos errados com frequência.

## Classificação supervisionada de atributos

A classificação usa atenção bidirecional em palavras e pares adjacentes. O treino emprega perguntas simuladas em português com variações de contexto. Na versão validada, a predição direta fez 88/90 nas fichas e 26/36 nas perguntas de desenvolvimento. O leitor em uso identifica uma pista lexical sem ambiguidade, pede ao Transformer que confirme a classe canônica e consulta exatamente esse campo na ficha. Os pesos são carregados localmente e a confirmação das classes é calculada em um único lote e reutilizada.

O leitor restrito acertou 90/90 também após a instalação, com três formulações por atributo em fichas oficiais. A comparação de desenvolvimento com 36 perguntas e seis testes de integração ajudou a verificar ambiguidades e expressões que as regras antigas não reconheciam. O agente manteve 74/74 na regressão completa. O gerador livre continuou em 0/74 nas duas condições. A nota do leitor valida a seleção de atributos com pistas explícitas e produto conhecido. A competição mantém separada a qualidade da geração livre.

## Treino do gerador sem fichas nem ferramentas no prompt

O treino por destilação usa o texto construído pelo agente local e as especificações oficiais em perguntas diferentes das mensagens da prova. O histórico entra como entrada e somente a resposta é supervisionada. O segundo ajuste repondera fichas e diálogos e usa lotes de até quatro pares. Os resultados da geração são separados dos acertos do leitor de atributos.

A avaliação continua em 74 roteiros e inclui 14 que dependem de estado simulado das lojas. Fotos, preços retornados e indisponibilidade nessas provas são dados de ferramenta. Um gerador sem esse retorno só pode responder com incerteza ou pedir os dados. A pontuação total conserva essa exigência e o relatório também conta o subconjunto sem dependência da consulta.

Os três ajustes produziram 4, 3 e 10 acertos dentre os 74 roteiros. O terceiro usou variação de abertura e fechamento das perguntas no treino e tokens integrais para as URLs do corpus. O melhor checkpoint foi o passo 800. A correção de oito URLs para a grafia original preservou os IDs e pesos, e a competição repetida continuou em 10 de 74. Em 45 citações na resposta gerada, todos os endereços correspondiam a URLs cadastradas. Isso mede grafia, enquanto a adequação de cada citação ao produto continua sujeita à verificação. O melhor candidato acertou 10 de 60 roteiros sem retorno simulado de loja. O desempenho baixo em diálogos novos, apesar da perda baixa na validação sintética, indica que o modelo aprendeu padrões dos moldes de treino sem generalizar de forma confiável.

## Geração de texto após consulta a ferramentas

O contexto contém os dados consultados e o estado, enquanto o Transformer redige livremente. Nas provas de estoque, a consulta devolve a fixture separada em cartões, tal como a interface. O gerador precisa produzir texto não vazio em cada turno. O relatório apresenta os casos com e sem consulta separadamente e inclui os dados fornecidos para auditoria da resposta. O processo de ativação exige que a geração passe também nos oito diálogos suplementares de segurança, contexto e linguagem cotidiana.

A terceira variante introduz referências de cópia para números apresentados pelas ferramentas. Durante o treino, medidas e preços que também aparecem na resposta passam a ser referências locais. Na inferência, o gerador produz texto livre intercalado com as referências e, só depois, elas são renderizadas com os números originais. A verificação invalida referências desconhecidas e medidas sem respaldo nas tarefas de encaixe e leitura de ficha. Uma resposta rejeitada conta como falha, assim como a seleção incorreta de uma referência válida.

Os resultados com ferramentas foram 25, 29 e 26 dentre 74. O primeiro candidato, sem dados externos ao diálogo, obteve 5. A variante com referências rejeitou algumas medições incompatíveis, mas não corrigiu a seleção de fatos e o raciocínio em todas as respostas. Após corrigir uma checagem suplementar que aceitava a palavra “modelo” fora do assunto, nenhum candidato passou em qualquer dos oito casos de liberação. O agente atual passou nos 74 roteiros originais. Nenhum gerador neural foi ativado.

## Marcadores de ação e verificação de fontes

Os marcadores de ação e referência foram incorporados ao vocabulário para evitar que a geração os divida em fragmentos. Durante a redação, somente as referências presentes nos dados do turno podem ser emitidas como tokens de cópia. A versão com subtipos diferencia, por exemplo, risco de bateria, bipes e atributo ausente. O treino reapresenta ações raras em vez de concentrar a maioria dos passos em exemplos numéricos. A qualidade é medida nos mesmos 74 roteiros e numa nova prova de seis conversas. A auditoria de citações verifica se os endereços emitidos pertencem às fichas retornadas antes de considerar o candidato elegível.

A terceira rodada colocou os dados imediatamente antes da resposta e obteve 36/74. Marcadores inteiros antes da pergunta tiveram 35/74. A busca em feixe com duas continuações conservou 35/74 e reduziu a incidência de problemas de citação de cinco para dois casos. Como as experiências também continuam o treinamento com etapas diferentes, não isolam por completo o efeito da posição ou dos subtipos. As provas suplementares ainda mostram falhas de contexto e segurança. O resultado de 74/74 do agente já em uso foi mantido separado da pontuação dos candidatos com geração neural.

## Roteamento entre especialistas geradores

Cinco ajustes partem do mesmo checkpoint causal e aprendem de forma independente a redigir respostas de catálogo, diagnóstico, compras, encaixe ou conversa. O conjunto de treino é filtrado pela ação e o histórico completo segue no prompt. Os blocos iniciais são congelados durante a especialização, e os pesos das últimas camadas podem mudar. O roteador escolhe o especialista com a ação efetivamente executada pelo agente. O modelo gera o texto completo. A transcrição registra qual especialista respondeu a cada turno, inclusive quando o usuário muda de assunto.

Uma variante de catálogo amplia a cópia de valores para nomes de produto, especificações em texto e URLs. Quando dois valores verificados são do mesmo campo e unidade, a diferença aritmética também entra no contexto estruturado. O gerador pode referenciar esses valores e escrever as frases completas. A restauração não corrige a escolha de um atributo incorreto, que continua sendo avaliada na prova.

Na competição final dos especialistas, o conjunto original alcançou 42/74. A segunda geração do generalista manteve a nota, e o catálogo com referências textuais caiu para 39/74. O conjunto original passou 5/8 na prova de ativação e 4/6 na prova suplementar. A escolha do modelo permanece separada do fluxo em uso. Vale revisar a competência em leitura de ficha, identificação de variantes e diagnóstico antes de avaliar um novo candidato no chat. Os nomes internos de classes e funções foram traduzidos, como `Agente`, `TransformerCausal` e `TokenizadorBPE`.

## Ajuste com fontes de reparo e avaliação do chat

As duas preparações de dados mesclam sintomas de reparos comunitários da Open Repair Alliance, contagens dos relatos de pesquisa do FACTO, uma observação diária da Backblaze e exemplos de triagem baseados na Dell. O especialista de diagnóstico foi ajustado a partir do peso anterior por 500 passos com 28 novos pares e por 400 passos com 64 pares mais variados. As variantes fizeram 41/74 e 43/74, respectivamente. A melhor também fez 5/8 e 4/6 nas duas provas suplementares. A etapa com três provas divergentes permanece condicionada a 74/74 por um candidato neural.

Os testes de compra separam a validação da disponibilidade do link e da foto da avaliação da compatibilidade. Os testes de imagem usam a API do chat e o OCR real do Windows. A validação verifica o código de parada e rótulos de hardware, e pede detalhes quando os pixels por si só não fornecem identificação segura.
