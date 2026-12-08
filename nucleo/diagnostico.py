"""Triagem de sintomas de hardware e códigos de inicialização."""
import re

DELL = 'https://www.dell.com/support/kbdoc/en-us/000125609/resolve-no-power-no-post-no-boot-or-no-video-issues-with-your-dell-computer'
WINDOWS = 'https://support.microsoft.com/en-us/windows/experience/performance-optimization/troubleshooting-windows-unexpected-restarts-and-stop-code-errors'
THERMAL = 'https://www.intel.com/content/www/us/en/support/articles/000005597/processors.html'
ETAPAS_INICIALIZACAO = frozenset({'power', 'power_present', 'no_video', 'post'})
SEM_VIDEO = (r'\b(?:sem sinal|sem video|nao da video|nao aparece imagem|'
             r'tela (?:(?:fica|ficou|esta|ta|continua|permanece) )?(?:preta|escura))\b')
LED_DIAGNOSTICO = (r'\b(?:led|luz|indicador) (?:d[aeo] )?(dram|vga|cpu|boot)\b'
                   r'|\b(dram|vga|cpu|boot) (?:(?:fica|continua|permanece) )?aces[oa]\b')
ERRORS = {
    'CRITICAL_PROCESS_DIED': (
        'Um processo essencial do Windows foi encerrado. O código sozinho não identifica uma peça defeituosa. '
        'Anote o horário e qualquer alteração recente. Se o sistema iniciar, confira o registro de eventos perto do horário da falha.',
        'https://learn.microsoft.com/en-us/windows-hardware/drivers/debugger/bug-check-0xef--critical-process-died',
    ),
    'WHEA_UNCORRECTABLE_ERROR': (
        'O Windows registrou um erro de hardware, mas o código sozinho não identifica a peça. '
        'Anote o horário e o que estava rodando. No Visualizador de Eventos, procure entradas WHEA-Logger perto desse horário. '
        'O PC sofreu alguma mudança recente, como troca de peça ou ajuste de memória?',
        'https://support.microsoft.com/en-us/windows/experience/performance-optimization/how-to-fix-whea-uncorrectable-error',
    ),
    'MEMORY_MANAGEMENT': (
        'Esse código aponta para um erro de gerenciamento de memória, mas não confirma defeito na RAM. '
        'Anote outros códigos e mudanças recentes. Se o Windows inicializar, rode o Diagnóstico de Memória do Windows e informe o resultado.',
        WINDOWS,
    ),
    'PAGE_FAULT_IN_NONPAGED_AREA': (
        'Esse código indica uma falha de acesso à memória. Anote se a tela também mostrou o nome de um arquivo ou driver e se o erro começou após uma atualização. '
        'Esses detalhes ajudam a separar uma falha de software de um possível problema de hardware.',
        WINDOWS,
    ),
    'NO BOOT DEVICE': (
        'A máquina não encontrou um dispositivo inicializável. Confira primeiro se o SSD ou HD aparece na UEFI. '
        'Se aparece, confira a ordem de inicialização. Se sumiu, informe o modelo da unidade e se algo mudou recentemente. '
        'Evite formatar a unidade enquanto investiga a causa.',
        DELL,
    ),
}


def reconhecer_erros(text, require_screen_context=False):
    """Reconhece códigos completos, inclusive quando o OCR troca sublinhados por espaços."""
    found = []
    if require_screen_context:
        # A confusão gráfica entre “L P” e “UP” foi observada em uma captura pública.
        text = re.sub(r'(\bstop\s+code\s*:\s*)CRITICAUPROCESS[\s_]+DIED\b',
                      r'\1CRITICAL_PROCESS_DIED', text, flags=re.IGNORECASE)
    for code in ERRORS:
        pattern = r'[\s_]+'.join(map(re.escape, code.replace('_', ' ').split()))
        suffix = r'(?:[\s_]+FOUND|[\s_]+AVAILABLE)?' if code == 'NO BOOT DEVICE' else ''
        match = re.search(r'(?<!\w)' + pattern + suffix + r'(?!\w)', text, re.IGNORECASE)
        if not match:
            continue
        if require_screen_context and code == 'MEMORY_MANAGEMENT' and '_' not in match[0]:
            # A expressão também ocorre em textos didáticos, fora de telas de erro.
            lead = text[max(0, match.start() - 80):match.start()]
            if not re.search(r'(?:stop code|codigo de parada|código de parada|bugcheck)\b', lead, re.IGNORECASE):
                continue
        found.append(code)
    return found


def responder_codigo_de_erro(codes):
    """Responde com a triagem e preserva a fonte de cada código reconhecido."""
    return '\n\n'.join(f'{code}\n{ERRORS[code][0]}\nFonte: {ERRORS[code][1]}' for code in codes)


def ler_codigo_de_parada(text):
    """Extrai um código explícito de uma captura de tela, sem inferir a causa."""
    marker = re.search(r'(?im)\b(?:stop\s+code|c[oó]digo\s+de\s+parada|bug\s*check)\s*[:\-]?\s*([^\r\n]{1,90})', text)
    if not marker:
        return None
    value = re.sub(r'\s+', ' ', marker.group(1).strip().strip('.,'))
    if re.fullmatch(r'0[xX][\dA-Fa-f]{2,8}', value):
        return value
    # Um final isolado como OR_EQUAL pode ser OCR truncado de vários códigos diferentes.
    if value in {'OR_EQUAL', 'NOT_LESS_OR_EQUAL', 'OR EQUAL', 'NOT LESS OR EQUAL'}:
        return None
    if re.fullmatch(r'[A-Z\d]+(?:[ _\-]+[A-Z\d]+){1,7}', value) and len(value) >= 8:
        return value.replace(' ', '_')
    return None


def extrair_pistas(plain, text, etapa):
    """Extrai só observações explícitas, preservando o modelo escrito pelo usuário."""
    pistas = {}
    if re.search(r'\b(?:ventoinhas?|coolers?) (?:nao (?:gira\w*|roda\w*)|parad[ao]s?)\b'
                 r'|\bnao gira(?:m)? (?:nenhuma |as? )?ventoinhas?\b', plain):
        pistas['ventoinhas_giram'] = False
    elif re.search(r'\b(?:ventoinhas?|coolers?) (?:gira\w*|roda\w*)\b', plain):
        pistas['ventoinhas_giram'] = True
    if re.search(r'\b(?:nenhuma luz|nao acende (?:nenhuma |nem uma )?luz|'
                 r'(?:luzes?|leds?) nao acend\w*)\b', plain):
        pistas['luzes_acendem'] = False
    elif re.search(r'\b(?:(?:luzes?|leds?) acend\w*|acende (?:uma |a )?luz)\b', plain):
        pistas['luzes_acendem'] = True
    if re.search(SEM_VIDEO, plain):
        pistas['sem_video'] = True
    mudanca = re.search(r'\b(nao )?(?:troquei|coloquei|instalei|adicionei|retirei|mudei) '
                        r'(?:\w+ ){0,4}(?:ram|memoria|pentes?|modulos?)\b', plain)
    if mudanca:
        pistas['troca_ram'] = not bool(mudanca[1])
    led = re.search(LED_DIAGNOSTICO, plain)
    if led and not re.match(r' (?:nao |(?:fica|esta|continua) )?(?:apag\w*|nao acend\w*)\b',
                            plain[led.end():]):
        if not re.search(r'\b(?:sem|nenhum\w*|nao (?:acende|vejo|tem))\s*$', plain[:led.start()]):
            pistas['led'] = (led[1] or led[2]).upper()
    elif etapa in {'no_video', 'post'} and plain in {'dram', 'vga', 'cpu', 'boot'}:
        pistas['led'] = plain.upper()
    modelo = re.search(r'\bplaca[- ]m[ãa]e\s*(?:é\b|modelo\b|:)\s*(?:(?:uma?|a)\s+)?'
                       r'([\w ()/.-]{2,64})\s*[.!]?$', text, re.IGNORECASE)
    if not modelo and etapa == 'post':
        modelo = re.fullmatch(r'(?:é\s+(?:uma?\s+)?)?'
                              r'((?:ASUS|ASRock|MSI|Gigabyte|Biostar|Dell|Lenovo|HP)\b'
                              r'[\w ()/-]{2,56})[.!]?', text, re.IGNORECASE)
    if modelo and any(char.isdigit() for char in modelo[1]):
        pistas['modelo_placa'] = modelo[1].strip().rstrip('.')
    return pistas


def classificar_sintoma(plain, state, pistas=None):
    """Classifica indícios observáveis antes de atribuir uma causa a uma peça."""
    if re.search(
        r'\b(?:fumaca|cheiro de queimado|faiscas?|bateria(?: (?:do|da) \w+)? '
        r'(?:(?:esta|ta|ficou) )?(?:inchada|estufada|inchou|estufou))\b', plain
    ):
        return 'hazard'
    etapa = state.get('diagnostic_topic')
    novas = pistas if pistas is not None else extrair_pistas(plain, plain, etapa)
    anteriores = state.get('diagnostic_clues', {})
    if novas.get('led') or re.search(
        r'\b(?:sem post|nao faz post|bipes? ao ligar|\d+ bipes? (?:curtos?|longos?)|pi pi(?: pi)*)\b', plain
    ):
        return 'post'
    if novas.get('sem_video'):
        return 'post' if anteriores.get('led') else 'no_video'
    if re.search(
        r'\b(?:superaquec\w*|esquent\w* (?:demais|muito|bastante|pra caramba|rapido)|muito quente'
        r'|(?:ta|esta|fica|ficando) (?:muito |bem )?(?:quente|fervendo)|thermal throttling)\b',
        plain,
    ):
        return 'thermal'
    if re.search(r'\b(?:nao liga|nao acende|nenhuma luz)\b', plain):
        if novas.get('ventoinhas_giram') or novas.get('luzes_acendem'):
            return 'power_present'
        return 'power'
    if etapa == 'power' and (novas.get('ventoinhas_giram') or novas.get('luzes_acendem')):
        return 'power_present'
    if etapa == 'power_present' and novas.get('ventoinhas_giram') is False and not (
        novas.get('luzes_acendem', anteriores.get('luzes_acendem'))
    ):
        return 'power'
    if etapa in ETAPAS_INICIALIZACAO and novas:
        return etapa
    return None


PERGUNTA_ENERGIA = 'Ao apertar o botão, alguma luz acende ou alguma ventoinha gira?'


def responder_sintoma(kind, pistas=None):
    """Propõe a próxima checagem sem declarar uma peça defeituosa."""
    answers = {
        'hazard': 'Interrompa o uso e desconecte a alimentação se puder fazer isso com segurança. Não tente ligar de novo nem abra a fonte. Se houver bateria inchada, não pressione nem perfure; procure assistência.',
        'power': PERGUNTA_ENERGIA + ' Se não há sinal de energia, comece pela tomada e pelo cabo ou carregador. Informe se é desktop ou notebook e o modelo. Não abra a fonte.',
        'power_present': 'Já temos algum sinal de energia. Aparece o logotipo, há bipes, LEDs de diagnóstico ou a tela diz “sem sinal”? Isso ajuda a separar falha de vídeo de falha no teste de partida (POST).',
        'no_video': 'Confira se o monitor está ligado, se a entrada selecionada corresponde ao cabo e se a conexão está firme. Quando liga, chega a aparecer o logotipo? Diga também se as ventoinhas giram ou se há LEDs de diagnóstico.',
        'post': 'Anote a sequência de bipes ou o LED que fica aceso. O significado depende da placa-mãe ou do notebook. Qual é a marca e o modelo exatos? Com isso, dá para conferir o manual antes de mexer nas peças.',
        'thermal': 'Me diga o modelo do processador ou da GPU, a temperatura e em que situação ela foi medida. Comece observando se a ventoinha funciona e se as saídas de ar estão livres. Temperatura em repouso, sob carga e o limite oficial do modelo ajudam a diferenciar um pico de um problema de refrigeração.',
    }
    if kind in ETAPAS_INICIALIZACAO and pistas:
        answers[kind] = orientar_inicializacao(kind, pistas)
    source = THERMAL if kind == 'thermal' else DELL
    return answers[kind] + (f'\n\nFonte: {source}' if kind != 'hazard' else '')


def orientar_inicializacao(kind, pistas):
    giro = pistas.get('ventoinhas_giram')
    led = pistas.get('led')
    modelo = pistas.get('modelo_placa')
    if kind == 'post':
        abertura = (f'O LED {led} ficou aceso. O significado depende do modelo da placa-mãe.'
                    if led else 'O padrão de bipes ou LEDs ajuda a identificar a etapa da falha.')
        troca = ' A troca recente de RAM é uma pista para conferir os módulos e os slots.' if pistas.get('troca_ram') else ''
        if not modelo:
            return abertura + troca + ' Qual é a marca e o modelo exatos da placa-mãe?'
        return (f'{abertura}{troca} Com a {modelo}, confira no manual o significado do LED '
                'ou dos bipes e os slots recomendados para seus módulos. Desligue o computador e '
                'tire-o da tomada antes de tocar nas peças.')
    if kind == 'no_video':
        energia = ('Como as ventoinhas já giram, há sinal de energia. ' if giro is True else '')
        memoria = ('Como houve troca de RAM, observe se o LED DRAM fica aceso ao ligar. '
                   if pistas.get('troca_ram') else '')
        return (f'{energia}Vamos investigar por que a imagem não aparece. '
                f'Confira a entrada e o cabo do monitor. {memoria}'
                'Se houver um LED de diagnóstico aceso, qual é a inscrição ao lado dele?')
    if kind == 'power_present':
        evidencia = 'As ventoinhas girando' if giro is True else 'As luzes acesas'
        return (f'{evidencia} indicam que o PC recebe energia. '
                'Aparece imagem ou o monitor fica sem sinal?')
    luzes = pistas.get('luzes_acendem')
    if giro is False and luzes is False:
        sinais = 'As ventoinhas não giram e nenhuma luz acende. Você ouve algum bipe ao apertar o botão?'
    elif giro is False:
        sinais = 'As ventoinhas não giram. Alguma luz acende ou você ouve um bipe ao apertar o botão?'
    elif luzes is False:
        sinais = 'Nenhuma luz acende. Alguma ventoinha gira ou você ouve um bipe ao apertar o botão?'
    else:
        sinais = PERGUNTA_ENERGIA
    identificar = ' Informe se é desktop ou notebook e o modelo.' if not modelo else ''
    return (f'{sinais} Se não houver sinal de energia, comece pela tomada e pelo cabo ou carregador.'
            f'{identificar} Não abra a fonte.')
