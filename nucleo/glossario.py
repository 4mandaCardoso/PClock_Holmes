"""Glossário local de conceitos de hardware que não são categorias do catálogo.

Os textos são explicações didáticas escritas para o projeto. Quando um termo não
está aqui, o agente pode recorrer à pesquisa na internet com fonte citada.
"""

import re

# chave: (padrão sobre texto normalizado, explicação, categoria de loja, termo de busca)
GLOSSARIO = {
    'arduino': (
        r'\barduinos?\b',
        'Arduino é uma plataforma de eletrônica aberta formada por placas com microcontrolador '
        '(como o Arduino UNO, que usa o ATmega328P) e por um ambiente de programação gratuito. '
        'Você escreve o programa no computador, envia pela USB e a placa passa a ler sensores '
        '(temperatura, luz, botões) e controlar LEDs, motores e relés. É muito usado para aprender '
        'eletrônica, prototipar projetos e automação simples. Quer saber a ficha de algum modelo, '
        'comparar com ESP32 ou ver preços?',
        'microcontroller', 'arduino',
    ),
    'raspberry_pi': (
        r'\braspberry(?: pi)?\b',
        'Raspberry Pi é uma família de computadores de placa única. Os modelos maiores (como o '
        'Raspberry Pi 4 e 5) rodam Linux e funcionam como um computador pequeno. Já o Raspberry Pi '
        'Pico é uma placa com microcontrolador, mais parecida com um Arduino: não roda sistema '
        'operacional e serve para controlar sensores e atuadores. Qual dos dois tipos te interessa?',
        'microcontroller', 'raspberry pi',
    ),
    'esp32': (
        r'\besp ?32\b',
        'ESP32 é uma família de microcontroladores da Espressif com Wi-Fi e, na maioria dos modelos, '
        'Bluetooth integrados. É uma escolha comum para projetos de Internet das Coisas, como '
        'sensores que enviam dados pela rede. Pode ser programado pela IDE do Arduino. Quer comparar '
        'algum modelo com um Arduino?',
        'microcontroller', 'esp32',
    ),
    'overclock': (
        r'\boverclock\w*\b',
        'Overclock é fazer o processador, a placa de vídeo ou a memória trabalhar acima da frequência '
        'definida de fábrica para ganhar desempenho. Em troca, aumentam o consumo e a temperatura, '
        'e pode haver instabilidade. Só é possível em peças e placas-mãe que permitem o ajuste, e '
        'exige uma boa refrigeração. Qual peça você está pensando em ajustar?',
        None, None,
    ),
    'pasta_termica': (
        r'\b(?:pasta termica|thermal paste|composto termico)\b',
        'Pasta térmica é um composto aplicado entre o processador (ou a GPU) e o dissipador. Ela '
        'preenche as microfalhas entre as duas superfícies e melhora a transferência de calor. '
        'Com o tempo ela pode ressecar; trocar costuma ajudar quando a temperatura sobe sem outro '
        'motivo aparente. Seu PC está esquentando?',
        None, None,
    ),
    'cooler': (
        r'\b(?:cooler|coolers|water ?cooler|air ?cooler|dissipador)\b',
        'Cooler é o conjunto que tira o calor de uma peça, geralmente o processador. O air cooler usa '
        'um dissipador metálico com ventoinha; o water cooler leva o calor por líquido até um '
        'radiador. Na escolha, confira a compatibilidade com o soquete, a altura máxima ou o espaço '
        'para radiador no gabinete e o TDP do processador.',
        None, None,
    ),
    'bios': (
        r'\b(?:bios|uefi)\b',
        'A BIOS (hoje quase sempre UEFI) é o programa gravado na placa-mãe que inicia o computador: '
        'testa as peças, reconhece os discos e entrega o controle ao sistema operacional. Nela se '
        'ajustam a ordem de boot, perfis de memória (XMP/EXPO) e ventoinhas. Atualizar a BIOS pode '
        'ser necessário para suportar processadores mais novos.',
        None, None,
    ),
    'chipset': (
        r'\bchipsets?\b',
        'Chipset é o conjunto de controladores da placa-mãe que define recursos como quantidade de '
        'portas USB e SATA, linhas PCIe extras e suporte a overclock. Por exemplo, em placas AMD, '
        'B650 e X670 são chipsets diferentes para o mesmo soquete AM5.',
        None, None,
    ),
    'vram': (
        r'\b(?:vram|memoria de video)\b',
        'VRAM é a memória da placa de vídeo. Ela guarda texturas, imagens e dados que a GPU usa ao '
        'desenhar a tela. Jogos em resolução alta e texturas detalhadas pedem mais VRAM; se faltar, '
        'podem aparecer travadas.',
        None, None,
    ),
    'nvme': (
        r'\bnvme\b',
        'NVMe é um protocolo para SSDs ligados direto às linhas PCIe, bem mais rápido que SATA. A '
        'maioria dos SSDs NVMe usa o formato M.2. Antes de comprar, confira se o slot M.2 da sua '
        'placa ou notebook aceita NVMe e qual geração PCIe ele suporta.',
        None, None,
    ),
    'hd': (
        r'\b(?:hd|hdd|disco rigido)\b',
        'O HD (disco rígido) guarda dados em discos magnéticos que giram. Tem custo por gigabyte '
        'baixo e serve bem para arquivos grandes e backup, mas é bem mais lento que um SSD para '
        'iniciar o sistema e abrir programas.',
        None, None,
    ),
    'driver': (
        r'\bdrivers?\b',
        'Driver é o programa que permite ao sistema operacional conversar com uma peça, como a placa '
        'de vídeo, o Wi-Fi ou a impressora. Drivers desatualizados ou corrompidos podem causar '
        'travamentos e tela azul; o ideal é baixá-los no site do fabricante da peça ou do notebook.',
        None, None,
    ),
    'taxa_atualizacao': (
        r'\b(?:hz|hertz|taxa de atualizacao)\b',
        'A taxa de atualização (em Hz) indica quantas vezes por segundo o monitor redesenha a imagem. '
        'Um monitor de 144 Hz mostra movimentos mais suaves que um de 60 Hz, desde que a placa de '
        'vídeo consiga gerar quadros suficientes.',
        None, None,
    ),
    'thermal_throttling': (
        r'\b(?:thermal throttling|throttling)\b',
        'Thermal throttling é quando o processador ou a GPU reduz a própria frequência para não '
        'passar do limite de temperatura. O resultado é queda de desempenho. Costuma indicar '
        'refrigeração insuficiente, poeira, pasta térmica ressecada ou fluxo de ar ruim.',
        None, None,
    ),
}

GLOSSARIO_COMPILADO = {chave: re.compile(dados[0]) for chave, dados in GLOSSARIO.items()}


def encontrar_conceito(plain: str):
    """Devolve a chave do primeiro conceito mencionado no texto normalizado."""
    for chave, padrao in GLOSSARIO_COMPILADO.items():
        if padrao.search(plain):
            return chave
    return None
