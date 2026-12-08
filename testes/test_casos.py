import pytest
from io import BytesIO
import servidor as app_module
import nucleo.banco as db
from servidor import app
from nucleo.compatibilidade import verificar_compatibilidade, buscar_montagens, montagens_exaustivas


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB", tmp_path / "test.sqlite3")
    with app.test_client() as c:
        yield c


def test_delete_one_case_and_keep_other(client):
    a = client.post("/api/cases").json["id"]
    b = client.post("/api/cases").json["id"]
    client.post(
        "/api/cart",
        json={
            "conversation": a,
            "item_id": "case-cooler-master-q300l-v2",
            "operation": "add",
        },
    )
    client.post(
        "/api/feedback", json={"conversation": a, "message": "teste", "rating": 1}
    )
    assert client.delete("/api/cases/" + a).status_code == 200
    assert client.get("/api/cases/" + a).status_code == 404
    assert client.get("/api/cases/" + b).status_code == 200
    with db.conectar_banco() as c:
        assert (
            c.execute(
                "SELECT COUNT(*) FROM feedback WHERE conversation_id=?", (a,)
            ).fetchone()[0]
            == 0
        )


def test_chat_remembers_the_ram_topic_only_in_its_own_case(client):
    first = client.post("/api/cases").json["id"]
    second = client.post("/api/cases").json["id"]

    def send(case, message):
        return client.post("/api/chat", json={"conversation": case, "text": message}).json

    assert send(first, "Olá, tudo bem?")["answer"].startswith("Oi!")
    assert "navegador" in send(first, "O que é RAM?")["answer"]
    reply = send(first, "E 16 GB é suficiente?")
    assert reply["action"]["name"] == "ram_capacity"
    assert "Gerenciador de Tarefas" in reply["answer"]
    assert len(reply["state"]["messages"]) == 6
    assert send(second, "E 16 GB é suficiente?")["action"]["name"] != "ram_capacity"
    assert "gaveta" in send(first, "Qual a diferença pro SSD?")["answer"]


def test_diagnostico_de_partida_acumula_pistas_por_caso(client):
    case = client.post("/api/cases").json["id"]

    def send(message, conversation=case):
        result = client.post("/api/chat", json={"conversation": conversation, "text": message})
        assert result.status_code == 200
        assert result.json["action"]["name"] == "diagnose_symptom"
        return result.json

    assert "alguma ventoinha gira?" in send("Meu PC não liga")["answer"]
    assert "Aparece imagem" in send("As ventoinhas giram")["answer"]
    image = send("Mas a tela fica preta")["answer"]
    assert "Como as ventoinhas já giram" in image
    assert "se as ventoinhas giram" not in image
    assert "LED DRAM" in send("Coloquei outro pente de RAM ontem, antes disso")["answer"]
    led = send("A luz DRAM fica acesa")["answer"]
    assert "O LED DRAM ficou aceso" in led
    assert "troca recente de RAM" in led
    assert "Qual é a marca e o modelo" in led

    board = send("A placa-mãe é uma ASUS Prime B450M-A")
    assert "Com a ASUS Prime B450M-A" in board["answer"]
    assert "?" not in board["answer"]
    assert board["state"]["diagnostic_clues"] == {
        "ventoinhas_giram": True,
        "sem_video": True,
        "troca_ram": True,
        "led": "DRAM",
        "modelo_placa": "ASUS Prime B450M-A",
    }

    other_case = client.post("/api/cases").json["id"]
    other = send("O LED DRAM fica aceso", other_case)
    assert other["state"]["diagnostic_clues"] == {"led": "DRAM"}
    assert "Qual é a marca e o modelo" in other["answer"]


def test_diagnostico_registra_ausencia_de_luzes_e_ventoinhas(client):
    case = client.post("/api/cases").json["id"]
    client.post("/api/chat", json={"conversation": case, "text": "Meu PC não liga"})
    result = client.post("/api/chat", json={
        "conversation": case,
        "text": "As ventoinhas não giram e nenhuma luz acende",
    }).json

    assert result["state"]["diagnostic_clues"] == {
        "ventoinhas_giram": False,
        "luzes_acendem": False,
    }
    assert "Você ouve algum bipe" in result["answer"]


def test_setup_preserves_budget_use_resolution_and_monitor_between_messages(client):
    case = client.post("/api/cases").json["id"]
    def send(message):
        return client.post("/api/chat", json={"conversation": case, "text": message}).json

    send("Monte meu setup")
    plan = send("6000 reais, para jogar")
    assert plan["state"]["budget_brl"] == "6000"
    assert plan["state"]["usage_goal"] == "jogos"
    assert "R$ 6.000,00" in plan["answer"]
    plan = send("1440p, só o PC")
    assert plan["state"]["includes_monitor"] is False
    assert plan["state"]["resolution"] == "1440p"
    assert "R$ 6.000,00" in plan["answer"] and "jogos" in plan["answer"]


def test_purchase_compares_user_quotes_and_resets_when_device_changes(client):
    case = client.post("/api/cases").json["id"]

    def send(text):
        return client.post("/api/chat", json={"conversation": case, "text": text}).json

    assert "Não tenho ofertas" in send("Que celular comprar até R$ 2.000?")["answer"]
    result = send("Modelo Alfa por R$ 1.850; Modelo Beta por R$ 2.200")
    assert result["state"]["budget_brl"] == "2000"
    assert "sobram R$ 150,00" in result["answer"]
    assert "ultrapassa o teto em R$ 200,00" in result["answer"]
    changed = send("Qual console comprar até R$ 2.600?")
    assert "Modelo Alfa" not in changed["answer"]
    assert not changed["state"]["quoted_offers"]


@pytest.mark.parametrize(("ocr", "action", "phrase"), [
    ("WHEA UNCORRECTABLE ERROR\ntexto privado de teste", "diagnose_error", "WHEA-Logger"),
    ("Arduino UNO R3 A000066", "catalog_facts", "2 KB"),
    ("Cardápio da semana\ntexto privado de teste", "image_out_of_scope", "Não posso ajudar"),
    ("Introduction to Memory Management", "image_out_of_scope", "Não posso ajudar"),
    ("Stop code: MEMORY MANAGEMENT", "diagnose_error", "Diagnóstico de Memória"),
    ("Stop code: DRIVER IRQL NOT LESS OR EQUAL", "unlisted_stop_code", "DRIVER_IRQL_NOT_LESS_OR_EQUAL"),
    ("Stop code: OR_EQUAL", "image_out_of_scope", "Não posso ajudar"),
])
def test_experimental_ocr_interprets_only_recognized_hardware_evidence(ocr, action, phrase):
    escolhido = app_module.agente.interpretar_imagem(ocr)
    resposta, _ = app_module.agente.executar_acao(escolhido, {}, "")
    assert escolhido["name"] == action
    assert phrase in resposta
    assert "texto privado de teste" not in resposta


def test_chat_rejects_image_uploads_and_keeps_case_empty(client):
    case = client.post("/api/cases").json["id"]
    result = client.post("/api/chat", data={
        "conversation": case, "image": (BytesIO(b"invalid"), "disfarce.png"),
    })
    assert result.status_code == 415
    assert "texto" in result.json["error"]
    assert client.post("/api/chat", json={"conversation": case, "text": "olá", "image": "fixture"}).status_code == 415
    assert not client.get("/api/cases/" + case).json["state"]["messages"]
    pagina = client.get("/").get_data(as_text=True)
    assert 'id="attach-image"' not in pagina and 'id="cart-store-search"' in pagina


def test_context_keeps_gpu_question_when_changing_brand(client):
    case = client.post("/api/cases").json["id"]
    assert client.post("/api/chat", json={"conversation": case, "text": "Qual é a melhor placa de vídeo?"}).json["action"]["name"] == "top_catalog_answer"
    amd = client.post("/api/chat", json={"conversation": case, "text": "da amd"}).json
    assert amd["action"]["name"] == "top_catalog_answer" and amd["action"]["marca"] == "rx"
    assert "AMD" in amd["answer"] and "7900 XTX" in amd["answer"] and "5090" not in amd["answer"]
    other = client.post("/api/cases").json["id"]
    assert client.post("/api/chat", json={"conversation": other, "text": "da amd"}).json["action"]["name"] != "top_catalog_answer"


def test_component_explanations_add_new_detail_without_changing_subject(client, monkeypatch):
    def sem_geracao(*args, **kwargs):
        pytest.fail("As explicações verificadas devem ir direto para o usuário.")

    monkeypatch.setattr(app_module.gerador_neural, "gerar", sem_geracao)
    case = client.post("/api/cases").json["id"]

    def send(text):
        response = client.post("/api/chat", json={"conversation": case, "text": text})
        assert response.status_code == 200
        return response.json

    cpu = send("me conte sobre processadores")
    assert cpu["action"]["category"] == "cpu" and len(cpu["answer"].split()) >= 55
    assert "física do cenário" in cpu["answer"]
    aprofundada = send("eu quero que você me explique mais sobre eles")
    assert "sequência de instruções" in aprofundada["answer"] and aprofundada["answer"] != cpu["answer"]
    mais = send("me explique com clareza o que é uma cpu")
    assert "ciclos ocorrem por segundo" in mais["answer"]
    gpu = send("o que é uma gpu?")
    assert gpu["action"]["category"] == "gpu" and "pixel" in gpu["answer"]
    assert "compartilhar a RAM" in send("pode explicar mais?")["answer"]
    assert "texturas" in send("e a VRAM?")["answer"]
    curta = send("Em poucas palavras, o que é uma GPU?")
    assert len(curta["answer"].split()) < len(gpu["answer"].split())


def test_online_search_inherits_category_and_offer_stays_with_its_case(client, monkeypatch):
    offer = {"id": "retail-ibyte-123", "kind": "ram", "model": "Módulo DDR4 16 GB",
             "variant": "SKU da loja 123", "merchant": "ibyte", "price_brl": "500",
             "source_url": "https://www.ibyte.com.br/exemplo/p",
             "image_url": "https://lojaibyte.vteximg.com.br/arquivos/exemplo.webp"}
    calls = []

    def fake_search(kind, generation):
        calls.append((kind, generation))
        return [offer], ["ibyte"]

    monkeypatch.setattr(app_module.agente, "consultar_varejo", fake_search)
    case = client.post("/api/cases").json["id"]
    for text in ("Qual RAM DDR4 é a melhor atualmente?", "fora do catálogo"):
        result = client.post("/api/chat", json={"conversation": case, "text": text}).json
        assert result["cards"] == [offer]
        assert result["state"]["messages"][-1]["retail_cards"][0]["image_url"] == offer["image_url"]
    assert calls == [("ram", "DDR4"), ("ram", "DDR4")]
    assert client.post("/api/cart", json={
        "conversation": case, "item_id": offer["id"], "operation": "add"
    }).status_code == 200
    assert client.get("/api/cases/" + case).json["cart"] == [offer]
    second = client.post("/api/cases").json["id"]
    assert client.post("/api/cart", json={
        "conversation": second, "item_id": offer["id"], "operation": "add"
    }).status_code == 400


def test_catalog_comparison_keeps_both_variants_and_tracks_followup(client):
    case = client.post("/api/cases").json["id"]

    def send(text):
        return client.post("/api/chat", json={"conversation": case, "text": text}).json

    initial = send("Qual a diferença entre Pico 2 e Pico 2 W?")
    assert initial["action"]["ids"] == ["mcu-raspberry-pi-pico-2", "mcu-raspberry-pi-pico-2-w"]
    assert "sem Wi-Fi e Bluetooth" in initial["answer"]
    assert "Bluetooth 5.2" in initial["answer"] and "raspberrypi.com" in initial["answer"]
    followup = send("E a flash?")
    assert "têm em comum memória flash: 4 MB" in followup["answer"]

    send("Diagnosticar superaquecimento")
    assert send("E a flash?")["action"]["name"] != "compare_catalog"


def test_fast_chat_paths_work_without_calling_either_model(client, monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("Este turno deve usar apenas o agente verificável.")

    monkeypatch.setattr(app_module.motor_ollama, "disponivel", True)
    monkeypatch.setattr(app_module.motor_ollama, "interpretar_pedido", unexpected)
    monkeypatch.setattr(app_module.motor_ollama, "redigir_resposta", unexpected)
    monkeypatch.setattr(app_module.gerador_neural, "gerar", unexpected)
    monkeypatch.setattr(app_module.agente, "consultar_varejo", unexpected)
    monkeypatch.setenv("PCLOCK_BUSCA_LOJAS_SUGESTAO", "1")
    case = client.post("/api/cases").json["id"]

    def send(text):
        result = client.post("/api/chat", json={"conversation": case, "text": text}).json
        assert result["origem_resposta"] == "agente_verificado"
        return result

    assert send("olá")["action"]["name"] == "greet"
    send("O que é um Arduino?")
    comparison = send("Quero comparar com um ESP32")
    assert "Arduino UNO R3 e ESP32-S3 como exemplos" in comparison["answer"]
    assert send("sim")["action"]["ids"] == comparison["action"]["ids"]
    details = send("comparar especificações como o número de pinos, processador, memória e outras características")
    assert all(value in details["answer"] for value in ("14 pinos", "45 GPIOs", "ATmega328P", "512 KB"))

    suggestion = send("Me dê uma sugestão de placa de vídeo")
    assert "orçamento" in suggestion["answer"] and not suggestion["cards"]
    recent = send("quero a mais recente")
    assert recent["action"]["criterio"] == "recencia"
    assert "RTX 5060" in recent["answer"] and "RX 9070 XT" in recent["answer"]
    assert all("GT 730" not in card["model"] for card in recent["cards"])


def test_web_fallback_uses_catalog_variant_for_a_short_followup(client, monkeypatch):
    monkeypatch.setenv("PCLOCK_PESQUISA_WEB_AUTO", "1")
    queries = []

    def search(term, timeout=5):
        queries.append(term)
        return {"titulo": "ESP32-S3", "resumo": "Resumo da família.", "url": "https://www.espressif.com/example"}

    monkeypatch.setattr(app_module.agente, "pesquisar_web", search)
    monkeypatch.setattr(app_module, "consultar_ficha", lambda *a, **k: {"fatos": {}, "conflitos": []})
    case = client.post("/api/cases").json["id"]
    client.post("/api/chat", json={"conversation": case, "text": "Qual o chip do ESP32-S3?"})
    result = client.post("/api/chat", json={"conversation": case, "text": "E a flash?"}).json
    assert queries == ["ESP32-S3 memória flash SoC da série ESP32-S3"]
    assert "Ainda não tenho dados verificados" in result["answer"]
    assert "https://www.espressif.com/example" in result["answer"]


def test_catalog_comparison_only_computes_differences_with_verified_values(client):
    case = client.post("/api/cases").json["id"]
    result = client.post("/api/chat", json={
        "conversation": case, "text": "Compare a SRAM do microcontrolador ESP32-S3 e Arduino UNO R3"
    }).json
    assert "510 KB a mais" in result["answer"]
    assert "espressif.com" in result["answer"] and "arduino.cc" in result["answer"]
    result = client.post("/api/chat", json={"conversation": case, "text": "E a flash?"}).json
    assert "Arduino UNO R3: 32 KB" in result["answer"]
    assert "Falta confirmar esse dado para ESP32-S3" in result["answer"]
    assert "a mais" not in result["answer"]


def test_catalog_question_and_followup_use_the_exact_verified_variant(client):
    case = client.post("/api/cases").json["id"]
    first = client.post("/api/chat", json={
        "conversation": case, "text": "Qual o comprimento da DUAL-RTX4060-O8G?"
    }).json
    assert "227,2 mm" in first["answer"]
    assert "asus.com" in first["answer"]
    followup = client.post("/api/chat", json={"conversation": case, "text": "E a VRAM?"}).json
    assert "8 GB" in followup["answer"]
    assert "DUAL-RTX4060-O8G" in followup["answer"]


def test_unverified_price_does_not_fit_budget():
    item = {"id": "a", "kind": "gpu", "price_brl": None}
    assert not buscar_montagens([[item]], 1000)["solutions"]
    assert not montagens_exaustivas([[item]], 1000)


def test_unverified_compatibility_is_not_confirmed():
    cpu = {"kind": "cpu", "socket": "LGA1700", "verification": "source_to_recheck"}
    board = {
        "kind": "motherboard",
        "socket": "LGA1700",
        "verification": "source_to_recheck",
    }
    assert verificar_compatibilidade([cpu, board])["status"] == "insufficient"


def test_verified_gpu_case_flow(client):
    cid = client.post("/api/cases").json["id"]
    for item in ("gpu-asus-dual-rtx4060-o8g", "case-corsair-4000d-airflow-black"):
        assert (
            client.post(
                "/api/cart",
                json={"conversation": cid, "item_id": item, "operation": "add"},
            ).status_code
            == 200
        )
    answer = client.post(
        "/api/chat", json={"conversation": cid, "text": "Ela cabe?"}
    ).json["answer"]
    assert "227.2 mm ≤ 360 mm" in answer
    assert "AIO frontal" in answer and "insufficient" in answer
    assert "asus.com" in answer and "corsair.com" in answer


def test_budget_and_usage_are_isolated_per_case(client):
    first = client.post("/api/cases").json["id"]
    second = client.post("/api/cases").json["id"]
    reply = client.post(
        "/api/chat", json={"conversation": first, "text": "Tenho R$ 1.800 para Blender"}
    ).json
    assert "preços verificados" in reply["answer"]
    assert client.get("/api/cases/" + first).json["state"]["budget_brl"] == "1800"
    assert client.get("/api/cases/" + first).json["state"]["usage_goal"] == "Blender"
    assert "budget_brl" not in client.get("/api/cases/" + second).json["state"]


def test_product_suggestions_persist_and_add_to_correct_cart(client):
    first = client.post('/api/cases').json['id']
    second = client.post('/api/cases').json['id']
    response = client.post('/api/chat', json={'conversation':first, 'text':'Quais processadores recomenda?'}).json
    assert response['action']['name'] == 'suggest_category'
    suggestion = response['cards'][0]['id']
    assert suggestion in client.get('/api/cases/' + first).json['state']['messages'][-1]['cards']
    assert client.post('/api/cart', json={'conversation':first, 'item_id':suggestion, 'operation':'add'}).status_code == 200
    assert len(client.get('/api/cases/' + first).json['cart']) == 1
    assert not client.get('/api/cases/' + second).json['cart']


def test_chat_uses_cart_to_exclude_gpu_that_does_not_fit(client, monkeypatch):
    agente = app_module.agente
    gabinete = {'id': 'teste-carrinho-gabinete', 'kind': 'case', 'model': 'Gabinete de teste', 'variant': 'G240',
                'gpu_max_length_mm': 240, 'verification': 'verified'}
    pequena = {'id': 'teste-gpu-curta', 'kind': 'gpu', 'model': 'GPU de teste curta', 'variant': 'P200',
               'length_mm': 200, 'verification': 'verified'}
    comprida = {'id': 'teste-gpu-longa', 'kind': 'gpu', 'model': 'GPU de teste longa', 'variant': 'P300',
                'length_mm': 300, 'verification': 'verified'}
    monkeypatch.setattr(agente, 'items', [gabinete, pequena, comprida])
    caso = client.post('/api/cases').json['id']
    assert client.post('/api/cart', json={'conversation': caso, 'item_id': gabinete['id'], 'operation': 'add'}).status_code == 200
    resposta = client.post('/api/chat', json={'conversation': caso, 'text': 'Qual placa de vídeo comprar?'}).json
    assert [item['id'] for item in resposta['cards']] == [pequena['id']]
    assert 'carrinho' in resposta['answer']
    assert client.post('/api/cart', json={'conversation': caso, 'item_id': pequena['id'], 'operation': 'add'}).status_code == 200
    analise = client.post('/api/chat', json={'conversation': caso, 'text': 'Verificar o carrinho'}).json
    assert '200 mm' in analise['answer'] and '240 mm' in analise['answer']


def test_retail_search_can_infer_ram_generation_from_cart(monkeypatch):
    agente = app_module.agente
    placa = {'id': 'teste-ddr5', 'kind': 'motherboard', 'model': 'Placa B de teste',
             'variant': 'B5', 'ram': 'DDR5', 'verification': 'verified'}
    monkeypatch.setattr(agente, 'items', [placa])
    estado = {'cart': [placa['id']]}
    acao = agente.escolher_acao('Procure RAM nas lojas', estado)
    assert acao['generation'] == acao['generation_from_cart'] == 'DDR5'
    assert agente.escolher_acao('Procure RAM DDR4 nas lojas', estado)['generation'] == 'DDR4'


def test_interface_portuguesa_status_e_conversa_ampliada(client):
    assert client.get('/').status_code == 200
    assert client.get('/interface/aplicativo.js').status_code == 200
    assert client.get('/interface/estilo.css').status_code == 200
    assert client.get('/interface/navegacao.css').status_code == 200

    status = client.get('/api/status')
    assert status.status_code == 200
    assert 'neural_ativo' in status.json

    caso = client.post('/api/cases').json['id']
    r1 = client.post('/api/chat', json={'conversation': caso, 'text': 'oi, como vai'}).json
    assert r1['action']['name'] == 'greet'
    assert r1['answer'].startswith('Oi!')
    assert isinstance(r1['tempo_ms'], int)
    assert isinstance(r1['etapas'], list) and len(r1['etapas']) >= 1

    r2 = client.post('/api/chat', json={'conversation': caso, 'text': 'quem é você?'}).json
    assert r2['action']['name'] == 'about_assistant'
    assert 'PClock Holmes' in r2['answer']

    r3 = client.post('/api/chat', json={'conversation': caso, 'text': 'me dá uma receita de bolo'}).json
    assert r3['action']['name'] == 'out_of_domain'
    assert 'hardware' in r3['answer'].lower()


def test_girias_glossario_precos_e_pesquisa_web(client, monkeypatch):
    agente = app_module.agente
    monkeypatch.setattr(
        agente,
        'consultar_varejo',
        lambda kind, gen=None, pref=(), termo=None: (
            [{
                'id': 'retail-teste-1',
                'kind': kind,
                'model': f'Oferta {termo or kind}',
                'variant': 'SKU 1',
                'merchant': 'KaBuM!',
                'price_brl': '1999.90',
                'source_url': 'https://www.kabum.com.br/produto/1/teste',
                'image_url': 'https://images.kabum.com.br/produtos/fotos/1/teste.jpg',
                'verification': 'store_listing',
            }],
            ['KaBuM!'],
        ),
    )
    monkeypatch.setattr(
        agente,
        'pesquisar_web',
        lambda termo: {
            'titulo': termo.title(),
            'resumo': f'Resumo verificado sobre {termo}.',
            'url': 'https://pt.wikipedia.org/wiki/Teste',
        },
    )

    caso = client.post('/api/cases').json['id']
    r_ard = client.post('/api/chat', json={'conversation': caso, 'text': 'oq é um arduino'}).json
    assert r_ard['action']['name'] == 'explain_concept'
    assert 'ATmega328P' in r_ard['answer']

    r_rep = client.post('/api/chat', json={'conversation': caso, 'text': 'oq'}).json
    assert r_rep['action']['name'] == 'ask_repeat'
    assert 'Arduino' in r_rep['answer']

    r_preco = client.post('/api/chat', json={'conversation': caso, 'text': 'quanto custa?'}).json
    assert r_preco['action']['name'] == 'search_retail'
    assert r_preco['action'].get('term') == 'arduino'
    assert len(r_preco['cards']) == 1

    r_rtx = client.post('/api/chat', json={'conversation': caso, 'text': 'quanto custa uma rtx 4060?'}).json
    assert r_rtx['action']['name'] == 'search_retail'
    assert r_rtx['action'].get('term') == 'rtx 4060'

    r_web = client.post('/api/chat', json={'conversation': caso, 'text': 'pesquisa na internet o que é um raspberry pi'}).json
    assert r_web['action']['name'] == 'web_lookup'
    assert 'https://pt.wikipedia.org/wiki/Teste' in r_web['answer']

    caso2 = client.post('/api/cases').json['id']
    r_hot = client.post('/api/chat', json={'conversation': caso2, 'text': 'meu pc ta esquentando mt'}).json
    assert r_hot['action']['name'] == 'diagnose_symptom'
    r_fix = client.post('/api/chat', json={'conversation': caso2, 'text': 'oq eu faço?'}).json
    assert r_fix['action']['name'] == 'diagnose_next_steps'
    assert 'HWMonitor' in r_fix['answer']


def test_consulta_ao_carrinho_orcamento_puro_e_compra_contextual(client, monkeypatch):
    agente = app_module.agente
    monkeypatch.setattr(
        agente,
        'consultar_varejo',
        lambda kind, gen=None, pref=(), termo=None: (
            [{
                'id': f'retail-{kind}-1',
                'kind': kind,
                'model': 'Mouse Multilaser MO300' if kind == 'mouse' else f'Placa {termo or kind}',
                'variant': 'SKU 1',
                'merchant': 'Americanas',
                'price_brl': '13.32' if kind == 'mouse' else '89.90',
                'source_url': 'https://www.americanas.com.br/produto/1',
                'image_url': 'https://americanas.vteximg.com.br/arquivos/ids/1/foto.jpg',
                'verification': 'store_listing',
            }],
            ['Americanas'],
        ),
    )

    caso = client.post('/api/cases').json['id']
    r1 = client.post('/api/chat', json={'conversation': caso, 'text': 'olá'}).json
    r2 = client.post('/api/chat', json={'conversation': caso, 'text': 'como vai?'}).json
    assert r1['answer'] != r2['answer']

    client.post('/api/chat', json={'conversation': caso, 'text': 'Monte meu setup'})
    r_orc = client.post('/api/chat', json={'conversation': caso, 'text': '6000'}).json
    assert r_orc['action']['name'] == 'describe_goal'
    assert r_orc['state']['budget_brl'] == '6000'

    r_mouse = client.post('/api/chat', json={'conversation': caso, 'text': 'preço de mouse'}).json
    oferta_id = r_mouse['cards'][0]['id']
    assert client.post('/api/cart', json={'conversation': caso, 'item_id': oferta_id, 'operation': 'add'}).status_code == 200
    r_qual = client.post('/api/chat', json={'conversation': caso, 'text': 'qual mouse eu escolhi?'}).json
    assert r_qual['action']['name'] == 'inspect_cart'
    assert 'Mouse Multilaser MO300' in r_qual['answer']
    assert 'R$ 13,32' in r_qual['answer']

    caso_ard = client.post('/api/cases').json['id']
    client.post('/api/chat', json={'conversation': caso_ard, 'text': 'oq é um arduino'})
    r_buy = client.post('/api/chat', json={'conversation': caso_ard, 'text': 'quero comprar um'}).json
    assert r_buy['action']['name'] == 'search_retail'
    assert r_buy['action'].get('term') == 'arduino'


def test_multiplos_carrinhos_modo_alertas_graficos_e_aliexpress(client, monkeypatch):
    agente = app_module.agente
    monkeypatch.setattr(
        agente,
        'consultar_varejo',
        lambda kind, gen=None, pref=(), termo=None: (
            [{
                'id': 'retail-ard-1',
                'kind': 'microcontroller',
                'model': 'Arduino Uno R4 Minima',
                'variant': 'SKU 1',
                'merchant': 'KaBuM!',
                'price_brl': '169.95',
                'source_url': 'https://www.kabum.com.br/produto/1/arduino',
                'image_url': 'https://images.kabum.com.br/produtos/fotos/1/arduino.jpg',
                'verification': 'store_listing',
            }],
            ['KaBuM!'],
        ),
    )

    caso = client.post('/api/cases').json['id']

    # 1. Define objetivo do carrinho principal e adiciona Arduino
    m = client.post('/api/cart/mode', json={'conversation': caso, 'mode': 'eletronica'}).json
    assert m['ok'] is True
    assert m['state']['cart_mode'] == 'eletronica'

    r_ard = client.post('/api/chat', json={'conversation': caso, 'text': 'preço de arduino'}).json
    assert any(l['merchant'] == 'AliExpress' for l in r_ard['action'].get('retail_links', []))
    assert client.post('/api/cart', json={'conversation': caso, 'item_id': 'retail-ard-1', 'operation': 'add'}).status_code == 200

    # 2. Sugestão de próximos componentes baseada no carrinho
    r_next = client.post('/api/chat', json={
        'conversation': caso,
        'text': 'quais outros componentes baseado na minha escolha, eu posso comprar?',
    }).json
    assert r_next['action']['name'] == 'suggest_next_from_cart'
    assert 'Protoboard' in r_next['answer']
    assert any(l['merchant'] == 'AliExpress' for l in r_next['action'].get('retail_links', []))

    # 3. Cria segundo carrinho de projeto independente ("PC Gamer") e verifica alerta de compatibilidade
    novo = client.post('/api/cart/projects', json={'conversation': caso, 'name': 'PC Gamer', 'mode': 'montar_pc'}).json
    assert novo['ok'] is True
    assert len(novo['state']['cart_projects']) == 2
    assert novo['cart'] == []

    # Volta para o projeto principal e confirma que o Arduino continua lá
    voltou = client.post('/api/cart/select', json={'conversation': caso, 'project_id': 'principal'}).json
    assert len(voltou['cart']) == 1

    # 4. Gráfico comparativo automático em encaixe GPU x gabinete
    r_chart = client.post('/api/chat', json={
        'conversation': caso,
        'text': 'Uma GPU de 320 mm cabe num gabinete com limite de 300 mm?',
    }).json
    assert r_chart['chart'] is not None
    assert r_chart['chart']['unidade'] == 'mm'
    assert len(r_chart['chart']['barras']) == 2


def test_criterio_desempenho_gpu_e_opiniao_contextual(client, monkeypatch):
    monkeypatch.setenv('PCLOCK_BUSCA_LOJAS_SUGESTAO', '1')
    agente = app_module.agente
    monkeypatch.setattr(
        agente,
        'consultar_varejo',
        lambda kind, gen=None, pref=(), termo=None: (
            [
                {'id': 'retail-gt610', 'kind': 'gpu', 'model': 'Placa de Vídeo GT 610 2GB', 'variant': 'SKU 1',
                 'merchant': 'ibyte', 'price_brl': '279.90', 'source_url': 'https://www.ibyte.com.br/p1',
                 'image_url': 'https://lojaibyte.vteximg.com.br/1.jpg', 'verification': 'store_listing'},
                {'id': 'retail-rtx4070', 'kind': 'gpu', 'model': 'Placa de Vídeo NVIDIA GeForce RTX 4070 12GB', 'variant': 'SKU 2',
                 'merchant': 'KaBuM!', 'price_brl': '3899.90', 'source_url': 'https://www.kabum.com.br/p2',
                 'image_url': 'https://images.kabum.com.br/2.jpg', 'verification': 'store_listing'},
            ],
            ['ibyte', 'KaBuM!'],
        ),
    )

    caso = client.post('/api/cases').json['id']
    r_top = client.post('/api/chat', json={'conversation': caso, 'text': 'qual é a melhor placa da nvidia?'}).json
    assert r_top['action']['name'] == 'top_catalog_answer'
    assert 'RTX 5090' in r_top['answer']
    assert r_top['state']['messages'][-1]['retail_cards'] == []

    r_best = client.post('/api/chat', json={'conversation': caso, 'text': 'qual é a melhor placa de vídeo para comprar?'}).json
    assert r_best['action']['name'] == 'suggest_gpu'
    assert r_best['action']['criterio'] == 'desempenho'
    assert r_best['state']['messages'][-1]['retail_cards'][0]['id'] == 'retail-rtx4070'

    r_ref = client.post('/api/chat', json={'conversation': caso, 'text': 'eu quero que considere o desempenho'}).json
    assert r_ref['action']['name'] == 'suggest_gpu'
    assert r_ref['action']['criterio'] == 'desempenho'

    r_op = client.post('/api/chat', json={'conversation': caso, 'text': 'bom, o que você acha?'}).json
    assert r_op['action']['name'] == 'contextual_opinion'
    assert 'Paraná' not in r_op['answer']





