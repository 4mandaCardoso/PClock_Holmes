"""Verifica a fronteira entre dados de ferramenta e texto de resposta."""

from nucleo.agente import Agente
from nucleo.contexto_resposta import (
    codificar_referencias_de_valores, restaurar_valores_referenciados, mapear_valores_para_referencias, montar_contexto_da_resposta,
)


def test_context_supplies_measurements_without_chat_answer():
    agent = Agente()
    state = {}
    question = 'A GPU mede 27 cm e o gabinete aceita no máximo 255 mm. Cabe?'
    action = agent.escolher_acao(question, state)
    answer, cards = agent.executar_acao(action, state, question)

    context = montar_contexto_da_resposta(agent, question, action, state, cards)

    assert 'GPU: 270 mm' in context
    assert 'limite: 255 mm' in context
    assert 'cabe: False' in context
    assert answer not in context


def test_references_decode_exact_measurements_and_reject_unknown_values():
    context, values = mapear_valores_para_referencias('GPU: 294 mm; limite: 288 mm; cabe: False')
    response = 'Os 294 mm ultrapassam os 288 mm.'
    encoded = codificar_referencias_de_valores(response, values)

    assert 'zref0 = 294 mm' in context
    assert encoded == 'Os zref0 ultrapassam os zref1.'
    assert restaurar_valores_referenciados(encoded, values, strict=True) == response
    assert restaurar_valores_referenciados('A GPU tem zref9.', values) == ''
    assert restaurar_valores_referenciados('A GPU mede 290 mm.', values, strict=True) == ''
    assert restaurar_valores_referenciados('Cabe: zref0, mas o limite é zreço.', values,
                                        strict=True, require_all=True) == ''


def test_typed_actions_distinguish_safety_diagnosis_from_other_symptoms():
    common, _ = mapear_valores_para_referencias('Ação: diagnose_symptom; kind: post',
                                 atomic_actions=True, typed_actions=True)
    hazardous, _ = mapear_valores_para_referencias('Ação: diagnose_symptom; kind: hazard',
                                    atomic_actions=True, typed_actions=True)
    missing, _ = mapear_valores_para_referencias('Ação: catalog_facts; memória flash: sem dado',
                                  atomic_actions=True, typed_actions=True)

    assert common.startswith('Ação: zaction_diagnose_symptom_post')
    assert hazardous.startswith('Ação: zaction_diagnose_symptom_hazard')
    assert missing.startswith('Ação: zaction_catalog_facts_lacuna')


def test_catalog_references_preserve_text_and_source():
    source = 'https://support.example.org/Specs/S3'
    evidence = f'Ação: catalog_facts; modelo: Controlador (R3); chip: Modelo A18; fonte: {source}'
    _, values = mapear_valores_para_referencias(evidence, rich_catalog=True)
    answer = f'O Controlador usa Modelo A18. Fonte: {source}'
    encoded = codificar_referencias_de_valores(answer, values, rich_catalog=True)

    assert 'Modelo A18' not in encoded and 'https://' not in encoded
    assert restaurar_valores_referenciados(encoded, values) == answer


def test_context_preserves_unknown_fields_and_official_source():
    agent = Agente()
    state = {}
    question = 'Qual a memória flash do ESP32-S3?'
    action = agent.escolher_acao(question, state)
    answer, cards = agent.executar_acao(action, state, question)

    context = montar_contexto_da_resposta(agent, question, action, state, cards)

    assert 'memória flash: sem dado' in context
    assert 'espressif.com' in context
    assert answer not in context
