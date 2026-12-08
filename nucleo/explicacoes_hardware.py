"""Explicações locais de componentes, com tópicos para aprofundar a conversa."""
import re


GUIAS = {
    "cpu": (
        "A **CPU**, ou processador, executa as instruções dos programas. Ela faz cálculos, toma decisões e coordena "
        "tarefas como abrir aplicativos, processar entradas e preparar dados para a placa de vídeo.",
        "Num jogo, por exemplo, a CPU pode calcular as ações dos personagens e a física do cenário. "
        "A GPU desenha a cena que sai no monitor. O trabalho de cada uma varia conforme o jogo.",
        (
            ("Núcleos e threads", r"\b(?:nucleos?|threads?)\b",
             "Um núcleo é uma unidade física de processamento. Uma thread é uma sequência de instruções que pode ser executada. "
             "Em CPUs com execução simultânea de múltiplas threads, um núcleo pode atender a mais de uma thread, compartilhando seus recursos. "
             "Isso pode ajudar quando o programa divide o trabalho, como numa exportação de vídeo. Uma tarefa que depende de uma sequência única pode ganhar pouco com mais núcleos."),
            ("Clock, cache e arquitetura", r"\b(?:cache|clock|ghz|arquitetura|frequencia)\b",
             "O **clock** indica quantos ciclos ocorrem por segundo. A arquitetura influencia quanto trabalho a CPU consegue fazer em cada ciclo. "
             "A **cache** guarda dados usados com frequência perto dos núcleos, reduzindo as esperas pela RAM. "
             "Por isso, dois processadores com o mesmo clock podem ter desempenhos diferentes no mesmo programa."),
            ("Escolha e compatibilidade", r"\b(?:soquete|socket|bios|compatibilidade|escolh\w*|upgrade)\b",
             "Compare CPUs no programa ou jogo que você pretende usar. Antes de instalar, confira o soquete, a lista de CPUs suportadas "
             "pela placa-mãe, a versão mínima da BIOS e se o cooler consegue atender ao processador. "
             "Ter o mesmo soquete é só uma das verificações."),
        ),
    ),
    "gpu": (
        "A **GPU** é o processador gráfico. Ela consegue executar muitas operações semelhantes em paralelo, como calcular a iluminação "
        "e as cores de uma cena. Esse tipo de processamento também pode acelerar renderização e edição de vídeo em aplicativos compatíveis.",
        "Em um jogo, aumentar a resolução faz a GPU desenhar mais pixels por quadro. Se ela já estiver no limite, "
        "reduzir a resolução ou um efeito gráfico pode ajudar a recuperar quadros por segundo.",
        (
            ("GPU integrada e dedicada", r"\b(?:integrad[ao]s?|dedicad[ao]s?|igpu)\b",
             "A GPU integrada costuma compartilhar a RAM do computador. Uma GPU dedicada normalmente tem memória própria e, no desktop, "
             "pode estar numa placa separada que ocupa um slot e exige espaço e alimentação. A integrada pode ser suficiente para escritório e vídeo. "
             "Para jogos ou trabalho 3D, compare o desempenho na aplicação que você usa."),
            ("VRAM e desempenho", r"\b(?:vram|memoria|fps|quadros|resolucao)\b",
             "A **VRAM** guarda texturas, quadros e outros dados usados pela GPU. Em um jogo, reduzir a qualidade das texturas pode aliviar o uso de VRAM. "
             "Ter memória suficiente ajuda a evitar esperas por transferência de dados. O desempenho também depende do chip, da largura de banda e do jogo."),
            ("Encaixe e alimentação", r"\b(?:fonte|gabinete|encaixe|alimentacao|conectores?|compatibilidade)\b",
             "Para comprar uma placa, confirme o comprimento e a espessura da variante exata, o espaço livre no gabinete e os conectores de energia disponíveis. "
             "Confira a potência recomendada pelo fabricante para o conjunto e se há espaço para passar o cabo de alimentação."),
        ),
    ),
    "ram": (
        "A **RAM** é a memória de trabalho temporária do computador. Ela mantém à mão os dados que os programas estão usando, "
        "como abas do navegador, imagens de um editor ou o mapa de um jogo.",
        "Se você abre muitos programas e a RAM fica cheia, o sistema pode recorrer ao SSD para guardar parte desses dados temporariamente. "
        "O acesso fica mais lento e pode causar travadas ao alternar entre aplicativos.",
        (
            ("Capacidade no uso real", r"\b(?:capacidade|espaco|uso)\b",
             "Observe o uso de memória com seus aplicativos habituais abertos. Se sobra RAM e o PC ainda está lento, vale investigar CPU, GPU ou armazenamento. "
             "Se a memória fica constantemente no limite, mais capacidade pode ajudar a manter o trabalho aberto."),
            ("Compatibilidade dos módulos", r"\b(?:ddr[345]|dimm|sodimm|compatibilidade|placa mae)\b",
             "Confira a geração de RAM, o formato do módulo e a capacidade aceita pela placa-mãe ou notebook. "
             "Em um notebook, parte ou toda a RAM pode ser soldada. Use a ficha do modelo ou o manual para descobrir os slots disponíveis."),
        ),
    ),
    "ssd": (
        "O **SSD** é o armazenamento onde ficam o Windows, os programas e os arquivos. Ele usa memória eletrônica e "
        "mantém os dados quando o computador é desligado.",
        "Em um PC com HD, trocar o disco do sistema por um SSD pode reduzir a espera para iniciar o Windows e abrir aplicativos. "
        "Em jogos, o ganho costuma aparecer nos carregamentos. Os quadros por segundo dependem mais da CPU e da GPU.",
        (
            ("SATA, NVMe e M.2", r"\b(?:sata|nvme|m 2|interface|slot)\b",
             "**M.2** descreve o formato do SSD. **SATA** e **NVMe** descrevem maneiras diferentes de conectar e acessar o armazenamento. "
             "Confira o protocolo e o tamanho físico aceitos pelo slot no manual do computador. O encaixe físico por si só não confirma que o SSD funciona."),
            ("Espaço e tipo de uso", r"\b(?:espaco|capacidade|desempenho|durabilidade)\b",
             "Some o espaço do sistema, dos programas e dos arquivos que precisam ficar no SSD. Deixe margem para atualizações. "
             "Se você grava arquivos grandes com frequência, compare a velocidade em gravações longas e a resistência de gravação informada na ficha."),
        ),
    ),
    "motherboard": (
        "A **placa-mãe** conecta o processador, a RAM, o armazenamento e outras peças. Ela oferece os encaixes físicos e os caminhos "
        "por onde os componentes trocam dados.",
        "Ao montar um PC, a placa-mãe determina quais gerações de RAM e processadores você pode usar e quantas unidades ou placas de expansão consegue instalar.",
        (
            ("Soquete, BIOS e RAM", r"\b(?:soquete|socket|bios|ram|ddr[345])\b",
             "Consulte a lista de CPUs suportadas e a versão mínima da BIOS para a revisão exata da placa. Confira a geração de RAM, "
             "o limite de capacidade e a configuração de slots recomendada no manual."),
            ("Slots e formato físico", r"\b(?:slots?|atx|formatos?|m 2|pcie|gabinete)\b",
             "Confirme se o gabinete aceita o formato da placa e se há espaço para a GPU. Confira quantos slots M.2 existem e se usar "
             "uma unidade em determinado slot desativa alguma porta SATA. O manual da placa informa essas combinações."),
        ),
    ),
    "psu": (
        "A **fonte de alimentação** transforma a energia da tomada nas tensões usadas pelos componentes do PC. "
        "Ela alimenta a placa-mãe, o processador e, quando necessário, a placa de vídeo por cabos próprios.",
        "Ao trocar a GPU, confira quanto o conjunto vai exigir e quais conectores a placa usa. Uma fonte pode ter potência nominal "
        "suficiente e ainda faltar o cabo adequado para aquela GPU.",
        (
            ("Potência e eficiência", r"\b(?:watts|potencia|consumo|eficiencia|80 plus)\b",
             "A potência nominal indica quanto a fonte pode entregar dentro das condições indicadas pelo fabricante. "
             "A eficiência indica quanto da energia da tomada chega aos componentes. Para escolher, use a recomendação da GPU para o conjunto e confira o comportamento da fonte em avaliações técnicas."),
            ("Cabos e formato físico", r"\b(?:cabos?|conectores?|atx|sfx|gabinete)\b",
             "Confira se o gabinete comporta a fonte e se ela oferece os conectores de CPU e GPU necessários. "
             "Em fontes modulares, use os cabos especificados para aquele modelo. Conectores parecidos do lado da fonte podem ter pinagens diferentes."),
        ),
    ),
}


def topico_explicacao(categoria, texto):
    guia = GUIAS.get(categoria)
    if guia:
        return next((i for i, (_, padrao, _) in enumerate(guia[2]) if re.search(padrao, texto)), None)
    return None


def explicar(categoria, estado, *, avancar=False, topico=None):
    abertura, exemplo, secoes = GUIAS[categoria]
    anterior = estado.get("explicacao_componente") or {}
    vistos = list(anterior.get("vistos", [])) if anterior.get("categoria") == categoria else []
    if topico is None and avancar:
        topico = next((i for i in range(len(secoes)) if i not in vistos), None)
        if topico is None:
            opcoes = ", ".join(secao[0].lower() for secao in secoes)
            return f"Qual ponto você quer ver com um exemplo diferente? Posso retomar {opcoes}."
    if topico is not None:
        titulo, _, conteudo = secoes[topico]
        estado["explicacao_componente"] = {"categoria": categoria, "vistos": list(dict.fromkeys([*vistos, topico]))}
        return f"**{titulo}**\n\n{conteudo}"
    estado["explicacao_componente"] = {"categoria": categoria, "vistos": []}
    return f"{abertura}\n\n{exemplo}\n\n**Por onde aprofundar**\n" + "\n".join(f"• {titulo}" for titulo, _, _ in secoes)
