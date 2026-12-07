# Relatório Técnico-Acadêmico Completo — PClock Holmes
**Assistente Local de Hardware Baseado em Agente Híbrido com Estado, Especialistas Transformer Treinados do Zero, Visão Computacional Separada e Auditoria de Evidências**

- **Autora:** Amanda Cardoso Lopes
- **Instituição:** Universidade Estadual de Santa Cruz (UESC)
- **Disciplina:** Inteligência Artificial — Turma 2026.2 (Prof. Álvaro Degas)
- **Referência da disciplina:** [Página da Disciplina de IA 2026.2 — Prof. Álvaro Degas](https://sites.google.com/site/alvarodegas/degas-home-page/acad%C3%AAmico/disciplinas/2026-2/26_2_ia?authuser=0)
- **Versão do documento:** 2.0 (detalhada) — 06/12/2026

---

## 1. Situação-Problema

A compra, montagem, atualização (*upgrade*) e manutenção de computadores pessoais, notebooks, celulares e placas de prototipagem (como Arduino, ESP32 e Raspberry Pi) concentram um conjunto crítico de problemas técnicos e informacionais que afetam tanto usuários iniciantes quanto técnicos experientes:

1. **Incompatibilidades físicas, elétricas e de firmware difíceis de detectar manualmente:**
   - Uma placa de vídeo de 300 mm não cabe em um gabinete com espaço útil de 240 mm — e, mesmo quando o gabinete declara 360 mm, um radiador frontal (*water cooler* AIO) pode reduzir o espaço real para abaixo de 340 mm.
   - Memórias DDR4 e DDR5 possuem encaixe físico e controlador diferentes; escolher o padrão errado inviabiliza a montagem.
   - Um processador pode compartilhar o mesmo soquete físico da placa-mãe (ex.: AM5 ou LGA1700), mas ainda exigir uma versão mínima de BIOS para inicializar.
   - Fontes de alimentação subdimensionadas frente ao consumo de pico (TDP/transientes) de GPU + CPU causam desligamentos súbitos ou riscos elétricos.
2. **Confiabilidade insuficiente de assistentes genéricos (LLMs comerciais em nuvem):**
   - Modelos de linguagem genéricos frequentemente **alucinam** especificações numéricas, misturam variantes físicas distintas (por exemplo, tratando especificações de chip de referência como se fossem dimensões de uma placa física parceira), fabricam URLs inexistentes ou omitem alertas imediatos de segurança diante de sintomas perigosos (fumaça, cheiro de queimado, bateria estufada).
   - Além disso, dependem de APIs pagas, conexão permanente à internet e servidores de terceiros, o que impede o uso offline, compromete a privacidade de dados locais e inviabiliza o estudo transparente dos algoritmos internos em ambiente acadêmico.
3. **Fragmentação de contexto, preços e evidências:**
   - Usuários precisam alternar entre fichas de fabricantes, lojas brasileiras, planilhas de orçamento e fóruns de diagnóstico. Em assistentes sem memória persistente por projeto, cada nova mensagem perde o orçamento, o objetivo ou as peças já escolhidas.
4. **Confusão metodológica entre OCR e Visão Computacional:**
   - Em diagnósticos por imagem, é comum sistemas alegarem "identificar defeito físico" quando na prática apenas leem texto (OCR). Sem separação clara entre leitura textual de códigos de parada (BSOD) e classificação visual de padrões de imagem, o sistema gera diagnósticos enganosos.

**Questão norteadora do projeto:** *Como construir, treinar do zero em GPU doméstica e validar cientificamente um assistente local de hardware em português do Brasil que una geração neural própria (sem APIs nem pesos externos), verificação determinística de compatibilidade, fontes oficiais rastreáveis, busca real de preços e aprendizado contínuo sem regressão?*

---

## 2. Solução: O PClock Holmes como Produto

O **PClock Holmes** foi concebido como um assistente web local de hardware (servido em `http://127.0.0.1:5000` por Python/Flask + SQLite), com identidade visual temática de **"detetive de hardware"** (*"Elementar, meu caro Wattson"*), operando integralmente em **português do Brasil**.

### 2.1 Arquitetura Funcional em Três Camadas

1. **Camada Simbólica e Verificável (Ferramentas e Memória):**
   - Persistência local em SQLite (`dados/pclock_holmes.sqlite3`) com isolamento estrito por conversa, múltiplos carrinhos de projeto, avaliações humanas (👍/👎) e histórico de preços (`price_history`).
   - Catálogo oficial verificado (`dados/catalogo_real.json` + `dados/catalogo_dispositivos.json`) com **42 registros** (incluindo **22 placas de vídeo** NVIDIA Série 40/50, AMD Radeon RX 6000/7000/9000 e Intel Arc B580), regras de BIOS (`dados/suporte_cpu_placa.json`) e trechos de manuais (`dados/trechos_manuais.json`).
   - Consulta real e paralela em lojas brasileiras (**ibyte, Bemol, Americanas e KaBuM!**) + links diretos (incluindo **AliExpress**, Mercado Livre, Amazon, Magazine Luiza e Pichau), com filtro de coerência de fotos (descarta imagens cuja URL declara outra geração DDR), ordenação por **desempenho, custo-benefício, marca ou menor preço** e rastreamento automático de variação de preço.
   - Pesquisa na internet com fonte verificável na **Wikipédia em português** (`nucleo/pesquisa_web.py`), expansão de gírias/abreviações (`nucleo/girias.py`: `oq`, `vc`, `pq`, `mt`, etc.) e glossário técnico local (`nucleo/glossario.py`).
2. **Camada Neural Própria (100% Treinada do Zero em PyTorch):**
   - **5 Transformers Causais Especialistas** (~36,5M parâmetros cada, compactados em `float16` com ~69,8 MB por domínio): `catalogo`, `diagnostico`, `compras`, `encaixe` e `conversa`.
   - **Leitor Neural Restrito de Atributos** (`nucleo/leitor_atributos.pt`, **90/90**).
   - **Classificador Neural de Intenções** (`nucleo/classificador_intencoes.pt`, 1,11M parâmetros) como reforço inteligente em frases informais.
   - **CNN Própria de Visão Computacional** (`nucleo/visao_hardware.pt`, 89,6K parâmetros) mantida rigorosamente separada do OCR do Windows (`ferramentas/ler_ocr_windows.ps1`).
3. **Camada de Auditoria, Transparência e MLOps Local:**
   - Toda resposta neural passa por `_auditar_resposta_neural` antes de ser exibida: qualquer URL não autorizada, medida alterada, repetição degenerada ou omissão de alerta de risco aciona automaticamente o respaldo verificável e grava o par `(aprovada, rejeitada)` em `dados/fila_aprendizado.jsonl`.
   - A interface exibe cronômetro ao vivo (*"Pensando e investigando as pistas..."*), tempo real (*"Pensou por X,XX s"*), painel expansível com as etapas da investigação, **gráficos de barras comparativos**, **barra visual de consumo (Watts) + gargalo CPU×GPU**, **alertas automáticos no carrinho**, **comparador lado a lado de projetos**, **exclusão de carrinhos e chats em massa** e botões **👍 / 👎**.

---

## 3. Classificação do Agente, Algoritmos e Fluxogramas

A modelagem teórica segue diretamente a literatura clássica de Inteligência Artificial (Russell & Norvig) e os tópicos da disciplina **IA 2026.2 (Prof. Álvaro Degas — UESC)**.

### 3.1 Formulação PEAS do Agente

| Elemento PEAS | Definição no PClock Holmes |
| :--- | :--- |
| **P — Medida de Desempenho (*Performance*)** | Acerto nos 74 roteiros oficiais (2.030 pts máx.), 0 problemas de citação, 0 turnos vazios, acerto nas provas de ativação (8/8), novas (6/6) e divergentes (36 casos), segurança em riscos elétricos, preservação de compatibilidade CSP e aprovação humana (👍/👎). |
| **E — Ambiente (*Environment*)** | Diálogo multi-turno com o usuário, banco SQLite por caso, catálogo técnico local, páginas públicas de lojas brasileiras e API da Wikipédia em português. |
| **A — Atuadores (*Actuators*)** | Geração de resposta textual em português, exibição de cartões de ofertas com imagem/link, gráficos comparativos, alertas de compatibilidade no carrinho, atualização de estado SQLite e gravação na fila de aprendizado. |
| **S — Sensores (*Sensors*)** | Mensagens de texto do usuário, anexos de imagem (via OCR do Windows + CNN local), eventos de interface (adicionar/remover/trocar carrinho, selecionar objetivo, avaliar 👍/👎) e respostas HTTP de lojas/Wikipédia. |

### 3.2 Classificação do Agente e Propriedades do Ambiente

- **Tipo de Agente:** **Agente Híbrido Baseado em Modelo (com Estado), Orientado a Objetivos e Utilidade, com Aprendizado**.
  - *Baseado em Modelo (com Estado):* mantém representação persistente do contexto (`topic`, `fact_item_id`, `comparison_ids`, `budget_brl`, `usage_goal`, `includes_monitor`, `cart_projects`, `cart_mode`).
  - *Orientado a Objetivos:* busca montagens viáveis que satisfaçam todas as restrições físicas/elétricas do projeto escolhido.
  - *Baseado em Utilidade:* quando há múltiplas opções viáveis, ranqueia por utilidade (desempenho estimado, relação custo-benefício, benchmark Blender ou menor preço).
  - *Com Aprendizado:* possui elementos críticos (*auditoria + portão de qualidade*), elemento de aprendizado (*SFT + DPO + treino da CNN e do classificador*) e gerador de problemas (*coleta automática de falhas reais*).
- **Propriedades do Ambiente:** Parcialmente observável, sequencial, discreto, estocástico na camada externa (estoque/preços das lojas) e determinístico na camada simbólica (CSP/SQLite).

### 3.3 Conceito e Funcionamento de Cada Algoritmo

| Algoritmo | Conceito Teórico | Funcionamento no PClock Holmes |
| :--- | :--- | :--- |
| **Agente com Estado** | Mantém memória interna $s_{t+1} = f(s_t, p_t)$ para resolver dependências temporais. | `nucleo/banco.py` e `nucleo/agente.py`: cada conversa e cada carrinho de projeto possuem estado isolado no SQLite, resolvendo continuações como *"E a flash?"*, *"quanto custa?"* e *"qual mouse eu escolhi?"*. |
| **CSP (Satisfação de Restrições)** | Define $\langle X, D, C \rangle$ onde $X$ são variáveis, $D$ domínios e $C$ restrições entre variáveis. | `nucleo/compatibilidade.py`: variáveis = categorias (`cpu`, `motherboard`, `ram`, `gpu`, `case`, `psu`); restrições = soquete idêntico, geração DDR compatível, $\text{GPU}_{\text{mm}} \le \text{Gabinete}_{\text{mm}}$ e potência mínima de fonte. |
| **DFS com Backtracking e Poda** | Explora atribuições em profundidade e poda ramos assim que uma restrição falha, evitando gerar combinações inválidas. | `buscar_montagens` em `nucleo/compatibilidade.py`, validada contra `montagens_exaustivas` nos testes unitários. |
| **Busca de Custo Uniforme (UCS)** | Expande sempre o estado de menor custo acumulado $g(n)$ com custos não negativos, garantindo otimalidade de preço. | Documentada como alternativa formal quando o objetivo é provar o menor preço global; a DFS com poda prioriza viabilidade e explicabilidade dos motivos de rejeição. |
| **Ordenação por Utilidade** | Aplica função $U(x) \to \mathbb{R}$ apenas sobre itens viáveis para ordenar preferências. | `ordenar_ofertas_por_criterio` em `nucleo/varejo.py` (desempenho estimado, custo-benefício ou menor preço) e `nucleo/desempenho.py` (Blender Open Data). |
| **BM25 (Okapi)** | Ranqueamento probabilístico de documentos: $\text{BM25}(q,d) = \sum_{t \in q} \text{IDF}(t)\frac{f(t,d)(k_1+1)}{f(t,d)+k_1(1-b+b\frac{|d|}{\text{avgdl}})}$. | `nucleo/busca.py`: recupera o trecho mais relevante de `dados/trechos_manuais.json` vinculado ao produto selecionado, citando URL e seção. |
| **TF-IDF + Regressão Logística** | Baseline linear interpretável em CPU com vetorização de termos e classificação probabilística. | `ferramentas/avaliar.py`: usado como linha de base comparativa no mesmo *split* reservado. |
| **BPE (*Byte Pair Encoding*)** | Compressão iterativa de subpalavras fundindo o par adjacente mais frequente no corpus. | `nucleo/tokenizador.py`: vocabulário próprio treinado do zero + tokens de controle atômicos (`zref0..zrefN`, `zaction_*`) que impedem corrupção de números e URLs. |
| **Transformer Causal (Decoder-Only)** | Camadas empilhadas de autoatenção multi-cabeça mascarada $\text{softmax}(\frac{QK^\top}{\sqrt{d_k}} + M)V$ + rede FFN com ativação GELU + conexões residuais pré-normalizadas (`LayerNorm`). | `nucleo/modelo.py`: 10 blocos, `dim=512`, `heads=8`, `ff_dim=2048`, `context=1024` (~36,5M parâmetros). Roteado em **5 especialistas** (`catalogo`, `diagnostico`, `compras`, `encaixe`, `conversa`) em `float16`. |
| **Estratégia de Competição de Agentes** | Avalia múltiplos candidatos no mesmo conjunto de provas fechadas com métricas estritas de fidelidade, sem atualizar pesos por recompensa durante a prova. | `ferramentas/competir_agentes.py`: compara cada candidato contra o agente verificável nos **74 roteiros** (2.030 pts máx.), exigindo 100% de geração própria, 0 turnos vazios e 0 URLs inventadas. |
| **DPO (*Direct Preference Optimization*)** | Otimiza diretamente a política $\pi_\theta$ usando pares $(y_w, y_l)$ frente a uma referência $\pi_{\text{ref}}$: $\mathcal{L} = -\log\sigma\left(\beta\left[\log\frac{\pi_\theta(y_w|x)}{\pi_{\text{ref}}(y_w|x)} - \log\frac{\pi_\theta(y_l|x)}{\pi_{\text{ref}}(y_l|x)}\right]\right)$. | `ferramentas/treinar_dpo.py` + `ferramentas/ciclo_autoaperfeicoamento.py`: usa respostas aprovadas vs rejeitadas pela auditoria/usuário para eliminar repetições e erros sem perder o 74/74. |
| **Classificador Neural de Intenções** | *Feature hashing* de palavras, bigramas e trigramas de caracteres + `EmbeddingBag` + MLP com `LayerNorm` e `GELU`. | `nucleo/classificador_intencoes.py` (1,11M parâmetros): reforça o roteamento quando frases informais não casam nas regras exatas. |
| **CNN de Visão Computacional** | Extração hierárquica de padrões espaciais via convoluções 2D (`Conv2d`), normalização (`BatchNorm2d`), `ReLU`, `MaxPool2d` e `AdaptiveAvgPool2d`. | `nucleo/visao_hardware.py` (89,6K parâmetros): classifica o padrão visual em 4 categorias preliminares, mantendo total separação metodológica do OCR do Windows. |

### 3.4 Fluxogramas do Projeto

#### Fluxograma 1 — Arquitetura Geral do Atendimento
```mermaid
flowchart TD
    U["Usuário (Chat / Imagem / Carrinho)"] --> S["servidor.py (Flask 127.0.0.1:5000)"]
    S --> DB[("SQLite: conversas, múltiplos carrinhos, feedback, price_history")]
    S --> IMG{"Anexo de imagem?"}
    IMG -- "Sim" --> OCR["OCR do Windows (ler_ocr_windows.ps1)"]
    IMG -- "Sim" --> CNN["CNN Visão Local (visao_hardware.pt)"]
    OCR --> AG
    CNN --> S
    IMG -- "Não" --> GIR["Expansão de Gírias (girias.py)"]
    GIR --> AG["Agente com Estado (agente.py)"]
    AG --> INT{"Regra simbólica casou?"}
    INT -- "Não (frase >= 3 palavras)" --> CLS["Classificador Neural de Intenções (classificador_intencoes.pt)"]
    CLS --> ACT["Ação Estruturada"]
    INT -- "Sim" --> ACT
    ACT --> TOOLS["Ferramentas: Catálogo (42 itens / 22 GPUs), CSP, Watts/Gargalo, BM25, Lojas Online, Wikipédia"]
    TOOLS --> CTX["Serialização + Referências zref (contexto_resposta.py)"]
    CTX --> ROUTE["Roteador de 5 Especialistas (roteamento_especialistas.py)"]
    ROUTE --> TR["Transformer Causal 36,5M (fp16) — Decodificação Híbrida"]
    TR --> AUD{"Auditoria Pós-Geração (URLs, Medidas, Segurança, Repetição)"}
    AUD -- "Aprovada" --> OUT["Resposta Neural + Gráfico + Cartões + Histórico de Preços + Etapas"]
    AUD -- "Rejeitada" --> FB["Respaldo Verificável + Fila de Aprendizado (fila_aprendizado.jsonl)"]
    FB --> OUT
    OUT --> U
```

#### Fluxograma 2 — Funcionamento Interno do Transformer + Mecanismo `zref`
```mermaid
flowchart LR
    P["Pergunta + Evidência bruta (ex.: 267,01 mm; https://asus.com/...)"] --> MAP["mapear_valores_para_referencias()"]
    MAP --> REF["Evidência controlada: Ação: zaction_catalog_facts_confirmado; zref0; zref1"]
    REF --> BPE["Tokenizador BPE (tokens atômicos para zref/zaction)"]
    BPE --> MASK["Bloqueio de tokens zref não presentes no contexto"]
    MASK --> FWD["TransformerCausal (10 blocos, máscara causal triangular)"]
    FWD --> DEC["Decodificação: Gulosa (fatos/segurança) ou Top-p/Temp 0,4 (conversa)"]
    DEC --> REST["restaurar_valores_referenciados() — substitui zref pelos valores oficiais"]
    REST --> FMT["_formatar_portugues_neural() — capitalização e siglas preservando URLs"]
```

#### Fluxograma 3 — Estratégia de Competição, DPO e Portão de Qualidade
```mermaid
flowchart LR
    D["Bases Públicas + Diálogos 3x + fila_aprendizado.jsonl + Feedback 👍/👎"] --> ISO["Filtro Anti-Vazamento (147 falas das 6 provas bloqueadas)"]
    ISO --> SFT["Treino SFT Especialistas (RTX 4070)"]
    ISO --> DPO["Treino DPO (Escolhida vs Rejeitada)"]
    SFT --> CAND["Candidato fp16 (< 70 MB)"]
    DPO --> CAND
    CAND --> GATE{"Portão Automático: 74/74 + 8/8 + 6/6 + 0 Erros de Citação"}
    GATE -- "Passou 100%" --> PROM["Promovido para artefatos/pesos_publicados/*.pt"]
    GATE -- "Qualquer Regressão" --> REJ["Mantém Peso Anterior + Relatório de Falha"]
```

---

## 4. Estrutura Completa do Projeto

### 4.1 Organização de Pastas e Arquivos Raiz

| Caminho | Papel no Sistema |
| :--- | :--- |
| `servidor.py` | Aplicação Flask local (`werkzeug.serving.make_server`), trava contra porta 5000 duplicada, orquestração de chat, carrinhos múltiplos, histórico de preços, gráficos, OCR+CNN e coleta de aprendizado. |
| `requisitos.txt` | Dependências Python (`flask`, `torch`, `pytest`, `pillow`). |
| `README.md` / `INICIAR_PCLOCK.md` | Documentação de instalação, execução, validação e publicação no GitHub (Git LFS / Releases). |
| `MEMORIA_PCLOCK_HOLMES.md` | Registro histórico completo de versões, hashes SHA-256, checkpoints, comandos, resultados e limitações. |
| `nucleo/` | Pacote Python principal contendo toda a lógica do agente, modelos PyTorch e integrações. |
| `interface/` | Front-end HTML/CSS/JS local (`inicio.php`, `aplicativo.js`, `estilo.css`, `navegacao.css`, `logo.css`, `logo.png`). |
| `dados/` | Catálogos JSON, regras de suporte, trechos de manuais, banco SQLite, conjuntos JSONL de treino e fila de aprendizado. |
| `artefatos/` | Manifesto `conjunto_especialistas_fp16.json`, 5 pesos `pesos_publicados/*.pt`, execuções experimentais (`runs/`) e relatórios JSON/MD. |
| `ferramentas/` | 40+ scripts de coleta, preparo, treinamento, competição, auditoria, DPO, visão, intenções e autoaperfeiçoamento. |
| `testes/` | Suíte automatizada `pytest` (13 arquivos, **75 testes**). |
| `documentacao/` | Relatórios acadêmicos, fluxogramas, guia de treinamento e laboratório do zero. |

### 4.2 Tabela Detalhada de Todos os Módulos de `nucleo/`

| Módulo | Responsabilidade Técnica |
| :--- | :--- |
| `agente.py` | Escolhe e executa as ações do assistente, mantém memória por caso, interpreta imagens via OCR e consulta o classificador neural de intenções antes de cair em `clarify`. |
| `banco.py` | Gerencia SQLite (`conversation`, `feedback`, `price_history`), exclusão individual e em massa de chats, registro de avaliações e cálculo de variação de preços. |
| `busca.py` | Implementação própria do algoritmo Okapi BM25 para busca em `dados/trechos_manuais.json`. |
| `catalogo.py` | Carrega e unifica `dados/catalogo_real.json` (42 registros, 22 GPUs) e `dados/catalogo_dispositivos.json`. |
| `classificador_intencoes.py` | Rede neural leve (`EmbeddingBag` + MLP, 1,11M parâmetros) + pesos `classificador_intencoes.pt`. |
| `coleta_aprendizado.py` | Grava automaticamente falhas de auditoria (`fallback_verificado`) e feedbacks 👎 em `dados/fila_aprendizado.jsonl`. |
| `compatibilidade.py` | CSP (`verificar_compatibilidade`) e busca DFS com poda (`buscar_montagens`) comparável contra `montagens_exaustivas`. |
| `compras.py` | Extração de ofertas informadas pelo usuário, comparação frente ao teto e formatação monetária BRL. |
| `contexto_resposta.py` | Serialização de evidências das ferramentas e codificação/restauração estrita de referências `zref`. |
| `desempenho.py` | Consulta e comparação de resultados de benchmark (Blender Open Data). |
| `diagnostico.py` | Classificação de sintomas (risco elétrico/térmico, energia, POST, boot, sem vídeo, temperatura) e códigos de parada Windows. |
| `evidencias.py` | Formatação com unidades e comparação entre fichas oficiais citando URLs. |
| `gerador_neural.py` | Carregamento dos 5 especialistas `float16`, decodificação híbrida, auditoria rigorosa e formatação ortográfica/siglas. |
| `girias.py` | Expansão de abreviações informais (`oq`, `vc`, `pq`, `mt`, `qnt`, `monitoe`, etc.) preservando URLs e texto original no histórico. |
| `glossario.py` | Glossário didático local (Arduino, Raspberry Pi, ESP32, overclock, pasta térmica, cooler, BIOS/UEFI, chipset, VRAM, NVMe, HD, driver, Hz, thermal throttling). |
| `inferencia.py` | Utilitários de geração e decodificação para o `TransformerCausal`. |
| `modelo.py` | Implementação PyTorch do `TransformerCausal` (`enable_nested_tensor=False`) e `herdar_pesos`. |
| `modelo_atributos.py` | Arquitetura do leitor neural restrito de atributos + pesos `leitor_atributos.pt` (90/90). |
| `ocr_imagem.py` | Validação de tamanho/formato de imagem e chamada segura ao OCR local do Windows (`ferramentas/ler_ocr_windows.ps1`). |
| `pesquisa_web.py` | Pesquisa verificada na API pública da Wikipédia em português com filtro de relevância semântica e citação de URL. |
| `projetos_carrinho.py` | Múltiplos carrinhos por projeto, modos de objetivo, alertas automáticos, calculadora de Watts/gargalo, sugestões baseadas no carrinho, comparador de projetos e geração de gráficos. |
| `roteamento_especialistas.py` | Roteia cada ação estruturada para um dos 5 domínios neurais (`catalogo`, `diagnostico`, `compras`, `encaixe`, `conversa`). |
| `tokenizador.py` | Tokenizador BPE próprio com suporte a marcadores atômicos. |
| `varejo.py` | Consulta paralela em ibyte, Bemol, Americanas e KaBuM!, links diretos (incluindo AliExpress), filtro de fotos DDR e ordenação por critério (desempenho/custo-benefício/preço). |
| `visao_hardware.py` | CNN leve em PyTorch (89,6K parâmetros) + pesos `visao_hardware.pt` para classificação visual preliminar separada do OCR. |

### 4.3 Rotas HTTP de `servidor.py`

| Método e Rota | Função |
| :--- | :--- |
| `GET /` e `GET /interface/<arquivo>` | Serve `interface/inicio.php` e os ativos CSS/JS/PNG locais. |
| `GET /api/status` | Informa se o conjunto neural está ativo, dispositivo (`cuda`/`cpu`), manifesto e os 5 domínios carregados. |
| `GET / POST /api/cases` | Lista casos salvos no SQLite ou cria um novo caso. |
| `GET / DELETE /api/cases/<cid>` | Recupera estado, carrinho ativo, alertas, consumo de Watts e modos; ou exclui um caso. |
| `POST /api/cases/bulk_delete` | Exclui múltiplos casos selecionados (`ids`) ou limpa todos (`all: true`) junto com seus feedbacks. |
| `GET /api/catalog` | Retorna o catálogo oficial completo (42 itens, 22 GPUs). |
| `POST /api/cart` | Adiciona ou remove item no carrinho de projeto ativo e devolve alertas + consumo em Watts. |
| `POST /api/cart/projects` e `DELETE /api/cart/projects/<id>` | Cria ou remove carrinhos de projeto independentes dentro da conversa. |
| `POST /api/cart/select` e `POST /api/cart/mode` | Alterna o carrinho ativo ou define o objetivo (`montar_pc`, `notebook`, `celular`, `eletronica`, `livre`). |
| `POST /api/cart/compare` | Compara dois carrinhos lado a lado com gráfico de custo total, consumo e prós/contras. |
| `GET /api/prices/<item_id>` | Retorna o histórico de preços registrados no SQLite para o item. |
| `POST /api/chat` | Processa texto ou imagem (OCR + CNN), executa ferramentas, gera resposta neural/auditada, gráfico e etapas. |
| `POST /api/feedback` | Registra avaliação humana 👍/👎 no SQLite e alimenta `dados/fila_aprendizado.jsonl` em caso negativo. |

### 4.4 Principais Ações do Agente (`nucleo/agente.py`)

| Ação | Domínio | Descrição |
| :--- | :--- | :--- |
| `catalog_facts`, `compare_catalog`, `catalog_disambiguate`, `catalog_compare_needs_model`, `remember_catalog_item` | `catalogo` | Consulta fichas oficiais, compara modelos com diferença calculada, pede variante exata e declara lacunas. |
| `diagnose_error`, `diagnose_symptom`, `diagnose_power`, `diagnose_next_steps`, `ask_stop_code`, `unlisted_stop_code` | `diagnostico` | Triagem estruturada, interrupção imediata em risco elétrico/bateria estufada, passos práticos e stop codes Windows. |
| `build_questions`, `describe_goal`, `compare_purchase`, `search_retail`, `ask_retail_category`, `suggest_gpu`, `suggest_category`, `inspect_cart`, `suggest_next_from_cart` | `compras` | Planejamento de PC, comparação de cotações, busca real com fotos/preços/gráficos, leitura e complemento do carrinho. |
| `compare_gpu_clearance`, `compatibility` | `encaixe` | Cálculo de comprimento GPU × gabinete (com gráfico) e verificação CSP do carrinho. |
| `greet`, `about_assistant`, `out_of_domain`, `acknowledge`, `explain_component`, `explain_concept`, `compare_ram_ssd`, `ram_capacity`, `ram_for_games`, `contextual_opinion`, `web_lookup`, `ask_repeat`, `introduce_user`, `clarify` | `conversa` | Diálogo natural, glossário local, opinião contextual e pesquisa verificada na Wikipédia em português. |

---

## 5. Treinamento Extremamente Detalhado (Passo a Passo)

### 5.1 Ambiente e Hardware Utilizado
- **GPU:** NVIDIA GeForce RTX 4070 Laptop GPU (8 GiB VRAM).
- **Software:** Python 3.12/3.14, PyTorch com CUDA, ambiente virtual `.venv` isolado.
- **Restrição acadêmica seguida integralmente:** **zero pesos pré-treinados externos** e **zero chamadas a APIs externas de LLM**. Todo parâmetro dos Transformers, do leitor de atributos, do classificador de intenções e da CNN foi inicializado aleatoriamente e treinado localmente.

### 5.2 Bases de Dados, Classificação de Origem e Integridade

| Base / Conjunto | Tipo de Origem | Volume | Finalidade |
| :--- | :--- | :--- | :--- |
| Wikipédia PT + Material Didático CC-BY (Cengage/Cursos) | **Humana aberta** | Corpus textual local | Pré-treino do tokenizador BPE e fluência linguística base em português. |
| OASST1, OASST2, Pirá 1.0, Aya PT | **Humana aberta** | Diálogos em português | Checkpoint supervisionado base (`artefatos/runs/human_dialogue_20261206_120949/best.pt`). |
| Open Repair Alliance, CompCat, FACTO, Backblaze (21.195 obs.), Guias Dell | **Derivada de fontes públicas** | 64 relatos/sintomas estruturados | Enriquecimento realista da triagem de diagnóstico (`ferramentas/preparar_fontes_reparo.py`). |
| `dados/treino_especialistas_3x.jsonl` | **Sintética/derivada verificada** | **4.996 pares** (77 ações, `sha256: 66ce0482...`) | Ajuste fino dos 5 especialistas com `zref` e **0 vazamentos** nas 147 falas reservadas. |
| `dados/treino_catalogo_rich_3x.jsonl` | **Sintética/derivada verificada** | **1.947 pares** (`sha256: 838d3f1c...`) | Especialista `catalogo` com fatos textuais e lacunas explícitas. |
| `dados/treino_diversidade_multiturno.jsonl` + `dados/fila_aprendizado.jsonl` | **Curada / Uso real** | Diálogos 3–5 turnos + falhas reais | Diversificação de respostas e pares contrastivos para **DPO**. |
| Base sintética estruturada com *data augmentation* | **Sintética documentada** | **2.240 imagens 64×64** (1.600/320/320) | Protótipo da CNN de visão (`nucleo/visao_hardware.pt`), claramente identificada como sintética. |

### 5.3 Política de Isolamento (Zero Vazamento)
Antes de gerar qualquer exemplo de treino, `coletar_todas_falas_reservadas()` em `ferramentas/preparar_treino_triplicado.py` coleta e normaliza todas as **147 falas literais** presentes nas **6 provas oficiais**:
1. Competição original (**74 roteiros**);
2. Prova de ativação (**8 casos**);
3. Prova suplementar de conversas novas (**6 casos**);
4. Três provas divergentes inéditas **A, B e C** (**36 casos** — 12 cada).

Qualquer exemplo cujo prompt ou histórico coincida com uma fala reservada é descartado automaticamente (`assert vazamentos == 0`). Além disso, as partições `train`, `validation` e `test` são divididas por `group_id` antes da geração de paráfrases, impedindo vazamento entre partições.

### 5.4 Cronologia Completa de Experimentos e Ablações

| Etapa / Experimento | Configuração | Resultado Medido | Lição Aprendida |
| :--- | :--- | :--- | :--- |
| Gerador isolado inicial | Transformer único sem ferramentas | **10 / 74** | Sem ferramentas nem `zref`, o modelo alucina números e URLs. |
| Especialistas com ferramentas (linha de base) | 5 especialistas (`reparos_diversos`) | **43 / 74**, 5/8, 4/6 | Separar domínios ajuda muito, mas havia bugs de recuperação, trigram blocking e `zref`. |
| Ablação: Busca em Feixe (`--beam-width 2`) | v10 com beam search | **62 / 74** (piorou de 72/74) | Trigram blocking dentro da busca em feixe corrompia nomes de produtos; decodificação gulosa (6-gram) foi superior e mais rápida. |
| Ablação: Fine-tuning sobre v10 (`lr=3e-5`) | v11 continuado de v10 | **69 / 74** (piorou) | Overfitting no especialista `catalogo`; treinar limpo a partir do checkpoint base com `CosineAnnealingLR` foi decisivo. |
| **Marco 74/74 (`v12`)** | `--unfreeze-layers 8`, `CosineAnnealingLR`, `batch=4`, `context=1024` | **74 / 74** (2.030/2.030 pts, 0 citações inválidas), **8/8**, **6/6** | 100% geração neural aprovada em todas as provas originais. |
| **Expansão 3× + Provas Divergentes** | `3x_hibrido` (4.699 → 4.996 pares) | **74 / 74**, **8/8**, **6/6**, **11/12 (A)**, **10/12 (B)**, **10/12 (C)** = **119/124 (96,0%)** | Boa generalização fora da distribuição, mantendo 100% no conjunto oficial. |
| **Compactação `float16`** | 5 especialistas em `artefatos/pesos_publicados/*.pt` (~69,8 MB cada) | **74 / 74** (2.030/2.030 pts), **8/8**, **6/6** | Metade do tamanho em disco (cabe no GitHub <100 MB/arquivo) com **zero perda de pontuação**. |
| **Ampliação `conversa` e `compras` (2.000 passos)** | 77 ações, 23 componentes, fluxos sem teto | `conversa` `val_loss = 0,001125`; `compras` `val_loss = 0,048408`; **74/74**, **8/8**, **6/6** | Queda de 35× na perda de validação de `conversa` e fim da repetição sobre monitor. |
| **Ciclo DPO + Portão Automático** | `treinar_dpo.py` (40 passos, $\beta=0,1$, `lr=2e-5`) | Perda DPO `0,6906 → 0,6064`; **74/74**, **8/8**, **6/6**, **promovido automaticamente** | Valida o ciclo completo de aprendizado contínuo sem regressão. |
| **Modelos Auxiliares** | `leitor_atributos.pt`, `classificador_intencoes.pt`, `visao_hardware.pt` | **90/90** leitor; **85,7% val / 81,8% teste** intenções; **100% F1** protótipo sintético CNN | Modularidade clara entre leitura de atributos, roteamento de intenções e visão computacional. |

---

## 6. Guia Didático Completo: Como o Professor Pode Replicar o Projeto do Zero à Mão

Esta seção foi escrita como um **roteiro prático de aula ou laboratório**, permitindo que qualquer docente ou estudante construa, passo a passo a partir de uma **pasta vazia**, um protótipo completo e executável da arquitetura do PClock Holmes — entendendo a fundo a diferença entre **reduzir a perda de treino** e **generalizar em perguntas inéditas**.

### Passo 1 — Criar a pasta do zero e o ambiente virtual
```powershell
mkdir Laboratorio_PClock
cd Laboratorio_PClock
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install flask torch pytest
```

### Passo 2 — Criar o catálogo verificado (`catalogo.json`)
Crie um arquivo JSON mínimo com campos explícitos, URL oficial e lacunas declaradas como `null` (nunca inventadas):
```json
[
  {"id": "gpu-1", "kind": "gpu", "model": "ASUS Dual RTX 4060", "length_mm": 227, "vram_gb": 8, "source_url": "https://www.asus.com/"},
  {"id": "gpu-2", "kind": "gpu", "model": "GPU Longa 320mm", "length_mm": 320, "vram_gb": 12, "source_url": "https://www.example.com/"},
  {"id": "case-1", "kind": "case", "model": "Gabinete Compacto", "gpu_max_length_mm": 240, "source_url": "https://www.example.com/"}
]
```

### Passo 3 — Implementar o CSP de Compatibilidade e a Busca com Poda (`csp.py`)
```python
def verificar_compatibilidade(pecas):
    gpus = [p for p in pecas if p["kind"] == "gpu"]
    gabinetes = [p for p in pecas if p["kind"] == "case"]
    for g in gpus:
        for c in gabinetes:
            if g["length_mm"] > c["gpu_max_length_mm"]:
                return False, f"{g['model']} ({g['length_mm']} mm) excede {c['model']} ({c['gpu_max_length_mm']} mm)."
    return True, "Compatível."

def buscar_montagens_dfs(catalogo):
    gpus = [p for p in catalogo if p["kind"] == "gpu"]
    gabinetes = [p for p in catalogo if p["kind"] == "case"]
    validas = []
    for c in gabinetes:
        for g in gpus:
            ok, motivo = verificar_compatibilidade([c, g])
            if ok:  # poda imediata quando ok == False
                validas.append((c["model"], g["model"]))
    return validas
```

### Passo 4 — Implementar a Memória em SQLite (`banco.py`)
```python
import json, sqlite3

def salvar(cid, estado, db="lab.sqlite3"):
    with sqlite3.connect(db) as con:
        con.execute("CREATE TABLE IF NOT EXISTS conv (id TEXT PRIMARY KEY, state TEXT)")
        con.execute("INSERT INTO conv VALUES(?,?) ON CONFLICT(id) DO UPDATE SET state=excluded.state", (cid, json.dumps(estado)))

def ler(cid, db="lab.sqlite3"):
    with sqlite3.connect(db) as con:
        con.execute("CREATE TABLE IF NOT EXISTS conv (id TEXT PRIMARY KEY, state TEXT)")
        row = con.execute("SELECT state FROM conv WHERE id=?", (cid,)).fetchone()
        return json.loads(row[0]) if row else {"cart": [], "messages": []}
```

### Passo 5 — Implementar o Tokenizador BPE Próprio (`bpe.py`)
```python
from collections import Counter

class BPE:
    def __init__(self):
        self.vocab = ["<pad>", "<bos>", "<eos>", "<unk>"]
        self.merges = []

    def treinar(self, textos, tamanho=128):
        palavras = [list(w) + ["</w>"] for t in textos for w in t.lower().split()]
        for ch in sorted({c for w in palavras for c in w}):
            if ch not in self.vocab:
                self.vocab.append(ch)
        while len(self.vocab) < tamanho:
            pares = Counter((w[i], w[i + 1]) for w in palavras for i in range(len(w) - 1))
            if not pares:
                break
            par, _ = pares.most_common(1)[0]
            self.merges.append(par)
            self.vocab.append("".join(par))
            novo = []
            for w in palavras:
                i, out = 0, []
                while i < len(w):
                    if i < len(w) - 1 and (w[i], w[i + 1]) == par:
                        out.append(w[i] + w[i + 1]); i += 2
                    else:
                        out.append(w[i]); i += 1
                novo.append(out)
            palavras = novo
        return self

    def codificar(self, texto):
        mapa = {t: i for i, t in enumerate(self.vocab)}
        ids = []
        for w in texto.lower().split():
            s = list(w) + ["</w>"]
            for a, b in self.merges:
                i, out = 0, []
                while i < len(s):
                    if i < len(s) - 1 and (s[i], s[i + 1]) == (a, b):
                        out.append(a + b); i += 2
                    else:
                        out.append(s[i]); i += 1
                s = out
            ids.extend(mapa.get(tok, 3) for tok in s)
        return ids

    def decodificar(self, ids):
        return "".join(self.vocab[i] for i in ids if i >= 4).replace("</w>", " ").strip()
```

### Passo 6 — Implementar o Transformer Causal do Zero (`transformer.py`)
```python
import torch
from torch import nn

class TransformerCausal(nn.Module):
    def __init__(self, vocab_size, dim=128, heads=4, layers=2, context=128):
        super().__init__()
        self.context = context
        self.tok = nn.Embedding(vocab_size, dim)
        self.pos = nn.Embedding(context, dim)
        bloco = nn.TransformerEncoderLayer(
            dim, heads, dim * 4, dropout=0.1, batch_first=True, norm_first=True, activation="gelu"
        )
        self.blocos = nn.TransformerEncoder(bloco, layers, enable_nested_tensor=False)
        self.norm = nn.LayerNorm(dim)
        self.out = nn.Linear(dim, vocab_size, bias=False)

    def forward(self, ids):
        _, T = ids.shape
        x = self.tok(ids) + self.pos(torch.arange(T, device=ids.device))
        mascara = torch.triu(torch.ones(T, T, device=ids.device, dtype=torch.bool), diagonal=1)
        return self.out(self.norm(self.blocos(x, mask=mascara, is_causal=True)))
```

### Passo 7 — Treinar Supervisionado (Mascarando o Prefixo) e Testar em Perguntas Reservadas (`treinar_lab.py`)
```python
import torch
from torch.nn import functional as F
from bpe import BPE
from transformer import TransformerCausal

treino = [
    ("Pergunta: 220 mm cabe em 240 mm? Evidência: cabe=True Resposta:", "Cabe: 220 mm entram no limite de 240 mm."),
    ("Pergunta: 300 mm cabe em 240 mm? Evidência: cabe=False Resposta:", "Não cabe: 300 mm excedem o limite de 240 mm."),
]
reservadas = [
    "Pergunta: 210 mm cabe em 250 mm? Evidência: cabe=True Resposta:",
    "Pergunta: 330 mm cabe em 290 mm? Evidência: cabe=False Resposta:",
]
tok = BPE().treinar([p + " " + r for p, r in treino], tamanho=96)
mod = TransformerCausal(len(tok.vocab))
opt = torch.optim.AdamW(mod.parameters(), lr=3e-3)

for passo in range(300):
    for pref, resp in treino:
        ip = tok.codificar(pref)
        full = ip + tok.codificar(resp) + [2]
        x = torch.tensor([full[:-1]])
        y = torch.tensor([[-100] * (len(ip) - 1) + full[len(ip):]])
        loss = F.cross_entropy(mod(x).transpose(1, 2), y, ignore_index=-100)
        opt.zero_grad(); loss.backward(); opt.step()

# Geração gulosa nas perguntas RESERVADAS (nunca vistas no treino!)
mod.eval()
for q in reservadas:
    ids = tok.codificar(q)
    inicio = len(ids)
    for _ in range(32):
        nxt = int(mod(torch.tensor([ids[-mod.context:]]))[0, -1].argmax())
        if nxt == 2:
            break
        ids.append(nxt)
    print(q, "->", tok.decodificar(ids[inicio:]))
```
> **Ponto pedagógico crucial para sala de aula:** com apenas 2 exemplos de treino, a perda chega perto de `0,0001`, mas as perguntas reservadas provavelmente falham nos números! Isso demonstra na prática **por que** o PClock Holmes precisou: (1) introduzir referências `zref`, (2) escalar para 4.996 exemplos variados com zero vazamento, (3) separar em 5 especialistas, (4) aplicar DPO e (5) manter auditoria pós-geração!

### Passo 8 — Expor via Flask e Validar com `pytest`
Conecte `csp.py`, `banco.py` e `transformer.py` em um arquivo `servidor.py` com rotas `/api/cases`, `/api/cart` e `/api/chat`, escreva testes `test_*.py` com banco SQLite temporário (`tmp_path`) e rode `pytest -q`. O pacote completo deste laboratório também está arquivado em `documentacao/Laboratorio_PClock_Holmes_do_Zero.zip`.

---

## 7. Limitações Conhecidas e Possíveis Melhorias Futuras

1. **Base fotográfica licenciada real para a CNN de visão (`visao_hardware.pt`):** hoje treinada sobre 2.240 padrões sintéticos com *data augmentation*; o próximo salto científico é coletar fotografias reais com licença aberta (telas azuis, placas-mãe, conectores danificados e fotos fora de escopo) e reavaliar a matriz de confusão.
2. **Ciclos de autoaperfeiçoamento com usuários reais:** acumular avaliações 👍/👎 reais na tabela `feedback` e na fila `dados/fila_aprendizado.jsonl`, executando periodicamente `ferramentas/ciclo_autoaperfeicoamento.py` (com SFT + DPO e portão automático 74/74 + 8/8 + 6/6).
3. **Ampliação das provas divergentes (de 31/36 para 36/36):** analisar os 5 erros remanescentes das provas divergentes A, B e C para enriquecer a cobertura de SKUs e formulações coloquiais.
4. **Exportação de projetos em PDF/Markdown e entrada por voz (Web Speech API):** permitir compartilhar orçamentos completos do carrinho em um clique e interagir por voz direto no navegador.
5. **Evolução arquitetural do Transformer próprio:** incorporar *Rotary Position Embeddings (RoPE)*, *RMSNorm* e quantização `int8` para reduzir ainda mais o uso de VRAM e acelerar inferência em CPU.

---

## 8. Conclusão

O **PClock Holmes** comprova que é plenamente viável desenvolver, treinar do zero em GPU doméstica e operar localmente um assistente de hardware completo em português sem depender de APIs comerciais de LLMs. A combinação entre **métodos simbólicos auditáveis** (agente com estado em SQLite, CSP, DFS com poda, BM25, calculadora de Watts/gargalo e busca real em lojas com histórico de preços) e **redes neurais próprias** (5 Transformers especialistas `float16`, leitor de atributos 90/90, classificador de intenções, CNN de visão separada do OCR e alinhamento DPO sob portão de regressão) atingiu **74/74 (2.030/2.030 pontos, 0 problemas de citação)** na competição oficial, **8/8** na ativação, **6/6** nas conversas novas, **31/36** nas provas divergentes inéditas e **75/75 testes automatizados aprovados**, servindo simultaneamente como produto funcional e como referência didática replicável para o ensino de Inteligência Artificial.
