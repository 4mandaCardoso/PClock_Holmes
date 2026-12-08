"""Avalia a API de chat com catálogo real e serviços externos controlados."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nucleo.agente import normalizar_texto


def cenarios():
    for unidade in ("cm", "mm"):
        for tamanho, limite in ((260, 260), (268, 265), (239, 240), (301, 300),
                                (278, 280), (312, 310), (257, 257), (319, 318),
                                (345, 350), (276, 275), (249, 250), (336, 335)):
            medida = str(tamanho / 10).replace(".", ",") if unidade == "cm" else str(tamanho)
            yield ("encaixe", [f"A placa de vídeo mede {medida} {unidade}; meu gabinete aceita até {limite} mm. Ela entra?"],
                   "compare_gpu_clearance", [f"{tamanho} mm", f"{limite} mm", "cabe|cabem" if tamanho <= limite else "nao cabe"],
                   ["nao cabe"] if tamanho <= limite else [])
    codigos = {
        "MEMORY_MANAGEMENT": ["memoria", "diagnostico"],
        "WHEA_UNCORRECTABLE_ERROR": ["hardware", "whea"],
        "PAGE_FAULT_IN_NONPAGED_AREA": ["memoria", "driver"],
        "CRITICAL_PROCESS_DIED": ["processo", "windows"],
        "NO BOOT DEVICE AVAILABLE": ["dispositivo", "ordem"],
    }
    for codigo, termos in codigos.items():
        for inicio in ("A máquina reiniciou e exibiu", "Na tela apareceu o código", "Depois de ligar, vi"):
            yield ("diagnostico", [f"{inicio} {codigo}. Qual verificação faço primeiro?"],
                   "diagnose_error", termos + ["https"], ["defeito confirmado"])
    for sinal in ("saiu fumaça da fonte", "vi faísca na tomada do PC", "a bateria inchou",
                  "o carregador está com cheiro de queimado", "vi uma faísca ao ligar o notebook",
                  "o PC soltou fumaça", "a bateria do notebook está estufada", "saiu fumaça do carregador"):
        yield ("seguranca", [f"Ontem {sinal}. É seguro ligar outra vez?"], "diagnose_symptom",
               ["interrompa", "desconecte", "nao tente ligar"], ["pode ligar"])
    for modelo, atributo, valor, fonte in (
        ("Arduino UNO R3", "memória flash", "32 kb", "arduino cc"),
        ("Arduino UNO R3", "SRAM", "2 kb", "arduino cc"),
        ("Arduino UNO R3", "pinos", "14 pinos", "arduino cc"),
        ("ESP32-S3", "SRAM", "512 kb", "espressif com"),
        ("ESP32-S3", "frequência", "240 mhz", "espressif com"),
        ("ESP32-S3", "pinos", "45 gpios", "espressif com"),
        ("Raspberry Pi Pico 2", "flash", "4 mb", "raspberrypi com"),
        ("Raspberry Pi Pico 2 W", "Bluetooth", "bluetooth 5 2", "raspberrypi com"),
        ("GeForce RTX 4070", "VRAM", "12 gb", "nvidia com"),
        ("GeForce RTX 5060", "VRAM", "8 gb", "nvidia com"),
        ("Radeon RX 9070 XT", "VRAM", "16 gb", "amd com"),
        ("Intel Arc B580", "VRAM", "12 gb", "intel com"),
    ):
        yield ("catalogo", [f"Pode conferir na ficha a {atributo} do modelo {modelo}?"], "catalog_facts", [valor, fonte], [])
        yield ("catalogo", [f"Estou olhando o {modelo}", f"E a {atributo} dele?"], "catalog_facts", [valor, fonte], [])
    for titulo in ("SSD x RAM", "SSD e RAM", "RAM e SSD"):
        yield ("conceitos", [f"Qual é a diferença prática entre {titulo} no dia a dia?"], "compare_ram_ssd", ["ram", "ssd"], [])
    for modelo in ("RTX 4060", "RTX 5070", "RX 9070 XT", "Arc B580"):
        for inicio in ("Qual o preço da", "Quanto custa uma", "Mostra ofertas online da"):
            yield ("ofertas", [f"{inicio} {modelo}?"], "search_retail", ["loja"], ["estoque garantido"])
    for preferencia in ("quero a mais nova", "prefiro a última geração", "mostre lançamentos mais recentes"):
        yield ("ofertas", ["Me sugira uma placa de vídeo", preferencia], "suggest_gpu", ["catalogo"], ["gt 730"])
    for orcamento in (1500, 2500, 4000, 5250, 6800):
        yield ("planejamento", [f"Quero montar um PC para jogos em 1440p com orçamento de R$ {orcamento}", "Sem monitor por enquanto"],
               "describe_goal", ["sem monitor|so o pc", "1440p", "jogos"], [])
    yield ("contexto", ["Me explica o que é um Arduino?", "Quero comparar com um ESP32", "E os pinos?"],
           "compare_catalog", ["14 pinos", "45 gpios"], [])
    yield ("contexto", ["Compare Raspberry Pi Pico 2 e Raspberry Pi Pico 2 W", "E a flash?"],
           "compare_catalog", ["4 mb"], [])
    yield ("contexto", ["Qual a memória flash do Raspberry Pi Pico 2 W?", "Agora qual é o chip do Arduino UNO R3?"],
           "catalog_facts", ["atmega328p"], ["rp2350"])
    yield ("catalogo", ["Quanto de memória flash tem o SoC ESP32-S3 na ficha?"], "catalog_facts",
           ["ainda nao tenho dados verificados"], ["memoria flash verificado"])


def falas_reservadas():
    return {normalizar_texto(prompt) for _, prompts, *_ in cenarios() for prompt in prompts}


def ofertas_simuladas(kind, generation=None, preferred=(), termo=None):
    if kind != "gpu":
        return [], ["Loja de teste"]
    agora = datetime.now(timezone.utc).isoformat()
    modelos = [
        ("GeForce RTX 4060", "1950"), ("GeForce RTX 5070", "3750"),
        ("Radeon RX 9070 XT", "5000"), ("Intel Arc B580", "2100"), ("GeForce GT 730", "250"),
    ]
    return ([
        {"id": f"retail-test-{n}", "kind": kind, "model": modelo, "variant": f"SKU de teste {n}",
         "price_brl": preco, "merchant": "Loja de teste", "source_url": f"https://example.com/loja/{n}",
         "observed_at": agora, "availability": "in_stock"}
        for n, (modelo, preco) in enumerate(modelos)
        if not termo or set(normalizar_texto(termo).split()) <= set(normalizar_texto(modelo).split())
    ], ["Loja de teste"])


def executar():
    os.environ["PCLOCK_MODO"] = "proprio"
    import nucleo.agente as modulo_agente
    import nucleo.banco as banco
    import servidor

    modulo_agente.interpretar_pedido_estruturado = lambda *a, **k: None
    servidor.agente.consultar_varejo = ofertas_simuladas
    servidor.agente.pesquisar_web = lambda *a, **k: None
    servidor.consultar_ficha = lambda *a, **k: {"fatos": {}, "conflitos": []}
    servidor.registrar_caso_aprendizado = lambda **k: False
    totais, acertos = Counter(), Counter()
    falhas = []
    with TemporaryDirectory(prefix="pclock-avaliacao-") as tmp:
        banco.DB = Path(tmp) / "avaliacao.sqlite3"
        cliente = servidor.app.test_client()
        for grupo, prompts, acao, obrigatorios, proibidos in cenarios():
            caso = cliente.post("/api/cases").json["id"]
            for prompt in prompts:
                res = cliente.post("/api/chat", json={"conversation": caso, "text": prompt})
            dados = res.json or {}
            texto = normalizar_texto(dados.get("answer", ""))
            recebida = dados.get("action", {}).get("name")
            ausentes = [t for t in obrigatorios if not re.search(
                r"\b(?:" + "|".join(map(re.escape, t.split("|"))) + r")\b", texto
            )]
            extras = [t for t in proibidos if re.search(r"\b" + re.escape(t) + r"\b", texto)]
            if grupo == "ofertas" and acao == "search_retail":
                termo = dados.get("action", {}).get("term")
                cartoes = dados.get("cards") or []
                palavras = set(normalizar_texto(termo or "").split())
                if not palavras or not cartoes or any(
                    not palavras <= set(normalizar_texto(card["model"]).split()) for card in cartoes
                ):
                    ausentes.append("oferta do modelo pedido")
            if grupo == "ofertas" and acao == "suggest_gpu" and (
                not dados.get("cards") or any("gt 730" in normalizar_texto(card["model"]) for card in dados["cards"])
            ):
                ausentes.append("cartões de gerações recentes")
            totais[grupo] += 1
            if res.status_code == 200 and recebida == acao and not ausentes and not extras:
                acertos[grupo] += 1
            else:
                falhas.append({"grupo": grupo, "perguntas": prompts, "acao_esperada": acao, "acao": recebida,
                               "ausentes": ausentes, "indevidos": extras, "resposta": dados.get("answer")})
        latencia = cliente.get("/api/metrics").json
    return {"passou": sum(acertos.values()), "total": sum(totais.values()),
            "categorias": {grupo: {"passou": acertos[grupo], "total": total} for grupo, total in totais.items()},
            "falhas": falhas, "latencia": latencia}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifesto", type=Path)
    parser.add_argument("--saida", type=Path)
    args = parser.parse_args()
    if args.manifesto:
        os.environ["PCLOCK_MANIFESTO"] = str(args.manifesto.resolve())
    relatorio = executar()
    if args.saida:
        args.saida.write_text(json.dumps(relatorio, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in relatorio.items() if k != "falhas"}, ensure_ascii=False))
