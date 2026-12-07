# Treinamento técnico local — 05/12/2026

Esta execução continua o Transformer causal de pesos inicialmente aleatórios. Ela é um pré-treino de linguagem, não um treinamento completo para agir ou conversar.

## Dados e método

O treino usou 12 artigos técnicos da Wikipédia em português. O artigo `Fonte de alimentação` ficou reservado à validação e `Laptop` ao teste. O BPE utilizado foi treinado somente nos quatro artigos de treino iniciais; novos artigos foram acrescentados apenas ao treino. A partição por artigo evita reutilizar o mesmo ID da página reservada, embora não elimine eventuais trechos semelhantes entre artigos relacionados. Cada fonte e revisão estão no manifesto dos arquivos JSON de corpus e do checkpoint.

Foram feitas duas continuações. Cada uma avaliou oito janelas fixas do artigo de validação a cada 100 passos e parou após quatro avaliações sem melhora relevante. Na segunda execução, o melhor checkpoint foi obtido no passo 2.620; o processo terminou no passo 3.020 por parada antecipada.

## Medidas

- Dispositivo: NVIDIA GeForce RTX 4070 Laptop, PyTorch 2.14.1+cu130.
- Arquitetura: 4 blocos, dimensão 256, 4 cabeças, contexto 256 e vocabulário 804.
- Segunda continuação: 48,65 segundos e pico de 110.427.648 bytes de memória alocada pelo PyTorch.
- Melhor perda média em oito janelas de validação: 4,2539.
- Perda média em oito janelas de teste: 4,4323. Na execução anterior a média nas mesmas janelas foi 4,8765.
- Nas três amostras de geração gulosa ainda houve repetição e texto incoerente. A melhora de perda não comprova qualidade de conversa.

## Arquivos

- `artifacts/runs/corpus_20261205_230106/best.pt`: pesos, configuração, otimizador, tokenizador e manifesto de fontes.
- `artifacts/runs/corpus_20261205_230106/report.json`: evolução de treino/validação.
- `artifacts/runs/corpus_20261205_230106/test_evaluation.json`: perda reservada e três gerações.

O checkpoint **não está integrado ao chat**: ainda faltam corpus apropriado de diálogo e ações sem exemplos produzidos por outra LLM, avaliação das ações, referências e fidelidade, e geração de respostas coerentes. Mais passos sobre os mesmos poucos artigos não garantem corrigir essa limitação.
