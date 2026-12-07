# Revisão dos exemplos antes do treino

O arquivo `data/training_examples.jsonl` contém exemplos criados durante o desenvolvimento por um assistente de IA. Eles estão identificados incorretamente no campo antigo `origin` como `authorial_deterministic`; sua origem real é geração por assistente. Eles servem apenas como referência de interface e **não estão autorizados para o treinamento principal**, mesmo que sejam revisados, pois a solicitação original exclui exemplos gerados por outra IA.

Os cinco modelos atuais são:

| Pergunta | Intenção proposta |
|---|---|
| o que é RAM? | explain_ram |
| mostre o manual da placa | retrieve_manual |
| ela cabe no gabinete? | compatibility |
| adicione ela ao carrinho | add_cart |
| tem oferta na loja? | offers |

Existem variações mínimas de pontuação e “por favor”. Essa coleção é repetitiva e insuficiente para avaliação de generalização. Ela **não demonstra ainda** o contexto de conversas, IDs, casos ambíguos, respostas fundamentadas nem capacidade de uso real. Não se recomenda liberá-la como corpus final apenas por aprovar as frases.

Você pode revisá-los para avaliar os rótulos e orientar novos cenários próprios. Para o treino, prepare perguntas e cenários escritos por você ou obtidos de fonte com licença apropriada e comprovada; variações determinísticas podem partir dos seus cenários. Use respectivamente `origin` igual a `user_authored`, `synthetic_user_scenarios` ou `licensed_source`, e registre `review_status` e a origem/licença. Preserve o `group_id` e o `split`. Textos iguais em partições distintas serão rejeitados, pois representariam vazamento. Não basta renomear a origem dos exemplos gerados por IA.

O teste em `scripts/smoke_gpu.py` usa somente IDs numéricos artificiais e salva um checkpoint técnico separado, que não é usado pelo chat nem constitui treinamento do modelo principal.
