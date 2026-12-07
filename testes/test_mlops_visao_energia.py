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

