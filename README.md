# PClock Holmes — Assistente Local de Hardware

Assistente conversacional em **português do Brasil**, desenvolvido por **Amanda Cardoso Lopes** (UESC), focado em peças de computador, eletrônica, comparação de fichas, compatibilidade, ofertas e diagnóstico. O núcleo usa especialistas treinados no projeto e pode chamar o Qwen via Ollama local para interpretar pedidos.

---

## Início rápido no Windows

1. **Instale e abra o Ollama** para habilitar o Qwen. [Baixar Ollama para Windows](https://ollama.com/download/windows).
2. **Baixe a LLM usada pelo projeto.** Instalar o Ollama e baixar os pesos do Qwen são etapas distintas. Em um PowerShell novo, rode uma vez:

   ```powershell
   ollama pull qwen3.5:4b-q4_K_M
   ollama list
   ```

   O modelo deve aparecer na lista. Se o serviço estiver parado, abra o Ollama pelo menu Iniciar ou execute `ollama serve` em outro terminal. [Modelo no catálogo do Ollama](https://ollama.com/library/qwen3.5:4b-q4_K_M).
3. **Inicie o PClock Holmes.** Abra o PowerShell na pasta que contém `servidor.py` e rode este comando se já tiver o ambiente virtual em `PC_Advisor`:

   ```powershell
   ..\..\PC_Advisor\.venv\Scripts\python.exe servidor.py
   ```

   Se esse ambiente ainda não existir, siga a [instalação manual](#passo-a-passo-manual-windows--powershell).
4. **Abra o chat** em [127.0.0.1:5000](http://127.0.0.1:5000/). Veja em [status do servidor](http://127.0.0.1:5000/api/status) se o Ollama e os especialistas próprios foram carregados.

O download do Qwen é necessário para usá-lo via Ollama. Com o serviço indisponível ou sem um modelo instalado, o chat continua com o motor de regras e os especialistas próprios quando seus pesos estão disponíveis. Consultar lojas e fontes online requer acesso à internet.

---

## Como funciona a arquitetura

O PClock Holmes combina três camadas integradas localmente:

1. **Motor verificável de contexto, ferramentas e evidências (`nucleo/`)**
   - Mantém o histórico e o carrinho independentes por conversa em SQLite (`dados/pclock_holmes.sqlite3`).
   - Consulta catálogo verificado com URLs oficiais dos fabricantes (`dados/catalogo_real.json`, `dados/catalogo_dispositivos.json`), tabela de suporte CPU/placa-mãe (`dados/suporte_cpu_placa.json`), trechos de manuais (`dados/trechos_manuais.json`), leitor neural restrito de atributos (`nucleo/leitor_atributos.pt`, 90/90) e OCR local do Windows (`ferramentas/ler_ocr_windows.ps1`).
   - Realiza busca online opcional em lojas brasileiras (ibyte, Bemol, Americanas, KaBuM!) e links diretos (incluindo Mercado Livre, Amazon, Magazine Luiza, Pichau e **AliExpress**), trazendo imagens reais das lojas e preços em R$ nas sugestões, aceitando busca por modelo citado e inferindo geração de RAM (DDR4/DDR5) pela placa-mãe do carrinho.
   - Suporta **múltiplos carrinhos por projeto** com seletor de objetivo ao abrir o carrinho (Montar PC, Notebook, Celular, Arduino/Eletrônica ou Modo livre), **alertas automáticos de compatibilidade**, **calculadora visual de consumo (Watts) com margem de 30% e estimativa de gargalo CPU×GPU**, **comparador lado a lado de projetos**, **sugestões baseadas nos itens escolhidos** e **gráficos comparativos** visuais.
   - Inclui **classificador neural próprio de intenções** (`nucleo/classificador_intencoes.pt`, 1,11M parâmetros), **interpretador estruturado opcional para JSON validado** (`nucleo/interpretador_estruturado.py`, desligado por padrão — nunca gera conversa livre nem substitui os 5 Transformers locais, apenas traduz pedidos livres em português para ação estruturada se configurado via `PCLOCK_LLM_API_KEY` ou `PCLOCK_LLM_BASE_URL`), **CNN própria de visão computacional separada do OCR** (`nucleo/visao_hardware.pt`), **decodificação híbrida**, **botões 👍/👎 com coleta automática**, **treino DPO** e **ciclo de autoaperfeiçoamento com portão de qualidade**.
   - Compreende escrita informal e abreviações (`nucleo/girias.py`: `oq`, `vc`, `pq`, `mt`, `qnt`, `blz`), explica conceitos técnicos pelo glossário local (`nucleo/glossario.py`: Arduino, ESP32, Raspberry Pi, overclock, pasta térmica, BIOS/UEFI, NVMe, VRAM, etc.) e realiza pesquisa na internet com fonte citada via Wikipédia em português (`nucleo/pesquisa_web.py`) quando o usuário pede ou pergunta algo fora do catálogo.
2. **Conjunto neural próprio treinado do zero (`nucleo/modelo.py` + `nucleo/gerador_neural.py`)**
   - Arquitetura **Transformer causal (decoder-only)** própria (~36,5 milhões de parâmetros por especialista, tokenizador BPE próprio em `nucleo/tokenizador.py`).
   - Cinco especialistas roteados por domínio (`nucleo/roteamento_especialistas.py`):
     - `catalogo` — fichas oficiais, comparações e lacunas de verificação;
     - `diagnostico` — triagem de sintomas, alertas de risco elétrico/térmico e códigos de tela azul;
     - `compras` — orçamento, comparação de cotações e buscas de varejo;
     - `encaixe` — comprimento de GPU × limite do gabinete e compatibilidade;
     - `conversa` — saudações naturais, explicações didáticas, apresentação do assistente e redirecionamento educado fora do escopo de hardware.
   - Os pesos publicados ficam em `artefatos/pesos_publicados/*.pt` em precisão **`float16`** (~69,8 MB cada — abaixo do limite de 100 MB por arquivo do GitHub), referenciados por `artefatos/conjunto_especialistas_fp16.json`.
3. **Auditoria de fidelidade e transparência de raciocínio (`servidor.py` + `interface/`)**
   - Antes de exibir qualquer resposta gerada pelos Transformers, `_auditar_resposta_neural` verifica preservação exata de URLs oficiais, medidas numéricas, lacunas (`sem dado`) e alertas de segurança. Se houver desvio, aciona automaticamente o respaldo verificável.
   - A interface exibe o cronômetro vivo **"Pensando e investigando as pistas..."**, o tempo real de inferência (**"Pensou por X,XX s"**) e o painel expansível com as etapas executadas em cada turno.

---

## Estrutura de pastas (100% em português)

```text
PC_Advisor/
├── servidor.py                       # Servidor HTTP local (Flask + Werkzeug)
├── requisitos.txt                    # Dependências Python
├── README.md                         # Esta documentação
├── INICIAR_PCLOCK.md                 # Guia rápido de inicialização local
├── MEMORIA_PCLOCK_HOLMES.md          # Diário técnico, versões, hashes e experimentos
├── nucleo/                           # Pacote principal do assistente
│   ├── agente.py                     # Planejamento de ações, memória do caso e execução
│   ├── banco.py                      # Persistência SQLite por conversa e avaliações
│   ├── busca.py                      # Recuperação de trechos de manuais
│   ├── catalogo.py                   # Leitura e filtragem de fichas oficiais
│   ├── compatibilidade.py            # Verificação de encaixe, soquete, RAM e BIOS
│   ├── compras.py                    # Orçamento, cotações e formatação monetária
│   ├── contexto_resposta.py          # Serialização de evidências e referências zref
│   ├── desempenho.py                 # Consultas de benchmarks (Blender Open Data)
│   ├── diagnostico.py                # Triagem de sintomas e códigos de parada Windows
│   ├── evidencias.py                 # Formatação e comparação de atributos oficiais
│   ├── gerador_neural.py             # Carregamento, inferência e auditoria dos 5 especialistas
│   ├── girias.py                     # Expansão de abreviações informais (oq, vc, pq, mt...)
│   ├── glossario.py                  # Explicações didáticas (Arduino, ESP32, overclock, BIOS...)
│   ├── interpretador_estruturado.py  # Interpretador NLU opcional (português -> JSON validado)
│   ├── inferencia.py                 # Utilitários de decodificação
│   ├── leitor_atributos.pt           # Pesos do leitor neural restrito de atributos (90/90)
│   ├── modelo.py                     # Transformer causal PyTorch treinado do zero
│   ├── modelo_atributos.py           # Arquitetura do leitor de atributos
│   ├── ocr_imagem.py                 # Integração com OCR local do Windows
│   ├── pesquisa_web.py               # Pesquisa online na Wikipédia em português com fonte
│   ├── projetos_carrinho.py          # Múltiplos carrinhos, modos de projeto, alertas e gráficos
│   ├── roteamento_especialistas.py   # Mapeamento de ações para os 5 domínios
│   ├── tokenizador.py                # Tokenizador BPE próprio
│   └── varejo.py                     # Consultas e filtros de ofertas online
├── interface/                        # Front-end local servido pelo Python
│   ├── inicio.php                    # Marcação HTML principal
│   ├── aplicativo.js                 # Chat, carrinho, cronômetro e painel de pensamento
│   ├── estilo.css                    # Estilos dos temas claro e escuro
│   ├── navegacao.css                 # Navegação e responsividade
│   ├── logo.css / logo.png           # Identidade visual PClock Holmes
├── dados/                            # Catálogos, evidências e bases de treinamento
│   ├── catalogo_real.json            # Fichas verificadas de componentes de PC
│   ├── catalogo_dispositivos.json    # Microcontroladores, celulares, notebooks e consoles
│   ├── suporte_cpu_placa.json        # Regras oficiais de BIOS/soquete
│   ├── evidencias.json               # Base auxiliar de evidências
│   ├── trechos_manuais.json          # Trechos verificados de manuais/fichas
│   └── treino_especialistas_3x.jsonl # Conjunto triplicado (0 vazamentos nas 6 provas)
├── artefatos/                        # Manifesto e pesos publicados em float16
│   ├── conjunto_especialistas_fp16.json
│   └── pesos_publicados/             # 5 arquivos .pt (~69,8 MB cada, presentes no ZIP com pesos)
├── ferramentas/                      # Scripts de preparo, treino, competição e validação
│   ├── competir_agentes.py           # Prova oficial dos 74 roteiros com auditoria de citações
│   ├── verificar_ativacao.py         # Provas suplementares (8/8 e 6/6)
│   ├── avaliar_provas_divergentes.py # Três provas inéditas divergentes (A, B, C — 36 casos)
│   ├── treinar_dialogo.py            # Treinamento/ajuste fino supervisionado dos especialistas
│   ├── preparar_especialistas_v2.py  # Gerador de diálogos balanceados sem vazamento
│   ├── preparar_treino_triplicado.py # Expansão 3x bloqueando todas as 147 falas reservadas
│   ├── validar_catalogo.py           # Auditoria de integridade do catálogo
│   ├── diagnosticar_gpu.py           # Verificação de CUDA e VRAM
│   └── ler_ocr_windows.ps1           # Leitura OCR local via API nativa do Windows
├── testes/                           # Suíte automatizada pytest (76 testes)
└── documentacao/                     # Relatório completo 2026.2 (8 capítulos), fluxogramas e laboratório
```

---

## Como foi feito o treinamento

Todo o treinamento foi realizado localmente em GPU **NVIDIA GeForce RTX 4070 Laptop (8 GiB VRAM)** com PyTorch, sem baixar pesos de LLMs externos:

1. **Pré-treino e base conversacional do zero:** treinamento do tokenizador BPE próprio e do `TransformerCausal` (`dim=512`, `heads=8`, `layers=10`, `ff_dim=2048`, `context=1024`, ~36,5M parâmetros) com AdamW sobre corpora abertos e diálogos em português (Wikipédia, material didático CC-BY, OASST1/2, Pirá, Aya PT) e dados estruturados de ferramentas com referências controladas (`zref`).
2. **Isolamento estrito das provas (zero vazamento):** antes de gerar qualquer exemplo de ajuste dos especialistas, todas as 147 falas das 6 provas oficiais (74 originais + 8 ativação + 6 suplementar + 36 divergentes A/B/C) foram reservadas e bloqueadas automaticamente por normalização de texto (`vazamentos_6_provas = 0`).
3. **Especialização por domínio e incorporação de fontes de reparo:** treinamento independente dos 5 especialistas descongelando os 8 blocos finais (`--unfreeze-layers 8`) com `CosineAnnealingLR`, combinando diálogos verificados de ferramentas, lacunas explícitas de catálogo e sintomas derivados de bases públicas de reparo (Open Repair Alliance, CompCat, FACTO, Backblaze e guias Dell).
4. **Expansão 3x e compactação `float16`:** após atingir **74/74** no conjunto de especialistas (`v12`), o volume de treino foi triplicado (`dados/treino_especialistas_3x.jsonl`, 4.767 pares; `dados/treino_catalogo_rich_3x.jsonl`, 1.944 pares), o especialista `conversa` foi ampliado para saudações variadas, apresentação do assistente e redirecionamento fora do escopo, e os 5 checkpoints finais foram exportados em `float16` (~69,8 MB cada) sem perda de pontuação.

### Resultados medidos (100% geração neural, sem texto reaproveitado do agente)

| Avaliação | Conjunto `conjunto_especialistas_fp16.json` | Observações |
| :--- | :---: | :--- |
| **Competição oficial (74 roteiros)** | **74 / 74** (2.030 / 2.030 pts) | 0 problemas de citação, 0 turnos vazios |
| **Prova de ativação** | **8 / 8** | 100% de aprovação |
| **Prova suplementar (conversas novas)** | **6 / 6** | 100% de aprovação |
| **Prova divergente A** (coloquial / segurança / encaixe) | **11 / 12** | Casos inéditos bloqueados do treino |
| **Prova divergente B** (catálogo / SKUs / lacunas) | **10 / 12** | Casos inéditos bloqueados do treino |
| **Prova divergente C** (compras / varejo / triagem) | **12 / 12** | Casos inéditos bloqueados do treino |
| **Leitor neural de atributos** (`leitor_atributos.pt`) | **90 / 90** | Atributo explícito com produto conhecido |
| **Suíte automatizada (`pytest`)** | **90 / 90** | Inclui testes do chat, contexto, ofertas, estoques e feedback |

---

## Pesquisa, ofertas no carrinho e avaliação

- **Pesquisa técnica.** O chat consulta primeiro a documentação oficial cadastrada para a variante. Um valor só complementa a ficha quando a página ou o PDF identifica a peça e sustenta o atributo. Quando duas fontes oficiais divergem, a resposta mostra os links sem escolher um valor. Páginas gerais entram como referências de conferência. Consultas técnicas usam cache de até sete dias e o complemento de catálogo tem prazo total de cinco segundos.
- **Carrinho.** Em **Buscar nas lojas**, escolha a categoria e, se quiser, informe marca, modelo ou código. O painel traz anúncios reais com preço e estoque verificados. **Catálogo técnico** reúne as fichas. Use **Atualizar ofertas** para conferir as peças já adicionadas. O subtotal usa as ofertas com confirmação recente (até 30 minutos e dentro da validade publicada pela loja). Quando a foto falha, o cartão mantém um ícone da categoria.
- **Desempenho.** As etapas da resposta exibem os tempos de interpretação, inferência e consultas. `GET /api/metrics` retorna p50, p95 e número de amostras dos últimos 2.000 turnos. “Frio” no modelo próprio marca a primeira inferência de cada especialista desde a inicialização. No Ollama o perfil é estimado pela duração de carregamento informada pelo serviço.
- **Ollama.** O modelo preferido é `qwen3.5:4b-q4_K_M`. A inicialização local pré-carrega o modelo em segundo plano. A interpretação usa JSON, considera os pedidos recentes do mesmo caso e tem uma espera de quatro segundos. Saudações e outras respostas verificáveis seguem diretamente pelo agente local.
- **Feedback.** 👍 registra a avaliação. 👎 preserva o turno marcado para revisão. Use `ferramentas/revisar_feedback.py` para listar pendências e `--aprovar N --resposta "..." --evidencia "..." --dominio conversa` para registrar uma correção verificável. `ferramentas/ciclo_autoaperfeicoamento.py --dominio conversa` filtra por domínio, exclui falas das provas e avalia o candidato antes de atualizar pesos.

Para repetir a bateria do chat em um banco temporário, com ofertas simuladas e os modelos locais:

```powershell
$env:PCLOCK_MODO = "proprio"
.\.venv\Scripts\python.exe -X utf8 ferramentas\avaliar_chat_hardware.py --saida artefatos\avaliacao_hardware.json
.\.venv\Scripts\python.exe -m pytest -q
```

## Como instalar e executar no seu computador

### Pré-requisitos
- Para usar o Qwen em qualquer forma de execução local, [instale o Ollama e baixe o modelo](#início-rápido-no-windows).
- **Python 3.10+** (testado em Python 3.12 / 3.14 no Windows 11).
- Em um ambiente virtual que já existia, atualize as dependências com `.\.venv\Scripts\python.exe -m pip install -r requisitos.txt` para habilitar a leitura dos PDFs oficiais.
- Opcional: GPU NVIDIA com CUDA para respostas mais rápidas (funciona normalmente em CPU caso não haja GPU).

### Execução em 1 clique (Windows — mais fácil!)

Se você baixou `PClock_Holmes_GitHub_Pronto_Para_Rodar.zip` (ou clonou o repositório com Git LFS), **os pesos dos especialistas próprios já vêm prontos**. Para usar o Qwen, baixe-o pelo Ollama como descrito no [início rápido](#início-rápido-no-windows).
1. Extraia a pasta do projeto.
2. Dê dois cliques em **`iniciar_pclock.bat`**.
3. Na primeira vez ele cria o `.venv`, instala `requisitos.txt`, carrega os **5 especialistas neurais + leitor de atributos + classificador de intenções + CNN de visão** e abre automaticamente `http://127.0.0.1:5000` no navegador!

### Passo a passo manual (Windows / PowerShell)

1. **Extraia o pacote `.zip`** (use `PClock_Holmes_GitHub_Com_Pesos.zip` para já ter os 5 especialistas treinados prontos para uso) e abra o PowerShell dentro da pasta do projeto.
2. **Crie e ative o ambiente virtual:**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
3. **Instale as dependências:**
   ```powershell
   pip install -r requisitos.txt
   ```
   *(Se tiver placa NVIDIA e quiser CUDA, instale o PyTorch com suporte CUDA via `https://pytorch.org/get-started/locally/`.)*
4. **Inicie o servidor local:**
   ```powershell
   .\.venv\Scripts\python.exe servidor.py
   ```
   > **Importante:** certifique-se de que não há outro terminal antigo rodando na porta `5000`.
5. **Abra no navegador:** `http://127.0.0.1:5000`
   - Para confirmar que os 5 especialistas estão ativos, abra `http://127.0.0.1:5000/api/status`.
   - Para desativar temporariamente o conjunto neural (usando apenas o motor de regras): `$env:PCLOCK_NEURAL="0"; .\.venv\Scripts\python.exe servidor.py`.

### Executar com Docker ou subir no Hugging Face Spaces

O projeto já inclui `Dockerfile` e `.dockerignore` prontos para rodar no **Hugging Face Spaces** (porta `7860`, usuário `user` UID 1000 e Tesseract OCR em português/inglês para Linux) ou no Docker local:

```powershell
docker build -t pclock-holmes .
docker run -p 7860:7860 pclock-holmes
# Acesse http://127.0.0.1:7860
```

Para subir no **Hugging Face Spaces**: crie um Space com **SDK = Docker**, envie os arquivos do repositório (com Git LFS para os `.pt`) e o Space construirá e publicará automaticamente em `https://huggingface.co/spaces/SEU_USUARIO/SEU_SPACE`.

---

## Como rodar testes e auditorias

```powershell
# Suíte completa de testes unitários e de integração (66 testes)
.\.venv\Scripts\python.exe -m pytest -q

# Auditoria de integridade do catálogo
.\.venv\Scripts\python.exe ferramentas\validar_catalogo.py

# Reproduzir a competição oficial de 74 roteiros (requer os pesos em artefatos/pesos_publicados/)
.\.venv\Scripts\python.exe -X utf8 ferramentas\competir_agentes.py --expert-manifest artefatos\conjunto_especialistas_fp16.json --max-new-tokens 256

# Reproduzir provas divergentes inéditas (36 casos — A, B e C)
.\.venv\Scripts\python.exe -X utf8 ferramentas\avaliar_provas_divergentes.py --expert-manifest artefatos\conjunto_especialistas_fp16.json
```

---

## Como retreinar e aperfeiçoar a IA localmente

1. **Conferir GPU (CUDA):** `.\.venv\Scripts\python.exe ferramentas\diagnosticar_gpu.py`
2. **Exportar avaliações humanas (👍/👎) e falhas coletadas:** `.\.venv\Scripts\python.exe ferramentas\exportar_feedback_humano.py`
3. **Regenerar base triplicada sem vazamento (0 vazamentos nas 6 provas):** `.\.venv\Scripts\python.exe -X utf8 ferramentas\preparar_treino_triplicado.py`
4. **Treinar um especialista do Transformer (`conversa`, `compras`, `diagnostico`, `encaixe` ou `catalogo`):**
   ```powershell
   .\.venv\Scripts\python.exe -X utf8 ferramentas\treinar_dialogo.py --free-dialogue --tool-context --expanded-tools --value-references --atomic-actions --typed-actions --plan-last --expert conversa --dados-especialista dados\treino_especialistas_3x.jsonl --base artefatos\runs\human_dialogue_20261206_120949\best.pt --steps 2000 --unfreeze-layers 8 --lr 0.00012 --batch-size 4 --context 1024
   ```
5. **Rodar o ciclo automático com DPO + Portão de Qualidade (só promove se mantiver 74/74 + 8/8 + 6/6):**
   ```powershell
   .\.venv\Scripts\python.exe -X utf8 ferramentas\ciclo_autoaperfeicoamento.py --dominio conversa --forcar --passos-dpo 40
   ```
6. **Retreinar modelos auxiliares:**
   - Classificador de intenções: `.\.venv\Scripts\python.exe -X utf8 ferramentas\treinar_classificador_intencoes.py`
   - CNN de visão computacional: `.\.venv\Scripts\python.exe -X utf8 ferramentas\treinar_visao_hardware.py`

---

## Como manter os modelos treinados no GitHub

Os 5 especialistas em `artefatos/pesos_publicados/*.pt` foram convertidos para **`float16`** (~69,8 MB cada, ~349 MB no total) para respeitar o limite rígido de 100 MB por arquivo do GitHub.

A forma mais limpa e recomendada de subir os pesos ao GitHub é usando **Git LFS** (evita inflar o histórico do repositório):

```powershell
git init
git lfs install
git lfs track "artefatos/pesos_publicados/*.pt"
git lfs track "nucleo/leitor_atributos.pt"
git add .gitattributes .
git commit -m "Versão completa do PClock Holmes em português com 5 especialistas neurais fp16"
git branch -M main
git remote add origin https://github.com/SEU_USUARIO/SEU_REPOSITORIO.git
git push -u origin main
```

Alternativamente, você pode publicar o código leve (`PClock_Holmes_GitHub.zip`) no repositório principal e anexar `artefatos/pesos_publicados/*.pt` em **GitHub Releases** (que aceita arquivos de até 2 GB gratuitamente).

---

## Limitações conhecidas

- **Escopo especializado:** o modelo de 36,5M parâmetros foi treinado do zero especificamente para hardware, compras verificadas e diagnóstico; perguntas fora desse domínio são redirecionadas educadamente de volta ao tema.
- **Visão/OCR:** o chat recebe apenas texto. As ferramentas experimentais de visão e OCR continuam disponíveis para testes offline com etiquetas e códigos de erro. Digite ou cole o código, o modelo ou a descrição do sintoma no chat.
- **Provas divergentes:** o conjunto atingiu 31/36 nas três provas inéditas divergentes (11/12, 10/12 e 10/12); o uso em produção conta com a camada de auditoria de fatos/fontes e respaldo verificável para garantir que nenhuma ficha ou URL seja inventada.
