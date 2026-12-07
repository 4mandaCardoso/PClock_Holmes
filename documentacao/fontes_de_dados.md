# Inventário de fontes e licenças

Data de consulta: 05/12/2026. “Verificada” significa que esta fonte foi aberta/consultada; não significa que cada SKU do catálogo já foi confirmado por ela.

| Grupo | Fonte e URL | Finalidade / acesso | Condições conhecidas | Campos úteis | Estado e limite |
|---|---|---|---|---|---|
| CPU | [Intel ARK](https://www.intel.com/content/www/us/en/ark.html) | página oficial, consulta web | páginas públicas; não copiar texto integral para corpus sem licença | SKU, socket, memória, núcleos | verificada; validar SKU por página individual |
| CPU | [AMD Specifications](https://www.amd.com/en/products/specifications/processors.html) | página oficial, busca/filtros | uso factual no catálogo; licença textual não confirmada para corpus | socket, memória, TDP, núcleos | verificada |
| GPU | [NVIDIA RTX 4070 Family](https://www.nvidia.com/en-eu/geforce/graphics-cards/40-series/rtx-4070-family/) | página oficial | uso factual; licença de corpus não verificada | VRAM, arquitetura, CUDA cores | verificada; não dá comprimento de placa de parceiros |
| Benchmark | [Blender Open Data download](https://opendata.blender.org/download/) | snapshot JSON/CSV e consulta web | CC0 para o arquivo de dados informado pela página | versão Blender, cena, dispositivo, score, memória, tempo | verificada; importador ainda depende do snapshot escolhido |
| Vídeos | [YouTube Data API search.list](https://developers.google.com/youtube/v3/docs/search/list) | API com chave | quota e chave exigidas | canal, título, URL, vídeo por SKU | planejada; sem credencial |
| Ofertas | APIs/feeds autorizados de varejistas | somente com acesso autorizado | credenciais/termos da loja | SKU, preço, frete, condição, disponibilidade | planejada; nenhuma loja integrada |
| Referência de projeto | [bot-de-automacao](https://github.com/gabrieldamasse-01/bot-de-automacao) | estudo de código | confirmar licença e comportamento antes de reutilizar | organização e deduplicação | planejada para inspeção; não reutilizado |

## Proveniência e corpus

Os exemplos antigos de diálogo foram criados por assistente de IA e ficam fora do treino principal. Para pré-treino técnico experimental, `scripts/collect_wikipedia.py` obteve seis artigos em português da Wikipédia. Cada arquivo em `data/corpus_wikipedia/` registra título, URL, revisão, histórico de autores e data. Os termos da Wikimedia preveem CC BY-SA 4.0 para a maior parte do texto, com atribuição e compartilhamento pela mesma licença; conteúdos importados de terceiros podem exigir atribuições adicionais, a conferir no histórico e na página. Licença: https://creativecommons.org/licenses/by-sa/4.0/. Esses textos não são fichas de produto nem fontes atuais de preço. Dois títulos planejados não foram encontrados.

`scripts/train_corpus.py` dividiu artigos inteiros em quatro de treino, um de validação e um de teste, ajustou BPE somente no treino e executou 20 passos na RTX. O checkpoint está em `artifacts/corpus_pretrain_experimental.pt`. `scripts/extend_corpus.py` continuou por 300 passos e salvou `artifacts/corpus_pretrain_extended.pt`, com registro em `artifacts/corpus_extended_report.json`. `scripts/evaluate_corpus.py` avaliou o artigo reservado e gerou a amostra em `artifacts/corpus_extended_evaluation.json`. A perda de teste caiu de cerca de 6,33 para 5,53, mas a geração repetiu palavras e não produziu resposta utilizável. O chat não usa esse checkpoint. Nenhum diálogo gerado por IA foi incluído nessa execução.

## Datasets de notebooks indicados pela usuária

Consultados em 05/12/2026: [Modern Laptops Hardware & Pricing Dataset 2026](https://www.kaggle.com/datasets/sohaibdevv/modern-laptops-hardware-and-pricing-dataset-2026) e [Laptop Dataset](https://www.kaggle.com/datasets/ketansp007/laptop-dataset). As páginas responderam, mas o conteúdo, esquema, origem, versão e licença não ficaram legíveis na consulta disponível; a API de metadados também não pôde ser acessada. Portanto, nenhuma amostra foi importada e nenhuma permissão de uso foi presumida. Verificar a aba Data Card/License e a origem dos registros no Kaggle; examinar SKU, moeda, data e cobertura antes de comparar com fichas do fabricante. Preços históricos não são ofertas atuais e dimensões de notebooks exigem variante exata.


## Blender: amostra real importada

Em 05/12/2026 (horário da Bahia), foi obtido o snapshot oficial `opendata-2026-12-06-000000+0000.jsonl` (nome em UTC). O ZIP está em `artifacts/blender-opendata-latest.zip` e inclui `LICENSE.txt` com CC0 1.0; SHA-256 `611e63bb74142840a500c29531b9ddd108e422456cb50122db26bd28928e0af2`. O JSONL descompactado tem cerca de 1,92 GB e é lido em fluxo, sem extração integral.

Comando executado: `.\.venv\Scripts\python.exe scripts\import_blender.py artifacts\blender-opendata-latest.zip --limit 100`. Das primeiras 100 linhas, 98 tinham esquema v3 e 2 foram rejeitadas por outro esquema; 304 medições válidas foram extraídas, pois cada linha pode conter várias cenas. Esta seleção é inicial, não aleatória e não representativa. Há 203 medições CPU, 60 CUDA, 20 OPTIX e 21 OPENCL. A saída está em `data/benchmarks/blender_sample.jsonl` e o relatório em `data/benchmarks/blender_sample_report.json`.

Cada medição mantém ID, versão do Blender, cena, dispositivo, tipo, sistema, métrica de tempo em segundos e licença. `pcadvisor/benchmarks.py` calcula medianas apenas por dispositivo e condições iguais e informa o tamanho da amostra; não interpreta score como FPS ou tempo de outro programa. A amostra não sustenta uma recomendação geral de compra.
