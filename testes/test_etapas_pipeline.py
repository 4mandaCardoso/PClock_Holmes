"""Provas inéditas separadas por etapa: recuperação/contexto, seleção de atributo e geração."""

from pathlib import Path
import sys

from nucleo.agente import Agente
from nucleo.contexto_resposta import (
    mapear_valores_para_referencias,
    montar_contexto_da_resposta,
)


def test_etapa_recuperacao_item_com_verificacao_pendente_sem_vazar_numero():
    agent = Agente()
    state = {'cart': [], 'messages': []}
    prompt = 'A ficha oficial confirma quantos watts a fonte RM750e entrega?'
    action = agent.escolher_acao(prompt, state)
    answer, cards = agent.executar_acao(action, state, prompt)

    context = montar_contexto_da_resposta(agent, prompt, action, state, cards)
    mapped, _ = mapear_valores_para_referencias(context, atomic_actions=True, typed_actions=True)

    assert 'RM750e' in context
    assert 'verificação: pendente' in context
    assert 'potência nominal: sem dado' in context
    assert '750 W' not in context
    assert 'corsair.com' in context
    assert mapped.startswith('Ação: zaction_catalog_facts_lacuna')
    assert answer not in context


def test_etapa_recuperacao_pico_2_w_nao_vira_watts_nem_duplica_flash():
    agent = Agente()
    state = {'cart': [], 'messages': []}
    prompt = 'Compare a memória flash do Raspberry Pi Pico 2 com a do Pico 2 W'
    action = agent.escolher_acao(prompt, state)
    _, cards = agent.executar_acao(action, state, prompt)

    context = montar_contexto_da_resposta(agent, prompt, action, state, cards)
    _, values = mapear_valores_para_referencias(context, atomic_actions=True, typed_actions=True)

    assert '2 W' not in values.values()
    assert '4 MB' in values.values()
    assert 'memória flash: sem dado' not in context


def test_etapa_recuperacao_diferenca_calculada_e_comparacao_de_compras():
    agent = Agente()
    state = {'cart': [], 'messages': []}
    prompt = 'Qual a diferença de SRAM entre Arduino UNO R3 e ESP32-S3 na ficha?'
    action = agent.escolher_acao(prompt, state)
    _, cards = agent.executar_acao(action, state, prompt)
    context = montar_contexto_da_resposta(agent, prompt, action, state, cards)
    assert 'diferença de SRAM: 510 KB a mais para ESP32-S3' in context

    buy_state = {'cart': [], 'messages': []}
    first = 'Preciso comprar um notebook de até R$ 4.000'
    act1 = agent.escolher_acao(first, buy_state)
    agent.executar_acao(act1, buy_state, first)
    second = 'Modelo Norte por R$ 3.650; Modelo Sul por R$ 4.300'
    act2 = agent.escolher_acao(second, buy_state)
    _, cards2 = agent.executar_acao(act2, buy_state, second)
    buy_ctx = montar_contexto_da_resposta(agent, second, act2, buy_state, cards2)
    mapped_buy, _ = mapear_valores_para_referencias(buy_ctx, atomic_actions=True, typed_actions=True)

    assert 'sobram R$ 350,00' in buy_ctx
    assert 'ultrapassa o teto em R$ 300,00' in buy_ctx
    assert 'menor preço dentro do teto: Modelo Norte' in buy_ctx
    assert mapped_buy.startswith('Ação: zaction_compare_purchase_ofertas')


def test_etapa_recuperacao_varejo_subtipos_e_loja_solicitada():
    agent = Agente()
    agent.consultar_varejo = lambda *args: ([], [])

    state_cat = {'cart': [], 'messages': []}
    act_cat = agent.escolher_acao('Dá uma olhada na KaBuM pra mim', state_cat)
    _, cards_cat = agent.executar_acao(act_cat, state_cat, 'Dá uma olhada na KaBuM pra mim')
    ctx_cat = montar_contexto_da_resposta(agent, 'Dá uma olhada na KaBuM pra mim', act_cat, state_cat, cards_cat)
    assert 'lojas: KaBuM!' in ctx_cat

    state_off = {'cart': [], 'messages': []}
    act_off = agent.escolher_acao('Busca um notebook nas lojas online agora', state_off)
    _, cards_off = agent.executar_acao(act_off, state_off, 'Busca um notebook nas lojas online agora')
    ctx_off = montar_contexto_da_resposta(agent, 'Busca um notebook nas lojas online agora', act_off, state_off, cards_off)
    mapped_off, _ = mapear_valores_para_referencias(ctx_off, atomic_actions=True, typed_actions=True)
    assert mapped_off.startswith('Ação: zaction_search_retail_offline')


def test_etapa_selecao_de_atributo_multiplo_e_variante_inexistente():
    agent = Agente()
    state = {'cart': [], 'messages': []}
    act_multi = agent.escolher_acao('Qual é o chip e a tela do iPhone 16 padrão?', state)
    assert act_multi['name'] == 'catalog_facts'
    assert set(act_multi['fields']) >= {'chip', 'screen_inches'}

    state_amb = {'cart': [], 'messages': []}
    act_amb = agent.escolher_acao('Qual o chip do iPhone 16e?', state_amb)
    assert act_amb['name'] == 'catalog_disambiguate'


def test_etapa_geracao_bloqueio_6grama_preserva_nomes_repetidos():
    scripts = Path(__file__).resolve().parents[1] / 'ferramentas'
    sys.path.insert(0, str(scripts))
    import torch
    from avaliar_dialogo import gerar_texto
    from nucleo.tokenizador import TokenizadorBPE

    tokenizer = TokenizadorBPE().treinar(['pergunta: resposta: a b c d e'], target_size=32)

    class ModeloDeterministico:
        def __init__(self, sequence):
            self.sequence = sequence
            self.step = 0

        def __call__(self, batch):
            logits = torch.full((1, batch.shape[1], len(tokenizer.vocab)), -10.0)
            target = self.sequence[min(self.step, len(self.sequence) - 1)]
            logits[0, -1, target] = 10.0
            self.step += 1
            return logits

    a, b, c = tokenizer.codificar('a')[0], tokenizer.codificar('b')[0], tokenizer.codificar('c')[0]
    seq = [a, b, c, a, b, c, 2]
    text = gerar_texto(ModeloDeterministico(seq), tokenizer, 'pergunta:', 64, 'cpu',
                       block_repeats=True, max_new_tokens=16)
    assert text == 'abcabc'


def test_retencao_contexto_conversa_natural_e_sintoma_curto():
    agent = Agente()
    state = {'cart': [], 'messages': []}

    a1 = agent.escolher_acao('como vai?', state)
    assert a1['name'] == 'greet'

    a2 = agent.escolher_acao('eu sou o carlos', state)
    assert a2['name'] == 'introduce_user'
    r2, _ = agent.executar_acao(a2, state, 'eu sou o carlos')
    assert 'Carlos' in r2

    a3 = agent.escolher_acao('o que é memória ram?', state)
    agent.executar_acao(a3, state, 'o que é memória ram?')

    a4 = agent.escolher_acao('certeza que é pra isso que serve?', state)
    assert a4['name'] == 'explain_component' and a4['category'] == 'ram'

    a5 = agent.escolher_acao('me dê', state)
    assert a5['name'] == 'suggest_category' and a5['category'] == 'ram'

    a6 = agent.escolher_acao('meu pc parou', state)
    assert a6['name'] == 'diagnose_power'


def test_gerador_neural_fallback_seguro_e_auditoria(tmp_path):
    from nucleo.gerador_neural import GeradorNeuralEspecializado, _auditar_resposta_neural

    gerador = GeradorNeuralEspecializado(manifesto=tmp_path / 'inexistente.json', dispositivo='cpu')
    assert gerador.ativo is False
    assert gerador.status()['neural_ativo'] is False

    ctx_gpu = 'Ação: zaction_compare_gpu_clearance_false; GPU: 310 mm; limite: 290 mm; cabe: False'
    assert _auditar_resposta_neural('310 mm ultrapassam 290 mm. Não cabe.', {'name': 'compare_gpu_clearance'}, ctx_gpu)
    assert not _auditar_resposta_neural('A GPU de 310 mm cabe no limite de 290 mm.', {'name': 'compare_gpu_clearance'}, ctx_gpu)

    ctx_cat = 'Ação: zaction_catalog_facts_confirmado; fonte: https://example.org/ok'
    assert not _auditar_resposta_neural('Fonte: https://example.org/errada', {'name': 'catalog_facts'}, ctx_cat)

