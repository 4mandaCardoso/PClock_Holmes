"""Gerenciamento de múltiplos carrinhos por projeto, alertas, sugestões e gráficos."""

from __future__ import annotations

import re
import uuid
from decimal import Decimal

from .compatibilidade import verificar_compatibilidade
from .compras import formatar_reais
from .varejo import links_de_busca_das_lojas

MODOS_PROJETO = {
    'montar_pc': 'Montar um PC',
    'notebook': 'Comprar um notebook',
    'celular': 'Comprar um celular',
    'eletronica': 'Projeto Arduino / Eletrônica',
    'livre': 'Modo livre',
}

ESSENCIAIS_PC = (
    ('cpu', 'Processador (CPU)', 'executa os programas e define a plataforma da placa-mãe'),
    ('motherboard', 'Placa-mãe', 'conecta todas as peças e define o soquete e o tipo de memória (DDR4/DDR5)'),
    ('ram', 'Memória RAM', 'mantém jogos e programas abertos com fluidez'),
    ('ssd', 'SSD', 'acelera o sistema operacional e o carregamento de programas'),
    ('gpu', 'Placa de vídeo (GPU)', 'responsável por gráficos em jogos, edição e 3D'),
    ('psu', 'Fonte de alimentação', 'entrega energia estável e segura para o conjunto'),
    ('case', 'Gabinete', 'acomoda placa-mãe, GPU e garante fluxo de ar'),
)

GPU_WATTS_MINIMOS = (
    (r'\brtx\s*4090\b', 850, 'RTX 4090'),
    (r'\brtx\s*4080\b', 750, 'RTX 4080'),
    (r'\brtx\s*4070\s*ti\b', 700, 'RTX 4070 Ti'),
    (r'\brtx\s*4070\b', 650, 'RTX 4070'),
    (r'\brtx\s*4060\s*ti\b', 550, 'RTX 4060 Ti'),
    (r'\brtx\s*4060\b', 550, 'RTX 4060'),
    (r'\brx\s*7900\b', 750, 'RX 7900'),
    (r'\brx\s*7800\b', 700, 'RX 7800'),
    (r'\brx\s*7600\b', 550, 'RX 7600'),
)


def garantir_projetos(estado: dict) -> dict:
    """Mantém múltiplos carrinhos por conversa sincronizados com o campo legado state['cart']."""
    projetos = estado.get('cart_projects')
    if not isinstance(projetos, list) or not projetos:
        projetos = [{
            'id': 'principal',
            'nome': 'Projeto principal',
            'modo': estado.get('cart_mode') or '',
            'itens': list(estado.get('cart', [])),
        }]
        estado['cart_projects'] = projetos
        estado['active_cart_id'] = 'principal'
    ativo_id = estado.get('active_cart_id')
    ativo = next((p for p in projetos if p['id'] == ativo_id), projetos[0])
    estado['active_cart_id'] = ativo['id']
    # Mantém compatibilidade com código/testes que mexem direto em state['cart']
    if estado.get('cart') != ativo['itens'] and len(projetos) == 1:
        ativo['itens'] = list(estado.get('cart', []))
    else:
        estado['cart'] = list(ativo['itens'])
    estado['cart_mode'] = ativo.get('modo') or ''
    return ativo


def criar_projeto_carrinho(estado: dict, nome: str, modo: str = 'livre') -> dict:
    garantir_projetos(estado)
    modo_valido = modo if modo in MODOS_PROJETO else 'livre'
    nome_limpo = (nome or '').strip()[:45] or MODOS_PROJETO[modo_valido]
    novo = {
        'id': uuid.uuid4().hex[:8],
        'nome': nome_limpo,
        'modo': modo_valido,
        'itens': [],
    }
    estado['cart_projects'].append(novo)
    estado['active_cart_id'] = novo['id']
    estado['cart'] = []
    estado['cart_mode'] = modo_valido
    if modo_valido == 'montar_pc':
        estado['planning'] = True
    elif modo_valido in ('notebook', 'celular'):
        estado['shopping_kind'] = modo_valido
    return novo


def selecionar_projeto_carrinho(estado: dict, projeto_id: str) -> dict | None:
    garantir_projetos(estado)
    alvo = next((p for p in estado['cart_projects'] if p['id'] == projeto_id), None)
    if not alvo:
        return None

    estado['active_cart_id'] = alvo['id']
    estado['cart'] = list(alvo['itens'])
    estado['cart_mode'] = alvo.get('modo') or ''
    return alvo


def definir_modo_projeto(estado: dict, modo: str, nome: str | None = None) -> dict:
    ativo = garantir_projetos(estado)
    modo_valido = modo if modo in MODOS_PROJETO else 'livre'
    ativo['modo'] = modo_valido
    if nome and nome.strip():
        ativo['nome'] = nome.strip()[:45]
    elif ativo['nome'] == 'Projeto principal':
        ativo['nome'] = MODOS_PROJETO[modo_valido]
    estado['cart_mode'] = modo_valido
    if modo_valido == 'montar_pc':
        estado['planning'] = True
    elif modo_valido in ('notebook', 'celular'):
        estado['shopping_kind'] = modo_valido
    elif modo_valido == 'eletronica':
        estado['topic'] = 'microcontroller'
    return ativo


def remover_projeto_carrinho(estado: dict, projeto_id: str) -> bool:
    garantir_projetos(estado)
    if len(estado['cart_projects']) <= 1:
        return False
    antes = len(estado['cart_projects'])
    estado['cart_projects'] = [p for p in estado['cart_projects'] if p['id'] != projeto_id]
    if len(estado['cart_projects']) == antes:
        return False
    if estado.get('active_cart_id') == projeto_id:
        novo_ativo = estado['cart_projects'][0]
        estado['active_cart_id'] = novo_ativo['id']
        estado['cart'] = list(novo_ativo['itens'])
        estado['cart_mode'] = novo_ativo.get('modo') or ''
    return True


def sincronizar_item_no_projeto_ativo(estado: dict, item_id: str, operacao: str) -> None:
    ativo = garantir_projetos(estado)
    itens = ativo['itens']
    if operacao == 'add' and item_id not in itens:
        itens.append(item_id)
    elif operacao == 'remove' and item_id in itens:
        itens.remove(item_id)
    estado['cart'] = list(itens)


def _watts_da_fonte(peca: dict) -> int | None:
    if peca.get('watts'):
        return int(peca['watts'])
    m = re.search(r'\b(\d{3,4})\s*w\b', str(peca.get('model', '')), re.IGNORECASE)
    return int(m.group(1)) if m else None


def _ddr_da_peca(peca: dict) -> str | None:
    if peca.get('ram') in ('DDR3', 'DDR4', 'DDR5'):
        return peca['ram']
    m = re.search(r'\bddr\s*([345])\b', str(peca.get('model', '')), re.IGNORECASE)
    return f'DDR{m.group(1)}' if m else None


def analisar_alertas_do_carrinho(itens_carrinho: list[dict]) -> list[dict]:
    """Detecta conflitos de compatibilidade em tempo real (peças verificadas e ofertas de loja)."""
    alertas: list[dict] = []
    if len(itens_carrinho) < 2:
        return alertas

    verificados = [p for p in itens_carrinho if p.get('verification') == 'verified']
    if len(verificados) >= 2:
        res = verificar_compatibilidade(verificados)
        for check in res.get('checks', []):
            if check['status'] == 'incompatible':
                alertas.append({'severidade': 'erro', 'mensagem': check['message']})
            elif check['status'] == 'needs_check':
                alertas.append({'severidade': 'aviso', 'mensagem': check['message']})

    # Alertas práticos também para ofertas de loja no carrinho (fonte x GPU, DDR4 x DDR5)
    fontes = [p for p in itens_carrinho if p.get('kind') == 'psu']
    gpus = [p for p in itens_carrinho if p.get('kind') == 'gpu']
    for fonte in fontes:
        watts = _watts_da_fonte(fonte)
        if not watts:
            continue
        for gpu in gpus:
            modelo_gpu = str(gpu.get('model', ''))
            for padrao, minimo, nome_curto in GPU_WATTS_MINIMOS:
                if re.search(padrao, modelo_gpu, re.IGNORECASE) and watts < minimo:
                    msg = (
                        f'Alerta de energia: a fonte selecionada ({watts} W) está abaixo da potência '
                        f'normalmente recomendada (~{minimo} W) para uma {nome_curto}.'
                    )
                    if not any(a['mensagem'] == msg for a in alertas):
                        alertas.append({'severidade': 'erro', 'mensagem': msg})
                    break

    ddrs = {(p['kind'], _ddr_da_peca(p)) for p in itens_carrinho if p.get('kind') in ('ram', 'motherboard') and _ddr_da_peca(p)}
    geracoes = {g for _, g in ddrs}
    if len(geracoes) > 1:
        msg = f'Alerta de memória: há gerações diferentes ({", ".join(sorted(geracoes))}) misturadas no carrinho.'
        if not any('gerações diferentes' in a['mensagem'] for a in alertas):
            alertas.append({'severidade': 'erro', 'mensagem': msg})

    return alertas


def sugerir_complementos_do_carrinho(itens_carrinho: list[dict], modo: str, estado: dict) -> dict:
    """Sugere os próximos componentes com justificativa técnica baseada no carrinho atual."""
    tipos = {p.get('kind') for p in itens_carrinho}
    modelos_txt = ' '.join(str(p.get('model', '')) for p in itens_carrinho).lower()
    alertas = analisar_alertas_do_carrinho(itens_carrinho)
    aviso_alerta = (
        '\n\n⚠️ Antes de comprar mais peças, observe os alertas no seu carrinho:\n'
        + '\n'.join(f'• {a["mensagem"]}' for a in alertas)
        if alertas else ''
    )

    if 'microcontroller' in tipos or modo == 'eletronica' or any(k in modelos_txt for k in ('arduino', 'esp32', 'raspberry')):
        usa_usbc = 'r4' in modelos_txt or 'esp32' in modelos_txt
        cabo = 'Cabo USB-C de dados (a placa UNO R4 / ESP32 moderna usa USB-C)' if usa_usbc else 'Cabo USB-B ou Micro-USB de dados para gravação e alimentação'
        texto = (
            'Com base no microcontrolador que está no seu carrinho, estes componentes formam um kit inicial completo:\n\n'
            '• **Protoboard (400 ou 830 pontos)** — permite montar e testar circuitos sem precisar soldar.\n'
            '• **Kit de cabos jumper (macho-macho e macho-fêmea)** — faz as ligações entre os pinos da placa, protoboard e sensores.\n'
            '• **Kit de resistores (220 Ω, 1 kΩ, 10 kΩ) e LEDs** — essencial para limitar corrente e testar saídas digitais sem queimar componentes.\n'
            '• **Sensores básicos (ex.: DHT11/DHT22 de temperatura/umidade ou HC-SR04 ultrassônico)** — ideais para seus primeiros projetos interativos.\n'
            f'• **{cabo}**.\n'
            '• **Fonte 9V / 1A com conector P4 (opcional)** — para rodar o projeto fora da porta USB do computador.\n\n'
            'Abaixo coloquei atalhos diretos nas lojas (incluindo AliExpress, KaBuM!, Mercado Livre e Amazon) para pesquisar esses kits.'
            + aviso_alerta
        )
        return {
            'texto': texto,
            'categoria_busca': 'microcontroller',
            'termo_busca': 'kit arduino protoboard jumper',
            'retail_links': links_de_busca_das_lojas('microcontroller', None, (), 'kit arduino protoboard jumper'),
        }

    if modo == 'notebook' or ('laptop' in tipos and not (tipos & {'cpu', 'motherboard', 'gpu', 'case', 'psu'})):
        texto = (
            'Para complementar o notebook do seu projeto, vale considerar:\n\n'
            '• **Mouse ergonômico ou sem fio** — aumenta muito o conforto e a produtividade frente ao touchpad.\n'
            '• **Base refrigerada ou suporte elevado** — melhora a postura e ajuda na circulação de ar.\n'
            '• **Headset ou fone com microfone** — útil para aulas, reuniões e jogos.\n'
            '• **SSD externo ou upgrade de RAM** — confira na ficha do modelo se há slot livre antes de comprar memória interna.\n\n'
            'Se quiser, peça “sugira um mouse” ou “sugira um headset” para ver opções com foto e preço agora.'
            + aviso_alerta
        )
        return {
            'texto': texto,
            'categoria_busca': 'mouse',
            'termo_busca': None,
            'retail_links': links_de_busca_das_lojas('mouse'),
        }

    if modo == 'celular' or ('phone' in tipos and not (tipos & {'cpu', 'motherboard', 'gpu', 'case', 'psu'})):
        texto = (
            'Para complementar o celular do seu carrinho, os itens mais úteis são:\n\n'
            '• **Carregador rápido certificado (USB-C PD)** compatível com a potência suportada pelo aparelho.\n'
            '• **Capinha reforçada e película de vidro** — proteção básica contra quedas e riscos.\n'
            '• **Fone de ouvido Bluetooth ou USB-C** — para chamadas, música e vídeos.\n\n'
            'Quer que eu procure preços de fones ou outros acessórios nas lojas (incluindo AliExpress)?'
            + aviso_alerta
        )
        return {
            'texto': texto,
            'categoria_busca': 'headset',
            'termo_busca': None,
            'retail_links': links_de_busca_das_lojas('headset'),
        }

    # Montagem de PC (ou carrinho com peças de desktop)
    faltando = [(cod, nome, motivo) for cod, nome, motivo in ESSENCIAIS_PC if cod not in tipos]
    if not itens_carrinho:
        texto = (
            'Seu carrinho ainda está vazio. Para montar um PC do zero, eu recomendo começar definindo '
            '**processador + placa-mãe** (para travar soquete e memória DDR4/DDR5) ou **placa de vídeo** '
            '(para dimensionar fonte e gabinete). Qual peça você quer pesquisar primeiro?'
        )
        return {
            'texto': texto,
            'categoria_busca': 'cpu',
            'termo_busca': None,
            'retail_links': links_de_busca_das_lojas('cpu'),
        }
    if not faltando:
        texto = (
            'Seu carrinho já cobre as 7 peças essenciais do PC (CPU, placa-mãe, RAM, SSD, GPU, fonte e gabinete)! '
            'Agora vale adicionar periféricos como **monitor**, **teclado**, **mouse** e **cooler** (se o processador não incluir), '
            'e clicar em “Verificar carrinho” para revisar a compatibilidade completa.'
            + aviso_alerta
        )
        return {
            'texto': texto,
            'categoria_busca': 'monitor',
            'termo_busca': None,
            'retail_links': links_de_busca_das_lojas('monitor'),
        }
    proxima_cat, proximo_nome, _ = faltando[0]
    linhas = '\n'.join(f'• **{nome}** — {motivo}.' for _, nome, motivo in faltando[:5])
    texto = (
        f'Analisando o que já está no seu carrinho, ainda faltam estas peças principais para completar o PC:\n\n'
        f'{linhas}\n\n'
        f'Sugestão de próximo passo: escolher **{proximo_nome}**. '
        'Você pode pedir “sugira um processador”, “sugira uma fonte” ou clicar nos links abaixo (incluindo AliExpress) para ver preços e fotos.'
        + aviso_alerta
    )
    return {
        'texto': texto,
        'categoria_busca': proxima_cat,
        'termo_busca': None,
        'retail_links': links_de_busca_das_lojas(proxima_cat),
    }


def gerar_grafico_comparativo(acao: dict, agente, estado: dict, cartoes: list, cartoes_loja: list) -> dict | None:
    """Produz dados estruturados de gráfico de barras para visualização na interface."""
    from .agente import CAMPOS_DO_CATALOGO, extrair_medidas_de_encaixe
    from .catalogo import buscar_por_id

    nome = acao.get('name', '')
    if nome == 'compare_gpu_clearance':
        medidas = extrair_medidas_de_encaixe(estado.get('_last_prompt', ''))
        if medidas:
            comp, lim = medidas
            cabe = comp <= lim
            return {
                'titulo': 'Comparativo de encaixe físico (GPU × Gabinete)',
                'subtitulo': 'Cabe no limite informado' if cabe else 'Ultrapassa o limite do gabinete',
                'unidade': 'mm',
                'barras': [
                    {'rotulo': 'Comprimento da GPU', 'valor': float(comp), 'destaque': 'ok' if cabe else 'erro'},
                    {'rotulo': 'Limite do gabinete', 'valor': float(lim), 'destaque': 'neutro'},
                ],
            }

    if nome == 'compare_catalog' and len(acao.get('ids', [])) == 2:
        p1 = buscar_por_id(agente.items, acao['ids'][0])
        p2 = buscar_por_id(agente.items, acao['ids'][1])
        if p1 and p2:
            for field in acao.get('fields', ()):
                if field not in CAMPOS_DO_CATALOGO:
                    continue
                _, rotulo, unidade = CAMPOS_DO_CATALOGO[field]
                v1, v2 = p1.get(field), p2.get(field)
                if isinstance(v1, (int, float)) and isinstance(v2, (int, float)) and v1 != v2:
                    maior = p1['model'] if v1 > v2 else p2['model']
                    return {
                        'titulo': f'Comparação oficial: {rotulo}',
                        'subtitulo': f'Maior valor: {maior}',
                        'unidade': unidade,
                        'barras': [
                            {'rotulo': p1['model'], 'valor': float(v1), 'destaque': 'ok' if v1 >= v2 else 'neutro'},
                            {'rotulo': p2['model'], 'valor': float(v2), 'destaque': 'ok' if v2 > v1 else 'neutro'},
                        ],
                    }

    if nome == 'compare_purchase' and estado.get('quoted_offers'):
        ofertas = sorted(
            estado['quoted_offers'].values(),
            key=lambda o: Decimal(o['price']),
        )[:6]
        teto = Decimal(estado['budget_brl']) if estado.get('budget_brl') else None
        barras = []
        for of in ofertas:
            val = Decimal(of['price'])
            status = 'ok' if (teto is None or val <= teto) else 'erro'
            barras.append({'rotulo': of['model'], 'valor': float(val), 'destaque': status})
        if teto is not None:
            barras.append({'rotulo': 'Seu teto de orçamento', 'valor': float(teto), 'destaque': 'neutro'})
        if len(barras) >= 2:
            return {
                'titulo': 'Comparativo de preços informados',
                'subtitulo': f'Orçamento: {formatar_reais(teto)}' if teto else 'Menor preço no topo',
                'unidade': 'R$',
                'barras': barras,
            }

    if len(cartoes_loja) >= 2:
        criterio = acao.get('criterio', 'preco')
        subtitulos = {
            'desempenho': 'Priorizando maior desempenho (modelos mais potentes primeiro)',
            'custo_beneficio': 'Priorizando custo-benefício (equilíbrio desempenho × preço)',
            'preco': 'Ordenado do menor para o maior preço (sem frete)',
        }
        barras = []
        for of in cartoes_loja[:6]:
            if of.get('price_brl'):
                titulo_curto = f"{of['merchant']} · {of['model'][:34]}"
                barras.append({
                    'rotulo': titulo_curto,
                    'valor': float(Decimal(str(of['price_brl']))),
                    'destaque': 'ok' if not barras else 'neutro',
                })
        if len(barras) >= 2:
            return {
                'titulo': 'Comparativo das opções encontradas nas lojas',
                'subtitulo': subtitulos.get(criterio, subtitulos['preco']),
                'unidade': 'R$',
                'barras': barras,
            }
    return None


def _estimar_tdp_item(peca: dict) -> int:
    """Estima consumo típico sob carga (em Watts) pela ficha ou família do componente."""
    kind = peca.get('kind', '')
    modelo = str(peca.get('model', '')).lower()
    if kind == 'gpu':
        for padrao, w in (
            (r'rtx\s*5090|rtx\s*4090', 450),
            (r'rtx\s*5080|rtx\s*4080|rx\s*7900', 320),
            (r'rtx\s*5070|rtx\s*4070\s*ti|rx\s*7800', 260),
            (r'rtx\s*4070|rx\s*7700|rtx\s*3080', 210),
            (r'rtx\s*5060|rtx\s*4060\s*ti|rx\s*7600|rtx\s*3070', 165),
            (r'rtx\s*4060|rtx\s*3060|rx\s*6600', 130),
            (r'rtx\s*3050|gtx\s*1660', 115),
            (r'gt\s*(?:210|610|710|730)', 30),
        ):
            if re.search(padrao, modelo):
                return w
        return 150
    if kind == 'cpu':
        for padrao, w in (
            (r'ryzen\s*9|i9|ultra\s*9', 150),
            (r'ryzen\s*7|i7|ultra\s*7', 105),
            (r'ryzen\s*5|i5|ultra\s*5', 75),
            (r'ryzen\s*3|i3', 55),
        ):
            if re.search(padrao, modelo):
                return w
        return 85
    if kind == 'motherboard':
        return 45
    if kind == 'ram':
        return 10
    if kind in ('ssd', 'hdd'):
        return 8
    if kind == 'cooler':
        return 12
    return 0


def _nivel_faixa(peca: dict) -> int:
    modelo = str(peca.get('model', '')).lower()
    if peca.get('kind') == 'cpu':
        if re.search(r'ryzen\s*9|i9|ultra\s*9', modelo):
            return 4
        if re.search(r'ryzen\s*7|i7|ultra\s*7', modelo):
            return 3
        if re.search(r'ryzen\s*5|i5|ultra\s*5', modelo):
            return 2
        return 1
    if peca.get('kind') == 'gpu':
        if re.search(r'5090|4090|5080|4080|7900', modelo):
            return 4
        if re.search(r'5070|4070|7800|7700|3080', modelo):
            return 3
        if re.search(r'5060|4060|7600|3070|3060|6600', modelo):
            return 2
        return 1
    return 0


def calcular_consumo_e_gargalo(itens_carrinho: list[dict]) -> dict | None:
    """Calcula consumo estimado (Watts), margem recomendada de 30% e equilíbrio CPU×GPU."""
    if not itens_carrinho:
        return None
    componentes_pc = [p for p in itens_carrinho if p.get('kind') in ('cpu', 'gpu', 'motherboard', 'ram', 'ssd', 'hdd', 'cooler', 'psu', 'case')]
    if not componentes_pc:
        return None
    consumo_itens = sum(_estimar_tdp_item(p) for p in componentes_pc)
    if consumo_itens == 0:
        return None
    base_sistema = 25 if any(p.get('kind') in ('cpu', 'gpu', 'motherboard') for p in componentes_pc) else 0
    consumo_w = consumo_itens + base_sistema
    recomendada_w = int(((consumo_w * 1.30) + 49) // 50 * 50)
    fontes = [_watts_da_fonte(p) for p in componentes_pc if p.get('kind') == 'psu']
    fontes_validas = [w for w in fontes if w]
    fonte_w = max(fontes_validas) if fontes_validas else None
    percentual = round((consumo_w / fonte_w) * 100) if fonte_w else None
    if fonte_w is None:
        status_energia = 'aviso'
        nota_energia = f'Consumo estimado: ~{consumo_w} W. Recomendado: fonte de pelo menos {recomendada_w} W (margem de 30%).'
    elif fonte_w < consumo_w:
        status_energia = 'erro'
        nota_energia = f'Fonte insuficiente ({fonte_w} W) para o consumo estimado (~{consumo_w} W). Suba para {recomendada_w} W ou mais.'
    elif fonte_w < recomendada_w:
        status_energia = 'aviso'
        nota_energia = f'Fonte de {fonte_w} W opera com pouca folga ({percentual}% de carga). Ideal: {recomendada_w} W (margem de 25–30%).'
    else:
        status_energia = 'ok'
        nota_energia = f'Fonte de {fonte_w} W tem boa folga ({percentual}% de carga estimada; recomendado mínimo: {recomendada_w} W).'

    cpus = [p for p in componentes_pc if p.get('kind') == 'cpu']
    gpus = [p for p in componentes_pc if p.get('kind') == 'gpu']
    gargalo = None
    if cpus and gpus:
        n_cpu, n_gpu = _nivel_faixa(cpus[0]), _nivel_faixa(gpus[0])
        if n_gpu - n_cpu >= 2:
            gargalo = 'Possível gargalo de processador em 1080p: a GPU está bem acima da faixa da CPU escolhida.'
        elif n_cpu - n_gpu >= 2:
            gargalo = 'Possível gargalo de placa de vídeo em jogos: a CPU sobra frente à GPU escolhida.'
        else:
            gargalo = 'Equilíbrio saudável estimado entre a faixa da CPU e da GPU.'
    return {
        'consumo_w': consumo_w,
        'recomendada_w': recomendada_w,
        'fonte_w': fonte_w,
        'percentual_carga': percentual,
        'status': status_energia,
        'nota_energia': nota_energia,
        'gargalo': gargalo,
    }


def comparar_projetos_carrinho(proj_a: dict, itens_a: list[dict], proj_b: dict, itens_b: list[dict]) -> dict:
    """Compara dois carrinhos de projeto lado a lado com gráfico de custo total, consumo e prós/contras."""
    def resumir(proj, itens):
        total = sum((Decimal(str(p['price_brl'])) for p in itens if p.get('price_brl')), Decimal('0'))
        alertas = analisar_alertas_do_carrinho(itens)
        energia = calcular_consumo_e_gargalo(itens)
        pros, contras = [], []
        if itens:
            pros.append(f'{len(itens)} {"peça" if len(itens) == 1 else "peças"} selecionadas')
        else:
            contras.append('Carrinho ainda vazio')
        if not alertas and len(itens) >= 2:
            pros.append('Sem conflitos de compatibilidade detectados')
        elif alertas:
            contras.append(f'{len(alertas)} alerta(s) de compatibilidade')
        if proj.get('modo') == 'notebook':
            pros.append('Portabilidade e uso pronto fora da caixa')
            contras.append('Menos margem de upgrade futuro')
        elif proj.get('modo') == 'montar_pc':
            pros.append('Fácil upgrade de peças e melhor refrigeração')
            contras.append('Exige conferência de encaixe, fonte e montagem')
        if energia:
            pros.append(f'Consumo estimado ~{energia["consumo_w"]} W')
        return {
            'id': proj['id'],
            'nome': proj['nome'],
            'modo': MODOS_PROJETO.get(proj.get('modo', ''), 'Modo livre'),
            'qtd_itens': len(itens),
            'total_brl': float(total),
            'total_fmt': formatar_reais(total),
            'alertas': len(alertas),
            'consumo_w': energia['consumo_w'] if energia else None,
            'pros': pros,
            'contras': contras,
        }

    ra = resumir(proj_a, itens_a)
    rb = resumir(proj_b, itens_b)
    barras = [
        {'rotulo': ra['nome'], 'valor': ra['total_brl'], 'destaque': 'ok' if ra['total_brl'] <= rb['total_brl'] else 'neutro'},
        {'rotulo': rb['nome'], 'valor': rb['total_brl'], 'destaque': 'ok' if rb['total_brl'] < ra['total_brl'] else 'neutro'},
    ]
    return {
        'projeto_a': ra,
        'projeto_b': rb,
        'chart': {
            'titulo': f'Comparação de projetos: {ra["nome"]} × {rb["nome"]}',
            'subtitulo': 'Custo total dos itens com preço em cada carrinho',
            'unidade': 'R$',
            'barras': barras,
        },
    }

