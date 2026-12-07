# Guia didático de treinamento

1. **Ambiente.** Entrada: `requirements.txt`. Rode os comandos do README. `scripts/diagnose_gpu.py` mostra `nvidia-smi`, `torch.cuda.is_available()` e VRAM. Saída: diagnóstico JSON. Se CUDA for falso, use o perfil CPU ou instale uma build PyTorch CUDA compatível.
2. **Dados.** Os exemplos antigos foram criados por assistente de IA e não podem compor o corpus principal, mesmo revisados. Consulte `docs/revisao_exemplos.md` para a revisão e prepare exemplos escritos pela usuária ou derivados de fontes adequadamente licenciadas. O treino e a avaliação rejeitam origens não autorizadas.
3. **Partições.** O gerador divide por `group_id`, nunca separa variações de uma conversa entre treino/validação/teste.
4. **Tokenizador.** `train.py` ajusta BPE somente nos textos de treino e grava `artifacts/tokenizer.json`. Veja a frase e IDs com `scripts/tokenize_demo.py`.
5. **Pesos aleatórios.** `--steps 1` cria embeddings, posições e blocos. `train.py` mostra parâmetros, perda e norma de gradiente. Tensores: entrada `[lote, contexto]`, logits `[lote, contexto, vocabulário]`.
6. **Próximo token.** A entrada é deslocada contra o alvo; entropia cruzada mede o próximo token, `backward()` calcula gradientes e AdamW atualiza pesos.
7. **Estágios.** O corpus técnico licenciado e os exemplos anotados revisados precisam ser preparados. O treinamento em dois estágios ainda não está implementado.
8. **Checkpoint.** Após revisão e treinamento, a saída prevista é `artifacts/checkpoints/minimo.pt`. `--resume` carrega pesos, otimizador, tokenizador e estado aleatório, e confere hash e configuração. A retomada ainda precisa ser testada com dados aprovados. O checkpoint `artifacts/smoke_checkpoint.pt` é apenas do teste numérico e não é usado pelo chat.
9. **Avaliação.** `evaluate.py` calcula TF-IDF + regressão logística com exemplos revisados e, se existir checkpoint do mesmo dataset, compara o Transformer por pontuação entre ações permitidas. Ainda não há uma execução em dados revisados; fidelidade aos fatos e referência a itens não são medidas por esse relatório.
10. **Demonstração.** `python app.py`; atualmente o chat usa regras, ainda não carrega o checkpoint.

Perfis: `cpu-minimo` = 2 blocos, dim 96, 4 cabeças, contexto 64; `gpu-inicial` = 4 blocos, dim 256, 4 cabeças, contexto 256. O script atual usa lote 1. O teste técnico `.\.venv\Scripts\python.exe scripts\smoke_gpu.py` usa IDs numéricos e registra `artifacts/smoke_gpu.json`; não mede qualidade de respostas.
