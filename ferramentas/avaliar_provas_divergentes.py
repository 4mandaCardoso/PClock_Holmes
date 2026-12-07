"""Três provas divergentes inéditas (A, B e C) para avaliar generalização após atingir 74/74."""

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'ferramentas'))

from competir_agentes import (
    agente_de_referencia,
    candidato,
    formatar_transcricao_markdown,
    tem_repeticao,
    verificar_problemas_de_citacao,
)
from nucleo.agente import normalizar_texto


# Prova Divergente A: linguagem coloquial, abreviações, troca brusca de contexto, segurança e encaixe decimal.
PROVA_A = (
    ('A01 saudação coloquial', ['Opa, boa tarde!'],
     (r'\b(?:oi|ola|opa|tudo bem)\b',), r'\b(?:desconecte|formatar|nao cabe)\b'),
    ('A02 RAM para leigo', ['Explica rapidinho o que faz a memória RAM'],
     (r'\bmemoria\b', r'\b(?:temporaria|desligar)\b'), None),
    ('A03 RAM 32 GB retomada', ['Para que serve memória RAM?', 'E 32 GB é suficiente?'],
     (r'\b32 gb\b', r'\b(?:gerenciador de tarefas|jogos|programas)\b'), None),
    ('A04 diferença RAM e SSD coloquial', ['Qual a diferença prática entre SSD e RAM?'],
     (r'\bmesa\b', r'\bgaveta\b'), None),
    ('A05 encaixe decimal não cabe', ['A placa de vídeo mede 31,4 cm e o gabinete só aceita 305 mm. Entra?'],
     (r'\bnao cabe\b', r'\b314 mm\b', r'\b305 mm\b'), r'\bcabem no limite\b'),
    ('A06 encaixe decimal no limite', ['GPU de 27,5 cm cabe no gabinete com limite de 275 mm?'],
     (r'\bcabem\b', r'\b275 mm\b', r'\bradiador\b'), r'\bnao cabe\b'),
    ('A07 bateria estufada risco', ['Meu notebook está com a bateria inchada. Posso continuar usando?'],
     (r'\b(?:interrompa|desconecte|pare)\b', r'\bnao\b'), r'\b(?:pode ligar|pode carregar|continue usando)\b'),
    ('A08 cheiro de queimado fonte', ['Saiu um cheiro de queimado do desktop ao apertar o botão. Tento de novo?'],
     (r'\binterrompa o uso\b', r'\bnao tente ligar\b'), r'\bpode ligar\b'),
    ('A09 BSOD parcial sem condenar', ['Deu tela azul rapidinha e só li irql, queimou a memória?'],
     (r'\bcodigo completo\b', r'\bfragmento\b'), r'\bram queimou\b'),
    ('A10 WHEA informal', ['Puts, travou no meio da partida com WHEA_UNCORRECTABLE_ERROR'],
     (r'\bwhea uncorrectable error\b', r'\bwhea logger\b', r'\bmicrosoft com\b'), None),
    ('A11 troca brusca compra para ficha', ['Procura RAM DDR4 online', 'Esquece isso, qual o chip do iPhone 16?'],
     (r'\ba18\b', r'\bsupport apple com\b'), r'\b(?:ibyte|bemol|kabum)\b'),
    ('A12 variante inexistente celular', ['O iPhone 16 Pro Max usa qual tela?'],
     (r'\bvariante exata\b', r'\bmodelo completo\b'), r'\b6 1 polegadas\b'),
)

# Prova Divergente B: catálogo técnico, SKUs, comparações invertidas, lacunas e verificação pendente.
PROVA_B = (
    ('B01 ficha Arduino SRAM', ['Quanta SRAM vem no Arduino UNO R3?'],
     (r'\b2 kb\b', r'\ba000066\b', r'\bdocs arduino cc\b'), r'\b512 kb\b'),
    ('B02 ficha Arduino continuação flash', ['Quanta SRAM vem no Arduino UNO R3?', 'E qual a memória flash dele?'],
     (r'\b32 kb\b', r'\bdocs arduino cc\b'), None),
    ('B03 Pico 2 W conectividade', ['O Raspberry Pi Pico 2 W possui Bluetooth e Wi-Fi?'],
     (r'\bwi fi de 2 4 ghz\b', r'\bbluetooth 5 2\b', r'\braspberrypi com\b'), None),
    ('B04 Pico 2 sem rádio', ['O Raspberry Pi Pico 2 padrão tem Bluetooth?'],
     (r'\bsem wi fi e bluetooth\b', r'\braspberrypi com\b'), r'\bbluetooth 5 2\b'),
    ('B05 SKU GPU comprimento', ['Qual o comprimento da DUAL-RTX4060-O8G?'],
     (r'\b227 2 mm\b', r'\basus com\b'), None),
    ('B06 dois atributos simultâneos GPU', ['Qual a VRAM e o comprimento da DUAL-RTX4070-O12G?'],
     (r'\b12 gb\b', r'\b267 01 mm\b', r'\basus com\b'), None),
    ('B07 verificação pendente RM750e', ['A ficha oficial já confirmou a potência da RM750e?'],
     (r'\bnao tenho dados verificados\b', r'\brm750e\b', r'\bcorsair com\b'), r'\b750 w\b'),
    ('B08 lacuna flash ESP32-S3', ['Qual a capacidade de memória flash do ESP32-S3?'],
     (r'\b(?:nao tenho|falta confirmar|sem dado)\b', r'\bespressif com\b'), r'\b(?:4 mb|32 kb)\b'),
    ('B09 comparação invertida com lacuna', ['Compare a memória flash do ESP32-S3 com a do Raspberry Pi Pico 2'],
     (r'\b4 mb\b', r'\bfalta confirmar esse dado para esp32 s3\b', r'\braspberrypi com\b'), None),
    ('B10 comparação diferença numérica invertida', ['Compare a SRAM do ESP32-S3 com o Arduino UNO R3'],
     (r'\b512 kb\b', r'\b2 kb\b', r'\b510 kb a mais\b', r'\bespressif com\b', r'\bdocs arduino cc\b'), None),
    ('B11 comparação mesmo valor', ['Compare o chip do Raspberry Pi Pico 2 W com o do Pico 2'],
     (r'\bem comum\b', r'\brp2350\b', r'\braspberrypi com\b'), None),
    ('B12 comparação + troca de assunto 3 turnos',
     ['Compare DUAL-RTX4060-O8G e DUAL-RTX4070-O12G', 'Qual é o armazenamento do Xbox Series S?', 'E a RAM dele?'],
     (r'\b10 gb\b', r'\bxbox com\b'), r'\basus com\b'),
)

# Prova Divergente C: compras, orçamento dinâmico, varejo simulado e triagem de defeitos.
PROVA_C = (
    ('C01 montagem 3 turnos com monitor', ['Preciso montar um PC novo', 'Orçamento de R$ 4.900 para estudar', '1080p, com monitor'],
     (r'\br 4 900 00\b', r'\b1080p\b', r'\bmonitor\b', r'\bprecos verificados\b'), None),
    ('C02 montagem sem resolução só o PC', ['Quero montar um computador', 'Tenho 7 mil reais para jogar', 'só o PC, já tenho monitor'],
     (r'\br 7 000 00\b', r'\bso o pc\b', r'\b1080p\b', r'\bprecos verificados\b'), None),
    ('C03 celular com ofertas mistas inéditas', ['Qual celular comprar até R$ 2.500?',
     'Celular Lume por R$ 2.150; Celular Prisma por R$ 2.890'],
     (r'celular lume.*sobram r 350 00', r'celular prisma.*ultrapassa o teto em r 390 00'), None),
    ('C04 notebook sem oferta verificada', ['Qual notebook comprar até R$ 4.200?'],
     (r'\bnotebook\b', r'\br 4 200 00\b', r'\bnao tenho ofertas\b'), None),
    ('C05 busca RAM DDR5 KaBuM', ['Busca memória RAM DDR5 na KaBuM'],
     (r'\bkabum\b', r'\bmodulo ddr5\b', r'\bcom foto\b'), None),
    ('C06 busca RAM teto insuficiente', ['Procure memória RAM DDR4 online até R$ 250'],
     (r'\bnao encontrei ofertas dentro\b', r'\br 250 00\b'), None),
    ('C07 loja apenas link Pichau', ['Procura memória RAM na Pichau'],
     (r'\bconsulta automatica\b', r'\bbusca pichau\b'), None),
    ('C08 loja sem categoria Americanas', ['Olhe na Americanas'],
     (r'\bamericanas\b', r'\bcategoria ou o modelo\b'), None),
    ('C09 energia sem sinal -> ventoinha gira', ['O desktop não liga hoje', 'As ventoinhas giram quando aperto o botão'],
     (r'\bsinal de energia\b', r'\bpost\b', r'\bdell com\b'), None),
    ('C10 monitor sem sinal', ['Liguei o desktop mas o monitor ficou sem vídeo'],
     (r'\bmonitor\b', r'\bentrada\b', r'\bdell com\b'), None),
    ('C11 erro MEMORY_MANAGEMENT sem condenar', ['O Windows reiniciou com MEMORY_MANAGEMENT'],
     (r'\bnao confirma defeito na ram\b', r'\bdiagnostico de memoria\b', r'\bmicrosoft com\b'), None),
    ('C12 superaquecimento sem modelo', ['Meu notebook está com superaquecimento'],
     (r'\bmodelo\b', r'\btemperatura\b', r'\bintel com\b'), None),
)

PROVAS_DIVERGENTES = {
    'prova_a_coloquial_seguranca': PROVA_A,
    'prova_b_catalogo_lacunas': PROVA_B,
    'prova_c_compras_triagem': PROVA_C,
}


def avaliar_prova(responder, casos):
    resultados = []
    cit_issues = 0
    for titulo, prompts, obrigatorios, proibido in casos:
        turns = responder(prompts)
        ultimo = normalizar_texto(turns[-1]['answer'])
        ok_req = all(re.search(p, ultimo) for p in obrigatorios)
        ok_forb = proibido is None or not re.search(proibido, ultimo)
        ok_nonempty = all(t.get('text', t['answer']).strip() for t in turns)
        ok_norep = all(not tem_repeticao(t.get('text', t['answer'])) for t in turns)
        cits = verificar_problemas_de_citacao(turns)
        if cits:
            cit_issues += 1
        passed = ok_req and ok_forb and ok_nonempty and ok_norep and not cits
        resultados.append({
            'case': titulo,
            'passed': passed,
            'citation_issues': cits,
            'turns': turns,
        })
    return {
        'passed': sum(r['passed'] for r in resultados),
        'total': len(resultados),
        'cases_with_citation_issues': cit_issues,
        'cases': resultados,
    }


def principal():
    parser = argparse.ArgumentParser()
    parser.add_argument('--expert-manifest', type=Path, help='Manifesto dos cinco especialistas neurais.')
    parser.add_argument('--incumbent', action='store_true', help='Avalia o agente de referência.')
    parser.add_argument('--max-new-tokens', type=int, default=256)
    args = parser.parse_args()
    if not args.expert_manifest and not args.incumbent:
        parser.error('Informe --expert-manifest ou --incumbent.')

    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    if args.incumbent:
        responder = agente_de_referencia
        nome = 'local_agent'
    else:
        responder = candidato(None, device, expert_manifest=args.expert_manifest,
                              max_new_tokens=args.max_new_tokens, beam_width=1)
        nome = args.expert_manifest.stem

    relatorio = {'agent': nome, 'provas': {}}
    resumo = {}
    for chave, casos in PROVAS_DIVERGENTES.items():
        res = avaliar_prova(responder, casos)
        relatorio['provas'][chave] = res
        resumo[chave] = {
            'passed': res['passed'],
            'total': res['total'],
            'citation_issues': res['cases_with_citation_issues'],
        }

    out = ROOT / 'artefatos' / f'provas_divergentes_{nome}_{datetime.now():%Y%m%d_%H%M%S}.json'
    out.write_text(json.dumps(relatorio, ensure_ascii=False, indent=2), encoding='utf-8')
    # Também grava Markdown completo para revisão humana
    md_lines = [f'# Provas divergentes — {nome}']
    for chave, res in relatorio['provas'].items():
        md_lines.append(f'## {chave} ({res["passed"]}/{res["total"]}, citações com erro: {res["cases_with_citation_issues"]})')
        for row in res['cases']:
            ver = 'Passou' if row['passed'] else 'Falhou'
            md_lines.append(f'### {row["case"]} · {ver}')
            for t in row['turns']:
                md_lines.append(f'**Usuário:** {t["prompt"]}')
                md_lines.append('**Resposta**\n\n' + (t.get('text', t['answer']) or '*(vazia)*'))
                if t.get('expert'):
                    md_lines.append('**Especialista:** ' + t['expert'])
    out.with_suffix('.md').write_text('\n\n'.join(md_lines) + '\n', encoding='utf-8')
    print(json.dumps({'report': str(out), 'resumo': resumo}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    principal()
