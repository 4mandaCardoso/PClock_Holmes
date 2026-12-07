"""Prepara conversas sintéticas do domínio para treinar o gerador de texto."""

import argparse
import hashlib
import json
import random
import sys
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from competir_agentes import CASES
from nucleo.agente import Agente, CAMPOS_DO_CATALOGO, normalizar_texto
from nucleo.evidencias import formatar_valor
from nucleo.contexto_resposta import codificar_referencias_de_valores, mapear_valores_para_referencias, montar_contexto_da_resposta


def cenarios():
    """Gera diálogos com novas perguntas, números e trajetórias por tópico."""
    for hello in ('Oi Holmes', 'Boa noite, tudo certo?', 'Opa, beleza?', 'Oi! Posso tirar uma dúvida?'):
        yield (hello, 'Pra que serve memória RAM mesmo?', 'E pra jogos serve?')
        yield (hello, 'Como funciona um SSD?', 'RAM e SSD fazem a mesma coisa?')
    yield ('Me explica o que é RAM em palavras simples', '20 GB de RAM serviriam para mim?')
    yield ('Estou perdido com o computador', 'Ele não liga', 'Uma luz acende quando aperto o botão')
    yield ('Ao ligar o gabinete, o monitor diz sem vídeo', 'O que devo observar?')
    yield ('Chegou um notebook com bateria estufada',)
    yield ('Apareceu cheiro de queimado ao conectar meu desktop',)
    yield ('Preciso interpretar os bipes ao ligar a máquina',)
    yield ('Um incidente mostrou WHEA UNCORRECTABLE ERROR ao sair de um jogo',)
    yield ('A máquina reiniciou com erro PAGE FAULT IN NONPAGED AREA',)
    yield ('Vi MEMORY MANAGEMENT depois do reinício',)
    yield ('O notebook ligou com NO BOOT DEVICE',)
    yield ('O notebook esquenta demais durante as reuniões',)
    for length in range(185, 391, 5):
        for offset in (-16, -8, 0, 10, 24):
            limit = length + offset
            yield (f'Minha placa de vídeo mede {length} mm. O gabinete suporta no máximo {limit} mm. Ela encaixa?',)
            cm = f'{length // 10},{length % 10}'
            yield (f'A GPU tem {cm} cm. O limite do gabinete é {limit} mm. Dá para encaixar?',)
    for budget in range(1700, 9100, 175):
        yield ('Me ajuda a montar um PC', f'Posso gastar R$ {budget:,}'.replace(',', '.') + ' e vou jogar',
               '1080p, sem monitor')
        yield ('Queria montar meu PC', f'Tenho {budget} reais para estudar', 'Tenho monitor e teclado, só o PC')
        for device in ('notebook', 'celular', 'console'):
            yield (f'Tem como me ajudar a escolher um {device} de até R$ {budget}?',)
        # Os preços fictícios são explicitamente informados pelo usuário.
        yield (f'Quero escolher um celular de até R$ {budget}',
               f'Opção Azul por R$ {budget-120}; Opção Cinza por R$ {budget+240}')
    yield ('Você conhece uma receita de torta?',)
    yield ('Me fala de um filme para ver à noite',)
    yield ('Minha tela azul foi rápida e só consegui ler metade do código',)


def cenarios_de_varejo():
    """Gera pedidos e retornos de loja sintéticos separados da fixture de competição."""
    for store in ('KaBuM', 'Americanas', 'ibyte', 'Bemol', 'Amazon', 'Pichau', 'Mercado Livre', 'Magalu'):
        for kind in ('DDR4', 'DDR5'):
            yield (f'Busque na {store} uma memória RAM {kind} com fotos, por favor.',)
            for budget in (280, 630, 920):
                yield (f'Procura uma RAM {kind} de até R$ {budget} na {store} pra mim?',)
    yield ('Você consegue procurar consoles em alguma loja agora?',)


def cenarios_variados_de_ferramentas(agent):
    """Acrescenta comparações com variantes e conversas com troca de assunto."""
    items = [item for item in agent.items if item.get('verification') == 'verified']
    for first, second in combinations(items, 2):
        if first['kind'] != second['kind']:
            continue
        for field, (_, label, _) in CAMPOS_DO_CATALOGO.items():
            if first.get(field) is None and second.get(field) is None:
                continue
            yield (f'Dá pra comparar {label} entre {first["variant"]} e {second["variant"]}?',)
    for item in items:
        for field, (_, label, _) in CAMPOS_DO_CATALOGO.items():
            if item.get(field) is not None:
                yield (f'Me fala sobre {item["variant"]}', f'Qual é a medida de {label} dele?')
        # Lacunas precisam aparecer no treino para o gerador aprender a admiti-las.
        group = {
            'microcontroller': ('flash', 'SRAM', 'frequência'),
            'phone': ('diagonal da tela', 'armazenamento', 'chip'),
            'gpu': ('comprimento', 'VRAM'),
            'console': ('memória RAM', 'armazenamento'),
        }.get(item['kind'], ())
        for label in group:
            yield (f'Na ficha de {item["variant"]} aparece o dado de {label}? Pode confirmar?',)
    for opener in ('Oi, queria ajuda com uma peça', 'Boa tarde', 'Opa, deu um problema aqui'):
        for diagnostic in ('O notebook mostra no boot device ao reiniciar',
                           'Peguei o código MEMORY_MANAGEMENT nesse Windows',
                           'Ao ligar aparecem 4 bipes curtos',
                           'O computador liga sem vídeo e o monitor está ligado',
                           'A bateria do meu notebook está inchada'):
            yield (opener, diagnostic)
    for opening in ('E aí, Holmes', 'Oi, bom dia!', 'Boa tarde, tudo bem?', 'Olá, boa noite',
                    'Olá, quanto tempo', 'Opa, e aí?', 'Oii', 'Bom dia, tudo bem por aí?'):
        yield (opening,)
    for device in ('notebook', 'laptop', 'celular', 'computador portátil'):
        yield (f'A bateria do meu {device} tá inchada e o aparelho ainda liga, o que faço?',)
        yield (f'Encontrei a bateria estufada no meu {device}. Tenho medo de ligar.',)
        yield (f'O {device} ficou com cheiro de queimado quando coloquei no carregador.',)
    for budget in (380, 510, 775, 1080):
        yield (f'Consulte RAM DDR4 online até R$ {budget}, por gentileza.',
               'Pode olhar fora do catálogo também?')
        yield (f'Veja opções de RAM DDR5 online até R$ {budget}.',
               'Aliás, qual a diagonal da tela do iPhone 16 padrão?')


def cenarios_de_validacao_dos_especialistas():
    """Fornece exemplos novos de seleção e teste para domínios com pouca validação."""
    yield 'validation', ('Quando conectei a fonte do micro, saiu fumaça do gabinete.',)
    yield 'validation', ('A tela mostrou MEMORY MANAGEMENT depois de reiniciar duas vezes.',)
    yield 'validation', ('O desktop está com o monitor sem sinal desde ontem.',)
    yield 'validation', ('Está aparecendo NO BOOT DEVICE antes do Windows.',)
    yield 'test', ('Bateria inchada na parte de baixo do portátil. Preciso salvar arquivos.',)
    yield 'test', ('Vi WHEA UNCORRECTABLE ERROR no meio da edição de vídeo.',)
    yield 'test', ('O desktop faz bipes ao ligar e o monitor continua apagado.',)
    yield 'test', ('O Windows exibiu PAGE FAULT IN NONPAGED AREA e reiniciou.',)
    yield 'validation', ('Confere o socket usado pelo Ryzen 5 7600 para minha lista.',)
    yield 'validation', ('Me fala a diagonal da tela que consta na ficha do iPhone 16.',)
    yield 'validation', ('Dá para comparar o chipset do Raspberry Pi Pico 2 com o Pico 2 W?',)
    yield 'test', ('Para a planilha, que frequência a ficha do ESP32-S3 indica?',)
    yield 'test', ('Quais tamanhos de armazenamento o Xbox Series S traz de fábrica?',)
    yield 'test', ('Preciso saber a SRAM indicada no Arduino UNO R3.',)
    yield 'validation', ('Olá, bom dia',)
    yield 'validation', ('Queria entender o que é um SSD com uma explicação rápida.',)
    yield 'validation', ('O que é RAM na prática? É a mesma coisa que o SSD?',)
    yield 'test', ('Boa tarde, Holmes',)
    yield 'test', ('Pra que serve uma memória RAM no computador?',)
    yield 'test', ('Obrigado pela ajuda!',)


def montar_registros(guided=False, expanded=False, rich_catalog=False):
    """Reaproveita respostas determinísticas e fichas verificadas como supervisão."""
    agent = Agente()
    agent.consultar_varejo = lambda *args: ([], [])
    excluded_prompts = {normalizar_texto(p) for _, prompts, _ in CASES for p in prompts}
    groups = list(cenarios())
    if guided:
        groups.extend(cenarios_de_varejo())

        def simulated_offers(kind, generation, preferred=()):
            supported = ('KaBuM!', 'Americanas', 'ibyte', 'Bemol')
            shops = [name for name in supported if not preferred or name in preferred]
            if kind != 'ram':
                return [], []
            cards = [{'merchant': shop, 'model': 'Módulo ' + (generation or 'DDR4'),
                      'price_brl': str(385 + index * 95), 'image_url': 'fixture'}
                     for index, shop in enumerate(shops)]
            return cards, shops

        agent.consultar_varejo = simulated_offers
    if expanded:
        groups.extend(cenarios_variados_de_ferramentas(agent))
    for index, prompts in enumerate(groups):
        split = 'test' if index % 19 == 0 else 'validation' if index % 23 == 0 else 'train'
        history = []
        state = {'cart': [], 'messages': []}
        for prompt in prompts:
            action = agent.escolher_acao(prompt, state)
            response, cards = agent.executar_acao(action, state, prompt)
            if action['name'] not in ('clarify', 'offers') and normalizar_texto(prompt) not in excluded_prompts:
                row = {'group_id': f'dialogue-{index}', 'split': split, 'history': list(history),
                       'prompt': prompt, 'response': response, 'origin': 'local_dialogue_distillation'}
                if guided:
                    row['evidence'] = montar_contexto_da_resposta(agent, prompt, action, state, cards, rich_catalog=rich_catalog)
                yield row
            history.extend(({'role': 'prompter', 'text': prompt}, {'role': 'assistant', 'text': response}))
            if normalizar_texto(prompt) in excluded_prompts:
                break
    for item in agent.items:
        if item['verification'] != 'verified' or not item.get('source_url'):
            continue
        for key, (_, label, unit) in CAMPOS_DO_CATALOGO.items():
            if item.get(key) is None:
                continue
            title = item['model']
            value = formatar_valor(item[key], unit)
            for pattern in ('Na ficha oficial de {title}, o que consta em {label}?',
                            'Preciso do dado de {label} de {title} para uma lista.',
                            'Veja pra mim {label} desse modelo: {title}.',
                            'Quero saber sobre {label} de {title}, com a fonte.'):
                prompt = pattern.format(title=title, label=label)
                if normalizar_texto(prompt) in excluded_prompts:
                    continue
                row = {'group_id': item['id'], 'split': 'train', 'prompt': prompt,
                       'response': f'Para {title}, a ficha informa {label} de {value}.\n\nFonte: {item["source_url"]}',
                       'origin': 'local_verified_fact_distillation'}
                if guided:
                    action = {'name': 'catalog_facts', 'id': item['id'], 'fields': [key]}
                    row['evidence'] = montar_contexto_da_resposta(agent, prompt, action, {}, [], rich_catalog=rich_catalog)
                yield row


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--guided', action='store_true', help='Inclui os dados das ferramentas.')
    parser.add_argument('--expanded', action='store_true', help='Amplia comparações e mudanças de assunto.')
    parser.add_argument('--value-references', action='store_true', help='Ensina a citar valores exatos das ferramentas.')
    parser.add_argument('--atomic-actions', action='store_true', help='Usa tokens inteiros de ações e referências.')
    parser.add_argument('--typed-actions', action='store_true', help='Distingue riscos, erros e lacunas nos marcadores.')
    parser.add_argument('--plan-last', action='store_true', help='Coloca os dados logo antes da resposta.')
    parser.add_argument('--experts', action='store_true', help='Prepara conjuntos de validação por domínio.')
    parser.add_argument('--rich-catalog', action='store_true', help='Copia nomes, atributos, fontes e diferenças verificadas.')
    args = parser.parse_args()
    if args.expanded and not args.guided:
        parser.error('--expanded exige --guided.')
    if args.value_references and not args.expanded:
        parser.error('--value-references exige --expanded.')
    if args.atomic_actions and not args.value_references:
        parser.error('--atomic-actions exige --value-references.')
    if args.typed_actions and not args.atomic_actions:
        parser.error('--typed-actions exige --atomic-actions.')
    if args.plan_last and not args.typed_actions:
        parser.error('--plan-last exige --typed-actions.')
    if args.experts and not args.plan_last:
        parser.error('--experts exige --plan-last.')
    if args.rich_catalog and not args.experts:
        parser.error('--rich-catalog exige --experts.')
    folder_name = ('guided_expert_rich_dialogue' if args.rich_catalog else 'guided_expert_dialogue'
                   if args.experts else 'guided_last_dialogue'
                   if args.plan_last else 'guided_typed_dialogue'
                   if args.typed_actions else 'guided_atomic_dialogue' if args.atomic_actions else
                   'guided_reference_dialogue' if args.value_references else
                   'guided_expanded_dialogue' if args.expanded else 'guided_dialogue' if args.guided else 'free_dialogue')
    folder = ROOT / 'dados' / folder_name
    folder.mkdir(exist_ok=True)
    records = list(montar_registros(args.guided, args.expanded, args.rich_catalog))
    if args.experts:
        agent = Agente()
        agent.consultar_varejo = lambda *args: ([], [])
        excluded = {normalizar_texto(prompt) for _, prompts, _ in CASES for prompt in prompts}
        for index, (split, prompts) in enumerate(cenarios_de_validacao_dos_especialistas()):
            prompt = prompts[0]
            if normalizar_texto(prompt) in excluded:
                continue
            state = {'cart': [], 'messages': []}
            action = agent.escolher_acao(prompt, state)
            answer, cards = agent.executar_acao(action, state, prompt)
            records.append({'group_id': f'expert_holdout_{index}', 'split': split, 'prompt': prompt,
                            'response': answer, 'evidence': montar_contexto_da_resposta(agent, prompt, action, state, cards,
                                                                             rich_catalog=args.rich_catalog),
                            'origin': 'local_dialogue_distillation'})
    if args.value_references:
        for row in records:
            row['evidence'], values = mapear_valores_para_referencias(row['evidence'], atomic_actions=args.atomic_actions,
                                                        typed_actions=args.typed_actions, rich_catalog=args.rich_catalog)
            row['response'] = codificar_referencias_de_valores(row['response'], values, rich_catalog=args.rich_catalog)
            if args.plan_last:
                row['evidence_after'] = True
    # Retira pares duplicados antes de separar a avaliação. Mantém turnos que
    # dependem do histórico mesmo quando o pedido final, sozinho, é idêntico.
    signatures = {}
    for row in sorted(records, key=lambda row: ('train', 'validation', 'test').index(row['split'])):
        signature = tuple(normalizar_texto(turn['text']) for turn in row.get('history', ()))
        signatures.setdefault((*signature, normalizar_texto(row['prompt'])), row)
    records = list(signatures.values())
    random.Random(223).shuffle(records)
    payload = ''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in records).encode('utf-8')
    (folder / 'pairs.jsonl').write_bytes(payload)
    print({'counts': {key: sum(row['split'] == key for row in records)
                      for key in ('train', 'validation', 'test')}, 'sha256': hashlib.sha256(payload).hexdigest()})
