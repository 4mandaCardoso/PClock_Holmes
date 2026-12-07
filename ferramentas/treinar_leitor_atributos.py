"""Treina classificação de atributos e avalia frases reservadas e fichas oficiais."""

import json
import random
import sys
from datetime import datetime
from pathlib import Path

import torch
from torch.nn import functional as F

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nucleo.agente import CAMPOS_DO_CATALOGO
from nucleo.catalogo import carregar_catalogo
from nucleo.modelo_atributos import CUES, FIELDS, TransformerDeAtributos, codificar_atributo, confirmar_grupo_pela_pista
from nucleo.evidencias import formatar_valor


# Vocabulário de treino por atributo. Nomes de produtos e valores são apenas ruído.
TERMS = {
    'length': ['comprimento da GPU', 'medida de ponta a ponta', 'quantos mm de comprimento', 'tamanho físico da placa'],
    'vram': ['memória de vídeo', 'VRAM', 'memória gráfica', 'memória dedicada à placa de vídeo'],
    'socket': ['soquete', 'socket', 'encaixe do processador', 'encaixe da CPU'],
    'capacity': ['capacidade', 'capacidade do disco', 'quantos GB cabem no disco', 'capacidade útil'],
    'power': ['potência nominal', 'potência elétrica', 'watts', 'quantos W de potência'],
    'chip': ['chip', 'SoC', 'processador usado', 'qual microcontrolador equipa'],
    'clock': ['frequência máxima', 'clock', 'quantos MHz', 'velocidade de clock'],
    'sram': ['SRAM', 'memória estática', 'RAM estática', 'memória de dados estática'],
    'ram': ['memória RAM', 'RAM', 'memória principal', 'memória do sistema'],
    'flash': ['memória flash', 'flash para programa', 'flash', 'memória de programa'],
    'storage': ['armazenamento', 'SSD interno', 'espaço para arquivos', 'espaço de armazenamento'],
    'screen': ['diagonal da tela', 'tamanho da tela', 'polegadas do display', 'dimensões da tela'],
    'wireless': ['conectividade sem fio', 'Wi-Fi', 'Bluetooth', 'conexão wireless'],
    'cores': ['núcleos', 'cores', 'núcleos físicos', 'quantos núcleos'],
    'threads': ['threads', 'processadores lógicos', 'linhas de execução', 'threads de hardware'],
    'unknown': ['preço', 'frete', 'qual cor', 'quero conhecer', 'bom dia', 'obrigado',
                'tem a pronta entrega', 'cabe no meu orçamento', 'ano de fabricação'],
}

# Perguntas escritas separadamente dos moldes de treino. Ambiguidade deve gerar recusa.
RESERVED = {
    'length': ['De uma extremidade à outra da placa são quantos milímetros?', 'O comprimento dela é qual?'],
    'vram': ['Quantos gigas a GPU tem só de memória de vídeo?', 'E a vram, qual é?'],
    'socket': ['Em qual socket esse processador entra?', 'Qual é o soquete dele mesmo?'],
    'capacity': ['Qual a capacidade em gigas desse disco?', 'Cabe quanto nesse SSD, em GB de capacidade?'],
    'power': ['A potência que está na etiqueta é de quantos watts?', 'Qual a potência nominal da fonte?'],
    'chip': ['Que chip vem dentro desse aparelho?', 'Qual SoC ele traz de fábrica?'],
    'clock': ['Até que frequência chega esse chip?', 'O clock máximo chega a quantos MHz?'],
    'sram': ['Quanta SRAM sobra para as variáveis?', 'Ele tem quantos KB de SRAM?'],
    'ram': ['Com quanta RAM ele vem de fábrica?', 'Qual é a quantidade de memória principal?'],
    'flash': ['Quantos KB de flash para guardar o firmware?', 'Me diz a memória flash que ele traz de fábrica.'],
    'storage': ['E o armazenamento para meus jogos?', 'Quais opções de espaço interno para arquivos?'],
    'screen': ['De ponta a ponta na diagonal, são quantas polegadas de tela?', 'Qual é a diagonal do display?'],
    'wireless': ['Dá pra conectar pelo Bluetooth?', 'Esse modelo tem Wi-Fi embutido?'],
    'cores': ['Quantos núcleos físicos vieram nessa CPU?', 'E quantos cores tem esse processador?'],
    'threads': ['Qual é o total de threads desse processador?', 'Quantos processadores lógicos o sistema enxerga?'],
    'unknown': ['Qual o prazo da entrega?', 'Vale a pena comprar?', 'Qual é a RAM e o chip?',
                'Pode falar a potência e o comprimento?', 'O que você acha da marca?', 'Que cor está disponível?'],
}


def exemplos_de_treinamento(rng):
    """Varia moldes, contexto irrelevante e posição do atributo sem usar a prova."""
    templates = (
        'me diga {term}', 'qual número aparece em {term}', 'onde vejo {term} nisso',
        'tava conferindo aquela peça e queria confirmar {term}', '{term} por favor',
        'sobre o aparelho {sku} consegue ver {term} pra mim', 'é sobre {term} do modelo {sku}',
        'no papel que veio na caixa procurei {term}', 'pra minha lista só falta {term}',
        '{term} do equipamento {sku}, sabe?', 'fala de {term} daquela ficha',
    )
    rows = []
    classes = list(FIELDS)
    for key, terms in TERMS.items():
        for _ in range(450):
            term = rng.choice(terms)
            sku = f'{rng.choice(("BA", "ZK", "NE", "X"))}{rng.randrange(100, 9999)}'
            rows.append((rng.choice(templates).format(term=term, sku=sku), classes.index(key)))
    # Contextos sem relação com o atributo variam para reduzir o peso de moldes e nomes.
    noise = (
        'a o e na no desse do da produto aparelho mesmo tem fala qual me pode checar ficha '
        'esse modelo etiqueta informa ver máximo lista quero ajuda acho quanto quantos está '
        'junto normal preço prateleira caixa anotar testar depois mudar'.split()
    )
    for key, terms in TERMS.items():
        terms = [*terms, *CUES.get(key, ())]
        for _ in range(480):
            lead = rng.choices(noise, k=rng.randrange(9))
            tail = rng.choices(noise, k=rng.randrange(9))
            thing = rng.choice(terms)
            rows.append((' '.join([*lead, thing, *tail]), classes.index(key)))
        if key in CUES:
            rows.extend((CUES[key][0], classes.index(key)) for _ in range(48))
    for _ in range(320):
        left, right = rng.sample(classes[:-1], 2)
        lead = ' '.join(rng.choices(noise, k=rng.randrange(5)))
        separator = rng.choice((', ', ' e ', ' além de ', ' junto com '))
        rows.append((f'{lead} {rng.choice(TERMS[left])}{separator}{rng.choice(TERMS[right])}',
                     classes.index('unknown')))
    rng.shuffle(rows)
    return rows


@torch.inference_mode()
def avaliar(model, device):
    """Mede classe, campo e valor separadamente da pontuação do gerador causal."""
    model.eval()
    classes = list(FIELDS)
    by_field = {field: group for group, fields in FIELDS.items() for field in fields}
    reserved = [(text, key) for key, questions in RESERVED.items() for text in questions]
    data = ROOT / 'dados/grounded_dialogue/pairs.jsonl'
    official = {item['id']: item for item in carregar_catalogo() if item.get('verification') == 'verified'}
    fichas = [
        row for line in data.read_text(encoding='utf-8').splitlines()
        if (row := json.loads(line))['split'] == 'test' and row['group_id'] in official
    ]
    rows = []
    for row in fichas:
        item = official[row['group_id']]
        label = row['response'].rsplit(' para ', 1)[-1].removesuffix('.')
        key = next(key for key, (_, name, _) in CAMPOS_DO_CATALOGO.items()
                   if name == label and item.get(key) is not None)
        rows.append((row['prompt'], by_field[key], key, item))
    model_inputs = [text for text, _ in reserved] + [text for text, *_ in rows]
    probabilities = model(torch.tensor([codificar_atributo(text) for text in model_inputs], device=device)).softmax(-1)
    result = {'reserved': [], 'catalog': [], 'reserved_guarded': [], 'catalog_guarded': []}
    tests = [(text, group, None, None) for text, group in reserved] + rows
    for (text, target, exact, item), probs in zip(tests, probabilities.tolist()):
        predicted = classes[max(range(len(classes)), key=probs.__getitem__)]
        record = {'question': text, 'expected': target, 'selected': predicted,
                  'score': max(probs), 'passed': predicted == target}
        if item is not None:
            field = next((key for key in FIELDS[predicted] if item.get(key) is not None), None)
            value = formatar_valor(item[field], CAMPOS_DO_CATALOGO[field][2]) if field else None
            record.update({'model': item['model'], 'expected_field': exact, 'field': field, 'value': value,
                           'source': item['source_url'], 'passed': field == exact})
        section = 'catalog' if item is not None else 'reserved'
        result[section].append(record)
        selected = confirmar_grupo_pela_pista(model, text, device)
        guarded = {**record, 'selected': selected, 'passed': selected == target}
        if item is not None:
            chosen = next((key for key in FIELDS[selected] if item.get(key) is not None), None)
            guarded.update({'field': chosen, 'passed': chosen == exact,
                            'value': formatar_valor(item[chosen], CAMPOS_DO_CATALOGO[chosen][2]) if chosen else None})
        result[section + '_guarded'].append(guarded)
    return result


def principal():
    rng = random.Random(104)
    torch.manual_seed(104)
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    model = TransformerDeAtributos().to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.002)
    rows = exemplos_de_treinamento(rng)
    inputs = torch.tensor([codificar_atributo(text) for text, _ in rows], device=device)
    labels = torch.tensor([label for _, label in rows], device=device)
    # A quantidade de épocas é fixa e a prova não participa da seleção de pesos.
    for epoch in range(12):
        model.train()
        for batch in torch.randperm(len(rows), device=device).split(96):
            loss = F.cross_entropy(model(inputs[batch]), labels[batch])
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            optimizer.step()
        print(f'Época {epoch + 1}: {loss.item():.4f}', flush=True)
    result = avaliar(model, device)
    run = ROOT / 'artefatos' / f'field_transformer_{datetime.now():%Y%m%d_%H%M%S}'
    run.mkdir()
    torch.save(model.state_dict(), run / 'weights.pt')
    (run / 'reading_report.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    for name, cases in result.items():
        print(name, sum(row['passed'] for row in cases), '/', len(cases))
    print(run)


if __name__ == '__main__':
    principal()
