"""Verifica que a competição usa os pesos aprendidos pelo candidato."""

from pathlib import Path
import json

import torch

from nucleo.modelo import TransformerCausal
from nucleo.roteamento_especialistas import DOMINIOS_ESPECIALIZADOS, dominio_da_acao, dominio_do_contexto
from nucleo.tokenizador import TokenizadorBPE


def test_candidate_generates_with_checkpoint_weights(tmp_path, monkeypatch):
    scripts = Path(__file__).resolve().parents[1] / 'ferramentas'
    monkeypatch.syspath_prepend(str(scripts))
    from competir_agentes import candidato

    tokenizer = TokenizadorBPE().treinar(['pergunta: resposta: oi'], target_size=24)
    config = {'dim': 8, 'heads': 2, 'layers': 1, 'context': 64}
    model = TransformerCausal(len(tokenizer.vocab), **config)
    # Zerar os pesos faz o EOS vencer o empate entre os tokens permitidos.
    with torch.no_grad():
        for parameter in model.parameters():
            parameter.zero_()
    path = tmp_path / 'trained.pt'
    torch.save({
        'config': config,
        'model': model.state_dict(),
        'tokenizer': {'vocab': tokenizer.vocab, 'merges': tokenizer.merges},
    }, path)

    assert candidato(path, 'cpu')(['Oi', 'E aí']) == [
        {'prompt': 'Oi', 'answer': '', 'evidence': []},
        {'prompt': 'E aí', 'answer': '', 'evidence': []},
    ]


def test_citation_audit_detects_source_for_wrong_product(monkeypatch):
    scripts = Path(__file__).resolve().parents[1] / 'ferramentas'
    monkeypatch.syspath_prepend(str(scripts))
    from competir_agentes import verificar_problemas_de_citacao

    turn = {
        'evidence': ['Ação: zaction_catalog_facts_confirmado; fonte: https://example.org/one'],
        'answer': 'Fonte: https://example.org/two',
    }
    assert verificar_problemas_de_citacao([turn]) == [{'turn': 1, 'unknown_sources': ['https://example.org/two']}]
    assert verificar_problemas_de_citacao([{**turn, 'answer': 'Fonte: https://example.org/one.'}]) == []


def test_expert_routing_uses_the_same_families_for_training_and_chat():
    for action, family in (
        ('diagnose_symptom_hazard', 'diagnostico'),
        ('compare_gpu_clearance_false', 'encaixe'),
        ('catalog_facts_lacuna', 'catalogo'),
        ('search_retail', 'compras'),
        ('greet', 'conversa'),
    ):
        assert dominio_da_acao(action) == family
        assert dominio_do_contexto('Ação: zaction_' + action + '; referência') == family


def test_expert_ensemble_generates_instead_of_returning_tool_text(tmp_path, monkeypatch):
    scripts = Path(__file__).resolve().parents[1] / 'ferramentas'
    monkeypatch.syspath_prepend(str(scripts))
    from competir_agentes import candidato

    tokenizer = TokenizadorBPE().treinar(['pergunta: resposta: evidência: ação: oi'], target_size=32)
    config = {'dim': 8, 'heads': 2, 'layers': 1, 'context': 64}
    model = TransformerCausal(len(tokenizer.vocab), **config)
    # EOS ganha o empate. Uma saudação do agente atual vazaria como texto não vazio.
    with torch.no_grad():
        for parameter in model.parameters():
            parameter.zero_()
    filenames = {}
    for family in DOMINIOS_ESPECIALIZADOS:
        path = tmp_path / f'{family}.pt'
        torch.save({'config': config, 'model': model.state_dict(),
                    'tokenizer': {'vocab': tokenizer.vocab, 'merges': tokenizer.merges},
                    'dataset_license': 'local_guided_expert', 'expert': family}, path)
        filenames[family] = path.name
    manifest = tmp_path / 'experts.json'
    manifest.write_text(json.dumps(filenames), encoding='utf-8')

    turn = candidato(None, 'cpu', expert_manifest=manifest)(['Oi'])[0]

    assert turn['expert'] == 'conversa'
    assert turn['text'] == ''


def test_grounding_check_compares_conclusion_with_measured_fit(monkeypatch):
    scripts = Path(__file__).resolve().parents[1] / 'ferramentas'
    monkeypatch.syspath_prepend(str(scripts))
    from competir_agentes import verificar_fidelidade_aos_dados

    action = {'name': 'compare_gpu_clearance'}
    context = 'Ação: zaction_compare_gpu_clearance_false; GPU: 294 mm; limite: 288 mm; cabe: False'
    assert verificar_fidelidade_aos_dados('294 mm excedem 288 mm. Não cabe.', action, context)[1]
    assert not verificar_fidelidade_aos_dados('A GPU de 294 mm cabe no limite de 288 mm.', action, context)[1]
