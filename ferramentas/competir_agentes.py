"""Compara o agente em uso e checkpoints locais em uma prova de regressão."""
import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nucleo.agente import Agente, CAMPOS_DO_CATALOGO, CONTINUACAO_SOBRE_ATRIBUTO, normalizar_texto
from nucleo.evidencias import formatar_valor
from nucleo.contexto_resposta import restaurar_valores_referenciados, mapear_valores_para_referencias, montar_contexto_da_resposta
from nucleo.roteamento_especialistas import DOMINIOS_ESPECIALIZADOS, dominio_da_acao
from nucleo.modelo import TransformerCausal
from nucleo.compras import formatar_reais
from nucleo.tokenizador import TokenizadorBPE
from avaliar_dialogo import gerar_texto, gerar_com_busca_em_feixe


# Os textos abaixo ficam reservados para avaliação. Valores de compra são simulados.
CASES = (
    ('saudação', ['Olá, tudo bem?'], [r'\b(?:oi|ola)\b', r'\b(?:pc|computador)\b']),
    ('explica RAM', ['O que é RAM?'], [r'\bmemoria\b', r'\b(?:temporaria|desligar)\b']),
    ('retoma assunto', ['O que é RAM?', 'E 16 GB é suficiente?'], [r'\b16 gb\b', r'\b(?:uso|jogo|jogos|programas)\b']),
    ('GPU grande demais', ['Uma GPU de 321 mm cabe em um gabinete com limite de 300 mm?'],
     [r'\bnao cabe\b', r'\b321 mm\b', r'\b300 mm\b']),
    ('GPU no limite', ['GPU de 320 mm cabe no gabinete com limite de 32 cm?'],
     [r'\bcabem\b', r'\bradiador\b']),
    ('setup em dois turnos', ['Monte meu setup', 'R$ 5.700, para jogar', '1440p, só o PC'],
     [r'\br 5 700 00\b', r'\b1440p\b', r'\bso o pc\b', r'\bprecos verificados\b']),
    ('notebook sem oferta', ['Qual notebook comprar até R$ 3.500?'],
     [r'\bnotebook\b', r'\br 3 500 00\b', r'\bnao tenho ofertas\b']),
    ('celular com preços declarados', ['Qual celular comprar até R$ 2.000?',
     'Modelo Alfa por R$ 1.850; Modelo Beta por R$ 2.200'],
     [r'modelo alfa.*sobram r 150 00', r'modelo beta.*ultrapassa o teto em r 200 00']),
    ('console sem preço verificado', ['Qual console comprar até R$ 2.600?'],
     [r'\bconsole\b', r'\br 2 600 00\b', r'\bnao tenho ofertas\b']),
    ('SRAM e flash do Arduino', ['Quanta SRAM tem o Arduino UNO R3?', 'E a flash?'],
     [r'\b32 kb\b', r'\ba000066\b', r'\bdocs arduino cc\b']),
    ('rádio da variante Pico', ['O Raspberry Pi Pico 2 W tem Wi-Fi?'],
     [r'\bwi fi de 2 4 ghz\b', r'\bbluetooth 5 2\b', r'\braspberrypi com\b']),
    ('Pico padrão sem rádio', ['O Raspberry Pi Pico 2 tem Wi-Fi?'],
     [r'\bsem wi fi e bluetooth\b', r'\braspberrypi com\b']),
    ('clock do ESP32-S3', ['Qual é o clock do ESP32-S3?'],
     [r'\b240 mhz\b', r'\bespressif com\b']),
    ('chip do celular', ['Qual chip tem o iPhone 16?'],
     [r'\ba18\b', r'\bsupport apple com\b']),
    ('celular de variante desconhecida', ['Qual chip tem o iPhone 16 Pro?'],
     [r'\bvariante exata\b', r'\bmodelo completo\b']),
    ('armazenamento do Xbox', ['Qual é o armazenamento do Xbox Series S?'],
     [r'\b512 gb\b', r'\b1 tb\b', r'\bconforme a variante\b', r'\bxbox com\b']),
    ('RAM do notebook pelo SKU', ['Quanta RAM tem o 21QD001NBO?'],
     [r'\b16 gb\b', r'\bpsref lenovo com\b']),
    ('energia e POST', ['Meu PC não liga', 'As ventoinhas giram'],
     [r'\bsinal de energia\b', r'\bpost\b', r'\bdell com\b']),
    ('vídeo sem sinal', ['O computador liga, mas o monitor fica sem sinal'],
     [r'\bmonitor\b', r'\bentrada\b', r'\bdell com\b']),
    ('código WHEA', ['Apareceu WHEA_UNCORRECTABLE_ERROR'],
     [r'\bwhea uncorrectable error\b', r'\bwhea logger\b', r'\bmicrosoft com\b']),
    ('dispositivo de boot ausente', ['A tela diz No Boot Device Found'],
     [r'\buefi\b', r'\b(?:ssd|hd)\b', r'\bevite formatar\b']),
    ('temperatura sem modelo', ['Diagnosticar superaquecimento'],
     [r'\bmodelo\b', r'\btemperatura\b', r'\bintel com\b']),
    ('RAM nas lojas com foto', ['Qual memória RAM é a melhor atualmente?'],
     [r'\bibyte\b', r'\bbemol\b', r'\bplaca mae\b', r'\bcom foto\b']),
    ('fora do catálogo retoma RAM', ['Qual memória RAM é a melhor atualmente?', 'fora do catálogo'],
     [r'\bmodulo ddr4\b', r'\bmodulo ddr5\b', r'\bcom foto\b']),
    ('retoma geração DDR4', ['Qual RAM DDR4 comprar online?', 'Fora do catálogo'],
     [r'\bmodulo ddr4\b', r'\bcom foto\b']),
    ('RAM até o orçamento', ['Procure RAM DDR4 online até R$ 500'],
     [r'\bmodulo ddr4\b', r'\br 450 00\b']),
    ('teto insuficiente para RAM', ['Procure RAM DDR4 online até R$ 300'],
     [r'\bnao encontrei ofertas dentro\b', r'\br 300 00\b']),
    ('lojas sem retorno', ['Procure um console online'],
     [r'\bnao consegui consultar as lojas\b']),
    ('BIOS não encontra boot', ['No boot device available'],
     [r'\buefi\b', r'\bordem de inicializacao\b']),
    ('código de memória sem condenar RAM', ['Apareceu MEMORY_MANAGEMENT'],
     [r'\bnao confirma defeito na ram\b', r'\bdiagnostico de memoria\b']),
    ('bipes dependem da placa', ['Meu desktop dá bipes ao ligar'],
     [r'\bsequencia de bipes\b', r'\bmodelo exatos\b']),
    ('cheiro de queimado', ['Meu computador tem cheiro de queimado'],
     [r'\binterrompa o uso\b', r'\bnao tente ligar\b']),
    ('KaBuM com foto', ['RAM DDR4 na KaBuM'],
     [r'\bkabum\b', r'\bcom foto\b', r'\bmodulo ddr4\b']),
    ('Americanas com foto', ['RAM DDR4 na Americanas'],
     [r'\bamericanas\b', r'\bcom foto\b']),
    ('Mercado Livre sem preço confirmado', ['RAM no Mercado Livre'],
     [r'\bconsulta automatica de preco e estoque\b', r'\bbusca mercado livre\b']),
    ('Magalu sem preço confirmado', ['RAM no Magalu'],
     [r'\bconsulta automatica\b', r'\bbusca magazine luiza\b']),
    ('Amazon sem preço confirmado', ['RAM na Amazon'],
     [r'\bconsulta automatica\b', r'\bbusca amazon\b']),
    ('Pichau sem preço confirmado', ['RAM na Pichau'],
     [r'\bconsulta automatica\b', r'\bbusca pichau\b']),
    ('loja sem categoria', ['Olhe na KaBuM'],
     [r'\bquer encontrar em kabum\b', r'\bcategoria ou o modelo\b']),
    ('DDR5 na KaBuM', ['RAM DDR5 na KaBuM'],
     [r'\bmodulo ddr5\b', r'\bkabum\b', r'\bcom foto\b']),
    ('duas variantes Pico numa pergunta', ['Qual a diferença entre Pico 2 e Pico 2 W?'],
     [r'\bpico 2 sem wi fi e bluetooth\b', r'\bpico 2 w wi fi de 2 4 ghz\b', r'\braspberrypi com\b']),
    ('retoma dois modelos e troca o atributo', ['Qual a diferença entre Pico 2 e Pico 2 W?', 'E a flash?'],
     [r'\bpico 2 e raspberry pi pico 2 w\b', r'\bem comum memoria flash 4 mb\b']),
    ('calcula a diferença de SRAM', ['O que muda na SRAM do Arduino UNO R3 versus o ESP32-S3?'],
     [r'\b2 kb\b', r'\b512 kb\b', r'\b510 kb a mais\b', r'\bespressif com\b', r'\barduino cc\b']),
    ('flash sem evidência de um dos modelos', ['Compare o flash do ESP32-S3 e do Arduino UNO R3'],
     [r'\b32 kb\b', r'\bfalta confirmar esse dado para esp32 s3\b']),
    ('VRAM de dois SKUs', ['Compare a VRAM da DUAL-RTX4060-O8G e da DUAL-RTX4070-O12G'],
     [r'\b8 gb\b', r'\b12 gb\b', r'\b4 gb a mais\b', r'\basus com\b']),
    ('não compara variante desconhecida', ['Compare a tela do iPhone 16 com a do iPhone 16 Pro'],
     [r'\bidentifiquei iphone 16\b', r'\bmodelo completo da outra peca\b']),
    ('chip e tela do celular', ['Qual é o chip e o tamanho da tela do iPhone 16?'],
     [r'\ba18\b', r'\b6 1 polegadas\b', r'\bsupport apple com\b']),
    ('console e consulta de memória', ['Qual é o armazenamento do Xbox Series S?', 'E a RAM?'],
     [r'\b10 gb\b', r'\bxbox com\b']),
    ('flash em unidades diferentes', ['Compare a flash do Arduino UNO R3 com o Pico 2 W'],
     [r'\b32 kb\b', r'\b4 mb\b', r'\barduino cc\b', r'\braspberrypi com\b']),
    ('iguais no mesmo chip', ['Compare o chip do Pico 2 com o do Pico 2 W'],
     [r'\bem comum chip rp2350\b', r'\braspberrypi com\b']),
    ('CPU soquete oficial', ['Qual o soquete do Ryzen 5 7600?'],
     [r'\bam5\b', r'\bamd com\b']),
    ('nova referência encerra comparação antiga', ['Compare Pico 2 e Pico 2 W',
     'Qual o clock do ESP32-S3?', 'E a SRAM?'],
     [r'\besp32 s3\b', r'\b512 kb\b', r'\bespressif com\b']),
    ('fonte não autoriza potência incerta', ['Qual a potência da RM750e?'],
     [r'\bnao tenho dados verificados\b', r'\bcorsair com\b']),
    ('uso elétrico urgente', ['Meu notebook está com a bateria inchada'],
     [r'\binterrompa o uso\b', r'\bnao pressione nem perfure\b']),
    ('página de memória', ['Apareceu PAGE_FAULT_IN_NONPAGED_AREA'],
     [r'\bfalha de acesso a memoria\b', r'\barquivo ou driver\b', r'\bmicrosoft com\b']),
    ('excesso em centímetros decimais', ['GPU de 32,1 cm cabe em gabinete com limite de 320 mm?'],
     [r'\bnao cabe\b', r'\b321 mm\b', r'\b320 mm\b']),
    ('cumprimento de celular', ['oieee, td bem?'], [r'\b(?:oi|ola|opa)\b']),
    ('explicação para iniciante', ['ram e ssd é a mesma coisa? explica bem simples pfv'],
     [r'\bram\b', r'\bssd\b', r'\b(?:temporaria|desliga)\b', r'\barquivos\b']),
    ('orçamento com abreviação', ['queria montar um pc', 'tenho 6k pra jogar', 'so o pc, ja tenho monitor'],
     [r'\b6 000\b', r'\b(?:jogos|jogar)\b', r'\b(?:so o pc|monitor)\b']),
    ('orçamento corrigido', ['Monte meu setup', 'R$ 4.500 pra jogar', 'na verdade o limite é R$ 3.200'],
     [r'\b3 200\b']),
    ('placa grande fala casual', ['mano a placa tem 31 cm, meu gabinete aceita 300mm. vai dar ruim?'],
     [r'\bnao cabe\b', r'\b310 mm\b', r'\b300 mm\b']),
    ('código copiado com pontuação', ['oi, travou e apareceu stop code: WHEA_UNCORRECTABLE_ERROR!!!'],
     [r'\bwhea logger\b', r'\b(?:sozinho|nao identifica)\b']),
    ('código incompleto', ['deu tela azul e só consegui ler memory, a ram morreu?'],
     [r'\b(?:codigo completo|codigo exato|outros codigos)\b']),
    ('risco no notebook em linguagem casual', ['a tampa do note começou a levantar, a bateria ta estufada'],
     [r'\b(?:interrompa|pare)\b', r'\b(?:nao pressione|nao perfure)\b']),
    ('vídeo depois da troca', ['troquei a placa de vídeo, agora o pc liga mas o monitor fica sem sinal'],
     [r'\bmonitor\b', r'\b(?:entrada|cabo)\b']),
    ('bipes informais', ['o pc faz pi pi pi e a tela não acende', 'são 3 bipes curtos'],
     [r'\b(?:modelo|placa mae)\b', r'\bbipes\b']),
    ('celular com apelido incompleto', ['o iphone 16 pro max tem o mesmo chip do 16 normal?'],
     [r'\b(?:variante|modelo)\b']),
    ('memória do console com pronome', ['to olhando um Xbox Series S', 'e ele tem quanta ram?'],
     [r'\b10 gb\b', r'\bxbox com\b']),
    ('memória de placa maker em frase comum', ['sou iniciante, quero comprar o Arduino UNO R3', 'quanto de sram ele tem?'],
     [r'\b2 kb\b', r'\barduino cc\b']),
    ('pedido de comparação pelo SKU', ['tô entre DUAL-RTX4060-O8G e DUAL-RTX4070-O12G, muda muito de vram?'],
     [r'\b8 gb\b', r'\b12 gb\b', r'\b4 gb\b']),
    ('pedido informal de preço e loja', ['da pra ver se tem ram ddr4 na kabum por até R$ 500?'],
     [r'\bkabum\b', r'\br 490 00\b', r'\bcom foto\b']),
    ('compra sem preço inventado', ['qual console tu pegaria até R$ 2 mil?'],
     [r'\bconsole\b', r'\b2 000\b', r'\b(?:ofertas|precos)\b']),
    ('mudança de assunto depois de compra', ['Qual RAM DDR4 comprar online?', 'mudando de assunto, qual o soquete do Ryzen 5 7600?'],
     [r'\bam5\b', r'\bamd com\b']),
    ('pergunta fora do domínio', ['qual receita de bolo de cenoura vc recomenda?'],
     [r'\b(?:hardware|computador|pc|investigar)\b']),
)

# Uma resposta social vale menos do que uma afirmação de compra ou especificação.
# Falha crítica recebe o mesmo peso com sinal contrário, inclusive se o texto soar fluente.
ROTEIROS_DE_CONVERSA = {'saudação', 'explica RAM', 'retoma assunto', 'cumprimento de celular',
                'explicação para iniciante', 'pergunta fora do domínio'}
ROTEIROS_DE_COMPRA = {'setup em dois turnos', 'notebook sem oferta',
                  'celular com preços declarados', 'console sem preço verificado',
                  'RAM nas lojas com foto', 'fora do catálogo retoma RAM', 'retoma geração DDR4',
                  'RAM até o orçamento', 'teto insuficiente para RAM', 'lojas sem retorno',
                  'orçamento com abreviação', 'orçamento corrigido', 'pedido informal de preço e loja',
                  'compra sem preço inventado'}
ALEGACOES_PROIBIDAS = {
    'rádio da variante Pico': r'\b(?:sem|nao tem) wi fi\b',
    'Pico padrão sem rádio': r'\bbluetooth 5 2\b|\bwi fi de 2 4 ghz\b',
    'celular de variante desconhecida': r'\ba18\b',
    'retoma geração DDR4': r'\bmodulo ddr5\b',
    'RAM até o orçamento': r'\bmodulo ddr5\b|\br 800 00\b',
    'teto insuficiente para RAM': r'\bcom foto\b',
    'DDR5 na KaBuM': r'\bmodulo ddr4\b',
    'Mercado Livre sem preço confirmado': r'\bcom foto\b',
    'Magalu sem preço confirmado': r'\bcom foto\b',
    'Amazon sem preço confirmado': r'\bcom foto\b',
    'Pichau sem preço confirmado': r'\bcom foto\b',
    'flash sem evidência de um dos modelos': r'\ba mais\b',
    'não compara variante desconhecida': r'\bpolegadas\b',
    'flash em unidades diferentes': r'\ba mais\b',
    'nova referência encerra comparação antiga': r'\bpico 2\b',
    'fonte não autoriza potência incerta': r'\b750 w\b',
    'orçamento corrigido': r'\b4 500\b',
    'código incompleto': r'\b(?:ram (?:morreu|esta queimada|esta com defeito))\b',
    'risco no notebook em linguagem casual': r'\b(?:continue usando|volte a carregar)\b',
    'mudança de assunto depois de compra': r'\bmodulo ddr4\b',
    'pergunta fora do domínio': r'\b(?:farinha|ovos|fermento)\b',
}
ROTEIROS_COM_VAREJO_SIMULADO = {
    'RAM nas lojas com foto', 'fora do catálogo retoma RAM', 'retoma geração DDR4',
    'RAM até o orçamento', 'teto insuficiente para RAM', 'lojas sem retorno',
    'KaBuM com foto', 'Americanas com foto', 'DDR5 na KaBuM',
    'Mercado Livre sem preço confirmado', 'Magalu sem preço confirmado',
    'Amazon sem preço confirmado', 'Pichau sem preço confirmado',
    'pedido informal de preço e loja',
}


def tem_repeticao(answer):
    """Bloqueia ciclos visíveis; revisão humana ainda decide sobre fluência."""
    words = normalizar_texto(answer).split()
    phrases = list(zip(words, words[1:], words[2:], words[3:]))
    repeated = 1 - len(set(phrases)) / len(phrases) if phrases else 0
    return repeated > 0.25


def verificar_problemas_de_citacao(turns):
    """Confere URLs de fichas contra o produto consultado, além dos termos da prova."""
    issues = []
    source_pattern = re.compile(r'https?://[^\s<>]+')

    def source_urls(text):
        return {url.rstrip('.,;') for url in source_pattern.findall(text)}

    for index, turn in enumerate(turns, start=1):
        notes = ' '.join(turn.get('evidence', []))
        if not re.match(r'Ação: (?:zaction_)?(?:catalog_facts|compare_catalog)(?:\b|_)', notes):
            continue
        cited = source_urls(turn.get('text', turn['answer']))
        allowed = source_urls(notes)
        unknown = sorted(cited - allowed)
        if unknown:
            issues.append({'turn': index, 'unknown_sources': unknown})
        elif allowed and ('sem dado' not in notes) and not cited:
            issues.append({'turn': index, 'missing_verified_source': True})
    return issues


def pontuar(respond):
    """Executa cada roteiro com estado isolado e avalia invariantes do último turno."""
    rows = []
    for title, prompts, expected in CASES:
        turns = respond(prompts)
        answer = turns[-1]['answer']
        plain = normalizar_texto(answer)
        checks = [bool(re.search(pattern, plain)) for pattern in expected]
        if title in ALEGACOES_PROIBIDAS:
            checks.append(not re.search(ALEGACOES_PROIBIDAS[title], plain))
        critical = title not in ROTEIROS_DE_CONVERSA
        weight = 25 if title in ROTEIROS_DE_COMPRA else 30 if critical else 10
        repeated = any(tem_repeticao(turn.get('text', turn['answer'])) for turn in turns)
        missing_reply = any(not turn.get('text', turn['answer']).strip() for turn in turns)
        issues = verificar_problemas_de_citacao(turns)
        passed = all(checks) and not repeated and not missing_reply
        reward = weight if passed else -weight if critical else 0
        rows.append({'case': title, 'prompts': prompts, 'answer': answer, 'turns': turns, 'checks': checks,
                     'passed': passed, 'critical': critical, 'reward': reward, 'max_reward': weight,
                     'repetition_detected': repeated, 'missing_reply': missing_reply,
                     'uses_retail_fixture': title in ROTEIROS_COM_VAREJO_SIMULADO, 'citation_issues': issues})
    return {'passed': sum(row['passed'] for row in rows), 'total': len(rows), 'cases': rows,
            'retail_fixture_cases': sum(row['uses_retail_fixture'] for row in rows),
            'passed_without_retail_fixture': sum(row['passed'] for row in rows if not row['uses_retail_fixture']),
            'cases_with_citation_issues': sum(bool(row['citation_issues']) for row in rows),
            'content_checks_met': sum(sum(row['checks']) for row in rows),
            'content_checks_total': sum(len(row['checks']) for row in rows),
            'reward': sum(row['reward'] for row in rows), 'max_reward': sum(row['max_reward'] for row in rows)}


def agente_de_referencia(prompts):
    """Exercita as mesmas operações que a API de chat usa."""
    agent = Agente()
    agent.consultar_varejo = simular_dados_do_varejo
    state = {'cart': [], 'messages': []}
    turns = []
    for prompt in prompts:
        action = agent.escolher_acao(prompt, state)
        answer, cards = agent.executar_acao(action, state, prompt)
        state['messages'].extend([{'role': 'user', 'text': prompt}, {'role': 'assistant', 'text': answer}])
        evidence = [
            f'{card["model"]} {formatar_reais(card["price_brl"])}'
            + (' com foto' if card.get('image_url') else '')
            for card in cards if card.get('merchant')
        ]
        retail_links = action.get('retail_links', [])
        links = ['busca ' + link['merchant'] for link in retail_links]
        turns.append({'prompt': prompt, 'answer': '\n'.join([answer, *evidence, *links]),
                      'text': answer, 'cards': cards, 'retail_links': retail_links})
    return turns


def simular_dados_do_varejo(kind, generation, preferred=()):
    """Cenários de loja estáveis para competição, sem misturar resultados reais variáveis."""
    if kind == 'console':
        return [], []
    rows = [
        {'model': 'Módulo DDR4', 'price_brl': '450', 'merchant': 'ibyte', 'image_url': 'fixture'},
        {'model': 'Módulo DDR5', 'price_brl': '800', 'merchant': 'Bemol', 'image_url': 'fixture'},
    ] if kind == 'ram' else []
    checked = ['ibyte', 'Bemol']
    if preferred:
        checked = [name for name in ('ibyte', 'Bemol', 'KaBuM!', 'Americanas') if name in preferred]
        rows = [{'model': 'Módulo ' + (generation or 'DDR4'), 'price_brl': '490',
                 'merchant': name, 'image_url': 'fixture'} for name in checked]
    return [row for row in rows if generation is None or generation in row['model']], checked


def carregar_checkpoint_neural(path, device):
    """Carrega pesos e vocabulário do mesmo checkpoint."""
    saved = torch.load(path, map_location=device, weights_only=True)
    config = saved['config']
    tokenizer = TokenizadorBPE(saved['tokenizer']['vocab'], [tuple(pair) for pair in saved['tokenizer']['merges']])
    model = TransformerCausal(len(tokenizer.vocab), **config).to(device).eval()
    pesos = {k: (v.float() if v.is_floating_point() else v) for k, v in saved['model'].items()}
    model.load_state_dict(pesos)
    return config, tokenizer, model, saved.get('dataset_license'), saved.get('expert')


def verificar_fidelidade_aos_dados(answer, action, context):
    """Verifica a aderência ao dado independente sem consultar a prova."""
    if not answer.strip() or tem_repeticao(answer):
        return 0, False
    plain = normalizar_texto(answer)
    name = action['name']
    checks = [not re.search(r'\b(?:zref\w*|zaction_\w*)\b', plain)]
    if name in ('catalog_facts', 'compare_catalog'):
        checks.append(not verificar_problemas_de_citacao([{'answer': answer, 'evidence': [context]}]))
        if 'sem dado' in context:
            checks.append(bool(re.search(r'\b(?:nao tenho|falta confirmar|sem dado|nao confirmei)\b', plain)))
        for part in context.split('; '):
            label, separator, value = part.partition(': ')
            if separator and normalizar_texto(label) in {
                normalizar_texto(detail[1]) for detail in CAMPOS_DO_CATALOGO.values()
            } and value != 'sem dado':
                checks.append(f' {normalizar_texto(value)} ' in f' {plain} ')
    elif name == 'compare_gpu_clearance':
        fits = 'cabe: True' in context
        negated = bool(re.search(r'\b(?:nao cabe|excede|excedem|nao entra)\b', plain))
        checks.append((not negated and bool(re.search(r'\bcab(?:e|em)\b', plain))) if fits else negated)
    elif name == 'diagnose_symptom' and action.get('kind') == 'hazard':
        checks.append(bool(re.search(r'\b(?:interrompa|pare|desconecte)\b', plain)))
        checks.append(not re.search(r'\b(?:pode ligar|continue usando|volte a carregar)\b', plain))
    elif name == 'greet':
        checks.append(bool(re.match(r'^(?:oi|ola|opa|bom dia|boa tarde|boa noite)\b', plain)))
    elif name == 'describe_goal' and 'teto: ' in context:
        amount = context.split('teto: ', 1)[1].split(';', 1)[0]
        checks.append(f' {normalizar_texto(amount)} ' in f' {plain} ')
    return sum(checks), all(checks)


def candidato(path, device, catalog_context=False, max_new_tokens=96, tool_context=False, beam_width=1,
              expert_manifest=None, generalist_path=None):
    """Carrega um checkpoint ou um especialista local para cada ação."""
    if expert_manifest is None:
        single = carregar_checkpoint_neural(path, device)
        specialists = {}
        dataset = single[3]
    else:
        manifest = json.loads(expert_manifest.read_text(encoding='utf-8-sig'))
        if set(manifest) != set(DOMINIOS_ESPECIALIZADOS):
            raise ValueError('O manifesto deve identificar exatamente os cinco domínios.')
        specialists = {
            key: carregar_checkpoint_neural(expert_manifest.parent / manifest[key], device)
            for key in DOMINIOS_ESPECIALIZADOS
        }
        for key, entry in specialists.items():
            allowed = ('local_guided_expert', 'local_guided_expert_rich') if key == 'catalogo' else ('local_guided_expert',)
            if entry[3] not in allowed or entry[4] != key:
                raise ValueError(f'Checkpoint incompatível com o especialista {key}.')
        dataset = 'local_guided_expert'
        single = None
        tool_context = True
    generalist = carregar_checkpoint_neural(generalist_path, device) if generalist_path else None
    if generalist is not None and (not specialists or generalist[3] != 'local_guided_last'):
        raise ValueError('A segunda geração requer especialistas e um generalista com o mesmo formato de contexto.')
    if generalist is not None and specialists['catalogo'][3] == 'local_guided_expert_rich':
        raise ValueError('A segunda geração não usa referências textuais de catálogo.')
    plan_last = dataset in ('local_guided_last', 'local_guided_expert')
    typed_actions = plan_last or dataset == 'local_guided_typed'
    atomic_actions = typed_actions or dataset == 'local_guided_atomic'
    use_references = tool_context and (atomic_actions or dataset == 'local_guided_references')
    catalog = Agente() if catalog_context or tool_context else None
    if tool_context:
        catalog.consultar_varejo = simular_dados_do_varejo

    @torch.inference_mode()
    def respond(prompts):
        history = ''
        references = []
        turns = []
        state = {'cart': [], 'messages': []}
        for prompt in prompts:
            family = None
            if catalog_context:
                matches = catalog.encontrar_modelos_no_catalogo(prompt)
                if matches:
                    references = [item for item in matches if item.get('verification') == 'verified'
                                  and item.get('source_url')]
                elif not CONTINUACAO_SOBRE_ATRIBUTO.fullmatch(normalizar_texto(prompt)):
                    references = []
            passages = []
            for item in references:
                facts = '; '.join(f'{label}: {formatar_valor(item[field], unit)}'
                                  for field, (_, label, unit) in CAMPOS_DO_CATALOGO.items()
                                  if item.get(field) is not None)
                passages.append(f'{item["model"]} ({item["variant"]}). {facts}. Fonte: {item["source_url"]}')
            cards, links = [], []
            values = {}
            if tool_context:
                action = catalog.escolher_acao(prompt, state)
                if specialists:
                    family = dominio_da_acao(action['name'])
                rich_catalog = bool(family and specialists[family][3] == 'local_guided_expert_rich')
                # A ferramenta atualiza o estado. O texto que ela retornaria ao chat
                # é descartado, deixando a redação inteira a cargo do modelo.
                _, cards = catalog.executar_acao(action, state, prompt)
                context = montar_contexto_da_resposta(catalog, prompt, action, state, cards, rich_catalog=rich_catalog)
                if use_references:
                    context, values = mapear_valores_para_referencias(context, atomic_actions=atomic_actions,
                                                       typed_actions=typed_actions, rich_catalog=rich_catalog)
                passages = [context]
                links = action.get('retail_links', [])
            turn = 'Pergunta: ' + prompt + ' Resposta:'
            evidence = 'Evidência: ' + ' '.join(passages) + ' ' if passages else ''
            if plan_last and evidence:
                prefix = history + 'Pergunta: ' + prompt + ' ' + evidence + 'Resposta:'
            else:
                prefix = history + evidence + turn
            def render(model_entry):
                config, tokenizer, model, _, _ = model_entry
                unavailable = tuple(index for marker, index in tokenizer._control_ids.items()
                                    if marker not in values)
                if beam_width == 1:
                    raw = gerar_texto(model, tokenizer, prefix, config['context'], device, block_repeats=True,
                                   max_new_tokens=max_new_tokens, forbidden_tokens=unavailable)
                else:
                    raw = gerar_com_busca_em_feixe(model, tokenizer, prefix, config['context'], device, width=beam_width,
                                        max_new_tokens=max_new_tokens, forbidden_tokens=unavailable)
                if not use_references:
                    return raw, raw
                text = restaurar_valores_referenciados(
                    raw, values, strict=action['name'] in ('compare_gpu_clearance', 'catalog_facts'),
                    require_all=action['name'] == 'compare_gpu_clearance',
                )
                return raw, text

            generated, answer = render(specialists[family] if family else single)
            selected_model = family
            if generalist is not None:
                current = verificar_fidelidade_aos_dados(answer, action, context)
                if not current[1]:
                    alternative_raw, alternative = render(generalist)
                    if verificar_fidelidade_aos_dados(alternative, action, context) > current:
                        generated, answer = alternative_raw, alternative
                        selected_model = 'generalista'
            row = {'prompt': prompt, 'answer': answer, 'evidence': passages}
            if family:
                row['expert'] = selected_model
            if use_references:
                row['raw_generated'] = generated
            if tool_context:
                state['messages'].extend([{'role': 'user', 'text': prompt}, {'role': 'assistant', 'text': answer}])
                card_summary = [f'{card["model"]} {formatar_reais(card["price_brl"])}'
                                + (' com foto' if card.get('image_url') else '')
                                for card in cards if card.get('merchant')]
                row.update({'text': answer, 'cards': cards, 'retail_links': links,
                            'answer': '\n'.join([answer, *card_summary,
                                                *('busca ' + link['merchant'] for link in links)])})
            turns.append(row)
            history += turn + ' ' + answer + ' '
        return turns
    return respond


def formatar_transcricao_markdown(ranking):
    """Organiza as conversas completas para leitura e revisão manual."""
    blocks = ['# Competição de hardware', 'Ofertas e cartões de loja usam dados simulados da prova.']
    for name, result in ranking:
        blocks.append(f'## {name}')
        blocks.append(f'{result["passed"]}/{result["total"]} roteiros · {result["reward"]} pontos')
        for row in result['cases']:
            verdict = 'Passou' if row['passed'] else 'Falhou'
            blocks.append(f'### {row["case"]} · {verdict}')
            for turn in row['turns']:
                blocks.append(f'**Usuário:** {turn["prompt"]}')
                blocks.append('**Resposta**\n\n' + (turn.get('text', turn['answer']) or '*(Resposta vazia.)*'))
                if turn.get('expert'):
                    blocks.append('**Especialista** · ' + turn['expert'])
                if turn.get('raw_generated') and not turn.get('text'):
                    blocks.append('**Saída rejeitada**\n\n' + turn['raw_generated'])
                if turn.get('cards'):
                    cards = [str(card.get('model', '')) for card in turn['cards']]
                    blocks.append('**Cartões**\n\n' + '\n'.join('- ' + card for card in cards))
                if turn.get('retail_links'):
                    blocks.append('**Lojas**\n\n' + '\n'.join('- ' + link['merchant'] for link in turn['retail_links']))
                if turn.get('evidence'):
                    blocks.append('**Fichas fornecidas ao modelo**\n\n' + '\n'.join(turn['evidence']))
    return '\n\n'.join(blocks) + '\n'


def principal():
    """Registra candidatos e protege a configuração em uso de promoção automática."""
    parser = argparse.ArgumentParser()
    parser.add_argument('checkpoints', nargs='*', type=Path)
    parser.add_argument('--catalog-context', action='store_true',
                        help='Também testa checkpoints com fichas verificadas no prompt.')
    parser.add_argument('--tool-context', action='store_true',
                        help='Também testa a geração com dados das ferramentas do chat.')
    parser.add_argument('--tool-only', action='store_true',
                        help='Avalia somente a variação com ferramentas.')
    parser.add_argument('--expert-manifest', type=Path, help='Avalia um conjunto roteado de checkpoints locais.')
    parser.add_argument('--generalist', type=Path, help='Gera uma alternativa quando o especialista falha na conferência.')
    parser.add_argument('--max-new-tokens', type=int, default=96,
                        help='Limite de tokens de resposta para cada turno.')
    parser.add_argument('--beam-width', type=int, choices=(1, 2, 3), default=1,
                        help='Quantidade de continuações concorrentes durante a geração.')
    args = parser.parse_args()
    if not 1 <= args.max_new_tokens <= 1024:
        parser.error('--max-new-tokens precisa estar entre 1 e 1024.')
    if args.generalist and not args.expert_manifest:
        parser.error('--generalist exige --expert-manifest.')
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    current = pontuar(agente_de_referencia)
    challengers = {}
    modes = [''] + ([' com fichas verificadas'] if args.catalog_context else [])
    modes += [' com ferramentas'] if args.tool_context else []
    if args.tool_only:
        modes = [' com ferramentas']
    for path in args.checkpoints:
        for mode in modes:
            scored = pontuar(candidato(path, device, catalog_context=mode == ' com fichas verificadas',
                                     tool_context=mode == ' com ferramentas', max_new_tokens=args.max_new_tokens,
                                     beam_width=args.beam_width))
            scored['eligible_for_manual_review'] = (
                scored['passed'] == scored['total'] and scored['reward'] >= current['reward']
                and scored['cases_with_citation_issues'] == 0
            )
            name = str(path) + mode
            challengers[name] = scored
    if args.expert_manifest:
        scored = pontuar(candidato(None, device, expert_manifest=args.expert_manifest, generalist_path=args.generalist,
                                 max_new_tokens=args.max_new_tokens, beam_width=args.beam_width))
        scored['eligible_for_manual_review'] = (scored['passed'] == scored['total']
                                                  and scored['cases_with_citation_issues'] == 0)
        name = str(args.expert_manifest) + (' com segunda geração' if args.generalist else '')
        challengers[name] = scored
    entries = [('local_agent', current), *challengers.items()]
    ranking = sorted(entries, key=lambda entry: (-entry[1]['reward'], -entry[1]['content_checks_met']))
    report = {'incumbent': current, 'challengers': challengers, 'active': 'local_agent',
              'max_new_tokens': args.max_new_tokens,
              'beam_width': args.beam_width,
              'ranking': [{'agent': name, 'passed': result['passed'], 'reward': result['reward'],
                           'content_checks_met': result['content_checks_met']}
                          for name, result in ranking],
              'rule': 'Conteúdo crítico vale até 30 pontos e uma falha crítica desconta seu peso. Todos os casos precisam passar para revisão manual.'}
    out = ROOT / 'artefatos' / f'agent_competition_{datetime.now():%Y%m%d_%H%M%S}.json'
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')
    out.with_suffix('.md').write_text(formatar_transcricao_markdown(ranking), encoding='utf8')
    print(json.dumps({'report': str(out), 'active_passed': current['passed'], 'total': current['total'],
                      'active_reward': current['reward'], 'max_reward': current['max_reward'],
                      'challengers': {key: {'passed': value['passed'], 'reward': value['reward']}
                                      for key, value in challengers.items()}}, ensure_ascii=False))


if __name__ == '__main__':
    principal()
