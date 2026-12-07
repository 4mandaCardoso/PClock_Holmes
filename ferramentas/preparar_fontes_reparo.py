"""Extrai fatos e sintomas públicos para um ajuste local do especialista."""

import csv
import argparse
import hashlib
import io
import json
import re
import sys
from collections import Counter
from pathlib import Path
from zipfile import ZipFile

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
from nucleo.agente import Agente, normalizar_texto
from nucleo.contexto_resposta import mapear_valores_para_referencias, montar_contexto_da_resposta

FONTES = RAIZ / 'artefatos' / 'fontes_reparo'
ORA = 'https://openrepair.org/open-data/downloads/'
COMPCAT = 'https://github.com/openrepair/data/tree/master/quests/computers'
FACTO = 'https://github.com/malu-maia/FACTO/blob/main/FACTO.csv'
BACKBLAZE = 'https://www.backblaze.com/cloud-storage/resources/hard-drive-test-data'
DELL = 'https://www.dell.com/support/kbdoc/pt-br/000125609/'


def ler_csv(nome, delimitador=','):
    with (FONTES / nome).open(encoding='utf-8-sig', newline='') as arquivo:
        yield from csv.DictReader(arquivo, delimiter=delimitador)


def registro(agente, pergunta, identificador, fonte, particao='train'):
    estado = {}
    acao = agente.escolher_acao(pergunta, estado)
    if acao['name'] not in ('diagnose_symptom', 'diagnose_error', 'ask_stop_code'):
        return None
    resposta, cartoes = agente.executar_acao(acao, estado, pergunta)
    dados = montar_contexto_da_resposta(agente, pergunta, acao, estado, cartoes)
    dados, _ = mapear_valores_para_referencias(dados, atomic_actions=True, typed_actions=True)
    return {'group_id': identificador, 'split': particao, 'prompt': pergunta,
            'response': resposta, 'evidence': dados, 'evidence_after': True,
            'origin': 'local_dialogue_distillation', 'source_url': fonte}


def principal():
    parser = argparse.ArgumentParser()
    parser.add_argument('--variar-relatos', action='store_true',
                        help='Acrescenta relatos curtos de reparo, com triagem de dados pessoais.')
    opcoes = parser.parse_args()
    pasta = RAIZ / 'dados' / 'guided_expert_dialogue' / 'pairs.jsonl'
    pares = [json.loads(linha) for linha in pasta.read_text(encoding='utf-8').splitlines()]
    agente = Agente()
    contagens = Counter()
    identificadores = set()
    vistos = {normalizar_texto(par['prompt']) for par in pares}
    sintomas = (
        (r'no power|will not power|doesn.t power', 'o equipamento não liga'),
        (r'no display|no video|blank screen', 'o equipamento liga e fica sem vídeo'),
        (r'overheat|too hot', 'o equipamento esquenta demais'),
        (r'beep(?:s|ing)', 'o equipamento dá bipes ao ligar'),
        (r'swollen battery|battery swelling', 'a bateria estufada está aparente'),
    )
    for nome, origem, coluna_id in (('compcat_desktops.csv', COMPCAT, 'id_ords'),
                                   ('compcat_laptops.csv', COMPCAT, 'id_ords'),
                                   ('openrepair.csv', ORA, 'id')):
        for linha in ler_csv(nome):
            id_ords = linha.get(coluna_id)
            categoria = linha.get('product_category', '').lower()
            if not id_ords or id_ords in identificadores or not re.search('computer|laptop|desktop', categoria):
                continue
            problema = linha.get('problem', '').lower()
            for padrao, sintoma in sintomas:
                if contagens[origem, sintoma] >= 10 or not re.search(padrao, problema):
                    continue
                dispositivo = 'desktop' if 'desktop' in categoria else 'computador portátil'
                retomada = ('O que verifico primeiro?', 'Qual o próximo passo?', 'Como separo as possíveis causas?')
                pergunta = f'No meu {dispositivo}, {sintoma}. {retomada[len(identificadores) % len(retomada)]}'
                if opcoes.variar_relatos:
                    trecho = ' '.join(linha['problem'].split())
                    # Só retém relatos curtos de sintomas, sem identificadores ou contatos.
                    if not 5 <= len(trecho.split()) <= 18 or re.search(
                        r'@|https?:|\d{3,}|\b(?:serial|name is|phone number|address|customer)\b',
                        trecho, re.IGNORECASE,
                    ):
                        continue
                    pergunta += f' Relato da bancada: {trecho}'
                forma = normalizar_texto(pergunta)
                if forma not in vistos:
                    par = registro(agente, pergunta, 'ora-' + id_ords, origem)
                    if par:
                        pares.append(par)
                        contagens[origem, sintoma] += 1
                        identificadores.add(id_ords)
                        vistos.add(forma)
                break

    # Usa apenas estatísticas derivadas de respostas de pesquisa, sem copiar texto misto.
    rotulos = Counter(linha['label'] for linha in ler_csv('FACTO.csv', ';')
                      if linha.get('source', '').strip().lower() == 'survey')
    # Uma data histórica basta para ensinar a diferença entre uma observação e uma previsão.
    with ZipFile(FONTES / 'backblaze_2013.zip') as arquivo:
        dia = next(nome for nome in sorted(arquivo.namelist()) if re.search(r'2013-\d\d-\d\d\.csv$', nome))
        with arquivo.open(dia) as entrada:
            falhas = Counter(linha['failure'] for linha in csv.DictReader(io.TextIOWrapper(entrada, encoding='utf-8-sig')))
    exemplos = (
        (FACTO, f'Em uma pesquisa com técnicos, {sum(rotulos.values())} relatos foram marcados como pesquisa. '
                'Se meu PC não liga, qual indício eu devo observar antes de suspeitar de uma peça?'),
        (BACKBLAZE, f'Vi {falhas["1"]} falhas no recorte histórico de {dia.rsplit("/", 1)[-1][:-4]}. '
                    'Meu PC mostra No Boot Device. Isso é evidência suficiente sobre meu próprio disco?'),
        (DELL, 'Vi luzes e o logotipo no meu computador, mas depois o monitor ficou sem vídeo. O que confiro?'),
        (DELL, 'O desktop está sem sinal na saída de vídeo, embora as ventoinhas girem. Como começo a localizar o problema?'),
    )
    for indice, (fonte, pergunta) in enumerate(exemplos):
        par = registro(agente, pergunta, f'fontes-reparo-{indice}', fonte)
        if par:
            if fonte == BACKBLAZE:
                par['response'] = 'Esse recorte histórico não diagnostica seu disco. ' + par['response']
            pares.append(par)
            contagens[fonte, 'exemplo derivado'] += 1
    nome_base = 'treino_fontes_reparo_variado' if opcoes.variar_relatos else 'treino_fontes_reparo'
    caminho = RAIZ / 'dados' / (nome_base + '.jsonl')
    conteudo = ''.join(json.dumps(par, ensure_ascii=False) + '\n' for par in pares).encode()
    caminho.write_bytes(conteudo)
    relatorio = {'novos_pares': sum(contagens.values()), 'usos': [
        {'fonte': fonte, 'tipo': tipo, 'quantidade': quantidade}
        for (fonte, tipo), quantidade in contagens.items()],
        'facto_rotulos_de_pesquisa': dict(rotulos), 'backblaze_dia': dia, 'backblaze_resultados': dict(falhas),
        'sha256': hashlib.sha256(conteudo).hexdigest()}
    arquivo_relatorio = 'preparo_variado.json' if opcoes.variar_relatos else 'preparo.json'
    (FONTES / arquivo_relatorio).write_text(json.dumps(relatorio, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(relatorio, ensure_ascii=False))


if __name__ == '__main__':
    principal()
