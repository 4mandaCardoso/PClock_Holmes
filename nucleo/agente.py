import json
import re
import unicodedata
from decimal import Decimal
from pathlib import Path
from .catalogo import carregar_catalogo, buscar_por_id
from .compatibilidade import verificar_compatibilidade
from .busca import BM25
from .compras import DEVICE_TERMS, comparar_ofertas, formatar_reais, ler_ofertas
from .diagnostico import (
    ETAPAS_INICIALIZACAO, WINDOWS, classificar_sintoma, extrair_pistas, ler_codigo_de_parada,
    reconhecer_erros, responder_codigo_de_erro, responder_sintoma,
)
from .varejo import FORA_DO_VAREJO_TECNICO, QUERIES, STORE_NAMES, buscar_ofertas, links_de_busca_das_lojas, oferta_em_escopo
from .evidencias import comparar_evidencias, formatar_valor
from .explicacoes_hardware import GUIAS, explicar, topico_explicacao
from .modelo_atributos import ler_campo_verificado
from .classificador_intencoes import prever_intencao_neural
from .girias import expandir_girias
from .glossario import GLOSSARIO, encontrar_conceito
from .interpretador_estruturado import interpretar_pedido_estruturado
from .pesquisa_web import eh_relevante_para_hardware, extrair_termo_de_pesquisa, pesquisar_wikipedia
from .projetos_carrinho import analisar_alertas_do_carrinho, sugerir_complementos_do_carrinho

ROOT = Path(__file__).resolve().parents[1]

# Associa palavras do usuário às categorias do catálogo local.
TERMOS_POR_CATEGORIA = {
    'cpu': ('processador', 'processadores', 'cpu', 'cpus', 'ryzen', 'core i5'),
    'gpu': ('placa de vídeo', 'placa de video', 'placas de vídeo', 'placas de video', 'gpu', 'gpus',
            'rtx', 'gtx', 'geforce', 'radeon'),
    'motherboard': ('placa-mãe', 'placas-mãe', 'placa mae', 'placas mae', 'motherboard'),
    'ram': ('memória ram', 'memoria ram', 'ram'),
    'case': ('gabinete', 'gabinetes'),
    'psu': ('fonte de alimentação', 'fonte de alimentacao', 'fonte', 'fontes'),
    'ssd': ('ssd', 'ssds', 'armazenamento'),
    'laptop': ('notebook', 'notebooks', 'laptop'),
    'microcontroller': ('microcontrolador', 'microcontroladores', 'arduino', 'esp32'),
    'phone': ('celular', 'celulares', 'smartphone', 'smartphones', 'iphone'),
    'console': ('console', 'consoles', 'videogame', 'playstation', 'ps5', 'xbox'),
    'monitor': ('monitor', 'monitores'),
    'keyboard': ('teclado', 'teclados'),
    'mouse': ('mouse', 'mouses'),
    'headset': ('headset', 'headsets', 'fone de ouvido', 'fones de ouvido', 'fone'),
    'cooler': ('cooler', 'coolers', 'water cooler', 'watercooler', 'air cooler'),
    'hdd': ('hd interno', 'hd externo', 'disco rigido', 'disco rígido', 'hdd'),
    'webcam': ('webcam', 'webcams'),
    'router': ('roteador', 'roteadores'),
    'tablet': ('tablet', 'tablets'),
    'chair': ('cadeira gamer', 'cadeira'),
    'microphone': ('microfone', 'microfones'),
    'ups': ('nobreak', 'nobreaks'),
}
# Modelos citados pelo usuário que refinam a busca nas lojas.
TERMO_DE_PRODUTO = re.compile(
    r'\b(?:(?:rtx|gtx|rx|arc) ?[a-z]?\d{3,4}(?: (?:ti|super|xtx|xt))?'
    r'|ryzen [3579](?: \d{4}[a-z0-9]*)?'
    r'|core i[3579](?: \d{4,5}[a-z]*)?|i[3579] \d{4,5}[a-z]*'
    r'|arduino(?: (?:uno|nano|mega|leonardo|due))?(?: r[34])?|esp ?32(?: [a-z]\d)?|raspberry pi(?: (?:pico|zero|\d))?'
    r'|iphone \d{1,2}(?: (?:pro|max|plus|mini))*|galaxy [a-z]\d{1,3}\w*|xbox series [sx]|playstation \d|ps[45])\b'
)
NOMES_TOPICO_PT = {
    'ram': 'memória RAM', 'ssd': 'SSD', 'cpu': 'processador',
    'gpu': 'placa de vídeo', 'motherboard': 'placa-mãe',
    'case': 'gabinete', 'psu': 'fonte', 'laptop': 'notebook',
    'microcontroller': 'microcontroladores', 'phone': 'celular', 'console': 'console',
    'monitor': 'monitor', 'keyboard': 'teclado', 'mouse': 'mouse',
    'headset': 'headset/fone', 'cooler': 'cooler', 'hdd': 'HD',
    'webcam': 'webcam', 'router': 'roteador', 'tablet': 'tablet',
    'chair': 'cadeira gamer', 'microphone': 'microfone', 'ups': 'nobreak',
}
PEDIDO_DE_DEFINICAO = re.compile(
    r'\b(?:o que (?:e|sao|significa|seria|quer dizer)|que e|(?:pra|para) que serve\w*|como funciona\w*'
    r'|oque e|explica|explique|o que voce sabe sobre|me (?:fala|fale|conta|conte) (?:sobre|de|do|da)'
    r'|(?:fale|fala|conte|quero saber) sobre)\b'
)
PEDIDO_DE_APROFUNDAMENTO = re.compile(
    r'(?:e )?(?:(?:eu )?(?:quero que voce|gostaria que voce) |(?:voce )?pode )?'
    r'(?:(?:me )?(?:explica|explique|explicar|fal(?:a|e|ar)|cont(?:a|e|ar)) (?:mais|melhor|com mais detalhes)'
    r'|(?:quero )?mais detalhes|pode detalhar|detalh(?:a|e)|como funciona(?:m)?)(?: sobre (?:el[ae]s?|isso)| por favor)?'
)
PEDIDO_DE_RESUMO = re.compile(r'\b(?:resum\w*|em poucas palavras|bem curto|resposta curta)\b')
PEDIDO_DE_PESQUISA = re.compile(
    r'\b(?:pesquis[ae]|pesquisar|(?:procur[ae]|busc[ae]) na (?:internet|web)|na internet|no google'
    r'|na wikipedia|da uma pesquisada)\b'
)
PERGUNTA_ABERTA = re.compile(
    r'^(?:e )?(?:voce sabe )?(?:me (?:diz|fala) )?'
    r'(?:o que (?:e|sao|significa|quer dizer)(?! (?:melhor|pior|mais|bom|boa|recomend))|quem (?:e|foi|sao|eram)'
    r'|qual (?:e )?a capital|onde fica|quando foi)\b'
)
PEDIDO_DE_REPETICAO = re.compile(
    r'(?:e )?(?:o que|que|hein|hum+|hm+|ahn|como assim|como|nao entendi(?: nada)?|nao entendi o que voce disse'
    r'|explica (?:de novo|melhor)|repete|pode repetir)'
)
PEDIDO_DE_SOLUCAO = re.compile(
    r'(?:e )?(?:o que (?:eu )?(?:faco|devo fazer|fazer|pode ser)|e agora|como (?:resolvo|resolver|arrumo|conserto)'
    r'|qual (?:a|e a) solucao|o que voce sugere|me ajuda)'
)
PEDIDO_DE_OPINIAO = re.compile(
    r'\b(?:o que voce acha|oq voce acha|qual voce recomenda|qual compensa mais|vale a pena|o que me diz|qual escolheria)\b'
)
REFINAMENTO_CRITERIO = re.compile(
    r'\b(?:desempenho|performance|mais potente|mais forte|topo de linha|melhor|custo beneficio|intermediari[oa]|'
    r'mais barat[oa]|menor preco|outras? opcoes|outros? modelos|nvidia|geforce|rtx|amd|radeon|intel|asus|msi|gigabyte|logitech)\b'
)


GPU_RECENTE = re.compile(r'\b(?:mais recentes?|mais nov[oa]s?|ultima geracao|lancamentos?)\b')
GPU_SERIE = re.compile(r'\b(rtx|rx)\s+(\d{2})\d{2}\b|\barc\s+([a-z])\d{3}\b')
RETOMA_MARCA = re.compile(
    r'(?:e )?(?:s[oó] |apenas )?(?:da |do |de |a |o )?(amd|nvidia|intel|geforce|radeon|asus|msi|gigabyte|kingston|corsair)'
)
RETOMA_PRECO = re.compile(r'(?:e )?(?:quanto (?:custa|sai)(?: (?:ela|ele|essa|esse))?|qual (?:e )?o preco|ver precos?|tem em estoque)')


def pedido_tecnico(texto):
    return not FORA_DO_VAREJO_TECNICO.search(texto) and (
        eh_relevante_para_hardware(texto, '') or bool(re.search(
            r'\b(?:pc|desktop|fonte de alimentacao|componentes? eletronicos?|sensores?|resistores?|capacitores?|'
            r'diodos?|reles?|atmega\w*|stm32\w*|(?:lm|ne)\d{3,5})\b',
            texto,
        ))
    )


def extrair_criterio_e_marca(plain: str) -> tuple[str, str | None]:
    criterio = 'preco'
    if re.search(r'\b(?:desempenho|performance|melhor|potente|forte|topo de linha|jogos pesados|4k|1440p|ray tracing|blender|render)\b', plain):
        criterio = 'desempenho'
    elif re.search(r'\b(?:custo beneficio|intermediari[oa]|equilibrad[oa])\b', plain):
        criterio = 'custo_beneficio'
    elif re.search(r'\b(?:barat[oa]|menor preco|mais em conta|economi\w*)\b', plain):
        criterio = 'preco'
    marca = None
    for m in ('nvidia', 'geforce', 'rtx', 'amd', 'radeon', 'intel', 'asus', 'msi', 'gigabyte', 'galax', 'kingston', 'corsair', 'samsung', 'lg', 'dell', 'lenovo', 'acer', 'logitech', 'razer', 'redragon'):
        if re.search(rf'\b{m}\b', plain):
            marca = 'rtx' if m in ('nvidia', 'geforce', 'rtx') else ('rx' if m in ('amd', 'radeon') else m)
            break
    return criterio, marca
EXPLANATIONS = {
    'cpu': 'O processador (CPU) executa instruções dos programas. Para escolher um, considere uso, placa-mãe compatível, refrigeração e orçamento.',
    'gpu': 'A placa de vídeo (GPU) processa gráficos e também pode acelerar renderização. Confira a aplicação, memória, dimensões e alimentação exigida.',
    'motherboard': 'A placa-mãe conecta processador, memória, armazenamento e outros dispositivos. Socket e geração de RAM são pontos de partida; a BIOS também precisa ser verificada.',
    'ram': (
        'RAM é a memória de trabalho temporária do computador. Quando você abre o navegador ou um jogo, '
        'o computador carrega na RAM os dados que precisa acessar rapidamente. Mais RAM dá espaço '
        'para manter mais coisas abertas. Se a que você tem já sobra, aumentar a capacidade pode mudar pouco.\n\n'
        'O SSD guarda seus arquivos mesmo quando o PC está desligado. A RAM perde o conteúdo ao desligar. '
        'Se você estiver pensando em melhorar seu PC, me diga o que costuma ficar aberto ao mesmo tempo.'
    ),
    'case': 'O gabinete abriga os componentes. Verifique formato da placa-mãe, espaço para a GPU e refrigeração, incluindo radiadores.',
    'psu': 'A fonte converte energia para os componentes. Potência, conectores, qualidade e dimensões precisam ser adequados ao conjunto.',
    'ssd': (
        'O SSD guarda o sistema, os programas e seus arquivos mesmo com o computador desligado. '
        'Ele ajuda, por exemplo, a reduzir a espera para abrir um jogo quando você sai de um HD.\n\n'
        'Para um upgrade, vale conferir quanto espaço você precisa e qual formato e interface seu PC aceita. '
        'M.2 é um formato. Um SSD M.2 pode usar SATA ou NVMe, dependendo do modelo e do slot.'
    ),
    'laptop': 'Notebooks reúnem os componentes em uma configuração específica. Compare o SKU, a memória, o processador, a tela e a possibilidade de upgrade.',
    'microcontroller': 'Um microcontrolador reúne CPU, memória e periféricos para controlar sensores e atuadores. Para escolher a placa, comece pelos pinos, pelos níveis lógicos, pela alimentação e pelos protocolos de que o projeto precisa.',
    'phone': 'Em celulares, vale conferir a variante, o armazenamento e a tela. Se você prefere câmera, jogos ou autonomia, diga qual é a prioridade para eu orientar a comparação.',
    'console': 'Para comparar consoles, comece pelos jogos que você quer usar, pelo armazenamento e pela necessidade de leitor de discos. O custo dos jogos e das assinaturas também entra no orçamento.',
    'monitor': 'Na escolha de um monitor, olhe o tamanho da tela, a resolução (Full HD, 1440p ou 4K), o tipo de painel (IPS, VA ou OLED) e a taxa de atualização (Hz).',
    'keyboard': 'Para escolher um teclado, defina o layout (ABNT2 ou ANSI), o formato (completo, TKL ou 60%) e o tipo de switch (membrana ou mecânico).',
    'mouse': 'Em mouses, o mais importante é a pegada, o peso, o sensor e se você prefere com fio ou sem fio.',
    'headset': 'Em headsets e fones, compare conforto, isolamento, qualidade do microfone e o tipo de conexão (P2, USB ou sem fio).',
    'cooler': 'O cooler remove o calor do processador. Confira compatibilidade com o soquete, altura máxima no gabinete ou espaço para radiador.',
    'hdd': 'O HD (disco rígido) oferece grande espaço por menor custo por gigabyte, ideal para backup e arquivos grandes, embora seja bem mais lento que um SSD.',
    'webcam': 'Em webcams, confira a resolução real (1080p ou superior), taxa de quadros e comportamento em pouca luz.',
    'router': 'Em roteadores, observe o padrão Wi-Fi (Wi-Fi 5, 6 ou 6E), portas Gigabit e cobertura necessária para o ambiente.',
    'tablet': 'Em tablets, compare tela, armazenamento, memória RAM, suporte a caneta e o sistema operacional.',
    'chair': 'Em cadeiras, priorize ergonomia, ajuste de altura e lombar, material do revestimento e peso suportado.',
    'microphone': 'Em microfones, escolha entre condensador ou dinâmico conforme o ruído do ambiente, além da conexão (USB ou XLR).',
    'ups': 'O nobreak protege contra quedas de energia e dá tempo de desligar o PC com segurança. Confira a potência em VA/Watts compatível com sua fonte.',
}
CAMPOS_DO_CATALOGO = {
    'length_mm': (r'\b(?:comprimento|quantos mm|mede)\b', 'comprimento da GPU', 'mm'),
    'vram_gb': (r'\b(?:vram|memoria de video)\b', 'memória de vídeo', 'GB'),
    'socket': (r'\b(?:socket|soquete)\b', 'soquete', ''),
    'capacity_gb': (r'\b(?:capacidade|quantos gb)\b', 'capacidade', 'GB'),
    'watts': (r'\b(?:watts|potencia)\b', 'potência nominal', 'W'),
    'chip': (r'\b(?:chip|soc|qual microcontrolador|qual processador|processador usado)\b', 'chip', ''),
    'pinout': (r'\b(?:pinos?|gpio)\b', 'pinos e GPIO', ''),
    'clock_mhz': (r'\b(?:clock|frequencia|quantos mhz)\b', 'frequência máxima', 'MHz'),
    'sram_kb': (r'\b(?:sram|ram)\b', 'SRAM', 'KB'),
    'ram_gb': (r'\bram\b|\bmemoria do console\b', 'memória RAM', 'GB'),
    'flash_kb': (r'\bflash\b', 'memória flash', 'KB'),
    'flash_mb': (r'\bflash\b', 'memória flash', 'MB'),
    'storage_options': (r'\b(?:armazenamento|ssd interno)\b', 'armazenamento', ''),
    'storage_gb': (r'\b(?:armazenamento|ssd interno)\b', 'armazenamento', 'GB'),
    'screen_inches': (r'\b(?:tela|polegadas)\b', 'diagonal da tela', 'polegadas'),
    'wireless': (r'\b(?:wi fi|wifi|bluetooth)\b', 'conectividade sem fio', ''),
    'cores': (r'\b(?:nucleos|cores)\b', 'núcleos', ''),
    'threads': (r'\bthreads\b', 'threads', ''),
}
CAMPOS_ALTERNATIVOS = (
    ('sram_kb', 'ram_gb'), ('flash_kb', 'flash_mb'), ('storage_options', 'storage_gb'),
)
COMPARISON = re.compile(r'\b(?:compar\w*|diferencas?|diferem|versus|vs|o que muda|muda muito|qual e melhor|qual (?:dos dois|deles) tem)\b')
CONTINUACAO_SOBRE_ATRIBUTO = re.compile(
    r'(?:e )?(?:(?:ele|ela) tem )?(?:(?:qual|quanto|quanta) (?:e |de )?)?(?:a |o |as |os )?'
    r'(?:capacidade de |memoria )?'
    r'(?:vram|memoria de video|comprimento|socket|soquete|capacidade|potencia|ram|sram|flash|clock|frequencia|tela|armazenamento|wi fi|bluetooth|nucleos|threads|pinos?|gpio)'
    r'(?: (?:dela|dele|deles|delas|dos dois|das duas|(?:ele|ela) tem))?'
)
CAMPOS_DE_RESUMO = {
    'microcontroller': ('chip', 'clock_mhz', 'sram_kb', 'wireless'),
    'gpu': ('vram_gb', 'length_mm'),
    'cpu': ('socket', 'cores', 'threads'),
    'laptop': ('ram_gb', 'storage_gb'),
    'phone': ('chip', 'screen_inches', 'storage_options'),
    'console': ('ram_gb', 'storage_options'),
    'ssd': ('capacity_gb',),
    'ram': ('capacity_gb',),
    'psu': ('watts',),
}


def normalizar_texto(text):
    """Uniformiza acentos, separadores e espaços para casar termos do catálogo."""
    plain = ''.join(
        char for char in unicodedata.normalize('NFD', text.casefold())
        if not unicodedata.combining(char)
    )
    return ' '.join(re.sub(r'[^\w\s]', ' ', plain).split())


def extrair_dados_do_planejamento(text, allow_abbreviated=False):
    """Extrai dados declarados, mantendo valores e unidades separados de modelos."""
    number = r'(?:\d{1,3}(?:\.\d{3})+|\d+)(?:,\d{1,2})?'
    amount = rf'({number})(?:\s*(mil|k))?(?![\d.,](?=\d))\b'
    match = re.search(
        rf'(?:r\$\s*|orçamento\s*(?:de|é|:)?\s*){amount}|(?<![\w.,]){amount}\s*(?:reais|brl)\b',
        text, re.IGNORECASE,
    )
    details = {}
    if match:
        raw, scale = match.groups()[:2] if match.group(1) else match.groups()[2:]
    elif allow_abbreviated:
        # Uma abreviação monetária após verbo de posse/limite, ou um valor isolado no planejamento, indica orçamento.
        abbreviated = re.search(rf'\b(?:tenho|até|limite de)\s+({number})\s*(mil|k)\b',
                                text, re.IGNORECASE)
        if abbreviated:
            raw, scale = abbreviated.groups()
        else:
            isolado = re.fullmatch(rf'\s*(?:uns?\s+|at[eé]\s+|de\s+)?({number})\s*(mil|k)?\s*', text, re.IGNORECASE)
            raw, scale = isolado.groups() if isolado else (None, None)
    else:
        raw, scale = None, None
    if raw is not None:
        value = Decimal(raw.replace('.', '').replace(',', '.')) * (1000 if scale else 1)
        if 0 < value <= 10_000_000:
            details['budget_brl'] = str(value)
    for pattern, label in (
        (r'\bblender\b', 'Blender'),
        (r'\b(?:jogar|jogos?|gaming)\b', 'jogos'),
        (r'\b(?:estudar|estudos?)\b', 'estudos'),
        (r'\b(?:trabalh\w*|escrit[oó]rio|home office)\b', 'trabalho'),
        (r'\b(?:program\w*|desenvolv\w*|c[oó]digo)\b', 'programação'),
        (r'\b(?:edi[cç][aã]o|editar v[ií]deos?|design)\b', 'edição e design'),
    ):
        if re.search(pattern, text, re.IGNORECASE):
            details['usage_goal'] = label
            break
    resolution = re.search(r'\b(?:1080p|1440p|2160p|full\s*hd|4k)\b', text, re.IGNORECASE)
    if resolution:
        details['resolution'] = resolution.group(0)
    if re.search(r'\b(?:s[oó]|somente|apenas)\s+(?:o\s+)?(?:pc|gabinete)\b|\bsem monitor\b', text, re.IGNORECASE):
        details['includes_monitor'] = False
    elif re.search(r'\b(?:inclui(?:r)?|com|precis[ao] de)\s+(?:o\s+|um\s+)?monitor\b', text, re.IGNORECASE):
        details['includes_monitor'] = True
    return details


def extrair_medidas_de_encaixe(text):
    """Extrai medidas explícitas após cada peça, sem supor números sem unidade."""
    component = re.compile(r'\b(?:gpu|placa de v[ií]deo|placa(?![ -]+(?:m[aã]e|de)\b)|gabinete)\b', re.IGNORECASE)
    measure = re.compile(r'(?<![\w.,])(\d+(?:[.,]\d+)?)\s*(mm|cm)\b', re.IGNORECASE)
    matches = list(component.finditer(text))
    values = {'gpu': [], 'case': []}
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        segment = text[match.end():min(end, match.end() + 100)]
        # A dimensão do gabinete, por si só, não é o espaço disponível para GPU.
        if match.group(0).lower() == 'gabinete' and not re.search(r'\b(?:limite|m[aá]xim[oa]|espa[cç]o|aceita|suporta)\b', segment, re.IGNORECASE):
            continue
        found = list(measure.finditer(segment))
        if len(found) == 2 and match.group(0).lower() != 'gabinete' and end < len(text) and text[end:end + 8].lower() == 'gabinete':
            found = [found[0]]
        if len(found) != 1:
            continue
        amount = Decimal(found[0].group(1).replace(',', '.'))
        if found[0].group(2).lower() == 'cm':
            amount *= 10
        if not 0 < amount <= 2000:
            continue
        key = 'case' if match.group(0).lower() == 'gabinete' else 'gpu'
        values[key].append(amount)
    if len(values['gpu']) == 1 and not values['case']:
        before_case = re.search(
            r'\b(?:sobram?|restam?|cabem?|espa[cç]o(?:\s+de)?|limite(?:\s+de)?|at[eé])\s+(?:s[oó]\s+|apenas\s+)?'
            r'(\d+(?:[.,]\d+)?)\s*(mm|cm)\b[^.?!]{0,40}\bgabinete\b',
            text, re.IGNORECASE,
        )
        if before_case:
            amount = Decimal(before_case.group(1).replace(',', '.'))
            if before_case.group(2).lower() == 'cm':
                amount *= 10
            if 0 < amount <= 2000:
                values['case'].append(amount)
    if len(values['gpu']) == len(values['case']) == 1:
        return values['gpu'][0], values['case'][0]
    return None


class Agente:
    """Interpretação por regras, ferramentas locais e respostas com evidências."""

    def __init__(self):
        self.items = carregar_catalogo()
        self.manuals = json.loads(
            (ROOT / "dados/trechos_manuais.json").read_text(encoding="utf-8")
        )
        self.search = BM25(self.manuals)
        self.consultar_varejo = buscar_ofertas
        self.pesquisar_web = pesquisar_wikipedia

    def encontrar_modelos_no_catalogo(self, text):
        """Identifica nomes e SKUs completos, priorizando variantes específicas."""
        plain = normalizar_texto(text)
        mentions = []
        for item in self.items:
            excluded = item.get('excluded_suffixes', [])
            suffix = r'(?! (?:' + '|'.join(map(re.escape, excluded)) + r')\b)' if excluded else ''
            names = (item['model'], item['variant'], *item.get('aliases', []))
            for name in map(normalizar_texto, names):
                if name:
                    for match in re.finditer(r'(?<!\w)' + re.escape(name) + r'(?!\w)' + suffix, plain):
                        mentions.append((match.start(), match.end(), item))
        # Uma ocorrência curta dentro de outra não apaga um nome curto mencionado separadamente.
        mentions.sort(key=lambda mention: (mention[0], -(mention[1] - mention[0])))
        found = {}
        for start, end, item in mentions:
            if not any(
                left <= start and right >= end and (left < start or right > end)
                for left, right, _ in mentions
            ):
                found.setdefault(item['id'], item)
        return list(found.values())

    def interpretar_imagem(self, extracted):
        """Só aceita códigos conhecidos ou um identificador inequívoco de peça verificada."""
        codes = reconhecer_erros(extracted, require_screen_context=True)
        if codes:
            return {'name': 'diagnose_error', 'codes': codes}
        unlisted = ler_codigo_de_parada(extracted)
        if unlisted:
            return {'name': 'unlisted_stop_code', 'code': unlisted}
        if re.search(r'\b(?:windows com stopcode|your pc ran into a problem|seu computador encontrou um problema)\b', normalizar_texto(extracted)):
            return {'name': 'image_error_unreadable'}
        matches = self.encontrar_modelos_no_catalogo(extracted)
        if len(matches) == 1 and matches[0]['verification'] == 'verified':
            product = matches[0]
            return {'name': 'catalog_facts', 'id': product['id'],
                    'fields': [field for field in CAMPOS_DO_CATALOGO if product.get(field) is not None]}
        if normalizar_texto(extracted) == 'arduino':
            return {'name': 'image_partial_hardware_label', 'label': 'Arduino'}
        return {'name': 'image_out_of_scope'}

    def filtrar_sugestoes_do_carrinho(self, candidatos, estado):
        """Usa pares verificáveis e não presume a geração ou as dimensões de ofertas."""
        ids = set(estado.get('cart', ()))
        pecas = [peca for peca in self.items if peca['id'] in ids]
        filtradas = []
        for produto in candidatos:
            if produto['id'] in ids:
                continue
            conflito = any(verificar_compatibilidade([produto, peca])['status'] == 'incompatible'
                           for peca in pecas if peca['kind'] != produto['kind'])
            if not conflito:
                filtradas.append(produto)
        return filtradas

    def sugerir_geracoes_de_gpu(self, candidates, state, marca):
        series = {}
        for item in candidates:
            match = GPU_SERIE.search(normalizar_texto(item['model']))
            if not match or item.get('verification') != 'verified' or not item.get('source_url'):
                continue
            familia = match[1] or 'arc'
            if marca and marca != familia and marca not in normalizar_texto(item['manufacturer']):
                continue
            geracao = match[2] or match[3]
            atual, modelos = series.get(familia, ('', []))
            if geracao > atual:
                series[familia] = (geracao, [item])
            elif geracao == atual:
                modelos.append(item)
        cards = [item for _, modelos in series.values() for item in modelos]
        if state.get('cart'):
            cards = self.filtrar_sugestoes_do_carrinho(cards, state)
        if not cards:
            return 'O catálogo ainda não tem uma opção de geração recente verificada para esse pedido.', []
        exemplos = ', '.join(next(item['model'] for item in modelos if item in cards)
                             for _, modelos in series.values() if any(item in cards for item in modelos))
        return (
            f'Estas são as gerações mais novas por família no meu catálogo. Exemplos: {exemplos}. '
            'Confira o preço e o estoque na loja antes de escolher.',
            cards,
        )

    def escolher_acao(self, text, state):
        """Escolhe uma ação estruturada; ainda não usa o Transformer."""
        # Abreviações como "oq", "vc" e "pq" são expandidas só para a interpretação;
        # o histórico guarda o texto original.
        text = expandir_girias(text)
        q = text.lower()
        # Normaliza a escrita informal sem alterar o texto que fica no histórico.
        plain = normalizar_texto(text)
        if FORA_DO_VAREJO_TECNICO.search(plain):
            return {'name': 'out_of_domain'}
        if re.fullmatch(
            r'(?:verificar|verifique|analisar|analise) (?:o )?(?:meu )?carrinho'
            r'|(?:o )?(?:meu )?carrinho (?:e|esta) compativel'
            r'|as pecas (?:do (?:meu )?carrinho )?(?:combinam|sao compativeis)',
            plain,
        ):
            return {'name': 'compatibility', 'selected_id': None, 'entire_cart': True}
        if re.search(
            r'\b(?:o que (?:tem|ha|esta|ta|eu coloquei|eu adicionei|eu escolhi) no (?:meu )?carrinho'
            r'|(?:ver|mostrar|mostre|listar|liste|quais|qual) (?:o |os |as |no )?(?:itens?|pecas?|produtos?)?(?: do| no)? (?:meu )?carrinho'
            r'|quanto (?:deu|ficou|esta|ta) (?:o |no )?(?:meu )?carrinho'
            r'|qual [a-z0-9 ]{2,25} eu (?:escolhi|adicionei|coloquei|peguei|selecionei)'
            r'|o que eu (?:escolhi|adicionei|coloquei|selecionei))\b',
            plain,
        ):
            categorias_filtro = [
                kind for kind, terms in TERMOS_POR_CATEGORIA.items()
                if any(re.search(r'(?<!\w)' + re.escape(term) + r'(?!\w)', q) for term in terms)
            ]
            return {'name': 'inspect_cart', 'category': categorias_filtro[0] if categorias_filtro else None}
        if re.search(
            r'\b(?:outros? componentes?|o que (?:mais )?(?:falta|posso comprar|combina|preciso comprar|devo comprar)'
            r'|quais (?:outras? )?(?:pecas?|componentes?) (?:faltam|posso comprar|combinam|preciso)'
            r'|basead[oa] na minha escolha|basead[oa] no (?:meu )?carrinho|para completar o (?:meu )?(?:carrinho|pc|setup|projeto))\b',
            plain,
        ):
            return {'name': 'suggest_next_from_cart'}
        topic = state.get('topic')
        anterior = state.get('shopping_context') or {}
        retomada = RETOMA_MARCA.fullmatch(plain)
        if retomada and topic in QUERIES and (anterior.get('category', topic) == topic):
            _, marca = extrair_criterio_e_marca(plain)
            if anterior.get('name') == 'top_catalog_answer' or (
                topic == 'gpu' and not anterior and any(
                    msg.get('role') == 'assistant' and msg.get('action_name') == 'top_catalog_answer'
                    for msg in (state.get('messages') or [])[-3:]
                )
            ):
                return {'name': 'top_catalog_answer', 'category': topic, 'marca': marca}
            if anterior.get('name') == 'search_retail':
                termo = {'cpu': {'amd': 'ryzen', 'intel': 'intel'},
                         'gpu': {'amd': 'radeon', 'nvidia': 'geforce', 'intel': 'arc'}}.get(topic, {}).get(retomada[1], retomada[1])
                geracao = anterior.get('generation')
                lojas = anterior.get('preferred', ())
                return {'name': 'search_retail', 'category': topic, 'term': termo, 'generation': geracao,
                        'preferred': lojas, 'retail_links': links_de_busca_das_lojas(topic, geracao, lojas, termo), 'details': {}}
            if anterior.get('name') in ('suggest_gpu', 'suggest_category'):
                return {**anterior, 'marca': marca}
        pistas = extrair_pistas(plain, text, state.get('diagnostic_topic'))
        symptom = classificar_sintoma(plain, state, pistas)
        if symptom == 'hazard':
            return {'name': 'diagnose_symptom', 'kind': symptom}
        codes = reconhecer_erros(text)
        if codes:
            return {'name': 'diagnose_error', 'codes': codes}
        if symptom:
            return {'name': 'diagnose_symptom', 'kind': symptom,
                    **({'pistas': pistas} if symptom in ETAPAS_INICIALIZACAO and pistas else {})}
        if state.get('diagnostic_topic') and PEDIDO_DE_SOLUCAO.fullmatch(plain):
            if state['diagnostic_topic'] == 'thermal':
                return {'name': 'diagnose_next_steps', 'kind': 'thermal'}
            return {'name': 'diagnose_symptom', 'kind': state['diagnostic_topic']}
        if re.search(r'\b(?:tela azul|bsod)\b', plain):
            return {'name': 'ask_stop_code'}
        offers = ler_ofertas(text)
        preferred = tuple(dict.fromkeys(
            name for alias, name in STORE_NAMES.items() if f' {alias} ' in f' {plain} '
        ))
        online = preferred or re.search(
            r'\b(?:fora do catalogo|online|lojas?|precos?|atualmente|ofertas?|custa|custam|quanto sai|quanto ta saindo|estoque)\b',
            plain,
        )
        if not online and state.get('pending_retail') and (
            TERMO_DE_PRODUTO.search(plain)
            or any(re.search(r'(?<!\w)' + re.escape(t) + r'(?!\w)', q) for terms in TERMOS_POR_CATEGORIA.values() for t in terms)
        ):
            online = True
        devices = [device for device, pattern in DEVICE_TERMS.items() if re.search(pattern, plain)]
        shopping_request = bool(
            devices and re.search(r'\b(?:comprar|recomenda|sugere|escolher|oferta|preco|pegaria)\b', plain)
            and (set(devices) & {'celular', 'console'} or 'budget_brl' in extrair_dados_do_planejamento(text))
        )
        if offers or (not online and (shopping_request or (
            state.get('shopping_kind') and re.search(r'^(?:e )?(?:ate|por|com)\b', plain)
        ))):
            # O custo de uma oferta não deve ser interpretado como o orçamento do usuário.
            request_text = '\n'.join(line for line in re.split(r'[;\n]', text) if not ler_ofertas(line))
            return {'name': 'compare_purchase', 'offers': offers,
                    'devices': devices, 'details': extrair_dados_do_planejamento(request_text)}
        if re.fullmatch(
            r'(?:(?:oi+e*|ola+|opa|e ai|fala|salve|bom dia|boa tarde|boa noite|(?:tudo|td) (?:bem|certo|joia|otimo)(?: por ai)?|como vai(?: voce| vc)?|como (?:voce|vc) esta|td bem)\s*)+',
            plain,
        ):
            return {'name': 'greet', 'followup_greet': bool(state.get('messages')) and bool(re.search(r'\b(?:como vai|como voce esta|tudo bem|tudo certo|tudo joia)\b', plain))}
        intro = re.fullmatch(r'(?:oi+e* |ola+ )?(?:eu sou (?:o |a )?|meu nome e |me chamo )([a-z]{2,24})', plain)
        if intro:
            return {'name': 'introduce_user', 'user_name': intro.group(1).capitalize()}
        if re.search(
            r'\b(?:quem e (?:voce|vc)|o que (?:voce|vc) (?:e|faz|sabe fazer)|como (?:voce|vc) funciona|(?:voce|vc) e uma ia|me ajuda com o que|qual seu papel)\b',
            plain,
        ):
            return {'name': 'about_assistant'}
        historico = state.get('messages') or []
        if topic in GUIAS and not state.get('concept') and not online and PEDIDO_DE_APROFUNDAMENTO.fullmatch(plain):
            return {'name': 'explain_component', 'category': topic, 'aprofundar': True}
        if historico and PEDIDO_DE_REPETICAO.fullmatch(plain):
            if not state.get('concept') and topic in EXPLANATIONS:
                return {'name': 'explain_component', 'category': topic, 'aprofundar': topic in GUIAS}
            return {'name': 'ask_repeat'}
        conceito = encontrar_conceito(plain)
        pedido_de_pesquisa = bool(PEDIDO_DE_PESQUISA.search(plain))
        if conceito == 'arduino' and not online and not pedido_de_pesquisa and re.search(
            r'\b(?:projeto|projetos|exercicio|exercicios|ideia|ideias)\b', plain
        ):
            return {'name': 'arduino_project'}
        if (
            conceito and not online and not pedido_de_pesquisa and PEDIDO_DE_DEFINICAO.search(plain)
            and not self.encontrar_modelos_no_catalogo(text)
        ):
            return {'name': 'explain_concept', 'concept': conceito}
        if (
            not online and state.get('concept') and not conceito
            and re.fullmatch(r'(?:e )?(?:(?:pra|para) que serve\w*|como funciona\w*|(?:me )?explica melhor)', plain)
        ):
            return {'name': 'explain_concept', 'concept': state['concept']}
        categorias_citadas = [
            kind for kind, terms in TERMOS_POR_CATEGORIA.items()
            if any(re.search(r'(?<!\w)' + re.escape(term) + r'(?!\w)', q) for term in terms)
        ]
        if (not online and not pedido_de_pesquisa and topic in GUIAS and not categorias_citadas
                and not state.get('fact_item_id') and not state.get('comparison_ids')):
            ponto = topico_explicacao(topic, plain)
            if ponto is not None and (
                PEDIDO_DE_DEFINICAO.search(plain) or re.match(r'^e (?:[ao]s? )?', plain)
            ):
                return {'name': 'explain_component', 'category': topic, 'topico_explicacao': ponto}
        pergunta_aberta = PERGUNTA_ABERTA.search(plain) and not conceito and not categorias_citadas
        if pedido_de_pesquisa or (pergunta_aberta and not self.encontrar_modelos_no_catalogo(text)):
            termo = extrair_termo_de_pesquisa(text)
            if termo:
                if pedido_tecnico(plain) or conceito or categorias_citadas:
                    return {'name': 'web_lookup', 'query': termo}
                return {'name': 'out_of_domain'}
        if re.search(
            r'\b(?:receita|bolo|torta|filme|serie|novela|futebol|musica|politica|clima|tempo hoje|piada|poema|historia do brasil|capital da|capital do)\b',
            plain,
        ):
            return {'name': 'out_of_domain'}
        if re.fullmatch(r'(?:obrigad[oa](?: pela ajuda)?|valeu|entendi|beleza|obg|perfeito)(?: holmes)?', plain):
            return {'name': 'acknowledge'}
        fields = [key for key, (pattern, _, _) in CAMPOS_DO_CATALOGO.items() if re.search(pattern, plain)]
        products = self.encontrar_modelos_no_catalogo(text) if fields or not online else []
        if not online and not products and state.get('comparison_ids') and (
            re.fullmatch(r'(?:sim|pode comparar|pode sim)', plain)
            or (fields and (COMPARISON.search(plain) or CONTINUACAO_SOBRE_ATRIBUTO.fullmatch(plain)))
        ):
            if COMPARISON.search(plain):
                if 'chip' not in fields and re.search(r'\bprocessador\b', plain):
                    fields.append('chip')
                if re.search(r'\bmemoria\b(?! (?:de video|flash))', plain) and 'sram_kb' not in fields:
                    fields.extend(('sram_kb', 'ram_gb'))
            return {'name': 'compare_catalog', 'ids': state['comparison_ids'],
                    'fields': fields or state.get('comparison_fields') or ['chip', 'clock_mhz', 'sram_kb', 'pinout'],
                    'detail_requested': bool(fields)}
        if not online and COMPARISON.search(plain):
            if len(products) >= 2:
                owner = products[0]['kind']
                available_fields = CAMPOS_DE_RESUMO.get(owner, ()) if all(p['kind'] == owner for p in products) else ()
                return {'name': 'compare_catalog', 'ids': [product['id'] for product in products],
                        'fields': fields or list(available_fields), 'detail_requested': bool(fields)}
            familias = {'arduino': 'mcu-arduino-uno-r3', 'esp32': 'mcu-esp32-s3-chip'}
            familia = re.search(r'\b(?:com|entre) (?:um |uma |o |a )?(arduino|esp32)$', plain)
            anterior = state.get('concept')
            segunda = familia[1] if familia else None
            par = re.search(r'\b(arduino|esp32) (?:com|e|vs|versus) (?:um |uma |o |a )?(arduino|esp32)$', plain)
            if par:
                anterior, segunda = par.groups()
            if segunda and anterior in familias and segunda != anterior:
                return {'name': 'compare_catalog', 'ids': [familias[anterior], familias[segunda]],
                        'example_variants': True,
                        'fields': ['pinout', 'chip', 'clock_mhz', 'sram_kb', 'flash_kb', 'flash_mb']}
            referencia = buscar_por_id(self.items, state.get('fact_item_id'))
            if products and referencia and referencia['kind'] == products[0]['kind'] and (
                referencia['id'] != products[0]['id'] and re.search(r'\bcompar\w* com\b', plain)
            ):
                return {'name': 'compare_catalog', 'ids': [referencia['id'], products[0]['id']],
                        'fields': fields or list(CAMPOS_DE_RESUMO.get(referencia['kind'], ()))}
            if products:
                return {'name': 'catalog_compare_needs_model', 'known': products[0]['model']}
        selected = state.get("selected_id")
        # Termos curtos como RAM devem coincidir com palavras inteiras, não com
        # partes de palavras como "programas".
        categories = [
            kind
            for kind, terms in TERMOS_POR_CATEGORIA.items()
            if any(re.search(r'(?<!\w)' + re.escape(term) + r'(?!\w)', q) for term in terms)
        ]
        # Uma busca nova tem precedência sobre o assunto anterior. Uma continuação curta reutiliza o assunto.
        kind = next((value for value in categories if value in QUERIES), None)
        if kind is None and online and re.search(r'\b(?:rx\s*\d{4}|arc\s*[ab]\d{3})\b', plain):
            kind = 'gpu'
        if kind is None and topic in QUERIES:
            kind = topic
        if kind == 'gpu' and not products and GPU_RECENTE.search(plain):
            _, marca = extrair_criterio_e_marca(plain)
            return {'name': 'suggest_gpu', 'criterio': 'recencia', 'marca': marca}
        if not kind and online and state.get('shopping_kind'):
            kind = {'notebook': 'laptop', 'celular': 'phone', 'console': 'console'}.get(state['shopping_kind'])
        if kind and online:
            generation = re.search(r'\bddr\s*([345])\b', plain)
            remembered = state.get('retail_generation') if kind == topic == 'ram' else None
            placas = [peca for peca in self.items if peca['kind'] == 'motherboard'
                      and peca['id'] in state.get('cart', []) and peca.get('verification') == 'verified']
            inferida = placas[0].get('ram') if kind == 'ram' and len(placas) == 1 else None
            if inferida not in ('DDR3', 'DDR4', 'DDR5'):
                inferida = None
            do_carrinho = inferida if not generation else None
            generation = 'DDR' + generation.group(1) if generation and kind == 'ram' else do_carrinho or remembered
            termo = TERMO_DE_PRODUTO.search(plain)
            termo = termo.group(0) if termo else None
            if RETOMA_PRECO.fullmatch(plain) and anterior.get('category') == kind:
                termo = termo or anterior.get('term')
                preferred = preferred or anterior.get('preferred', ())
            if not termo and state.get('concept') and GLOSSARIO[state['concept']][2] == kind:
                termo = GLOSSARIO[state['concept']][3]
            return {'name': 'search_retail', 'category': kind,
                    'generation': generation, 'preferred': preferred,
                    **({'term': termo} if termo else {}),
                    **({'generation_from_cart': do_carrinho} if do_carrinho else {}),
                    'retail_links': links_de_busca_das_lojas(kind, generation, preferred, termo),
                    'details': extrair_dados_do_planejamento(text)}
        if preferred:
            return {'name': 'ask_retail_category', 'preferred': preferred}
        if online and re.search(r'\b(?:custa|custam|quanto sai|precos?|valor)\b', plain) and not kind:
            return {'name': 'ask_retail_category', 'preferred': ()}
        related_topics = set(categories)
        if topic in ('ram', 'ssd'):
            related_topics.add(topic)
        if {'ram', 'ssd'} <= related_topics and re.search(r'\b(diferenca|mesma coisa|diferente|diferem)\b', plain):
            return {'name': 'compare_ram_ssd'}
        capacities = re.findall(r'\b(\d{1,3})\s*gb\b', plain)
        if len(capacities) == 1 and (
            'ram' in categories or (not categories and topic == 'ram')
        ):
            return {'name': 'ram_capacity', 'capacity': int(capacities[0])}
        if not categories and topic == 'ram' and re.fullmatch(
            r'(?:e )?(?:pra|para) (?:jogar|jogos)(?: serve)?', plain
        ):
            return {'name': 'ram_for_games'}
        if not categories and topic in EXPLANATIONS and re.match(r'^(?:e )?(?:pra que serve|para que serve|como funciona)\b', plain):
            return {'name': 'explain_component', 'category': topic}
        # Medidas informadas pelo usuário permitem comparar o comprimento sem
        # inventar modelos ou substituir as demais verificações físicas.
        if re.search(r'\b(?:cabe|encaixa|entra|passa|compat\w*|dar ruim)\b', plain) and extrair_medidas_de_encaixe(text):
            return {'name': 'compare_gpu_clearance'}
        if fields:
            exact = products
            if len(exact) == 1:
                return {'name': 'catalog_facts', 'id': exact[0]['id'], 'fields': fields}
            if len(exact) > 1:
                return {'name': 'catalog_disambiguate'}
            if not exact and CONTINUACAO_SOBRE_ATRIBUTO.fullmatch(plain):
                reference = state.get('fact_item_id')
                if reference:
                    return {'name': 'catalog_facts', 'id': reference, 'fields': fields}
            if re.search(r'\b(?:iphone|esp32|arduino|pico|xbox)\b', plain):
                return {'name': 'catalog_disambiguate'}
        # O leitor local cobre expressões que não aparecem nas regras originais.
        # Uma variante explícita e uma ficha oficial são exigidas antes da leitura.
        if not online and not fields and len(products) == 1 and '?' in text:
            product = products[0]
            field = ler_campo_verificado(text, product)
            if field:
                return {'name': 'catalog_facts', 'id': product['id'], 'fields': [field]}
        if not online and re.match(r'^(?:me (?:fale|fala)|fale|fala|quero saber) sobre\b', plain):
            if len(products) == 1:
                product = products[0]
                return {'name': 'catalog_facts', 'id': product['id'],
                        'fields': [field for field in CAMPOS_DO_CATALOGO if product.get(field) is not None]}
        if categories and PEDIDO_DE_DEFINICAO.search(plain):
            categoria = categories[0]
            return {'name': 'explain_component', 'category': categoria,
                    'topico_explicacao': topico_explicacao(categoria, plain),
                    'aprofundar': state.get('topic') == categoria and bool(re.search(
                        r'\b(?:mais sobre|com mais detalhes|com clareza|com um exemplo|melhor)\b', plain
                    )),
                    'curto': bool(PEDIDO_DE_RESUMO.search(plain))}
        if any(phrase in q for phrase in ('não liga', 'nao liga', 'não inicia', 'nao inicia')) or (
            re.search(r'\b(?:pc|computador|notebook|micro|desktop)\b', plain)
            and re.search(r'\b(?:parou|apagou|desligou|morreu|nao funciona|travou)\b', plain)
        ):
            return {'name': 'diagnose_power'}
        if any(phrase in q for phrase in ('monte meu', 'montar um pc', 'montar meu', 'monte um pc', 'montagem de pc')):
            details = extrair_dados_do_planejamento(text)
            if details:
                return {'name': 'describe_goal', 'details': details}
            return {'name': 'build_questions'}
        if not categories and topic in EXPLANATIONS and re.search(
            r'\b(?:certeza|tem certeza|por que|pq|como assim|explica melhor|resumindo)\b', plain
        ):
            return {'name': 'explain_component', 'category': topic}
        if not categories and topic in QUERIES and re.fullmatch(
            r'(?:(?:me de|me da|mostra|mostre|manda|mande|quais|me mostra)(?: opcoes| modelos| uns| algumas)?'
            r'|(?:eu )?(?:quero|queria|vou|preciso) comprar(?: um| uma| uns| umas)?'
            r'|(?:eu )?quero (?:um|uma)'
            r'|onde (?:posso )?compr(?:ar|o)'
            r'|ver precos?)',
            plain,
        ):
            if re.search(r'\b(?:comprar|compro|quero|precos?)\b', plain):
                termo = GLOSSARIO[state['concept']][3] if state.get('concept') and GLOSSARIO[state['concept']][2] == topic else None
                return {
                    'name': 'search_retail', 'category': topic, 'generation': None,
                    'preferred': (), **({'term': termo} if termo else {}),
                    'retail_links': links_de_busca_das_lojas(topic, None, (), termo),
                    'details': extrair_dados_do_planejamento(text),
                }
            return {'name': 'suggest_category', 'category': topic}
        if len(products) == 1 and re.search(r'\b(?:comprar|quero|olhando|tenho)\b', plain):
            return {'name': 'remember_catalog_item', 'id': products[0]['id']}
        if re.search(r'\b(?:qual (?:e )?a melhor|mais potente|maior desempenho)\b', plain) and any(
            x in q for x in ('placa de vídeo', 'placa de video', 'gpu', 'placa da nvidia', 'placa da amd', 'placa da intel')
        ) and not re.search(r'\b(?:comprar|compra|suger\w*|recomend\w*|preco|precos|custa|loja|lojas|orcamento|barat\w*)\b', plain):
            _, marca = extrair_criterio_e_marca(plain)
            return {'name': 'top_catalog_answer', 'category': 'gpu', **({'marca': marca} if marca else {})}
        if ("sug" in q or "comprar" in q or "recomend" in q or "melhor" in q) and any(
            x in q for x in ["placa de vídeo", "placa de video", "gpu"]
        ):
            criterio, marca = extrair_criterio_e_marca(plain)
            return {"name": "suggest_gpu", "criterio": criterio, **({"marca": marca} if marca else {})}
        if categories and any(word in q for word in ('sug', 'comprar', 'recomend', 'opções', 'opcoes', 'mostre', 'quais', 'qual', 'melhor')):
            criterio, marca = extrair_criterio_e_marca(plain)
            return {'name': 'suggest_category', 'category': categories[0], 'criterio': criterio, **({'marca': marca} if marca else {})}
        if not categories and topic in QUERIES and REFINAMENTO_CRITERIO.search(plain) and re.search(
            r'\b(?:considere|considerar|prefiro|quero|mostre|mostra|tem|mais|foco|por|melhor|outras|outros)\b',
            plain,
        ):
            criterio, marca = extrair_criterio_e_marca(plain)
            if topic == 'gpu':
                return {'name': 'suggest_gpu', 'criterio': criterio, **({'marca': marca} if marca else {})}
            return {'name': 'suggest_category', 'category': topic, 'criterio': criterio, **({'marca': marca} if marca else {})}
        if state.get('gpu_purchase_pending') and not products and set(categories) <= {'gpu'}:
            details = extrair_dados_do_planejamento(text, allow_abbreviated=True)
            if 'budget_brl' in details or 'usage_goal' in details:
                return {'name': 'suggest_gpu', 'criterio': 'preco', 'details': details}
        if PEDIDO_DE_OPINIAO.search(plain):
            pede_carrinho = bool(re.search(r'\bcarrinho\b', plain))
            return {'name': 'contextual_opinion', **({'entire_cart': True} if pede_carrinho else {})}
        if "manual" in q or "montagem" in q:
            return {"name": "retrieve_manual", "product_id": selected}
        if "oferta" in q or "loja" in q or "preço" in q:
            return {"name": "offers", "query": text}
        if "cabe" in q or "compat" in q:
            return {"name": "compatibility", "selected_id": selected}
        if "adicion" in q:
            return {"name": "add_cart", "selected_id": selected}
        if "ram" in q and "o que" in q:
            return {"name": "explain_ram"}
        details = extrair_dados_do_planejamento(text, allow_abbreviated=bool(state.get('planning')))
        if 'budget_brl' in details or 'usage_goal' in details or (state.get('planning') and details):
            return {"name": "describe_goal", "details": details}
        if len(products) == 1:
            return {'name': 'remember_catalog_item', 'id': products[0]['id']}
        if len(plain.split()) >= 3:
            intencao_neural, confianca = prever_intencao_neural(text, limiar=0.92)
            if intencao_neural and intencao_neural not in ('ram_for_games', 'inspect_cart'):
                return {'name': intencao_neural, 'via_classificador_neural': True, 'confianca': round(confianca, 3)}
            estruturada = interpretar_pedido_estruturado(text, state)
            if estruturada:
                return estruturada
        return {"name": "clarify"}

    def itens_do_caso(self, estado):
        """Reúne as fichas e os anúncios que podem ser referenciados no caso."""
        ofertas = {}
        for mensagem in estado.get('messages', []):
            for oferta in mensagem.get('retail_cards') or []:
                ofertas[oferta['id']] = oferta
        ofertas.update(estado.get('saved_retail_items') or {})
        return self.items + [oferta for oferta in ofertas.values() if oferta_em_escopo(oferta)]

    def itens_carrinho(self, estado):
        itens = {peca['id']: peca for peca in self.itens_do_caso(estado)}
        return [itens[item_id] for item_id in estado.get('cart', []) if item_id in itens]

    def executar_acao(self, action, state, text):
        """Executa a ação no estado da conversa e devolve texto e cartões."""
        name = action["name"]
        if name in ('top_catalog_answer', 'search_retail', 'suggest_gpu', 'suggest_category'):
            estado_compra = {k: action[k] for k in ('name', 'category', 'term', 'generation', 'preferred', 'marca', 'criterio')
                            if k in action}
            estado_compra.setdefault('category', 'gpu')
            state['shopping_context'] = estado_compra
        elif name not in ('greet', 'acknowledge', 'clarify'):
            state.pop('shopping_context', None)
        if name not in ('suggest_gpu', 'greet'):
            state.pop('gpu_purchase_pending', None)
        if name != 'ask_retail_category':
            state.pop('pending_retail', None)
        if name == 'inspect_cart':
            no_carrinho = self.itens_carrinho(state)
            if not no_carrinho:
                return 'Seu carrinho neste caso está vazio no momento. Quando você clicar em “+ Adicionar” em qualquer produto ou oferta, eu passo a acompanhar o item aqui.', []
            filtro = action.get('category')
            filtrados = [p for p in no_carrinho if p.get('kind') == filtro] if filtro else no_carrinho
            if filtro and not filtrados:
                nome_cat = NOMES_TOPICO_PT.get(filtro, filtro)
                lista = '; '.join(p['model'] for p in no_carrinho)
                return f'Não encontrei {nome_cat} no seu carrinho neste caso. O que está no carrinho agora é: {lista}.', []
            linhas = []
            subtotal = Decimal('0')
            tem_preco = False
            for p in filtrados:
                preco = f' — {formatar_reais(p["price_brl"])}' if p.get('price_brl') else ''
                loja = f' ({p["merchant"]})' if p.get('merchant') else ''
                linhas.append(f'• {p["model"]}{loja}{preco}')
                if p.get('price_brl'):
                    subtotal += Decimal(str(p['price_brl']))
                    tem_preco = True
            cabecalho = (
                f'Você escolheu no carrinho ({len(filtrados)} {"item" if len(filtrados) == 1 else "itens"}):'
            )
            rodape = f'\n\nSubtotal dos preços registrados: {formatar_reais(subtotal)}.' if tem_preco else ''
            return cabecalho + '\n' + '\n'.join(linhas) + rodape, []
        if name == 'top_catalog_answer':
            cat = action.get('category', 'gpu')
            marca = action.get('marca')
            state['topic'] = cat
            gpus = [p for p in self.items if p.get('kind') == cat and p.get('verification') == 'verified']
            if marca == 'rtx':
                gpus = [p for p in gpus if p.get('manufacturer', '').lower() == 'nvidia']
            elif marca == 'rx':
                gpus = [p for p in gpus if p.get('manufacturer', '').lower() == 'amd']
            elif marca == 'intel':
                gpus = [p for p in gpus if p.get('manufacturer', '').lower() == 'intel']
            elif marca:
                gpus = [p for p in gpus if marca in p.get('manufacturer', '').lower()]
            ordem_topo = (
                '5090', '4090', '5080', '4080', '7900 xtx', '5070 ti', '4070 ti',
                '9070 xt', '7800 xt', '5070', '4070 super', '4070', '7700 xt',
                '5060 ti', '4060 ti', '5060', 'b580', '7600', '4060', '6600',
            )
            def rank_gpu(item):
                m = item['model'].lower()
                for idx, chave in enumerate(ordem_topo):
                    if chave in m:
                        return idx
                return 999
            ordenadas = sorted(gpus, key=rank_gpu)
            if not ordenadas:
                return 'Ainda não tenho modelos verificados dessa fabricante no catálogo. Quer que eu busque opções nas lojas?', []
            top = ordenadas[0]
            identificador = TERMO_DE_PRODUTO.search(normalizar_texto(top['model']))
            if identificador:
                state['shopping_context']['term'] = identificador[0]
            outras = ', '.join(p['model'] for p in ordenadas[1:4])
            vram = f'{top["vram_gb"]} GB de VRAM' if top.get('vram_gb') else ''
            tdp = f'TDP de referência {top["watts"]} W' if top.get('watts') else ''
            detalhes = ' · '.join(x for x in (vram, tdp) if x)
            alvo_txt = {'rtx': 'da NVIDIA', 'rx': 'da AMD', 'intel': 'da Intel'}.get(marca, '')
            return (
                f'A placa de vídeo mais potente{(" " + alvo_txt) if alvo_txt else ""} no catálogo verificado é a **{top["model"]}**'
                + (f' ({detalhes})' if detalhes else '')
                + (f'. Logo abaixo vêm: {outras}.' if outras else '.')
                + f'\n\nFonte oficial: {top["source_url"]}'
                + '\n\nSe você quiser ver opções com preço e foto nas lojas para comprar, é só me pedir uma sugestão ou informar seu orçamento!',
                [],
            )
        if name == 'suggest_next_from_cart':
            no_carrinho = self.itens_carrinho(state)
            sug = sugerir_complementos_do_carrinho(no_carrinho, state.get('cart_mode') or '', state)
            action['categoria_busca'] = sug.get('categoria_busca')
            action['termo_busca'] = sug.get('termo_busca')
            action['retail_links'] = sug.get('retail_links', [])
            return sug['texto'], []
        if name == 'contextual_opinion':
            no_carrinho = self.itens_carrinho(state)
            if no_carrinho:
                nomes = ', '.join(p['model'] for p in no_carrinho[:4])
                alertas = analisar_alertas_do_carrinho(no_carrinho)
                linhas = [f'Analisei seu carrinho: {nomes}.']
                if alertas:
                    linhas.extend(f'• {alerta["mensagem"]}' for alerta in alertas)
                    linhas.append('Eu conferiria esses pontos antes de comprar.')
                else:
                    linhas.append('As informações disponíveis ainda não bastam para garantir o encaixe da montagem completa.')
                if any(p.get('merchant') for p in no_carrinho):
                    linhas.append('Para confirmar o encaixe dos anúncios, preciso da ficha da variante exata.')
                faltam = []
                if not state.get('usage_goal'):
                    faltam.append('o uso principal')
                if not state.get('budget_brl'):
                    faltam.append('o orçamento total')
                if faltam:
                    linhas.append('Para avaliar custo-benefício, me diga ' + ' e '.join(faltam) + '.')
                return '\n\n'.join(linhas), []
            if action.get('entire_cart'):
                return 'Seu carrinho está vazio neste caso. Adicione as peças que você quer que eu avalie.', []
            ultimas_ofertas = next(
                (m['retail_cards'] for m in reversed(state.get('messages', [])) if m.get('retail_cards')),
                [],
            )
            if ultimas_ofertas:
                mais_barata = ultimas_ofertas[0]
                return (
                    f'Entre as últimas opções consultadas, a mais acessível é **{mais_barata["model"]}** '
                    f'({mais_barata["merchant"]}, {formatar_reais(mais_barata["price_brl"])}), mas nem sempre a mais barata entrega o melhor desempenho. '
                    'Se você quiser priorizar performance ou custo-benefício, diga “considere o desempenho” ou informe seu orçamento máximo!',
                    [],
                )
            topico = NOMES_TOPICO_PT.get(state.get('topic'), '')
            if topico:
                return (
                    f'Para escolher bem em {topico}, eu recomendaria equilibrar desempenho, compatibilidade com suas peças atuais e orçamento. '
                    'Quer que eu busque opções focadas em **desempenho**, **custo-benefício** ou **menor preço**?',
                    [],
                )
            return (
                'Me conta qual peça, modelo ou objetivo você está avaliando agora — assim eu comparo desempenho, preço e compatibilidade pra você.',
                [],
            )
        if name == 'diagnose_next_steps':
            return (
                'Passos práticos, do mais simples ao mais trabalhoso:\n\n'
                '1. Meça a temperatura com um programa de monitoramento (por exemplo, HWMonitor) parado e durante o uso pesado, e anote os valores.\n'
                '2. Deixe as entradas e saídas de ar livres. No notebook, use sobre uma superfície rígida, não na cama ou no colo.\n'
                '3. Com o computador desligado e fora da tomada, limpe a poeira das ventoinhas, grades e filtros.\n'
                '4. Confira se todas as ventoinhas giram quando o PC está ligado.\n'
                '5. Se a pasta térmica tiver alguns anos, a troca costuma ajudar. Em notebook, considere uma assistência.\n\n'
                'Se o computador desligar sozinho ou a temperatura ficar perto do limite oficial do modelo, evite uso pesado até resolver. '
                'É desktop ou notebook, e qual é o processador ou a placa de vídeo?',
                [],
            )
        if name == 'explain_concept':
            chave = action['concept']
            _, explicacao, categoria, _ = GLOSSARIO[chave]
            state['concept'] = chave
            state.pop('fact_item_id', None)
            state.pop('comparison_ids', None)
            if categoria:
                state['topic'] = categoria
            return explicacao, []
        if name == 'arduino_project':
            state['concept'] = 'arduino'
            state['topic'] = 'microcontroller'
            state.pop('fact_item_id', None)
            state.pop('comparison_ids', None)
            return (
                'Um bom primeiro projeto é piscar o LED integrado da placa. No Arduino IDE, conecte sua placa, '
                'selecione o modelo e a porta, abra Arquivo → Exemplos → 01.Basics → Blink e carregue o exemplo. '
                'Depois, altere o intervalo para ver como o programa controla o LED. '
                'Se me disser o modelo da sua placa, posso adaptar os próximos passos.\n\n'
                'Fonte oficial: https://docs.arduino.cc/built-in-examples/basics/Blink/',
                [],
            )
        if name == 'ask_repeat':
            if state.get('concept'):
                return 'Explicando de outro jeito: ' + GLOSSARIO[state['concept']][1], []
            anteriores = [m for m in state.get('messages', []) if m.get('role') == 'assistant']
            if anteriores:
                ultima = str(anteriores[-1].get('text', '')).strip()
                paragrafos = [p.strip() for p in ultima.split('\n\n') if p.strip()]
                uteis = [p for p in paragrafos if not re.match(r'^(?:Pesquisei|Consultei|Procurei|Fonte:|Ficha do fabricante:)', p)]
                base = (uteis or paragrafos or [''])[0]
                primeira_frase = re.split(r'(?<=[.!?])\s+', base)[0] if base else ''
                return (
                    'Desculpa, acho que não fui claro. Resumindo o que eu disse: '
                    f'{primeira_frase}\n\nQual parte você quer que eu explique melhor? '
                    'Se preferir, me diga com outras palavras o que você quer saber.',
                    [],
                )
            return 'Pode completar a pergunta? Por exemplo: “o que é um Arduino?” ou “quanto custa uma RTX 4060?”.', []
        if name == 'web_lookup':
            termo = action['query']
            if not (pedido_tecnico(normalizar_texto(termo)) or pedido_tecnico(normalizar_texto(text))):
                return 'Posso pesquisar sobre computadores, periféricos, componentes e eletrônica. Qual equipamento ou assunto você quer verificar?', []
            resultado = self.pesquisar_web(termo)
            action['web_result'] = resultado
            if not resultado:
                return (
                    f'Tentei pesquisar “{termo}” na internet, mas não consegui um resultado agora '
                    '(sem conexão ou sem uma fonte correspondente). Pode reformular ou dar mais detalhes?',
                    [],
                )
            state['web_topic'] = resultado['titulo']
            data = f"\nConsultado em {resultado['consultado_em'][:10]}." if resultado.get("consultado_em") else ""
            return (
                f'Encontrei esta referência sobre “{resultado["titulo"]}”:\n\n'
                f'{resultado["resumo"]}\n\nFonte: {resultado["url"]}{data}',
                [],
            )
        if name == 'ask_retail_category' and not action.get('preferred'):
            state['pending_retail'] = True
            return (
                'Qual peça ou modelo você quer que eu procure nas lojas? Por exemplo: '
                '“quanto custa uma RTX 4060?” ou “preço de memória RAM DDR4”. Se tiver um orçamento, me diga também.',
                [],
            )
        if name == 'ask_stop_code':
            return ('Você consegue copiar ou digitar o código completo da tela azul? '
                    'Esse fragmento sozinho não permite identificar a causa.', [])
        if name == 'remember_catalog_item':
            product = buscar_por_id(self.items, action['id'])
            state.pop('comparison_ids', None)
            state['fact_item_id'] = product['id']
            return f'O que você quer saber sobre {product["model"]}?', []
        # Uma troca de assunto explícita encerra a referência aos dois modelos.
        if name in ('search_retail', 'compare_purchase', 'describe_goal', 'build_questions',
                    'diagnose_error', 'diagnose_symptom', 'suggest_gpu', 'suggest_category',
                    'explain_component', 'compare_ram_ssd', 'compare_gpu_clearance'):
            state.pop('comparison_ids', None)
            state.pop('fact_item_id', None)
            if name != 'search_retail' or not action.get('term'):
                state.pop('concept', None)
        if name == 'catalog_compare_needs_model':
            state.pop('comparison_ids', None)
            return f'Identifiquei {action["known"]}. Qual é o modelo completo da outra peça? Assim posso comparar as fichas sem confundir variantes.', []
        if name == 'compare_catalog':
            products = [buscar_por_id(self.items, item_id) for item_id in action['ids']]
            if len(products) < 2 or any(product is None for product in products):
                state.pop('comparison_ids', None)
                return 'Informe os modelos exatos que deseja comparar.', []
            if not action['fields']:
                return 'São produtos de categorias diferentes. Qual característica você quer comparar?', []
            state['comparison_ids'] = action['ids']
            state['comparison_fields'] = action['fields']
            state.pop('fact_item_id', None)
            lacunas = {}
            comparison = comparar_evidencias(products, action['fields'], CAMPOS_DO_CATALOGO, CAMPOS_ALTERNATIVOS, lacunas)
            if lacunas and action.get('detail_requested'):
                action['comparison_gaps'] = lacunas
            if action.get('example_variants'):
                variants = ' e '.join(product['model'] for product in products)
                comparison = f'Vou usar {variants} como exemplos. As especificações variam conforme o modelo.\n\n{comparison}'
            return comparison, []
        if name == 'ask_retail_category':
            return 'O que você quer encontrar em ' + ' ou '.join(action['preferred']) + '? Diga a categoria ou o modelo e, se tiver, o orçamento.', []
        if name == 'search_retail':
            kind = action['category']
            state['topic'] = kind
            state['retail_generation'] = action['generation']
            state.update(action['details'])
            preferred = action.get('preferred', ())
            termo = action.get('term')
            if termo:
                offers, checked = self.consultar_varejo(kind, action['generation'], preferred, termo)
            else:
                offers, checked = (
                    self.consultar_varejo(kind, action['generation'], preferred)
                    if preferred else self.consultar_varejo(kind, action['generation'])
                )
            action['retail_checked'] = list(checked)
            offers = [offer for offer in offers if offer.get('kind') == kind and oferta_em_escopo(offer)]
            if not checked:
                if preferred and action.get('retail_links'):
                    action['retail_status'] = 'links_only'
                    return 'A consulta automática de preço e estoque nessa loja ainda não está disponível. Abra a busca da loja abaixo para conferir os anúncios.', []
                action['retail_status'] = 'offline'
                return 'Não consegui consultar as lojas agora. Posso comparar preços que você me enviar ou tentar novamente quando a conexão voltar.', []
            if not offers:
                action['retail_status'] = 'no_stock'
                alvo = f' por “{termo}”' if termo else ''
                return 'Consultei ' + ' e '.join(checked) + f'{alvo}, mas não encontrei ofertas dessa categoria com preço e estoque confirmados.', []
            budget = state.get('budget_brl')
            if budget:
                offers = [offer for offer in offers if Decimal(offer['price_brl']) <= Decimal(budget)]
            if not offers:
                action['retail_status'] = 'over_budget'
                return f'Não encontrei ofertas dentro de {formatar_reais(budget)} nas lojas consultadas. O frete depende da sua região.', []
            action['retail_status'] = 'offers'
            reply = 'Consultei ' + ' e '.join(checked) + '. Estas opções estão em ordem de preço do produto. Frete, estoque e condições de pagamento podem mudar.'
            if termo:
                reply = f'Procurei por “{termo}”. ' + reply
            if action.get('generation_from_cart'):
                reply += f' A busca usou {action["generation_from_cart"]}, a geração indicada na ficha da placa-mãe do carrinho.'
            elif kind == 'ram':
                reply += ' Para escolher a melhor para o seu PC, qual é o modelo da placa-mãe ou do notebook? DDR4 e DDR5 exigem suporte da plataforma, e módulos de notebook e desktop podem ter formatos diferentes.'
            return reply, offers[:8]
        if name == 'image_out_of_scope':
            return 'Não posso ajudar com esta imagem sem reconhecer um código de erro ou confirmar um modelo de hardware. Envie um recorte legível do código ou da etiqueta da peça. Se houver dano visível, descreva o que aconteceu e o que ainda funciona.', []
        if name == 'image_error_unreadable':
            return 'Há indícios de uma tela de erro, mas não consegui ler o código completo. Envie um recorte da linha do código de parada ou escreva o código no chat.', []
        if name == 'image_partial_hardware_label':
            return f'Li “{action["label"]}” na imagem. Envie um recorte da identificação do modelo para eu conferir a ficha certa.', []
        if name == 'unlisted_stop_code':
            return f'Li o código de parada {action["code"]} na imagem. Ainda não tenho uma orientação específica verificada para ele. Se a tela também mostrou um arquivo ou driver, diga o nome e quando o erro ocorreu.\n\nFonte: {WINDOWS}', []
        if name == 'diagnose_error':
            return responder_codigo_de_erro(action['codes']), []
        if name == 'diagnose_symptom':
            state['diagnostic_topic'] = action['kind']
            if action.get('pistas'):
                state.setdefault('diagnostic_clues', {}).update(action['pistas'])
            return responder_sintoma(action['kind'], state.get('diagnostic_clues')), []
        if name == 'catalog_disambiguate':
            state.pop('fact_item_id', None)
            state.pop('comparison_ids', None)
            return 'Preciso identificar a variante exata para verificar isso. Qual é o modelo completo ou o código impresso na placa ou na caixa?', []
        if name == 'compare_purchase':
            devices = action['devices']
            if devices:
                kind = ' ou '.join(devices)
                if kind != state.get('shopping_kind'):
                    state['quoted_offers'] = {}
                state['shopping_kind'] = kind
            state.update(action['details'])
            offers = state.setdefault('quoted_offers', {})
            offers.update(action['offers'])
            budget = state.get('budget_brl')
            lines = comparar_ofertas(offers.values(), budget)
            if lines:
                lead = f'Com seu teto de {formatar_reais(budget)}, os preços informados ficam assim:' if budget else 'Ordenei as opções pelos preços que você informou:'
                recommendation = ''
                if budget:
                    affordable = [offer for offer in offers.values() if Decimal(offer['price']) <= Decimal(budget)]
                    cheapest = min(affordable, key=lambda offer: Decimal(offer['price']), default=None)
                    recommendation = (
                        f'{cheapest["model"]} é a opção de menor preço dentro do teto. '
                        if cheapest else 'Nenhum dos preços informados cabe no teto. '
                    )
                return lead + '\n\n' + '\n'.join(lines) + '\n\n' + recommendation + 'Para indicar o melhor para você, também preciso saber o uso principal e confirmar a configuração de cada opção.', []
            kind = state.get('shopping_kind', 'dispositivo')
            lead = f'Para escolher {kind}' + (f' até {formatar_reais(budget)}' if budget else '')
            return lead + ', me diga o uso principal e quais modelos você está considerando. Não tenho ofertas de lojas verificadas neste caso. Se já encontrou preços, envie uma opção por linha, no formato “Modelo por R$ 1.500”.', []
        if name == 'catalog_facts':
            product = buscar_por_id(self.items, action['id'])
            if not product:
                return 'Qual é o modelo completo da peça?', []
            state['fact_item_id'] = product['id']
            state.pop('comparison_ids', None)
            facts = []
            missing = []
            fields = list(action['fields'])
            for group in CAMPOS_ALTERNATIVOS:
                requested = [field for field in group if field in fields]
                if len(requested) > 1:
                    available = next((field for field in requested if product.get(field) is not None), None)
                    preferred = available or (requested[0] if product['kind'] == 'microcontroller' else requested[-1])
                    fields = [field for field in fields if field not in requested or field == preferred]
            for field in fields:
                _, label, unit = CAMPOS_DO_CATALOGO[field]
                value = product.get(field)
                if value is not None and product.get('verification') == 'verified':
                    facts.append((label, formatar_valor(value, unit)))
                else:
                    missing.append(label)
            parts = []
            if facts:
                heading = f'Na ficha de {product["model"]} ({product["variant"]})'
                if len(facts) == 1:
                    label, display = facts[0]
                    parts.append(f'{heading}, {label}: {display}.')
                else:
                    parts.append(heading + ':\n' + '\n'.join(f'• {label}: {display}' for label, display in facts))
            if missing:
                action['missing_fields'] = list(dict.fromkeys(missing))
                action['missing_keys'] = [field for field in fields if CAMPOS_DO_CATALOGO[field][1] in missing]
                parts.append(f'Ainda não tenho dados verificados de {", ".join(missing)} para {product["model"]}.')
            if product.get('source_url'):
                parts.append(f'Ficha do fabricante: {product["source_url"]}')
            return '\n\n'.join(parts), []
        if name == 'introduce_user':
            user_name = action['user_name']
            state['user_name'] = user_name
            return (
                f'Prazer, {user_name}! Eu sou o PClock Holmes. Me conta o que você quer investigar sobre seu PC, notebook ou alguma peça.',
                [],
            )
        if name == 'about_assistant':
            return (
                'Sou o PClock Holmes, assistente local especialista em hardware. Posso ajudar a escolher peças, comparar fichas oficiais, verificar encaixe e compatibilidade no carrinho, consultar ofertas online e fazer triagem de sintomas ou códigos de erro do PC. Sobre qual computador ou peça você quer conversar?',
                [],
            )
        if name == 'out_of_domain':
            assunto_anterior = state.get('topic')
            retomada = (
                f' Se quiser, podemos retomar a conversa sobre {assunto_anterior} ou investigar outro componente.'
                if assunto_anterior else
                ' Me conta se você quer escolher uma peça, comparar modelos ou resolver algum problema no PC ou notebook.'
            )
            return (
                'Esse assunto foge do meu foco principal, que é hardware e manutenção de computadores, notebooks, celulares e microcontroladores.'
                + retomada,
                [],
            )
        if name == 'greet':
            saudacao = f'Oi, {state["user_name"]}!' if state.get('user_name') else 'Oi!'
            if action.get('followup_greet'):
                return 'Tudo ótimo por aqui, pronto para investigar! Me conta: você está montando um PC, procurando alguma peça ou querendo resolver algum problema?', []
            if state.get('budget_brl') and state.get('usage_goal'):
                return f'{saudacao} Quer retomar o setup que estávamos planejando ou tem outro caso em mente?', []
            topics = {
                'ram': 'memória RAM', 'ssd': 'armazenamento', 'cpu': 'processadores',
                'gpu': 'placas de vídeo', 'motherboard': 'placas-mãe', 'case': 'gabinetes',
                'psu': 'fontes', 'laptop': 'notebooks',
            }
            topic = topics.get(state.get('topic'))
            if topic:
                return f'{saudacao} Quer continuar falando de {topic} ou investigar outra coisa hoje?', []
            return f'{saudacao} Tudo bem? Me conta o que você quer descobrir sobre seu PC. Está escolhendo uma peça ou tentando resolver algum problema?', []
        if name == 'acknowledge':
            return 'De nada! Se aparecer mais alguma dúvida, a gente continua daqui.', []
        if name == 'compare_ram_ssd':
            return (
                'Pensa numa mesa e numa gaveta. A RAM é a mesa onde você deixa o que está usando agora. '
                'O SSD é a gaveta onde os arquivos continuam guardados depois que você desliga o PC.\n\n'
                'Se o PC fica lento com vários programas abertos, vale olhar o uso da RAM. '
                'Se o problema é falta de espaço para salvar arquivos ou instalar jogos, olhe o armazenamento.',
                [],
            )
        if name == 'ram_for_games':
            return (
                'Pra jogar, a RAM ajuda a manter os dados do jogo e de outros programas disponíveis '
                'ao mesmo tempo. Se já tem memória sobrando, adicionar mais costuma mudar pouco. '
                'Eu começaria pelos requisitos recomendados do jogo e pelo uso de memória com ele aberto. '
                'Qual jogo você tem em mente?',
                [],
            )
        if name == 'ram_capacity':
            state['topic'] = 'ram'
            capacity = action['capacity']
            opening = (
                '16 GB podem bastar para navegar, estudar e jogar, dependendo dos jogos '
                'e do que fica aberto junto. '
                if capacity == 16 else
                f'Para saber se {capacity} GB fazem sentido, precisamos olhar seu uso real. '
            )
            return (
                opening + 'Confira o uso de memória '
                'no Gerenciador de Tarefas enquanto usa seus jogos ou programas. Se a memória fica '
                'quase cheia e o PC começa a travar, pode fazer sentido aumentar a capacidade. '
                'Antes de comprar, confira o tipo de RAM e o limite de memória do seu modelo.\n\n'
                'Quais jogos ou programas você usa, e quanta RAM já tem instalada?',
                [],
            )
        item = buscar_por_id(self.items, state.get("selected_id"))
        state.update(action.get('details', {}) if name == 'describe_goal' else extrair_dados_do_planejamento(text))
        if name == 'compare_gpu_clearance':
            measurements = extrair_medidas_de_encaixe(text)
            if measurements is None:
                return 'Informe o comprimento da GPU e o limite para GPU do gabinete, com unidades.', []
            length, limit = measurements
            if length > limit:
                result = f'Não cabe pelo comprimento informado: {formatar_valor(length, "mm")} excedem o limite de {formatar_valor(limit, "mm")}.'
            else:
                result = f'Pelo comprimento nominal informado, {formatar_valor(length, "mm")} cabem no limite de {formatar_valor(limit, "mm")}.'
            return result + ' Confira se esse limite considera ventoinhas ou radiador e verifique também espessura, conectores e demais dimensões.', []
        if name == "describe_goal":
            state['planning'] = True
            budget = state.get("budget_brl")
            usage = state.get("usage_goal")
            facts = []
            if budget:
                display = format(Decimal(budget), ',.2f').translate(str.maketrans(',.', '.,'))
                facts.append(f"um teto de R$ {display}")
            if usage:
                facts.append(f"foco em {usage}")
            if state.get('resolution'):
                facts.append(f"resolução de {state['resolution']}")
            if 'includes_monitor' in state:
                facts.append('monitor incluído' if state['includes_monitor'] else 'só o PC')
            followups = []
            if not budget:
                followups.append('Quanto você quer gastar?')
            if usage == 'jogos' and not state.get('resolution'):
                followups.append('Você quer jogar em qual resolução, por exemplo 1080p ou 1440p?')
            if 'includes_monitor' not in state:
                followups.append('O orçamento inclui o monitor ou é só para o PC?')
            if not followups:
                followups.append('Quais jogos ou programas você quer usar e quais peças já tem?')
            return (
                'Até aqui temos ' + ', '.join(facts) + '. '
                + ' '.join(followups)
                + (' Sem preços verificados, ainda não consigo confirmar uma montagem dentro desse valor.' if budget else ''),
                [],
            )
        if name == "suggest_gpu":
            state['topic'] = 'gpu'
            state.update(action.get('details', {}))
            if 'budget_brl' in (action.get('details') or extrair_dados_do_planejamento(text)):
                state['gpu_budget_brl'] = state['budget_brl']
            state.pop('gpu_purchase_pending', None)
            candidates = [x for x in self.items if x["kind"] == "gpu"]
            if action.get('criterio') == 'recencia':
                return self.sugerir_geracoes_de_gpu(candidates, state, action.get('marca'))
            if action.get('criterio', 'preco') == 'preco' and not (
                state.get('cart') or action.get('marca') or REFINAMENTO_CRITERIO.search(normalizar_texto(text))
            ):
                faltam = [label for key, label in (('budget_brl', 'qual é o orçamento para a placa de vídeo'),
                                                   ('usage_goal', 'qual será o uso principal'))
                          if not (state.get('gpu_budget_brl') or (state.get(key) and not state.get('planning'))
                                  if key == 'budget_brl' else state.get(key))]
                if faltam:
                    state['gpu_purchase_pending'] = True
                    return 'Para sugerir uma placa de vídeo, me diga ' + ' e '.join(faltam) + '.', []
            if state.get('cart'):
                candidates = self.filtrar_sugestoes_do_carrinho(candidates, state)
                headline = 'Separei opções considerando as peças do seu carrinho.' if candidates else 'Não encontrei uma nova opção no catálogo com os dados do seu carrinho.'
                return headline + ' Confira a variante e a compatibilidade completa antes de comprar.', candidates
            return (
                "Encontrei estas opções no catálogo. Confira a variante física e a compatibilidade; ainda não tenho preços ou disponibilidade de lojas.",
                candidates,
            )
        if name == 'suggest_category':
            state['topic'] = action['category']
            candidates = [p for p in self.items if p['kind'] == action['category'] and p.get('status') != 'retirado de linha']
            if state.get('cart') and candidates:
                candidates = self.filtrar_sugestoes_do_carrinho(candidates, state)
                headline = 'Estas opções consideram as peças do seu carrinho.' if candidates else 'Não encontrei uma nova opção no catálogo com os dados do seu carrinho.'
                return headline + ' A disponibilidade e a compatibilidade completa ainda precisam ser confirmadas.', candidates
            if not candidates:
                return 'Ainda não tenho opções disponíveis e verificadas nessa categoria. Informe um modelo exato para investigarmos.', []
            return 'Estas são opções do catálogo para investigar, não um ranking de compra. Ainda faltam preços, disponibilidade e dados para compará-las ao seu objetivo.', candidates
        if name == 'explain_component':
            categoria = action['category']
            state['topic'] = categoria
            if categoria in GUIAS and not action.get('curto'):
                return explicar(categoria, state, avancar=action.get('aprofundar', False),
                                topico=action.get('topico_explicacao')), []
            return EXPLANATIONS[categoria], []
        if name == 'diagnose_power':
            state.pop('topic', None)
            return 'Vamos começar pelas verificações externas: a tomada funciona com outro aparelho? O cabo está bem conectado e há alguma luz ou som ao apertar o botão? Informe também se é notebook ou desktop e o modelo. Desligue da tomada antes de manipular cabos; não abra a fonte.', []
        if name == 'build_questions':
            state.pop('topic', None)
            state['planning'] = True
            return 'Vamos reunir as pistas: qual é o orçamento, o uso principal, as peças que você já tem e o que falta comprar? Informe também se precisa de monitor e periféricos. Sem preços verificáveis não consigo afirmar que uma montagem cabe no orçamento.', []
        if name == "explain_ram":
            return (
                "RAM é a memória de trabalho temporária: programas ativos usam-na enquanto o computador está ligado.",
                [],
            )
        if name == "offers":
            return (
                "Nenhuma loja está conectada. Não há ofertas reais para exibir; conectores autorizados exigem credenciais.",
                [],
            )
        if name == "add_cart":
            if not item:
                return "Selecione um produto antes de adicioná-lo ao carrinho.", []
            cart = state.setdefault("cart", [])
            if item["id"] not in cart:
                cart.append(item["id"])
            return f"{item['model']} está no carrinho.", [item]
        if name == "compatibility":
            if any(str(part).startswith('retail-') for part in state.get('cart', [])):
                return 'Há ofertas de loja no carrinho. Para verificar a compatibilidade, informe ou selecione os modelos exatos em fichas técnicas verificadas.', []
            if not item and not action.get('entire_cart'):
                return (
                    "“Ela” está ambíguo: selecione a GPU ou informe o modelo/variante exata.",
                    [],
                )
            parts = [
                buscar_por_id(self.items, x)
                for x in state.get("cart", [])
                if buscar_por_id(self.items, x)
            ]
            if item and not action.get('entire_cart') and item["id"] not in [x["id"] for x in parts]:
                parts.append(item)
            if any(
                sum(1 for p in parts if p["kind"] == kind) > 1
                for kind in ("gpu", "case", "cpu", "motherboard")
            ):
                return (
                    "Há mais de uma peça da mesma categoria no carrinho. Qual delas devo usar na verificação?",
                    [],
                )
            r = verificar_compatibilidade(parts)
            sources = " ".join(
                f"{p['model']}: {p['source_url']}" for p in parts if p.get("source_url")
            )
            ids = {p["id"] for p in parts}
            bios_note = ""
            for rule in json.loads(
                (ROOT / "dados/suporte_cpu_placa.json").read_text(encoding="utf-8")
            ):
                if {rule["cpu_id"], rule["motherboard_id"]} <= ids:
                    bios_note = f" A lista oficial da ASUS indica BIOS {rule['minimum_bios']} para esse processador; a versão instalada ainda precisa ser verificada. {rule['source_url']}"
            return (
                f"Resultado: {r['status']}. "
                + " ".join(c["message"] for c in r["checks"])
                + bios_note
                + (" Fontes para consulta: " + sources if sources else ""),
                parts,
            )
        if name == "retrieve_manual":
            if not action.get("product_id"):
                return (
                    "Selecione o produto e informe o tema ou a seção que deseja consultar.",
                    [],
                )
            hits = self.search.recuperar(text, action.get("product_id"))
            if not hits:
                return (
                    "Não encontrei um trecho relevante para o produto selecionado. Informe o tema ou consulte o manual exato.",
                    [],
                )
            h = hits[0]
            return (
                f"{h['text']} Fonte: {h['source_url']}, seção {h['section']}. Página não aplicável: é uma ficha web, não um manual paginado.",
                [],
            )
        contextos_abertos = []
        if state.get('fact_item_id'):
            ref = buscar_por_id(self.items, state['fact_item_id'])
            if ref:
                contextos_abertos.append(f'o modelo {ref["model"]}')
        elif state.get('topic'):
            contextos_abertos.append(NOMES_TOPICO_PT.get(state['topic'], state['topic']))
        if state.get('budget_brl'):
            contextos_abertos.append(f'o orçamento de {formatar_reais(state["budget_brl"])}')
        if contextos_abertos:
            em_aberto = ' e '.join(contextos_abertos)
            anterior = next((m.get('text', '') for m in reversed(state.get('messages', [])) if m.get('role') == 'assistant'), '')
            if f'Ainda estamos falando sobre {em_aberto}?' in anterior:
                return (
                    f'Para eu te ajudar melhor com {em_aberto}, você pode pedir preços (ex.: “quanto custa?”), '
                    'pedir uma sugestão com fotos das lojas, comparar dois modelos ou mudar de assunto perguntando qualquer outra coisa.',
                    [],
                )
            return (
                f'Ainda estamos falando sobre {em_aberto}? Me diga o que você quer verificar, comparar ou resolver nesse caso.',
                [],
            )
        anterior = next((m.get('text', '') for m in reversed(state.get('messages', [])) if m.get('role') == 'assistant'), '')
        if 'Não peguei bem o que você quer investigar.' in anterior:
            return (
                'Pode mandar a pergunta completa ou dizer o nome da peça? Por exemplo: '
                '“qual monitor comprar?”, “quanto custa uma RTX 4060?”, “o que é SSD?” ou “pesquisa na internet o que é Linux”.',
                [],
            )
        return (
            "Não peguei bem o que você quer investigar. Me conta um pouco mais sobre o que você está tentando fazer ou o que aconteceu com o computador.",
            [],
        )
