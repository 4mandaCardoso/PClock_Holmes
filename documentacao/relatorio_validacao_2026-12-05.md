# Primeira validação de campos

Consulta em 05/12/2026. Registros por campo estão em `data/evidence.json`. Os itens no catálogo continuam com status global `source_to_recheck`: a ficha de alguns campos não valida todos os campos, nem a combinação inteira.

* Intel i5-14600K: tabela oficial confirma socket LGA1700 e suporte DDR4/DDR5 para o modelo. O antigo endereço com identificador 236789 redirecionava para i7-14700KF e foi corrigido. O código da embalagem ainda precisa de confirmação.
* ASUS PRIME B760M-A WIFI D4: ficha oficial confirma socket LGA1700 e DDR4. O processador exato, versão mínima e versão instalada da BIOS continuam pendentes de verificação na lista oficial de CPUs suportadas.
* Kingston KF432C16BB/16: ficha oficial página 1 confirma 16 GB e DDR4. Isso não demonstra inclusão desse módulo em uma lista de compatibilidade específica.
* Gabinete Q300L V2: a página de especificações não foi acessível na consulta. O limite de GPU de 360 mm foi removido por falta de comprovação; a regra retorna informação insuficiente.
* A referência anterior a uma página de manual para o gabinete não era comprovada e foi retirada. A ficha web ASUS não é um manual paginado.
* Nenhum preço real foi confirmado. As integrações de loja e benchmarks permanecem pendentes.

## Próximos passos

Validar uma GPU de variante física exata e um gabinete com limites oficiais; conferir compatibilidade CPU/BIOS no suporte ASUS; obter trechos paginados do manual; importar amostra Blender; então montar o fluxo de recomendação e avaliar. Os dados extraídos de fichas não foram adicionados automaticamente ao corpus de treino.
