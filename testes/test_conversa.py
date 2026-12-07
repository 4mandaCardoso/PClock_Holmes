"""Exercita respostas do agente e persistência dos cartões por conversa."""
from nucleo.agente import Agente


def ask(agent, text, state=None):
    state = state or {'cart': [], 'selected_id': None}
    return agent.executar_acao(agent.escolher_acao(text, state), state, text)


def test_answers_match_hardware_topic():
    agent = Agente()
    assert 'processador' in ask(agent, 'O que é CPU?')[0].lower()
    assert 'gabinete' in ask(agent, 'Para que serve o gabinete?')[0].lower()
    assert 'tomada' in ask(agent, 'Meu PC não liga')[0].lower()
    assert 'orçamento' in ask(agent, 'Monte meu setup')[0].lower()


def test_cpu_suggestions_and_retired_laptop_warning():
    agent = Agente()
    answer, cards = ask(agent, 'Quais processadores você recomenda?')
    assert len(cards) >= 2 and all(card['kind'] == 'cpu' for card in cards)
    assert 'preços' in answer.lower()
    answer, cards = ask(agent, 'Qual notebook comprar?')
    assert len(cards) >= 2 and all(card['kind'] == 'laptop' for card in cards)
    assert all(card.get('status') != 'retirado de linha' for card in cards)
    assert 'disponibilidade' in answer.lower()


def test_programas_is_not_misread_as_ram():
    agent = Agente()
    action = agent.escolher_acao('Qual fonte usar para programas?', {'cart': [], 'selected_id': None})
    assert action['name'] == 'suggest_category'
    assert action['category'] == 'psu'


def test_explicit_gpu_clearance_compares_units_and_respects_boundary():
    agent = Agente()
    answer, _ = ask(agent, 'Uma GPU de 320 mm cabe em um gabinete com limite de 300 mm?')
    assert 'não cabe' in answer.lower()
    assert '320 mm' in answer and '300 mm' in answer
    answer, _ = ask(agent, 'No gabinete com limite de 32 cm, cabe uma placa de vídeo de 320 mm?')
    assert 'cabem' in answer.lower()
    assert 'radiador' in answer.lower()


def test_clearance_does_not_guess_unlabelled_or_multiple_dimensions():
    from nucleo.agente import extrair_medidas_de_encaixe

    assert extrair_medidas_de_encaixe('GPU 320 e gabinete 300') is None
    assert extrair_medidas_de_encaixe('GPU 320 mm x 120 mm e gabinete 350 mm') is None
    assert extrair_medidas_de_encaixe('GPU 320 mm e gabinete com 350 mm') is None
