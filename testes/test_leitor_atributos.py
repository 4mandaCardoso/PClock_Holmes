"""Verifica a leitura de fichas pelo caminho normal do agente."""

import pytest

from nucleo.agente import Agente
from nucleo.modelo_atributos import identificar_grupo_pela_pista, ler_campo_verificado


@pytest.mark.parametrize(('question', 'field', 'expected'), [
    ('Qual a medida do display do iPhone 16?', 'screen_inches', '6,1 polegadas'),
    ('O Ryzen 5 7600 tem quantos processadores lógicos?', 'threads', '12'),
    ('Quanto de memória gráfica há na DUAL-RTX4070-O12G?', 'vram_gb', '12 GB'),
    ('O Raspberry Pi Pico 2 W tem conexão wireless?', 'wireless', 'Bluetooth'),
    ('Qual o encaixe da CPU Ryzen 5 7600?', 'socket', 'AM5'),
])
def test_reads_verified_field_in_normal_chat(question, field, expected):
    agent = Agente()
    state = {}
    action = agent.escolher_acao(question, state)

    assert action['name'] == 'catalog_facts'
    assert action['fields'] == [field]
    answer, _ = agent.executar_acao(action, state, question)
    assert expected.casefold() in answer.casefold()
    assert 'https://' in answer


def test_reader_rejects_ambiguity_unverified_product_and_other_intents():
    assert identificar_grupo_pela_pista('Quero memória gráfica e largura da tela.') is None
    agent = Agente()
    product = agent.encontrar_modelos_no_catalogo('iPhone 16')[0]
    assert ler_campo_verificado('Quanto custa o iPhone 16? Não quero o tamanho do display.', product) is None
    assert ler_campo_verificado('Tem Bluetooth?', {**product, 'verification': 'source_to_recheck'}) is None
    assert ler_campo_verificado('Quantas threads?', product) is None
