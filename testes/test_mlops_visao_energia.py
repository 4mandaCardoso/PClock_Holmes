"""Testes de calculadora de Watts/gargalo, comparador de projetos, visão CNN, intenções e MLOps."""

import sys
from pathlib import Path

import pytest
import torch

import nucleo.banco as banco
import servidor
from nucleo.classificador_intencoes import ClassificadorIntencoes, prever_intencao_neural
from nucleo.coleta_aprendizado import registrar_caso_aprendizado
from nucleo.projetos_carrinho import calcular_consumo_e_gargalo
from nucleo.visao_hardware import CLASSES_VISAO, ClassificadorVisaoHardware


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(banco, 'DB', tmp_path / 'mlops.sqlite3')
    with servidor.app.test_client() as c:
        yield c


def test_calculadora_watts_e_gargalo_no_carrinho():
    itens_ok = [
        {'kind': 'cpu', 'model': 'AMD Ryzen 5 5600'},
        {'kind': 'gpu', 'model': 'NVIDIA GeForce RTX 4060 8GB'},
        {'kind': 'motherboard', 'model': 'ASUS B550M'},
        {'kind': 'ram', 'model': '16GB DDR4'},
        {'kind': 'ssd', 'model': 'NVMe 1TB'},
        {'kind': 'psu', 'model': 'Fonte 650W 80 Plus'},
    ]
    res = calcular_consumo_e_gargalo(itens_ok)
    assert res is not None
    assert res['consumo_w'] > 200
    assert res['fonte_w'] == 650
    assert res['status'] == 'ok'
    assert 'Equilíbrio saudável' in res['gargalo']

    itens_fraca = [
        {'kind': 'cpu', 'model': 'Intel Core i3'},
        {'kind': 'gpu', 'model': 'NVIDIA GeForce RTX 4090 24GB'},
        {'kind': 'psu', 'model': 'Fonte 400W'},
    ]
    res2 = calcular_consumo_e_gargalo(itens_fraca)
    assert res2['status'] == 'erro'
    assert 'gargalo de processador' in res2['gargalo'].lower()


def test_comparador_lado_a_lado_de_projetos(client):
    cid = client.post('/api/cases').json['id']
    client.post('/api/cart/mode', json={'conversation': cid, 'mode': 'montar_pc', 'name': 'PC Gamer'})
    client.post('/api/cart/projects', json={'conversation': cid, 'name': 'Notebook Estudos', 'mode': 'notebook'})
    res = client.post('/api/cart/compare', json={'conversation': cid}).json
    assert res['ok'] is True
    comp = res['comparison']
    assert comp['projeto_a']['nome'] == 'PC Gamer'
    assert comp['projeto_b']['nome'] == 'Notebook Estudos'
    assert len(comp['chart']['barras']) == 2


def test_coleta_aprendizado_e_filtro_zero_vazamento(tmp_path):
    fila = tmp_path / 'fila.jsonl'
    assert registrar_caso_aprendizado(
        prompt='Pergunta nova de teste de hardware',
        acao='greet',
        dominio='conversa',
        resposta_aprovada='Resposta verificada segura.',
        resposta_rejeitada='Resposta degenerada.',
        evidencia='Ação: zaction_greet',
        destino=fila,
    ) is True
    # Tenta gravar uma fala reservada literal das 6 provas e garante que o filtro bloqueia
    registrar_caso_aprendizado(
        prompt='Olá, tudo bem?',
        acao='greet',
        dominio='conversa',
        resposta_aprovada='Oi!',
        destino=fila,
    )
    ferramentas = Path(__file__).resolve().parents[1] / 'ferramentas'
    sys.path.insert(0, str(ferramentas))
    from ciclo_autoaperfeicoamento import filtrar_fila_segura
    validos, bloqueados = filtrar_fila_segura(fila)
    assert len(validos) == 1
    assert bloqueados == 1


def test_classificador_neural_de_intencoes_e_visao_cnn():
    acao, conf = prever_intencao_neural('queria montar uma máquina nova do zero', limiar=0.5)
    assert conf > 0.0
    assert isinstance(ClassificadorIntencoes(4), torch.nn.Module)

    cnn = ClassificadorVisaoHardware(len(CLASSES_VISAO)).eval()
    saida = cnn(torch.zeros(1, 3, 64, 64))
    assert saida.shape == (1, len(CLASSES_VISAO))


def test_exclusao_chats_em_massa_historico_precos_e_catalogo_gpus(client):
    c1 = client.post('/api/cases').json['id']
    c2 = client.post('/api/cases').json['id']
    c3 = client.post('/api/cases').json['id']
    res = client.post('/api/cases/bulk_delete', json={'ids': [c1, c2]}).json
    assert res['ok'] is True and res['deleted'] == 2
    assert len(client.get('/api/cases').json) == 1
    res_all = client.post('/api/cases/bulk_delete', json={'all': True}).json
    assert res_all['deleted'] == 1
    assert client.get('/api/cases').json == []

    t1 = banco.registrar_preco_observado('retail-gpu-1', 'KaBuM!', 'RTX 5070', 4500.0)
    assert t1['direcao'] == 'primeira'
    t2 = banco.registrar_preco_observado('retail-gpu-1', 'KaBuM!', 'RTX 5070', 4200.0)
    assert t2['direcao'] == 'caiu' and t2['variacao_brl'] == -300.0
    hist = client.get('/api/prices/retail-gpu-1').json['history']
    assert len(hist) == 2

    catalogo = client.get('/api/catalog').json
    gpus = [p for p in catalogo if p['kind'] == 'gpu']
    fabricantes = {p['manufacturer'] for p in gpus}
    assert len(gpus) >= 20
    assert {'NVIDIA', 'AMD', 'Intel'} <= fabricantes


def test_interpretador_estruturado_valida_schema_e_recusa_texto_livre():
    from nucleo.interpretador_estruturado import (
        interpretador_ativo,
        validar_e_converter_json,
    )
    assert interpretador_ativo() is False
    # Rejeita ações fora do schema ou texto livre
    assert validar_e_converter_json({'acao': 'gerar_texto_livre', 'resposta': 'qualquer coisa'}) is None
    assert validar_e_converter_json({'acao': 'clarify'}) is None

    # Aceita JSON estruturado válido para GPU por desempenho
    acao_gpu = validar_e_converter_json({
        'acao': 'suggest_gpu',
        'categoria': 'gpu',
        'criterio': 'desempenho',
        'marca': 'rtx',
    })
    assert acao_gpu == {
        'name': 'suggest_gpu',
        'criterio': 'desempenho',
        'marca': 'rtx',
        'via_interpretador_estruturado': True,
    }

    # Aceita JSON estruturado válido para planejamento de setup
    acao_meta = validar_e_converter_json({
        'acao': 'describe_goal',
        'orcamento_brl': 4800,
        'uso': 'jogos',
        'resolucao': '1440p',
        'inclui_monitor': False,
    })
    assert acao_meta['name'] == 'describe_goal'
    assert acao_meta['details'] == {
        'budget_brl': '4800',
        'usage_goal': 'jogos',
        'resolution': '1440p',
        'includes_monitor': False,
    }


def test_auditoria_saida_ollama_protege_urls_e_seguranca():
    from nucleo.motor_ollama import auditar_saida_ollama
    # Rejeita URL inventada
    assert auditar_saida_ollama(
        'Veja em https://site-inventado.example/gpu',
        'Ficha: https://www.nvidia.com/rtx',
        {'name': 'catalog_facts'},
        {},
    ) is None
    # Anexa fonte oficial se omitida
    ok = auditar_saida_ollama(
        'A placa possui 12 GB de VRAM segundo a ficha oficial.',
        'VRAM: 12 GB. Fonte: https://www.nvidia.com/rtx',
        {'name': 'catalog_facts'},
        {},
    )
    assert ok is not None and 'https://www.nvidia.com/rtx' in ok
    # Bloqueia conselho perigoso em risco elétrico
    assert auditar_saida_ollama(
        'Pode ligar de novo para testar a fonte.',
        'Interrompa o uso e desconecte.',
        {'name': 'diagnose_symptom', 'kind': 'hazard'},
        {},
    ) is None


def test_busca_online_automatica_em_lacuna_do_catalogo(client, monkeypatch):
    monkeypatch.setenv('PCLOCK_PESQUISA_WEB_AUTO', '1')
    monkeypatch.setattr(servidor, 'consultar_ficha', lambda *a, **k: {'fatos': {}, 'conflitos': []})
    monkeypatch.setattr(
        servidor.agente,
        'pesquisar_web',
        lambda termo, timeout=5: {
            'titulo': 'GeForce RTX 5090',
            'resumo': 'Placa topo de linha Blackwell com 32 GB GDDR7.',
            'url': 'https://en.wikipedia.org/wiki/GeForce_50_series',
        },
    )
    caso = client.post('/api/cases').json['id']
    r = client.post('/api/chat', json={
        'conversation': caso,
        'text': 'Qual o comprimento da GeForce RTX 5090?',
    }).json
    assert 'Complemento encontrado online' in r['answer']
    assert 'https://en.wikipedia.org/wiki/GeForce_50_series' in r['answer']


def test_web_knowledge_salva_hardware_relevante_e_ignora_fora_de_escopo(tmp_path, monkeypatch):
    monkeypatch.setattr(banco, 'DB', tmp_path / 'wk.sqlite3')
    from nucleo import pesquisa_web

    assert pesquisa_web.eh_relevante_para_hardware('GeForce RTX 5090', 'Placa de vídeo NVIDIA com 32 GB GDDR7') is True
    assert pesquisa_web.eh_relevante_para_hardware('França', 'País localizado na Europa Ocidental') is False

    chamadas = {'n': 0}

    def fake_buscar(termo, host, palavras, timeout):
        chamadas['n'] += 1
        return {
            'titulo': 'PCI Express',
            'resumo': 'Barramento de alta velocidade usado por placas de vídeo e SSDs NVMe.',
            'url': 'https://pt.wikipedia.org/wiki/PCI_Express',
            'idioma': 'pt',
        }

    monkeypatch.setattr(pesquisa_web, '_buscar_em_host', fake_buscar)
    r1 = pesquisa_web.pesquisar_wikipedia('PCI Express')
    assert r1 is not None and r1['salvo_no_banco'] is True and chamadas['n'] == 1

    # Segunda consulta deve vir direto do banco local sem chamar a internet novamente
    r2 = pesquisa_web.pesquisar_wikipedia('PCI Express')
    assert r2 is not None and r2['origem_cache'] == 'banco_local' and chamadas['n'] == 1


def test_pesquisa_web_usa_fallback_duckduckgo_e_superuser(tmp_path, monkeypatch):
    monkeypatch.setattr(banco, 'DB', tmp_path / 'multi.sqlite3')
    from nucleo import pesquisa_web

    monkeypatch.setattr(pesquisa_web, '_buscar_em_host', lambda *a, **kw: None)
    monkeypatch.setattr(
        pesquisa_web,
        '_buscar_duckduckgo',
        lambda *a, **kw: {
            'titulo': 'DLSS 4',
            'resumo': 'Tecnologia de upscaling neural da NVIDIA para placas de vídeo GeForce RTX.',
            'url': 'https://www.nvidia.com/en-us/geforce/technologies/dlss/',
            'idioma': 'web',
            'fonte': 'DuckDuckGo',
        },
    )
    res = pesquisa_web.pesquisar_wikipedia('DLSS 4')
    assert res is not None
    assert res['fonte'] == 'DuckDuckGo'
    assert res['salvo_no_banco'] is True
