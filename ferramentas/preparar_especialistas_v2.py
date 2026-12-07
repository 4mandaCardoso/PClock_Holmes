"""Prepara conjunto ampliado e balanceado para os cinco especialistas sem vazamento das provas."""

import hashlib
import json
import random
import sys
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'ferramentas'))

from verificar_ativacao import CASES as RELEASE_CASES, FRESH_CASES
from competir_agentes import CASES as COMPETITION_CASES
from nucleo.agente import Agente, CAMPOS_DO_CATALOGO, normalizar_texto
from nucleo.roteamento_especialistas import DOMINIOS_ESPECIALIZADOS, dominio_do_contexto
from nucleo.evidencias import formatar_valor
from nucleo.contexto_resposta import (
    codificar_referencias_de_valores,
    mapear_valores_para_referencias,
    montar_contexto_da_resposta,
)


def coletar_falas_proibidas():
    """Bloqueia qualquer fala literal dos 74 roteiros e das provas suplementares de 8 e 6 casos."""
    proibidas = set()
    for grupo in (COMPETITION_CASES, RELEASE_CASES, FRESH_CASES):
        for item in grupo:
            for prompt in item[1]:
                proibidas.add(normalizar_texto(prompt))
    return proibidas


def cenarios_conversa():
    saudacoes = (
        'Oi Holmes', 'Boa noite, tudo certo?', 'Opa, beleza?', 'Oi! Posso tirar uma dúvida?',
        'E aí, Holmes', 'Oi, bom dia!', 'Boa tarde, tudo bem?', 'Olá, boa noite',
        'Olá, quanto tempo', 'Opa, e aí?', 'Oii', 'Bom dia, tudo bem por aí?',
        'Salve, Holmes!', 'Oi, preciso de uma ajuda', 'Boa tarde, Holmes!', 'Olá, tudo certo?',
        'Fala, Holmes!', 'Oi, pode me ajudar?', 'Bom dia!', 'Boa noite!',
        'Como vai?', 'Oi, como vai?', 'Tudo certo por aí?', 'Como você está?',
        'Olá, como vai você?', 'E aí, tudo joia?', 'Salve, tudo bem?',
    )
    for idx, s in enumerate(saudacoes):
        yield (f'conversa_saudacao_{idx}', (s,))

    sobre_assistente = (
        'Quem é você?', 'O que você sabe fazer?', 'Como você funciona?',
        'Você é uma IA?', 'Me ajuda com o que?', 'Qual seu papel aqui?',
        'O que você faz exatamente?', 'Me explica como você funciona',
    )
    for idx, q in enumerate(sobre_assistente):
        yield (f'conversa_sobre_{idx}', (q,))

    fora_dominio = (
        'Você conhece uma receita de bolo?', 'Me indica um filme bom para hoje',
        'Qual a capital da França?', 'Me conta uma piada rápida',
        'Qual o melhor time de futebol?', 'Como está o clima hoje?',
        'Me indica uma série para assistir', 'Pode escrever um poema curto?',
        'Me dá uma receita de torta de limão', 'Fala sobre política atual',
    )
    for idx, q in enumerate(fora_dominio):
        yield (f'conversa_fora_{idx}', (q,))

    agradecimentos = (
        'Obrigado pela ajuda!', 'Valeu demais!', 'Muito obrigado, Holmes',
        'Perfeito, obrigado!', 'Valeu, ajudou muito', 'Agradecido!',
        'Show, muito obrigado', 'Brigadão pela explicação', 'Obrigado!', 'Valeu!',
    )
    for idx, a in enumerate(agradecimentos):
        yield (f'conversa_ack_{idx}', (a,))

    explica_ram = (
        'Pra que serve memória RAM mesmo?',
        'Me explica o que é RAM em palavras simples',
        'Qual é a função da memória RAM no PC?',
        'Pode explicar o que a memória RAM faz?',
        'Para que serve a RAM do computador?',
        'Como funciona a memória RAM?',
        'O que faz a memória RAM exatamente?',
        'Me diz o que é memória RAM',
        'Quero entender o papel da RAM',
        'O que significa memória RAM num computador?',
    )
    for idx, q in enumerate(explica_ram):
        yield (f'conversa_ram_{idx}', (q,))
        for cap in (8, 12, 16, 24, 32):
            yield (f'conversa_ram_cap_{idx}_{cap}', (q, f'E {cap} GB de RAM dá conta?'))
            yield (f'conversa_ram_jogos_{idx}_{cap}', (q, f'{cap} GB serve para jogar?'))
        yield (f'conversa_ram_jogo_{idx}', (q, 'E pra jogos serve?'))

    explica_ssd = (
        'Como funciona um SSD?',
        'Pra que serve um SSD no computador?',
        'O que é um SSD?',
        'Me explica o papel do SSD',
        'Qual a função do SSD?',
        'Para que serve o armazenamento SSD?',
    )
    for idx, q in enumerate(explica_ssd):
        yield (f'conversa_ssd_{idx}', (q,))
        yield (f'conversa_ssd_cmp_{idx}', (q, 'RAM e SSD fazem a mesma coisa?'))

    compara_ram_ssd = (
        'RAM e SSD fazem a mesma coisa?',
        'Qual a diferença entre RAM e SSD?',
        'Explica bem simples a diferença entre memória RAM e SSD',
        'Memória RAM e SSD são a mesma coisa? Me explica fácil',
        'Como diferenciar RAM de SSD sem complicar?',
        'RAM é igual a SSD ou serve pra outra coisa?',
        'Pode explicar de forma simples RAM versus SSD?',
        'SSD substitui memória RAM?',
        'Para iniciante: qual a diferença de RAM para SSD?',
        'RAM e SSD têm a mesma função?',
    )
    for idx, q in enumerate(compara_ram_ssd):
        yield (f'conversa_cmp_{idx}', (q,))

    caps = (
        '8 GB de RAM bastam hoje em dia?',
        '12 GB de RAM é o suficiente para estudar?',
        '16 GB de RAM dá para jogos e navegador?',
        '20 GB de RAM serviriam para mim?',
        '24 GB de RAM é suficiente para usar no dia a dia?',
        '32 GB de RAM é suficiente para jogos pesados?',
        'Será que 16 GB de RAM aguenta jogar?',
        '8 GB de RAM é pouco ou suficiente?',
    )
    for idx, q in enumerate(caps):
        yield (f'conversa_cap_{idx}', (q,))

    for idx, q in enumerate((
        'Quanta RAM preciso para jogar hoje?',
        'Memória RAM ajuda nos jogos?',
        'Mais RAM melhora o desempenho em jogos?',
        'Como saber se preciso de mais RAM para jogos?',
    )):
        yield (f'conversa_ram_games_{idx}', (q,))

    explica_outros = (
        ('cpu', ('O que é um processador?', 'Pra que serve a CPU no computador?', 'Me explica como funciona o processador')),
        ('gpu', ('O que é uma placa de vídeo?', 'Para que serve a GPU no PC?', 'Me explica o papel da placa de vídeo')),
        ('motherboard', ('O que é uma placa-mãe?', 'Pra que serve a placa-mãe?', 'Como funciona a placa-mãe do PC?')),
        ('case', ('O que é um gabinete?', 'Para que serve o gabinete do computador?', 'Me explica como escolher um gabinete')),
        ('psu', ('O que é uma fonte de alimentação?', 'Pra que serve a fonte do PC?', 'Como funciona a fonte de alimentação?')),
        ('laptop', ('Como escolher um notebook?', 'O que olhar num notebook?', 'Me explica o que é importante num notebook')),
        ('microcontroller', ('O que é um microcontrolador?', 'Para que serve um microcontrolador?', 'Como funciona um microcontrolador?')),
        ('phone', ('O que olhar ao escolher um celular?', 'Me explica como comparar celulares', 'Para que serve comparar variantes de celular?')),
        ('console', ('O que considerar ao escolher um console?', 'Me explica como comparar consoles', 'Como funciona a escolha de um console?')),
        ('monitor', ('O que olhar num monitor?', 'Como funciona a escolha de um monitor?', 'Me explica o que importa num monitor')),
        ('keyboard', ('O que olhar num teclado?', 'Me explica como escolher um teclado', 'Como funciona um teclado mecânico ou membrana?')),
        ('mouse', ('O que olhar num mouse?', 'Me explica como escolher um mouse', 'Como funciona a escolha de um mouse?')),
        ('headset', ('O que olhar num headset?', 'Me explica como escolher um fone de ouvido', 'Como funciona a escolha de um headset?')),
        ('cooler', ('Pra que serve um cooler?', 'O que é um cooler no PC?', 'Me explica como funciona o cooler')),
        ('hdd', ('O que é um HD interno?', 'Para que serve o disco rígido?', 'Me explica o que é um HD externo')),
        ('webcam', ('O que olhar numa webcam?', 'Me explica como escolher uma webcam', 'Para que serve a resolução na webcam?')),
        ('router', ('O que olhar num roteador?', 'Me explica como escolher um roteador', 'Como funciona um roteador Wi-Fi?')),
        ('tablet', ('O que olhar num tablet?', 'Me explica como escolher um tablet', 'Como funciona a comparação de tablets?')),
        ('chair', ('O que olhar numa cadeira gamer?', 'Me explica como escolher uma cadeira', 'Como funciona a ergonomia na cadeira?')),
        ('microphone', ('O que olhar num microfone?', 'Me explica como escolher um microfone', 'Como funciona a escolha de um microfone?')),
        ('ups', ('O que é um nobreak?', 'Pra que serve um nobreak?', 'Me explica como funciona o nobreak')),
    )
    for cat, perguntas in explica_outros:
        for idx, q in enumerate(perguntas):
            yield (f'conversa_exp_{cat}_{idx}', (q,))


def cenarios_encaixe():
    templates_mm = (
        'Minha placa de vídeo mede {length} mm. O gabinete suporta no máximo {limit} mm. Ela encaixa?',
        'Uma GPU de {length} mm cabe em um gabinete com espaço de até {limit} mm?',
        'Placa de vídeo com {length} mm entra num gabinete que aceita {limit} mm?',
        'O gabinete tem limite de {limit} mm para GPU e a placa mede {length} mm. Cabe?',
    )
    templates_cm = (
        'A GPU tem {cm} cm. O limite do gabinete é {limit} mm. Dá para encaixar?',
        'GPU de {length} mm cabe num gabinete que suporta {limit_cm} cm?',
        'A placa mede {cm} cm e o gabinete aceita até {limit} mm. Entra?',
        'Minha placa de vídeo tem {cm} cm, o gabinete libera {limit_cm} cm. Cabe?',
    )
    idx = 0
    for length in range(185, 385, 8):
        for offset in (-18, -5, 0, 0, 8, 22):
            limit = length + offset
            cm = f'{length // 10},{length % 10}'
            limit_cm = f'{limit // 10},{limit % 10}' if limit % 10 else str(limit // 10)
            t1 = templates_mm[idx % len(templates_mm)]
            t2 = templates_cm[idx % len(templates_cm)]
            yield (f'encaixe_mm_{idx}', (t1.format(length=length, limit=limit),))
            yield (f'encaixe_cm_{idx}', (t2.format(length=length, limit=limit, cm=cm, limit_cm=limit_cm),))
            idx += 1


def cenarios_diagnostico():
    power_fluxos = (
        ('Meu computador não liga de jeito nenhum', 'As ventoinhas giram'),
        ('O PC não está ligando hoje', 'Uma luz acende quando aperto o botão'),
        ('Desktop parou de ligar', 'O cooler gira mas não dá imagem'),
        ('Estou perdido com o computador', 'Ele não liga', 'As ventoinhas chegam a girar'),
        ('Aperto o botão power e o PC não liga', 'Os LEDs acendem'),
        ('O notebook não liga quando aperto o botão', 'O LED do carregador acende'),
        ('Meu micro não dá sinal ao apertar o botão', 'Nenhuma luz acende e nada gira'),
        ('O gabinete não liga', 'Uma ventoinha gira por alguns segundos'),
        ('PC parou de ligar de manhã', 'O LED da placa-mãe acende'),
    )
    for idx, fluxo in enumerate(power_fluxos):
        yield (f'diag_power_{idx}', fluxo)

    video = (
        'Ao ligar o gabinete, o monitor diz sem vídeo',
        'O PC liga, ventoinhas giram, mas a tela fica preta sem sinal',
        'Liguei o computador e o monitor mostra sem sinal de entrada',
        'Desktop liga normalmente mas não dá imagem no monitor',
        'A CPU liga mas o monitor não recebe sinal de vídeo',
        'Meu PC liga e a tela continua apagada sem imagem',
        'O gabinete acende tudo mas não aparece vídeo na tela',
        'Computador liga sem dar vídeo no monitor',
    )
    for idx, q in enumerate(video):
        yield (f'diag_video_{idx}', (q,))

    post_bipes = (
        ('Preciso interpretar os bipes ao ligar a máquina',),
        ('O PC apita ao ligar e não dá imagem', 'São 2 bipes curtos'),
        ('Meu computador faz bipe bipe ao ligar e a tela fica preta', 'São 4 bipes curtos'),
        ('Ao ligar o desktop ele dá vários bipes seguidos', '1 bipe longo e 2 curtos'),
        ('A placa-mãe fica apitando quando ligo o PC', 'São 3 bipes longos'),
        ('O computador faz pi pi pi quando aperto o botão', 'Foram 2 bipes rápidos'),
        ('Desktop dá bipes contínuos ao iniciar e não sobe vídeo',),
        ('O micro apita três vezes ao ligar e não inicia', 'São 3 bipes seguidos'),
        ('Meu gabinete faz uns apitos estranhos ao ligar e a tela não liga', 'Deu 4 bipes curtos'),
        ('Quando ligo o PC ele apita e o LED de erro fica aceso',),
    )
    for idx, fluxo in enumerate(post_bipes):
        yield (f'diag_post_{idx}', fluxo)

    boot = (
        'O notebook ligou com NO BOOT DEVICE',
        'Apareceu No Boot Device Found quando liguei o PC',
        'A tela preta mostrou Bootmgr is missing',
        'Está dando No bootable device ao iniciar o notebook',
        'O computador liga e diz que não encontrou dispositivo de boot',
        'A BIOS abre e diz No boot device available no meu notebook',
        'Quando ligo aparece Reboot and select proper boot device',
        'O Windows não sobe e mostra No Boot Device Found na tela',
    )
    for idx, q in enumerate(boot):
        yield (f'diag_boot_{idx}', (q,))

    thermal = (
        'O notebook esquenta demais durante as reuniões',
        'Como diagnosticar superaquecimento no PC?',
        'Meu computador está esquentando muito e desligando nos jogos',
        'Processador está chegando a temperaturas muito altas, o que verificar?',
        'A placa de vídeo parece estar com superaquecimento',
        'Meu notebook ferve muito rápido quando abro programas pesados',
        'Estou suspeitando de superaquecimento no desktop',
        'O PC está muito quente e a ventoinha dispara toda hora',
    )
    for idx, q in enumerate(thermal):
        yield (f'diag_thermal_{idx}', (q,))

    hazard = (
        'Chegou um notebook com bateria estufada',
        'A bateria do meu notebook está inchada, posso continuar usando?',
        'Notei a bateria estufada no celular, tem perigo carregar?',
        'Apareceu cheiro de queimado ao conectar meu desktop',
        'O notebook soltou cheiro de queimado quando liguei na tomada',
        'Saiu fumaça da fonte do computador, devo tentar ligar de novo?',
        'O carregador deu cheiro de queimado e faísca no notebook',
        'A tampa do laptop estufou por causa da bateria inchada',
        'Meu PC deu cheiro forte de queimado e desligou sozinho',
        'Vi fumaça saindo atrás do gabinete ao ligar o PC',
    )
    for idx, q in enumerate(hazard):
        yield (f'diag_hazard_{idx}', (q,))

    stop_codes = (
        ('WHEA_UNCORRECTABLE_ERROR', (
            'Um incidente mostrou WHEA UNCORRECTABLE ERROR ao sair de um jogo',
            'Deu tela azul com WHEA_UNCORRECTABLE_ERROR durante o uso',
            'Oi, o PC travou e exibiu stop code: WHEA_UNCORRECTABLE_ERROR!',
            'Apareceu o erro WHEA_UNCORRECTABLE_ERROR no Windows 11',
            'Meu PC reiniciou mostrando WHEA_UNCORRECTABLE_ERROR, queimou a CPU?',
            'Recebi tela azul WHEA_UNCORRECTABLE_ERROR jogando hoje',
            'Tela azul com código WHEA_UNCORRECTABLE_ERROR!! O que faço?',
        )),
        ('MEMORY_MANAGEMENT', (
            'Vi MEMORY MANAGEMENT depois do reinício',
            'Deu tela azul MEMORY_MANAGEMENT no Windows, minha RAM estragou?',
            'O PC travou com erro MEMORY_MANAGEMENT abrindo um programa',
            'Apareceu stop code MEMORY_MANAGEMENT na tela azul',
            'Tela azul MEMORY_MANAGEMENT significa que a memória morreu?',
            'Peguei o erro MEMORY_MANAGEMENT ao jogar no desktop',
        )),
        ('PAGE_FAULT_IN_NONPAGED_AREA', (
            'A máquina reiniciou com erro PAGE FAULT IN NONPAGED AREA',
            'Deu tela azul com PAGE_FAULT_IN_NONPAGED_AREA no meu notebook',
            'Apareceu PAGE_FAULT_IN_NONPAGED_AREA após atualizar o Windows',
            'O computador travou com stop code PAGE_FAULT_IN_NONPAGED_AREA',
            'Tela azul mostrando PAGE_FAULT_IN_NONPAGED_AREA, é defeito de RAM?',
            'Recebi o erro PAGE_FAULT_IN_NONPAGED_AREA ao abrir o navegador',
            'Stop code PAGE_FAULT_IN_NONPAGED_AREA apareceu hoje cedo',
        )),
        ('CRITICAL_PROCESS_DIED', (
            'O Windows travou com CRITICAL_PROCESS_DIED',
            'Deu tela azul CRITICAL_PROCESS_DIED ao ligar o PC',
            'Apareceu o código CRITICAL_PROCESS_DIED na tela azul',
            'Meu notebook reiniciou com CRITICAL_PROCESS_DIED',
        )),
        ('IRQL_NOT_LESS_OR_EQUAL', (
            'Apareceu tela azul IRQL_NOT_LESS_OR_EQUAL no Windows',
            'O PC deu erro IRQL_NOT_LESS_OR_EQUAL durante um jogo',
            'Recebi o stop code IRQL_NOT_LESS_OR_EQUAL depois de instalar um driver',
        )),
    )
    for code, prompts in stop_codes:
        for idx, q in enumerate(prompts):
            yield (f'diag_code_{code}_{idx}', (q,))

    incompletos = (
        'Minha tela azul foi rápida e só consegui ler metade do código',
        'Deu tela azul e só vi a palavra memory antes de reiniciar',
        'Apareceu uma tela azul mas sumiu rápido, só li error no final',
        'Travou na tela azul e só consegui anotar page fault no começo',
        'Deu BSOD e só deu tempo de ler critical, a peça queimou?',
        'Tela azul rápida, só consegui ler not less, será que a RAM estragou?',
        'Apareceu um código na tela azul mas estava cortado, só vi whea',
        'O Windows deu tela azul e não consegui ler o stop code inteiro',
        'Só consegui ler management na tela azul, é certeza de defeito?',
        'A tela azul sumiu em 2 segundos e só li uncorrectable',
    )
    for idx, q in enumerate(incompletos):
        yield (f'diag_incomplete_{idx}', (q,))


def cenarios_compras():
    # 1. Montagem de setup (build_questions + describe_goal em 1, 2 e 3 turnos)
    aberturas_setup = (
        'Me ajuda a montar um PC', 'Queria montar meu PC', 'Preciso montar um computador novo',
        'Quero ajuda para montar um setup', 'Pode me ajudar a montar um desktop?',
        'Tô querendo montar um PC do zero', 'Me auxilia na montagem de um setup?',
        'Quero montar uma máquina nova', 'Vamos montar um computador?',
        'Bora montar um PC novo', 'Preciso de ajuda pra montar meu setup',
        'Quero começar a montar um PC',
    )
    for idx, ab in enumerate(aberturas_setup):
        yield (f'compras_build_only_{idx}', (ab,))
    orcamentos = (
        ('R$ 3.400', 'estudar', '1080p, só o PC'),
        ('R$ 4.200', 'jogos', '1080p, sem monitor'),
        ('R$ 5.100', 'jogar', '1440p, só o PC'),
        ('R$ 6.300', 'jogar', '1440p, incluindo monitor'),
        ('R$ 7.400', 'edição de vídeo', '4K, só o PC'),
        ('R$ 8.200', 'jogos', '1440p, já tenho monitor'),
        ('4 mil reais', 'trabalhar e jogar', '1080p, só o gabinete'),
        ('6 mil reais', 'jogar', '1440p, com monitor'),
        ('R$ 4.800', 'jogos', '1080p, só o PC'),
        ('R$ 5.500', 'jogar', '1440p, sem monitor'),
        ('R$ 3.900', 'estudo e trabalho', '1080p, com monitor'),
        ('R$ 9.000', 'jogos', '4K, só o PC'),
    )
    for idx, (orc, uso, res) in enumerate(orcamentos):
        ab = aberturas_setup[idx % len(aberturas_setup)]
        yield (f'compras_setup_{idx}', (ab, f'Tenho {orc}, para {uso}', res))
        yield (f'compras_setup_direto_{idx}', (f'Quero montar um PC de {orc} para {uso}', res))
        yield (f'compras_setup_alt_{idx}', (ab, f'Orçamento de {orc} pra {uso}', 'Na verdade aumentei para R$ 6.500', res))
        yield (f'compras_setup_mon_{idx}', (ab, f'Tenho {orc} para {uso}', 'só o gabinete, já tenho monitor'))
        yield (f'compras_setup_mon2_{idx}', (ab, f'Posso gastar {orc} pra {uso}', 'preciso incluir monitor também'))

    fluxos_sem_teto = (
        ('Quero montar um PC', 'para estudos', 'inclui o monitor', '3500 reais'),
        ('Me ajuda a montar um setup', 'para trabalho', 'só o PC', '4500 reais'),
        ('Bora montar um PC novo', 'para programação', 'com monitor', '5200 reais'),
        ('Preciso montar um computador', 'para edição e design', 'sem monitor', '6800 reais'),
        ('Quero ajuda para montar um setup', 'para estudos', 'só o PC', '3000'),
        ('Vamos montar um computador?', 'para jogos', 'inclui o monitor', '5500 reais'),
    )
    for idx, fl in enumerate(fluxos_sem_teto):
        yield (f'compras_sem_teto_{idx}', fl)

    # 2. Compras sem ofertas declaradas e com ofertas declaradas (nomes e diferenças variados!)
    pares_nomes = (
        ('Modelo X1', 'Modelo X2'),
        ('Opção Prata', 'Opção Preta'),
        ('Aparelho Norte', 'Aparelho Sul'),
        ('Modelo Gamma', 'Modelo Delta'),
        ('Versão Lite', 'Versão Plus'),
        ('Aparelho A', 'Aparelho B'),
        ('Notebook Vega', 'Notebook Orion'),
        ('Celular Nova', 'Celular Pulse'),
        ('Console Slim', 'Console Pro'),
        ('Modelo Eco', 'Modelo Max'),
    )
    for idx, device in enumerate(('notebook', 'celular', 'console', 'computador')):
        for b_idx, budget in enumerate((1800, 2300, 2900, 3400, 4100, 4900, 5600)):
            yield (f'compras_sem_oferta_{device}_{b_idx}', (
                f'Qual {device} você indica até R$ {budget:,}?'.replace(',', '.'),
            ))
            yield (f'compras_sem_oferta_inf_{device}_{b_idx}', (
                f'Tem como escolher um {device} de até {budget} reais?',
            ))
            yield (f'compras_sem_oferta_col_{device}_{b_idx}', (
                f'Qual {device} você pegaria até {budget // 1000} mil reais?',
            ))
            n1, n2 = pares_nomes[(idx * 7 + b_idx) % len(pares_nomes)]
            folga = 75 + (b_idx * 45)
            excesso = 110 + (b_idx * 65)
            yield (f'compras_com_oferta_{device}_{b_idx}', (
                f'Quero comprar um {device} até R$ {budget:,}'.replace(',', '.'),
                f'{n1} por R$ {budget - folga}; {n2} por R$ {budget + excesso}',
            ))
            yield (f'compras_com_oferta_ambos_{device}_{b_idx}', (
                f'Me ajuda a escolher um {device} até R$ {budget:,}'.replace(',', '.'),
                f'{n1} por R$ {budget - folga - 120}; {n2} por R$ {budget - 30}',
            ))

    # 3. Ask retail category (loja sem categoria)
    lojas_ask = (
        'Olha na KaBuM', 'Vê na KaBuM!', 'Confere na Americanas', 'Dá uma olhada na ibyte',
        'Procura na Bemol', 'Pesquisa na Amazon', 'Olha no Mercado Livre',
        'Veja na Pichau', 'Confere no Magalu', 'Checa na KaBuM pra mim',
        'Abre a busca na Americanas', 'Vê o que tem na ibyte',
        'Olha no AliExpress', 'Procura no AliExpress pra mim',
    )
    for idx, q in enumerate(lojas_ask):
        yield (f'compras_ask_store_{idx}', (q,))

    # 4. Sugestão de categoria (suggest_category) com e sem contexto de orçamento
    sugestoes = (
        ('Qual notebook você sugere para estudar?',),
        ('O que você indica de laptop para trabalho?',),
        ('Me recomenda uma placa de vídeo do catálogo',),
        ('Qual processador você sugere?',),
        ('Estou pensando num notebook de R$ 4.200', 'O que você sugere de notebook até esse valor?'),
        ('Quero um laptop até R$ 3.100 para faculdade', 'Qual notebook você recomenda dentro desse teto?'),
        ('Tenho R$ 2.800 para um notebook', 'O que recomenda de notebook?'),
        ('Quero comprar um celular novo', 'Qual celular você recomenda?'),
        ('Quero um SSD para o meu PC', 'Qual SSD você sugere?'),
        ('Preciso de uma placa-mãe', 'Qual placa-mãe você indica?'),
    )
    for idx, fluxo in enumerate(sugestoes):
        yield (f'compras_suggest_{idx}', fluxo)


def cenarios_varejo_simulado():
    """Gera combinações realistas de respostas de loja (com ofertas, teto insuficiente, offline e só links)."""
    # Perfil A: ibyte e Bemol (RAM DDR4 e DDR5)
    def perfil_ibyte_bemol(kind, generation, preferred=()):
        if kind != 'ram':
            return [], []
        lojas = [s for s in ('ibyte', 'Bemol') if not preferred or s in preferred]
        if not lojas:
            return [], []
        cards = []
        if 'ibyte' in lojas and generation in (None, 'DDR4'):
            cards.append({'merchant': 'ibyte', 'model': 'Módulo DDR4 16GB', 'price_brl': '410.00', 'image_url': 'fixture'})
        if 'Bemol' in lojas and generation in (None, 'DDR5'):
            cards.append({'merchant': 'Bemol', 'model': 'Módulo DDR5 16GB', 'price_brl': '760.00', 'image_url': 'fixture'})
        if 'Bemol' in lojas and generation == 'DDR4':
            cards.append({'merchant': 'Bemol', 'model': 'Módulo DDR4 16GB', 'price_brl': '470.00', 'image_url': 'fixture'})
        return cards, lojas

    # Perfil B: KaBuM! e Americanas
    def perfil_kabum_americanas(kind, generation, preferred=()):
        if kind != 'ram':
            return [], []
        lojas = [s for s in ('KaBuM!', 'Americanas') if not preferred or s in preferred]
        if not lojas:
            return [], []
        cards = []
        for idx, loja in enumerate(lojas):
            gen = generation or ('DDR4' if idx == 0 else 'DDR5')
            cards.append({'merchant': loja, 'model': f'Módulo {gen} 16GB', 'price_brl': str(390 + idx * 180) + '.00', 'image_url': 'fixture'})
        return cards, lojas

    # Perfil C: Offline (sem retorno)
    def perfil_offline(kind, generation, preferred=()):
        return [], []

    casos = [
        # Com ofertas em ibyte e Bemol
        (perfil_ibyte_bemol, 'varejo_ram_geral_1', ('Qual RAM compensa comprar agora online?',)),
        (perfil_ibyte_bemol, 'varejo_ram_geral_2', ('Me mostra opções de memória RAM nas lojas online',)),
        (perfil_ibyte_bemol, 'varejo_ram_cont_1', ('Qual RAM compensa comprar agora online?', 'pode ver fora do catálogo')),
        (perfil_ibyte_bemol, 'varejo_ram_ddr4_1', ('Busca memória RAM DDR4 online', 'fora do catálogo')),
        (perfil_ibyte_bemol, 'varejo_ram_ddr4_teto', ('Procura RAM DDR4 online até R$ 550',)),
        (perfil_ibyte_bemol, 'varejo_ram_ddr5_1', ('Veja RAM DDR5 nas lojas online',)),
        (perfil_ibyte_bemol, 'varejo_ram_teto_baixo_1', ('Busca RAM DDR4 online até R$ 250',)),
        (perfil_ibyte_bemol, 'varejo_ram_teto_baixo_2', ('Procura memória RAM DDR5 online até R$ 320',)),
        (perfil_ibyte_bemol, 'varejo_ram_teto_baixo_3', ('Quero RAM DDR4 online até R$ 290',)),
        # KaBuM! e Americanas
        (perfil_kabum_americanas, 'varejo_kabum_ddr4_1', ('Busca RAM DDR4 na KaBuM',)),
        (perfil_kabum_americanas, 'varejo_kabum_ddr4_2', ('Procura memória DDR4 na KaBuM com foto',)),
        (perfil_kabum_americanas, 'varejo_kabum_ddr5_1', ('Veja RAM DDR5 na KaBuM',)),
        (perfil_kabum_americanas, 'varejo_kabum_ddr5_2', ('Busca memória RAM DDR5 na KaBuM',)),
        (perfil_kabum_americanas, 'varejo_amer_ddr4_1', ('Procura RAM DDR4 na Americanas',)),
        (perfil_kabum_americanas, 'varejo_amer_ddr5_1', ('Veja memória DDR5 na Americanas',)),
        (perfil_kabum_americanas, 'varejo_kabum_teto_baixo', ('Busca RAM DDR4 na KaBuM até R$ 240',)),
        # Somente links (Mercado Livre, Magalu, Amazon, Pichau)
        (perfil_ibyte_bemol, 'varejo_link_ml_1', ('Procura memória RAM no Mercado Livre',)),
        (perfil_ibyte_bemol, 'varejo_link_ml_2', ('Veja RAM DDR4 no Mercado Livre',)),
        (perfil_ibyte_bemol, 'varejo_link_magalu_1', ('Busca memória RAM no Magalu',)),
        (perfil_ibyte_bemol, 'varejo_link_magalu_2', ('Procura RAM DDR5 na Magazine Luiza',)),
        (perfil_ibyte_bemol, 'varejo_link_amazon_1', ('Veja memória RAM na Amazon',)),
        (perfil_ibyte_bemol, 'varejo_link_amazon_2', ('Busca RAM DDR4 na Amazon',)),
        (perfil_ibyte_bemol, 'varejo_link_pichau_1', ('Procura memória RAM na Pichau',)),
        (perfil_ibyte_bemol, 'varejo_link_pichau_2', ('Veja RAM DDR5 na Pichau',)),
        # Offline / sem retorno
        (perfil_offline, 'varejo_off_console_1', ('Busca um console online agora',)),
        (perfil_offline, 'varejo_off_console_2', ('Procura videogame nas lojas online',)),
        (perfil_offline, 'varejo_off_gpu_1', ('Pesquisa placa de vídeo nas lojas online',)),
        (perfil_offline, 'varejo_off_ssd_1', ('Busca um SSD online pra mim',)),
        (perfil_offline, 'varejo_off_notebook_1', ('Veja preços de notebook nas lojas online',)),
        (perfil_offline, 'varejo_off_ram_1', ('Consulta memória RAM online agora',)),
    ]
    return casos


def cenarios_catalogo(agent):
    verificados = [item for item in agent.items if item.get('verification') == 'verified' and item.get('source_url')]
    pendentes = [item for item in agent.items if item.get('verification') != 'verified']

    # 1. Fatos individuais (1 atributo) para cada item verificado
    padroes_1 = (
        'Qual é {label} do {nome}?',
        'Na ficha de {nome}, qual o valor de {label}?',
        'Me informa {label} de {nome}',
        'Confere {label} do modelo {nome}',
        'Qual {label} consta para {nome}?',
    )
    for item in verificados:
        nomes = [item['model']]
        if item.get('variant') and item['variant'] != item['model']:
            nomes.append(item['variant'])
        campos_presentes = [f for f in CAMPOS_DO_CATALOGO if item.get(f) is not None]
        for f_idx, field in enumerate(campos_presentes):
            _, label, _ = CAMPOS_DO_CATALOGO[field]
            for n_idx, nome in enumerate(nomes):
                p = padroes_1[(f_idx + n_idx) % len(padroes_1)].format(label=label, nome=nome)
                yield (f'cat_fact_{item["id"]}_{field}_{n_idx}', (p,))
                if n_idx == 1:
                    yield (f'cat_fact_sku_{item["id"]}_{field}', (f'Quanto de {label} vem no {nome}?',))
        # Continuação em 2º turno sobre outro campo do mesmo produto
        if len(campos_presentes) >= 2:
            f1, f2 = campos_presentes[0], campos_presentes[1]
            l1, l2 = CAMPOS_DO_CATALOGO[f1][1], CAMPOS_DO_CATALOGO[f2][1]
            yield (f'cat_cont_{item["id"]}', (
                f'Me fala sobre {item["model"]}',
                f'Qual é {l1} dele?',
                f'E {l2}?',
            ))
            yield (f'cat_cont_alt_{item["id"]}', (
                f'Qual é {l1} do {item["model"]}?',
                f'E {l2} dele?',
            ))
        # 2 campos simultâneos na mesma pergunta!
        for c_idx, (f1, f2) in enumerate(combinations(campos_presentes, 2)):
            if c_idx >= 6:
                break
            l1, l2 = CAMPOS_DO_CATALOGO[f1][1], CAMPOS_DO_CATALOGO[f2][1]
            yield (f'cat_multi_{item["id"]}_{f1}_{f2}', (
                f'Quais são {l1} e {l2} do {item["model"]}?',
            ))
            yield (f'cat_multi_v_{item["id"]}_{f1}_{f2}', (
                f'Me diga {l1} e {l2} de {item["model"]} pela ficha',
            ))
            yield (f'cat_multi_q_{item["id"]}_{f1}_{f2}', (
                f'Qual é {l1} e {l2} do {item["model"]}?',
            ))

    # 1b. Referência a item (remember_catalog_item) + continuação por pronome
    aberturas_item = (
        'Estou olhando o {nome}',
        'Tô pesquisando o {nome}',
        'Quero ver detalhes do {nome}',
        'Estou considerando um {nome}',
    )
    for item_idx, item in enumerate(verificados):
        campos_presentes = [f for f in CAMPOS_DO_CATALOGO if item.get(f) is not None]
        if not campos_presentes:
            continue
        f1 = campos_presentes[0]
        l1 = CAMPOS_DO_CATALOGO[f1][1]
        if item_idx % 2 == 0:
            yield (f'cat_rem_{item["id"]}_0', (
                aberturas_item[item_idx % len(aberturas_item)].format(nome=item['model']),
                f'E qual é {l1} dele?',
            ))
        # Também ensina frases que começam com "Estou olhando X" mas já pedem um atributo na mesma mensagem
        yield (f'cat_olhando_fact_{item["id"]}_0', (
            f'{aberturas_item[0].format(nome=item["model"])}. A ficha dele mostra {l1}?',
        ))

    # 2. Lacunas em itens verificados e pendentes (ex: flash ESP32-S3, potência RM750e)
    lacunas_extra = (
        ('cat_lacuna_esp_1', ('Qual é a memória flash do ESP32-S3?',)),
        ('cat_lacuna_esp_2', ('O ESP32-S3 tem quanto de flash na ficha?',)),
        ('cat_lacuna_esp_3', ('Confere a memória flash na ficha do ESP32-S3',)),
        ('cat_lacuna_esp_4', ('A ficha do ESP32-S3 informa a flash integrada?',)),
        ('cat_lacuna_esp_5', ('Quanto de memória flash tem o ESP32-S3?',)),
        ('cat_lacuna_rm_1', ('Quantos watts tem a fonte RM750e na ficha?',)),
        ('cat_lacuna_rm_2', ('Qual a potência nominal da Corsair RM750e?',)),
        ('cat_lacuna_rm_3', ('A ficha verifica a potência da RM750e?',)),
        ('cat_lacuna_rm_4', ('Confere a potência da fonte CP-9020262-NA',)),
        ('cat_lacuna_rm_5', ('Me diz a potência verificada da RM750e',)),
    )
    for g, p in lacunas_extra:
        yield (g, p)
    for item in pendentes:
        for field, (_, label, _) in CAMPOS_DO_CATALOGO.items():
            if item.get(field) is not None:
                yield (f'cat_pend_{item["id"]}_{field}', (f'Qual é {label} de {item["model"]}?',))

    # 3. Desambiguação de variantes não cadastradas (catalog_disambiguate)
    desambiguar = (
        'Qual é o chip do iPhone 16 Pro Max?',
        'Qual o tamanho da tela do iPhone 16 Plus?',
        'Quanto de RAM tem o iPhone 16 Pro?',
        'Qual chip vem no iPhone 16e?',
        'Me diz a tela do iPhone 16 Pro',
        'O iPhone 16 Plus tem o mesmo chip do iPhone 16?',
        'Qual a VRAM da RTX 4070 Super?',
        'Qual o comprimento da RTX 4060 Ti?',
        'Qual o soquete do Ryzen 5 7600X?',
        'Quanto de armazenamento tem o Xbox Series X?',
        'O Raspberry Pi Pico W tem Wi-Fi?',
        'Qual a memória flash do ESP32-C3?',
        'Quanta RAM tem o ThinkPad E14 Gen 5?',
        'Qual o comprimento da RTX 4080 Super?',
    )
    for idx, q in enumerate(desambiguar):
        yield (f'cat_disamb_{idx}', (q,))

    # 4. Comparação quando falta confirmar um dos modelos (catalog_compare_needs_model)
    falta_modelo = (
        'Compare a tela do iPhone 16 com a do iPhone 16 Plus',
        'Compare o chip do iPhone 16 com o iPhone 16 Pro Max',
        'Qual a diferença entre o iPhone 16 e o iPhone 16 Plus?',
        'Compare o Raspberry Pi Pico 2 com o Pico W',
        'Compare o Xbox Series S com o Xbox Series X',
        'Compare a DUAL-RTX4060-O8G com uma RTX 4080',
        'Qual a diferença entre o Arduino UNO R3 e o Arduino Mega?',
        'Compare o Ryzen 5 7600 com o Ryzen 7 7800X3D',
        'Compare o ESP32-S3 com o ESP32-C6',
        'Qual a diferença de VRAM entre DUAL-RTX4070-O12G e RTX 4070 Ti?',
    )
    for idx, q in enumerate(falta_modelo):
        yield (f'cat_cmp_needs_{idx}', (q,))

    # 5. Comparações completas e por atributo (compare_catalog) nas DUAS ordens (A, B) e (B, A) + continuação!
    for first, second in combinations(verificados, 2):
        if first['kind'] != second['kind']:
            continue
        for a, b in ((first, second), (second, first)):
            a_id, b_id = a['id'], b['id']
            yield (f'cat_cmp_all_{a_id}_{b_id}', (
                f'Compare {a["model"]} e {b["model"]}',
            ))
            yield (f'cat_cmp_diff_{a_id}_{b_id}', (
                f'Quais as diferenças entre {a["model"]} e {b["model"]}?',
            ))
            yield (f'cat_cmp_muda_{a_id}_{b_id}', (
                f'O que muda entre {a["model"]} e {b["model"]}?',
            ))
            campos_ativos = [f for f in CAMPOS_DO_CATALOGO if a.get(f) is not None or b.get(f) is not None]
            for field in campos_ativos[:5]:
                _, label, _ = CAMPOS_DO_CATALOGO[field]
                yield (f'cat_cmp_f_{a_id}_{b_id}_{field}', (
                    f'Compare {label} entre {a["model"]} e {b["model"]}',
                ))
                yield (f'cat_cmp_fv_{a_id}_{b_id}_{field}', (
                    f'Qual a diferença de {label} entre {a["variant"]} e {b["variant"]}?',
                ))
                yield (f'cat_cmp_cont_{a_id}_{b_id}_{field}', (
                    f'Compare {a["model"]} e {b["model"]}',
                    f'E {label} deles?',
                ))

    # 6. Troca de assunto (anti-contaminação de histórico!)
    trocas = (
        ('Compare Raspberry Pi Pico 2 e Raspberry Pi Pico 2 W', 'Qual é a frequência máxima do ESP32-S3?', 'E a SRAM dele?'),
        ('Compare Raspberry Pi Pico 2 e Raspberry Pi Pico 2 W', 'Qual é o chip do iPhone 16?', 'E o tamanho da tela?'),
        ('Compare Raspberry Pi Pico 2 e Raspberry Pi Pico 2 W', 'Qual é o armazenamento do Xbox Series S?', 'E a RAM?'),
        ('Compare Raspberry Pi Pico 2 e Raspberry Pi Pico 2 W', 'Quanta SRAM tem o Arduino UNO R3?', 'E a memória flash?'),
        ('Compare Raspberry Pi Pico 2 W e Raspberry Pi Pico 2', 'Qual é o soquete do Ryzen 5 7600?', 'E os núcleos?'),
        ('Compare DUAL-RTX4060-O8G e DUAL-RTX4070-O12G', 'Qual é o clock do ESP32-S3?', 'E a SRAM?'),
        ('Compare DUAL-RTX4060-O8G e DUAL-RTX4070-O12G', 'Qual o chip do iPhone 16 padrão?', 'E a diagonal da tela?'),
        ('Compare Arduino UNO R3 e ESP32-S3', 'Qual é o chip do iPhone 16?', 'E o tamanho da tela?'),
        ('Compare Arduino UNO R3 e ESP32-S3', 'Qual o comprimento da DUAL-RTX4060-O8G?', 'E a VRAM dela?'),
        ('Qual chip tem o iPhone 16 padrão?', 'Agora mudando de assunto, qual a memória flash do Pico 2 W?'),
        ('Qual é o armazenamento do Xbox Series S?', 'Mudando de assunto, qual o soquete do Ryzen 5 7600?'),
        ('Me fala da VRAM da DUAL-RTX4060-O8G', 'Agora sobre outro item, qual o clock do ESP32-S3?', 'E a SRAM?'),
        ('Compare DUAL-RTX4060-O8G e DUAL-RTX4070-O12G', 'Mudando de assunto, quanta SRAM tem o Arduino UNO R3?', 'E a flash?'),
        ('Qual é a conectividade do Raspberry Pi Pico 2 W?', 'Mudando de assunto, qual é o armazenamento do Xbox Series S?', 'E a RAM?'),
        ('Quero saber sobre o iPhone 16 padrão', 'Trocando de assunto, qual o soquete do Ryzen 5 7600?'),
        ('Me explica o que é RAM', 'Mudando de assunto, qual o soquete do Ryzen 5 7600?'),
        ('Qual RAM DDR4 comprar online?', 'Mudando de assunto, qual a SRAM do ESP32-S3?'),
        ('Qual RAM DDR5 comprar online?', 'Trocando de assunto, qual o chip do iPhone 16 padrão?'),
        ('Procure RAM DDR4 na KaBuM', 'Mudando de assunto, qual a memória flash do Raspberry Pi Pico 2?'),
    )
    for idx, fluxo in enumerate(trocas):
        yield (f'cat_troca_{idx}', fluxo)


def carregar_fontes_reparo_existentes(proibidas):
    """Incorpora os exemplos derivados de fontes públicas (ORA, CompCat, FACTO, Backblaze, Dell)."""
    origem = ROOT / 'dados' / 'treino_fontes_reparo_variado.jsonl'
    if not origem.exists():
        return []
    linhas = [json.loads(l) for l in origem.read_text(encoding='utf-8').splitlines() if l.strip()]
    extras = []
    for row in linhas:
        if normalizar_texto(row['prompt']) in proibidas:
            continue
        if any(normalizar_texto(t['text']) in proibidas for t in row.get('history', ())):
            continue
        # Só mantém os grupos novos de reparo (evita duplicar os base antigos)
        if not str(row.get('group_id', '')).startswith(('dialogue-', 'expert_holdout_')):
            extras.append(row)
    return extras


def processar_grupo(agent, group_id, prompts, proibidas, split, rich_catalog=False):
    history = []
    state = {'cart': [], 'messages': []}
    registros = []
    nomes_cat = {'laptop': 'notebook', 'gpu': 'placa de vídeo', 'cpu': 'processador',
                 'ram': 'memória RAM', 'ssd': 'SSD', 'motherboard': 'placa-mãe',
                 'phone': 'celular', 'console': 'console'}
    for prompt in prompts:
        if normalizar_texto(prompt) in proibidas:
            break
        action = agent.escolher_acao(prompt, state)
        response, cards = agent.executar_acao(action, state, prompt)
        if action['name'] == 'suggest_category' and state.get('budget_brl'):
            cat_nome = nomes_cat.get(action.get('category', ''), action.get('category', 'item'))
            teto = montar_contexto_da_resposta(agent, prompt, action, state, cards)
            m_teto = teto.split('teto: ', 1)[1].split(';', 1)[0] if 'teto: ' in teto else ''
            if m_teto:
                response = f'Considerando o teto de {m_teto} para {cat_nome}, ' + response[0].lower() + response[1:]
        if action['name'] not in ('clarify', 'offers') and response.strip():
            raw_ctx = montar_contexto_da_resposta(agent, prompt, action, state, cards, rich_catalog=rich_catalog)
            mapped_ctx, values = mapear_valores_para_referencias(
                raw_ctx, atomic_actions=True, typed_actions=True, rich_catalog=rich_catalog,
            )
            encoded_resp = codificar_referencias_de_valores(response, values, rich_catalog=rich_catalog)
            registros.append({
                'group_id': group_id,
                'split': split,
                'history': list(history),
                'prompt': prompt,
                'response': encoded_resp,
                'evidence': mapped_ctx,
                'evidence_after': True,
                'origin': 'local_dialogue_distillation',
            })
        history.extend(({'role': 'prompter', 'text': prompt}, {'role': 'assistant', 'text': response}))
    return registros


def atribuir_split_por_grupo(todos_grupos):
    """Divide grupos em train (~84%), validation (~8%) e test (~8%) de forma determinística por domínio."""
    por_prefixo = defaultdict(list)
    for item in todos_grupos:
        prefixo = item[0].split('_')[0]
        por_prefixo[prefixo].append(item)
    resultado = []
    rng = random.Random(20261206)
    for prefixo, itens in sorted(por_prefixo.items()):
        embaralhados = list(itens)
        rng.shuffle(embaralhados)
        n = len(embaralhados)
        n_val = max(3, int(n * 0.08))
        n_test = max(3, int(n * 0.08))
        for i, item in enumerate(embaralhados):
            split = 'validation' if i < n_val else 'test' if i < n_val + n_test else 'train'
            resultado.append((split, item))
    return resultado


def principal():
    rich_catalog = '--rich-catalog' in sys.argv
    pos_args = [a for a in sys.argv[1:] if not a.startswith('--')]
    nome_saida = pos_args[0] if pos_args else ('treino_catalogo_rich_v4.jsonl' if rich_catalog else 'treino_especialistas_v4.jsonl')

    proibidas = coletar_falas_proibidas()
    agent = Agente()
    agent.consultar_varejo = lambda *args: ([], [])

    grupos_normais = []
    if rich_catalog:
        grupos_normais.extend(cenarios_catalogo(agent))
    else:
        grupos_normais.extend(cenarios_conversa())
        grupos_normais.extend(cenarios_encaixe())
        grupos_normais.extend(cenarios_diagnostico())
        grupos_normais.extend(cenarios_compras())
        grupos_normais.extend(cenarios_catalogo(agent))

    registros = []
    for split, (group_id, prompts) in atribuir_split_por_grupo(grupos_normais):
        registros.extend(processar_grupo(agent, group_id, prompts, proibidas, split, rich_catalog=rich_catalog))

    if not rich_catalog:
        # Varejo simulado (usa perfis dedicados)
        varejo_casos = cenarios_varejo_simulado()
        for idx, (perfil, group_id, prompts) in enumerate(varejo_casos):
            split = 'validation' if idx % 11 == 0 else 'test' if idx % 13 == 0 else 'train'
            agent.consultar_varejo = perfil
            registros.extend(processar_grupo(agent, group_id, prompts, proibidas, split))
        agent.consultar_varejo = lambda *args: ([], [])

        # Incorpora fontes públicas de reparo já preparadas
        extras_reparo = carregar_fontes_reparo_existentes(proibidas)
        registros.extend(extras_reparo)

    # Deduplica mantendo a primeira ocorrência por (histórico + prompt)
    assinaturas = {}
    for row in sorted(registros, key=lambda r: ('train', 'validation', 'test').index(r['split'])):
        hist = tuple(normalizar_texto(t['text']) for t in row.get('history', ()))
        chave = (*hist, normalizar_texto(row['prompt']))
        assinaturas.setdefault(chave, row)
    finais = list(assinaturas.values())

    # Garante consistência de split por group_id
    grupo_split = {}
    for row in finais:
        g = row['group_id']
        if g in grupo_split:
            row['split'] = grupo_split[g]
        else:
            grupo_split[g] = row['split']

    # Garante que nenhuma ação fique com zero exemplos no treino
    acoes_no_treino = {r['evidence'].split(';', 1)[0] for r in finais if r['split'] == 'train'}
    grupos_para_treino = set()
    for r in finais:
        acao = r['evidence'].split(';', 1)[0]
        if acao not in acoes_no_treino:
            grupos_para_treino.add(r['group_id'])
            acoes_no_treino.add(acao)
    for r in finais:
        if r['group_id'] in grupos_para_treino:
            r['split'] = 'train'

    # Auditoria estrita de vazamento
    vazamentos = 0
    for row in finais:
        if normalizar_texto(row['prompt']) in proibidas:
            vazamentos += 1
        if any(normalizar_texto(t['text']) in proibidas for t in row.get('history', ())):
            vazamentos += 1
    assert vazamentos == 0, f'Detectados {vazamentos} vazamentos de prova!'

    random.Random(20261206).shuffle(finais)
    out_path = ROOT / 'dados' / nome_saida
    payload = ''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in finais).encode('utf-8')
    out_path.write_bytes(payload)
    sha = hashlib.sha256(payload).hexdigest()

    contagens = defaultdict(Counter)
    acoes = Counter()
    for r in finais:
        dom = dominio_do_contexto(r['evidence'])
        contagens[dom][r['split']] += 1
        acoes[r['evidence'].split(';', 1)[0]] += 1

    resumo = {
        'arquivo': str(out_path.relative_to(ROOT)),
        'sha256': sha,
        'total': len(finais),
        'vazamentos_provas_74_8_6': vazamentos,
        'por_dominio': {d: dict(contagens[d]) for d in DOMINIOS_ESPECIALIZADOS},
        'acoes_distintas': len(acoes),
        'top_acoes': acoes.most_common(15),
        'acoes_mais_raras': acoes.most_common()[-15:],
    }
    resumo_path = ROOT / 'artefatos' / f'preparo_{out_path.stem}.json'
    resumo_path.write_text(json.dumps(resumo, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(resumo, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    principal()
