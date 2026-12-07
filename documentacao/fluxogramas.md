# Fluxogramas

## Agente com estado

```mermaid
flowchart LR
U[Pergunta] --> S[Estado: carrinho e item selecionado]
S --> A[Ação estruturada] --> V{IDs válidos?}
V -- não --> C[Pedir esclarecimento]
V -- sim --> T[Regra, catálogo ou BM25] --> F[Fatos com fonte] --> R[Resposta]
```

## DFS com poda

```mermaid
flowchart TD
I[Próxima categoria] --> X[Acrescentar candidato] --> K{Viola restrição?}
K -- sim --> P[Podar e registrar motivo]
K -- não --> N{Fim?}
N -- não --> I
N -- sim --> O[Guardar solução]
```

## Treinamento

```mermaid
flowchart LR
D[Exemplos de treino] --> B[BPE] --> E[IDs] --> M[Transformer causal aleatório] --> L[Cross entropy] --> G[Backward + AdamW] --> K[Checkpoint e métricas]
```
