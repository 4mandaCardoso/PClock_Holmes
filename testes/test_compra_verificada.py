from datetime import datetime, timedelta, timezone
import json

import pytest

import servidor
from nucleo import banco, evidencia_online, ofertas_carrinho
from nucleo import motor_ollama
from nucleo.recomendacoes import ordenar_compras
from nucleo.varejo import mesma_variante, preco_valido_ate


@pytest.fixture
def cliente(tmp_path, monkeypatch):
    monkeypatch.setattr(banco, "DB", tmp_path / "compra.sqlite3")
    return servidor.app.test_client()


def oferta(ident, preco="2500", mpn="MODELO-123", **outros):
    return {"id": ident, "kind": "gpu", "model": "Placa GeForce RTX 4070", "variant": ident,
            "mpn": mpn, "merchant": "ibyte", "seller": "ibyte", "price_brl": preco,
            "source_url": f"https://www.ibyte.com.br/{ident}", "availability": "in_stock",
            "observed_at": datetime.now(timezone.utc).isoformat(), **outros}


def test_carrinho_atualiza_sem_trocar_item_e_sugere_alternativas(cliente, monkeypatch):
    cid = cliente.post("/api/cases").json["id"]
    item = oferta("retail-ibyte-123")
    alternativa = oferta("retail-ibyte-777", preco="2299")
    estado = banco.ler_estado(cid)
    estado.update({"cart": [item["id"]], "saved_retail_items": {item["id"]: item}})
    banco.salvar_estado(cid, estado)
    monkeypatch.setattr(servidor.agente, "consultar_varejo", lambda *a: ([alternativa], ["ibyte"]))
    monkeypatch.setattr(ofertas_carrinho, "consultar_anuncio_salvo",
                        lambda item: [item | {"price_brl": "2400"}])
    assert cliente.post("/api/cart/refresh", json={"conversation": cid}).status_code == 200
    info = cliente.get(f"/api/cases/{cid}").json["cart_commerce"][0]
    assert info["commercial"]["price_brl"] == "2400"
    assert info["stock_status"] == "in_stock"

    def loja_fora(_):
        raise TimeoutError()

    monkeypatch.setattr(ofertas_carrinho, "consultar_anuncio_salvo", loja_fora)
    cliente.post("/api/cart/refresh", json={"conversation": cid})
    info = cliente.get(f"/api/cases/{cid}").json["cart_commerce"][0]
    assert info["stock_status"] == "unknown"
    assert info["commercial"]["price_brl"] == "2400"
    monkeypatch.setattr(ofertas_carrinho, "consultar_anuncio_salvo", lambda _: [])
    cliente.post("/api/cart/refresh", json={"conversation": cid})
    info = cliente.get(f"/api/cases/{cid}").json["cart_commerce"][0]
    assert info["stock_status"] == "unavailable"
    assert info["alternatives"][0]["match"] == "exact"
    assert banco.ler_estado(cid)["cart"] == [item["id"]]
    assert cliente.post("/api/cart", json={"conversation": cid, "operation": "add",
                                          "item_id": alternativa["id"]}).status_code == 200
    assert banco.ler_estado(cid)["cart"] == [item["id"], alternativa["id"]]


def test_validade_e_identidade_da_oferta():
    agora = datetime(2026, 12, 7, 22, tzinfo=timezone.utc)
    registro = oferta("a") | {"observed_at": (agora - timedelta(minutes=31)).isoformat()}
    assert ofertas_carrinho.estado_da_oferta(registro, agora) == "stale"
    assert preco_valido_ate("2026-12-07", agora) and not preco_valido_ate("2026-12-06", agora)
    assert not mesma_variante(oferta("a") | {"ean": "123"}, oferta("b", mpn="OUTRA") | {"ean": "123"})
    assert not mesma_variante(oferta("a"), oferta("b", mpn="OUTRA"))


def test_compras_conferem_teto_fonte_gabinete_e_ficha_da_variante():
    ficha = {"id": "ficha", "kind": "gpu", "model": "GeForce RTX 4070", "variant": "MODELO-123",
             "mpn": "MODELO-123", "verification": "verified", "length_mm": 245,
             "recommended_psu_w": 650, "source_url": "https://fabricante.example/mod-123"}
    gabinete = {"kind": "case", "verification": "verified", "gpu_max_length_mm": 250}
    fonte = {"kind": "psu", "verification": "verified", "watts": 750}
    opcoes = [oferta("barata", preco="2000", mpn="OUTRO"), oferta("confirmada"), oferta("cara", preco="3500")]
    estado = {"gpu_budget_brl": "3000", "usage_goal": "jogos", "resolution": "1440p"}
    ranking = ordenar_compras(opcoes, [ficha], [gabinete, fonte], estado, "custo_beneficio")
    assert [x["id"] for x in ranking] == ["confirmada", "barata"]
    assert ranking[0]["technical_url"] == ficha["source_url"]
    assert any("650 W" in m for m in ranking[0]["recommendation"])
    assert any("1440p" in m for m in ranking[0]["recommendation"])
    assert [x["id"] for x in ordenar_compras(opcoes, [ficha], [gabinete, fonte | {"watts": 500}], estado, "preco")] == ["barata"]
    assert [x["id"] for x in ordenar_compras(opcoes, [ficha], [gabinete | {"gpu_max_length_mm": 240}], estado, "preco")] == ["barata"]


def test_documentacao_oficial_respeita_variante_conflito_e_validade(cliente, monkeypatch):
    host = "https://fabricante.example"
    item = {"id": "sku-a", "kind": "gpu", "model": "Placa Teste", "variant": "SKU-A123", "mpn": "SKU-A123",
            "source_url": host + "/ficha", "official_urls": [host + "/manual"]}
    chamadas = []

    def fonte(url, _):
        chamadas.append(url)
        medidas = 245 if url.endswith("ficha") else 242
        produto = {"name": "Placa Teste", "mpn": "SKU-A123",
                   "image": host + "/sku-a.jpg",
                   "additionalProperty": [{"name": "Card length", "value": medidas, "unitText": "mm"}]}
        outro = {"name": "Placa Teste", "mpn": "SKU-B333", "image": host + "/sku-b.jpg",
                 "additionalProperty": [{"name": "Video memory", "value": "48 GB"}]}
        return url, [], [produto, outro]

    monkeypatch.setattr(evidencia_online, "_ler_fonte", fonte)
    dados = evidencia_online.consultar_ficha(item, ["length_mm", "vram_gb"])
    assert dados["fatos"] == {}
    assert dados["conflitos"][0]["campo"] == "length_mm"
    assert dados["foto"] == host + "/sku-a.jpg"
    evidencia_online.consultar_ficha(item, ["vram_gb", "length_mm"])
    assert len(chamadas) == 2
    with banco.conectar_banco() as db:
        db.execute("UPDATE web_knowledge SET saved_at = datetime('now','-8 days')")
    evidencia_online.consultar_ficha(item, ["vram_gb", "length_mm"])
    assert len(chamadas) == 4


def test_feedback_e_metricas_referenciam_o_turno_correto(cliente, monkeypatch):
    cid = cliente.post("/api/cases").json["id"]
    valor = cliente.post("/api/chat", json={"conversation": cid, "text": "olá"}).json
    cliente.post("/api/chat", json={"conversation": cid, "text": "Quem é você?"})
    fila = []
    monkeypatch.setattr(servidor, "registrar_caso_aprendizado", lambda **kw: fila.append(kw))
    res = cliente.post("/api/feedback", json={"conversation": cid, "message_index": 1,
                                             "message": valor["answer"], "rating": -1})
    assert res.status_code == 200 and fila[0]["prompt"] == "olá"
    dados = cliente.get("/api/metrics").json["grupos"][0]
    assert dados["amostras"] == 2 and dados["perfil"] == "sem_modelo"
    assert dados["latencias_ms"]["total"]["p95"] >= dados["latencias_ms"]["total"]["p50"]


def test_ollama_precarrega_e_envia_apenas_json_para_interpretacao(monkeypatch):
    chamadas = []

    class Resposta:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self, _):
            if not chamadas[-1][0]["messages"]:
                return b'{"done":true}'
            return json.dumps({"message": {"content": '{"acao":"suggest_gpu"}'}}).encode()

    def requisicao(req, timeout):
        chamadas.append((json.loads(req.data), timeout))
        return Resposta()

    monkeypatch.setattr(motor_ollama, "urlopen", requisicao)
    motor = motor_ollama.MotorOllamaLocal()
    motor.disponivel, motor.modelo = True, "qwen2.5:3b"
    assert motor.precarregar()
    assert chamadas[0][0]["messages"] == []
    resultado = motor.interpretar_pedido("Quero o melhor desempenho para meus gráficos", {})
    assert resultado["name"] == "suggest_gpu" and resultado["criterio"] == "desempenho"
    assert chamadas[1][0]["format"] == "json" and chamadas[1][1] == 4


def test_marketplace_search_keeps_only_actual_computing_offers(cliente, monkeypatch):
    case = cliente.post("/api/cases").json["id"]
    item = oferta("retail-ibyte-56") | {"kind": "cpu", "model": "Processador AMD Ryzen 5 5600"}
    cozinha = oferta("retail-ibyte-86", preco="99") | {"kind": "cpu", "model": "Mini Processador de Alimentos"}
    cooler = oferta("retail-ibyte-38", preco="125") | {"kind": "cpu", "model": "Air Cooler CPU OX LED, Intel/AMD"}
    monkeypatch.setattr(servidor.agente, "consultar_varejo", lambda *a: ([cozinha, cooler, item], ["ibyte"]))
    chat = cliente.post("/api/chat", json={"conversation": case, "text": "Quanto custa um processador?"}).json
    assert [o["id"] for o in chat["cards"]] == [item["id"]]
    assert "Alimentos" not in str(chat.get("chart"))
    busca = cliente.post("/api/cart/search", json={"conversation": case, "category": "cpu", "query": "processador"})
    assert [o["id"] for o in busca.json["offers"]] == [item["id"]]
    assert cliente.post("/api/cart", json={"conversation": case, "item_id": cozinha["id"],
                                            "operation": "add"}).status_code == 400
    assert cliente.post("/api/cart", json={"conversation": case, "item_id": item["id"],
                                            "operation": "add"}).status_code == 200
    fora = cliente.post("/api/chat", json={"conversation": case, "text": "Quero um processador de alimentos."}).json
    assert fora["action"]["name"] == "out_of_domain" and fora["cards"] == []


def test_busca_ampla_prioriza_familias_e_variantes_e_oferece_links(cliente, monkeypatch):
    case = cliente.post("/api/cases").json["id"]
    nvidia = oferta("retail-ibyte-4070", preco="2300")
    repetidas = [oferta(f"retail-ibyte-{i}", preco=str(2301 + i)) for i in range(12)]
    amd = oferta("retail-ibyte-7800", preco="2600", mpn="RX-7800-XT") | {"model": "Radeon RX 7800 XT"}
    intel = oferta("retail-ibyte-b580", preco="2700", mpn="ARC-B580") | {"model": "Intel Arc B580"}
    suporte = oferta("retail-ibyte-suporte", preco="35") | {"model": "Suporte para Placa de Vídeo RTX 4070"}
    resultados = {None: [suporte, nvidia, *repetidas], "rtx": [nvidia], "radeon": [amd], "arc": [intel]}
    consultas = []

    def buscar(_categoria, _geracao, _lojas, termo):
        consultas.append(termo)
        return resultados.get(termo, [amd]), ["ibyte"]

    monkeypatch.setattr(servidor.agente, "consultar_varejo", buscar)

    dados = cliente.post("/api/cart/search", json={"conversation": case, "category": "gpu"}).json
    assert [item["id"] for item in dados["offers"][:3]] == [nvidia["id"], amd["id"], intel["id"]]
    assert len(dados["offers"]) == 12
    assert set(consultas) == {None, "rtx", "radeon", "arc"}
    assert suporte["id"] not in {item["id"] for item in dados["offers"]}
    consultas.clear()
    especifica = cliente.post("/api/cart/search", json={
        "conversation": case, "category": "gpu", "query": "RX 7800 XT",
    }).json
    assert consultas == ["RX 7800 XT"]
    assert especifica["offers"] == [amd]
    lojas = {link["merchant"]: link["url"] for link in dados["retail_links"]}
    assert lojas["Mercado Livre"].startswith("https://lista.mercadolivre.com.br/")
    assert "Mercado Livre" not in dados["stores"]


def test_chat_opina_sobre_ofertas_adicionadas_no_painel_do_carrinho(cliente, monkeypatch):
    case = cliente.post("/api/cases").json["id"]
    other_case = cliente.post("/api/cases").json["id"]
    gpu = oferta("retail-ibyte-4070")
    fonte = oferta("retail-ibyte-fonte", preco="219", mpn="ATX450") | {
        "kind": "psu", "model": "Fonte ATX 450 W para PC",
    }
    monkeypatch.setattr(servidor.agente, "consultar_varejo",
                        lambda kind, *a: ([gpu if kind == "gpu" else fonte], ["ibyte"]))

    def chat(conversation, text):
        return cliente.post("/api/chat", json={"conversation": conversation, "text": text}).json

    for item in (gpu, fonte):
        busca = cliente.post("/api/cart/search", json={"conversation": case, "category": item["kind"]})
        assert busca.json["offers"][0]["id"] == item["id"]
        incluir = cliente.post("/api/cart", json={"conversation": case, "item_id": item["id"], "operation": "add"})
        assert incluir.status_code == 200

    inventario = chat(case, "O que tem no meu carrinho?")
    assert all(item["model"] in inventario["answer"] for item in (gpu, fonte))
    assert "R$ 2.719,00" in inventario["answer"]
    opiniao = chat(case, "O que você acha do meu carrinho?")
    assert opiniao["action"]["name"] == "contextual_opinion"
    assert "abaixo da potência" in opiniao["answer"]
    assert "variante exata" in opiniao["answer"]
    compat = chat(case, "Meu carrinho é compatível?")
    assert compat["action"]["name"] == "compatibility"
    assert "modelos exatos" in compat["answer"]
    assert "carrinho está vazio" in chat(other_case, "O que você acha do meu carrinho?")["answer"]
