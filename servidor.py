"""Servidor HTTP local do PClock Holmes: interface, conversas, carrinho e agente."""
import json
import logging
import os
import sys
import time
import uuid
import warnings

warnings.filterwarnings("ignore", message=".*enable_nested_tensor.*")

from decimal import Decimal
from flask import Flask, jsonify, request, send_from_directory
from nucleo.agente import Agente, NOMES_TOPICO_PT
from nucleo.catalogo import buscar_por_id
from nucleo.banco import (
    conectar_banco,
    consultar_historico_preco,
    excluir_conversas_em_massa,
    ler_estado,
    registrar_avaliacao,
    registrar_preco_observado,
    salvar_estado,
)
from nucleo.coleta_aprendizado import registrar_caso_aprendizado
from nucleo.gerador_neural import GeradorNeuralEspecializado
from nucleo.ocr_imagem import MAX_IMAGE_BYTES, ErroDeLeituraDeImagem, ler_texto_da_imagem
from nucleo.pesquisa_web import extrair_termo_de_pesquisa
from nucleo.visao_hardware import classificar_imagem_hardware
from nucleo.projetos_carrinho import (
    MODOS_PROJETO,
    analisar_alertas_do_carrinho,
    calcular_consumo_e_gargalo,
    comparar_projetos_carrinho,
    criar_projeto_carrinho,
    definir_modo_projeto,
    garantir_projetos,
    gerar_grafico_comparativo,
    remover_projeto_carrinho,
    selecionar_projeto_carrinho,
    sincronizar_item_no_projeto_ativo,
)
from nucleo.varejo import QUERIES, links_de_busca_das_lojas, ordenar_ofertas_por_criterio

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = MAX_IMAGE_BYTES + 64 * 1024
agente = Agente()
gerador_neural = GeradorNeuralEspecializado()

NOMES_ACOES_PT = {
    "greet": "Saudação e retomada do caso",
    "introduce_user": "Registro do nome do usuário no caso",
    "about_assistant": "Apresentação das capacidades do PClock Holmes",
    "out_of_domain": "Redirecionamento educado fora do escopo de hardware",
    "acknowledge": "Confirmação de encerramento",
    "explain_component": "Explicação técnica de componente",
    "compare_ram_ssd": "Comparação didática entre RAM e SSD",
    "ram_capacity": "Análise de capacidade de memória RAM",
    "ram_for_games": "Avaliação de RAM para jogos",
    "catalog_facts": "Consulta à ficha oficial verificada",
    "compare_catalog": "Comparação entre fichas oficiais",
    "catalog_disambiguate": "Pedido de confirmação da variante exata",
    "catalog_compare_needs_model": "Pedido do modelo completo para comparação",
    "remember_catalog_item": "Registro do produto em foco no caso",
    "compare_gpu_clearance": "Cálculo de comprimento da GPU vs limite do gabinete",
    "compatibility": "Verificação de compatibilidade das peças do carrinho",
    "diagnose_error": "Análise de código de erro (stop code)",
    "diagnose_symptom": "Triagem de sintoma de hardware",
    "diagnose_power": "Triagem inicial de energia e inicialização",
    "ask_stop_code": "Pedido do código completo da tela azul",
    "build_questions": "Levantamento de requisitos para montagem",
    "describe_goal": "Atualização do plano de montagem e orçamento",
    "compare_purchase": "Comparação de preços informados frente ao teto",
    "search_retail": "Consulta em tempo real nas lojas",
    "ask_retail_category": "Pedido da categoria ou produto para busca",
    "suggest_gpu": "Sugestão de GPUs compatíveis com o carrinho",
    "suggest_category": "Sugestão de peças verificadas do catálogo",
    "clarify": "Pedido de esclarecimento mantendo o contexto do caso",
    "explain_concept": "Explicação de conceito pelo glossário local",
    "ask_repeat": "Reformulação da última resposta",
    "web_lookup": "Pesquisa na internet com fonte",
    "diagnose_next_steps": "Passos práticos de solução do sintoma",
    "inspect_cart": "Consulta aos itens do carrinho do caso",
    "suggest_next_from_cart": "Sugestão de próximos componentes baseada no carrinho",
    "contextual_opinion": "Análise e recomendação contextual",
}


NOMES_TOPICOS_PT = {
    **NOMES_TOPICO_PT,
    "ssd": "armazenamento SSD",
    "psu": "fonte de alimentação",
}


def estado_do_caso(cid):
    return ler_estado(cid)


def itens_do_caso(estado):
    """Ofertas pertencem ao caso em que foram consultadas."""
    ofertas = {}
    for mensagem in estado.get("messages", []):
        for oferta in mensagem.get("retail_cards", []):
            ofertas[oferta["id"]] = oferta
    return agente.items + list(ofertas.values())


@app.get("/")
def inicio():
    return send_from_directory("interface", "inicio.php", mimetype="text/html")


@app.get("/interface/<path:nome_do_arquivo>")
def arquivo_da_interface(nome_do_arquivo):
    return send_from_directory("interface", nome_do_arquivo)


@app.route("/api/cases", methods=["GET", "POST"])
def conversas():
    """Cria um caso ou lista os casos salvos no SQLite local."""
    if request.method == "POST":
        cid = uuid.uuid4().hex
        salvar_estado(cid, {"title": "Novo caso", "cart": [], "messages": []})
        return jsonify(id=cid)
    with conectar_banco() as db:
        registros = db.execute(
            "SELECT id,state FROM conversation ORDER BY rowid DESC"
        ).fetchall()
    return jsonify(
        [{"id": i, "title": json.loads(estado).get("title", "Novo caso")} for i, estado in registros]
    )


@app.post("/api/cases/bulk_delete")
def excluir_conversas_lote():
    """Exclui várias conversas selecionadas ou limpa todas as conversas do banco local."""
    dados = request.get_json(silent=True) or {}
    todas = bool(dados.get("all"))
    ids = dados.get("ids") or []
    removidas = excluir_conversas_em_massa(ids=ids, todas=todas)
    return jsonify(ok=True, deleted=removidas)


@app.get("/api/prices/<item_id>")
def historico_precos_item(item_id):
    """Retorna o histórico de preços observados no SQLite para uma oferta."""
    return jsonify(item_id=item_id, history=consultar_historico_preco(item_id))


@app.route("/api/cases/<cid>", methods=["GET", "DELETE"])
def conversa(cid):
    """Consulta ou apaga exclusivamente o caso solicitado e seu feedback."""
    if request.method == "DELETE":
        with conectar_banco() as db:
            quantidade_excluida = db.execute("DELETE FROM conversation WHERE id=?", (cid,)).rowcount
            if quantidade_excluida:
                db.execute("DELETE FROM feedback WHERE conversation_id=?", (cid,))
        return (
            (jsonify(ok=True), 200)
            if quantidade_excluida
            else (jsonify(error="Caso não encontrado."), 404)
        )
    with conectar_banco() as db:
        if not db.execute("SELECT 1 FROM conversation WHERE id=?", (cid,)).fetchone():
            return jsonify(error="Caso não encontrado."), 404
    estado = estado_do_caso(cid)
    garantir_projetos(estado)
    itens = itens_do_caso(estado)
    carrinho = [peca for item_id in estado.get("cart", []) if (peca := buscar_por_id(itens, item_id))]
    alertas = analisar_alertas_do_carrinho(carrinho)
    energia = calcular_consumo_e_gargalo(carrinho)
    return jsonify(state=estado, cart=carrinho, cart_alerts=alertas, power_summary=energia, cart_modes=MODOS_PROJETO)


@app.get("/api/catalog")
def catalogo():
    return jsonify(agente.items)


@app.get("/api/status")
def status_servidor():
    """Informa se o conjunto neural local está ativo e qual dispositivo está em uso."""
    return jsonify(gerador_neural.status())


@app.post("/api/cart")
def carrinho():
    """Adiciona ou remove uma peça identificada do carrinho de um caso."""
    dados = request.json
    cid = dados.get("conversation")
    if not cid:
        return jsonify(error="Produto ou conversa inválida"), 400
    estado = estado_do_caso(cid)
    garantir_projetos(estado)
    itens = itens_do_caso(estado)
    peca = buscar_por_id(itens, dados.get("item_id"))
    if not peca:
        return jsonify(error="Produto ou conversa inválida"), 400
    operacao = dados.get("operation")
    if operacao == "add":
        sincronizar_item_no_projeto_ativo(estado, peca["id"], "add")
        estado["selected_id"] = peca["id"]
    elif operacao == "remove":
        sincronizar_item_no_projeto_ativo(estado, peca["id"], "remove")
        if estado.get("selected_id") == peca["id"]:
            estado["selected_id"] = None
    else:
        return jsonify(error="Operação inválida"), 400
    salvar_estado(cid, estado)
    itens_carrinho = [p for i in estado.get("cart", []) if (p := buscar_por_id(itens, i))]
    alertas = analisar_alertas_do_carrinho(itens_carrinho)
    return jsonify(ok=True, cart_alerts=alertas, power_summary=calcular_consumo_e_gargalo(itens_carrinho))


@app.post("/api/cart/projects")
def criar_carrinho_projeto():
    """Cria um novo carrinho de projeto independente dentro da conversa."""
    dados = request.get_json(silent=True) or {}
    cid = dados.get("conversation")
    if not cid:
        return jsonify(error="Conversa inválida."), 400
    estado = estado_do_caso(cid)
    projeto = criar_projeto_carrinho(estado, dados.get("name", ""), dados.get("mode", "livre"))
    salvar_estado(cid, estado)
    return jsonify(ok=True, project=projeto, state=estado, cart=[], cart_alerts=[])


@app.post("/api/cart/select")
def selecionar_carrinho_projeto():
    """Alterna o carrinho de projeto ativo na conversa."""
    dados = request.get_json(silent=True) or {}
    cid = dados.get("conversation")
    pid = dados.get("project_id")
    if not cid or not pid:
        return jsonify(error="Projeto ou conversa inválida."), 400
    estado = estado_do_caso(cid)
    alvo = selecionar_projeto_carrinho(estado, pid)
    if not alvo:
        return jsonify(error="Carrinho de projeto não encontrado."), 404
    salvar_estado(cid, estado)
    itens = itens_do_caso(estado)
    itens_carrinho = [p for i in estado.get("cart", []) if (p := buscar_por_id(itens, i))]
    return jsonify(ok=True, state=estado, cart=itens_carrinho, cart_alerts=analisar_alertas_do_carrinho(itens_carrinho))


@app.post("/api/cart/mode")
def definir_modo_carrinho():
    """Define o objetivo do carrinho ativo (montar PC, notebook, celular, eletrônica ou livre)."""
    dados = request.get_json(silent=True) or {}
    cid = dados.get("conversation")
    modo = dados.get("mode", "livre")
    if not cid:
        return jsonify(error="Conversa inválida."), 400
    estado = estado_do_caso(cid)
    projeto = definir_modo_projeto(estado, modo, dados.get("name"))
    salvar_estado(cid, estado)
    itens = itens_do_caso(estado)
    itens_carrinho = [p for i in estado.get("cart", []) if (p := buscar_por_id(itens, i))]
    return jsonify(ok=True, project=projeto, state=estado, cart=itens_carrinho, cart_alerts=analisar_alertas_do_carrinho(itens_carrinho))


@app.delete("/api/cart/projects/<project_id>")
def excluir_carrinho_projeto(project_id):
    """Exclui um carrinho secundário preservando ao menos um projeto na conversa."""
    cid = request.args.get("conversation")
    if not cid:
        return jsonify(error="Conversa inválida."), 400
    estado = estado_do_caso(cid)
    if not remover_projeto_carrinho(estado, project_id):
        return jsonify(error="Não foi possível remover este carrinho."), 400
    salvar_estado(cid, estado)
    itens = itens_do_caso(estado)
    itens_carrinho = [p for i in estado.get("cart", []) if (p := buscar_por_id(itens, i))]
    return jsonify(ok=True, state=estado, cart=itens_carrinho, cart_alerts=analisar_alertas_do_carrinho(itens_carrinho))


@app.post("/api/cart/compare")
def comparar_carrinhos():
    """Compara dois carrinhos de projeto lado a lado com gráfico e prós/contras."""
    dados = request.get_json(silent=True) or {}
    cid = dados.get("conversation")
    if not cid:
        return jsonify(error="Conversa inválida."), 400
    estado = estado_do_caso(cid)
    garantir_projetos(estado)
    projetos = estado.get("cart_projects", [])
    if len(projetos) < 2:
        return jsonify(error="Crie ao menos dois carrinhos de projeto para comparar."), 400
    id_a = dados.get("project_a") or projetos[0]["id"]
    id_b = dados.get("project_b") or next((p["id"] for p in projetos if p["id"] != id_a), projetos[1]["id"])
    pa = next((p for p in projetos if p["id"] == id_a), projetos[0])
    pb = next((p for p in projetos if p["id"] == id_b), projetos[1])
    itens = itens_do_caso(estado)
    itens_a = [x for i in pa.get("itens", []) if (x := buscar_por_id(itens, i))]
    itens_b = [x for i in pb.get("itens", []) if (x := buscar_por_id(itens, i))]
    return jsonify(ok=True, comparison=comparar_projetos_carrinho(pa, itens_a, pb, itens_b))


@app.post("/api/select")
def selecionar():
    dados = request.json
    cid = dados.get("conversation", "default")
    estado = estado_do_caso(cid)
    estado["selected_id"] = dados["item_id"]
    salvar_estado(cid, estado)
    return jsonify(ok=True)


@app.post("/api/chat")
def responder_chat():
    """Aceita mensagens de texto ou um anexo local de imagem."""
    dados = request.form if request.mimetype == "multipart/form-data" else (request.get_json(silent=True) or {})
    if not hasattr(dados, "get"):
        return jsonify(error="Mensagem inválida."), 400
    cid = dados.get("conversation", "default")
    texto = dados.get("text", "")
    anexo = request.files.get("image")
    if not isinstance(texto, str) or (not texto.strip() and anexo is None):
        return jsonify(error="Escreva uma mensagem ou anexe uma imagem."), 400
    if len(texto) > 12000:
        return jsonify(error="A mensagem está longa demais."), 400
    texto = texto.strip()
    inicio_turno = time.perf_counter()
    etapas_pensamento = []
    cartoes_loja = []
    em_pytest = bool(os.environ.get("PYTEST_CURRENT_TEST") or "pytest" in sys.modules)
    if anexo is not None:
        dados_img = anexo.read()
        anexo.stream.seek(0)
        visao = classificar_imagem_hardware(dados_img)
        try:
            texto_extraido = ler_texto_da_imagem(anexo.stream)
        except ErroDeLeituraDeImagem as exc:
            return jsonify(error=str(exc)), 422
        estado = estado_do_caso(cid)
        acao = agente.interpretar_imagem(texto_extraido)
        etapas_pensamento.append("Leitura local da imagem concluída via OCR do Windows.")
        if visao:
            etapas_pensamento.append(
                f"Visão computacional local (CNN separada do OCR): padrão '{visao['classe']}' "
                f"(confiança {int(visao['confianca'] * 100)}%)."
            )
        etapas_pensamento.append(f"Etapa selecionada: {NOMES_ACOES_PT.get(acao['name'], acao['name'])}.")
        resposta, cartoes = agente.executar_acao(acao, estado, "")
        origem_resposta = "agente_verificado"
        especialista = None
        # A imagem e a transcrição bruta não ficam no banco de dados.
        texto = (texto + "\n" if texto else "") + "Imagem anexada"
    else:
        estado = estado_do_caso(cid)
        garantir_projetos(estado)
        acao = agente.escolher_acao(texto, estado)
        etapas_pensamento.append(f"Intenção identificada: {NOMES_ACOES_PT.get(acao['name'], acao['name'])}.")
        if estado.get("cart_mode") in MODOS_PROJETO:
            etapas_pensamento.append(f"Objetivo do carrinho ativo: {MODOS_PROJETO[estado['cart_mode']]}.")
        if estado.get("topic"):
            nome_topico = NOMES_TOPICOS_PT.get(estado["topic"], estado["topic"])
            etapas_pensamento.append(f"Assunto em memória no caso: {nome_topico}.")
        if estado.get("cart"):
            etapas_pensamento.append(f"Peças consideradas no carrinho: {len(estado['cart'])}.")
        resposta_verificada, cartoes = agente.executar_acao(acao, estado, texto)
        if acao["name"] == "search_retail":
            cartoes_loja = cartoes
        if acao["name"] == "suggest_next_from_cart" and (
            not em_pytest or os.environ.get("PCLOCK_BUSCA_LOJAS_SUGESTAO") == "1"
        ):
            cat_b = acao.get("categoria_busca")
            termo_b = acao.get("termo_busca")
            if cat_b in QUERIES:
                ofertas_comp, lojas_comp = (
                    agente.consultar_varejo(cat_b, None, (), termo_b)
                    if termo_b else agente.consultar_varejo(cat_b, None)
                )
                cartoes_loja = ofertas_comp[:6]
                if cartoes_loja:
                    etapas_pensamento.append(
                        f"Ofertas complementares encontradas em {', '.join(lojas_comp)}: {len(cartoes_loja)} opções com foto e preço."
                    )
        if acao["name"] in ("suggest_gpu", "suggest_category") and (
            not em_pytest or os.environ.get("PCLOCK_BUSCA_LOJAS_SUGESTAO") == "1"
        ):
            categoria_loja = "gpu" if acao["name"] == "suggest_gpu" else acao.get("category")
            if categoria_loja in QUERIES:
                geracao_inferida = None
                if categoria_loja == "ram":
                    placas = [
                        p for p in agente.items
                        if p["kind"] == "motherboard"
                        and p["id"] in estado.get("cart", [])
                        and p.get("verification") == "verified"
                    ]
                    if len(placas) == 1 and placas[0].get("ram") in ("DDR3", "DDR4", "DDR5"):
                        geracao_inferida = placas[0]["ram"]
                criterio = acao.get("criterio", "preco")
                marca = acao.get("marca")
                termo_busca_extra = marca
                if not termo_busca_extra and categoria_loja == "gpu" and criterio in ("desempenho", "custo_beneficio"):
                    ofertas_rtx, lojas_rtx = agente.consultar_varejo(categoria_loja, geracao_inferida, (), "placa de video rtx")
                    ofertas_rx, lojas_rx = agente.consultar_varejo(categoria_loja, geracao_inferida, (), "placa de video rx")
                    combinadas = {o["id"]: o for o in (ofertas_rtx + ofertas_rx)}
                    ofertas_online = list(combinadas.values())
                    lojas_consultadas = list(dict.fromkeys(list(lojas_rtx) + list(lojas_rx)))
                    termo_busca_extra = "placa de video rtx"
                elif termo_busca_extra:
                    ofertas_online, lojas_consultadas = agente.consultar_varejo(
                        categoria_loja, geracao_inferida, (), termo_busca_extra
                    )
                    if not ofertas_online:
                        ofertas_online, lojas_consultadas = agente.consultar_varejo(categoria_loja, geracao_inferida)
                else:
                    ofertas_online, lojas_consultadas = agente.consultar_varejo(categoria_loja, geracao_inferida)
                teto = estado.get("budget_brl")
                if teto and ofertas_online:
                    dentro = [o for o in ofertas_online if Decimal(o["price_brl"]) <= Decimal(teto)]
                    if dentro:
                        ofertas_online = dentro
                ofertas_online = ordenar_ofertas_por_criterio(ofertas_online, criterio=criterio, marca=marca)
                cartoes_loja = ofertas_online[:8]
                acao["retail_links"] = links_de_busca_das_lojas(categoria_loja, geracao_inferida, (), termo_busca_extra)
                if cartoes_loja:
                    lojas_txt = " e ".join(lojas_consultadas) if lojas_consultadas else "lojas parceiras"
                    rotulo_criterio = {
                        "desempenho": "priorizando maior desempenho",
                        "custo_beneficio": "priorizando custo-benefício",
                        "preco": "ordenadas por menor preço",
                    }.get(criterio, "ordenadas por preço")
                    etapas_pensamento.append(
                        f"Consulta online em {lojas_txt} ({rotulo_criterio}): {len(cartoes_loja)} ofertas encontradas."
                    )
                    nota_catalogo = (
                        " Também separei fichas verificadas do catálogo local para comparação técnica e verificação no carrinho."
                        if cartoes else ""
                    )
                    resposta_verificada = (
                        f"Consultei opções em tempo real em {lojas_txt} ({len(cartoes_loja)} modelos abaixo, {rotulo_criterio}, com foto, preço e link da loja)."
                        + nota_catalogo
                    )
                else:
                    etapas_pensamento.append("Links diretos das lojas anexados para conferência de preço e foto.")
        if acao["name"] == "clarify" and (
            not em_pytest or os.environ.get("PCLOCK_PESQUISA_WEB_AUTO") == "1"
        ) and "?" in texto and len(texto) >= 5 and any(
            texto.lower().lstrip().startswith(p)
            for p in ("o que ", "oq ", "quem ", "onde ", "quando ", "como ", "por que ", "pq ")
        ):
            termo_auto = extrair_termo_de_pesquisa(texto)
            if termo_auto and len(termo_auto) >= 3:
                achado_auto = agente.pesquisar_web(termo_auto)
                if achado_auto:
                    acao = {"name": "web_lookup", "query": termo_auto, "web_result": achado_auto}
                    estado["web_topic"] = achado_auto["titulo"]
                    resposta_verificada = (
                        f"Pesquisei na internet sobre “{achado_auto['titulo']}”. Segundo a Wikipédia em português:\n\n"
                        f"{achado_auto['resumo']}\n\nFonte: {achado_auto['url']}"
                    )
        if acao["name"] == "web_lookup":
            achado = acao.get("web_result")
            etapas_pensamento.append(
                f"Pesquisa na internet (Wikipédia em português) por “{acao['query']}”: "
                + (f"página encontrada — {achado['titulo']}." if achado else "sem resultado ou sem conexão.")
            )
        if acao["name"] == "search_retail" and acao.get("retail_checked") is not None:
            alvo = f" por “{acao['term']}”" if acao.get("term") else ""
            lojas = ", ".join(acao["retail_checked"]) or "nenhuma loja respondeu"
            etapas_pensamento.append(f"Consulta de preços em tempo real{alvo}: {lojas}.")
        resposta_neural, especialista = (
            (None, None)
            if (acao["name"] in ("suggest_gpu", "suggest_category") and cartoes_loja)
            else gerador_neural.gerar(agente, texto, acao, estado, cartoes)
        )
        if resposta_neural:
            resposta = resposta_neural
            origem_resposta = "neural"
            etapas_pensamento.append(f"Resposta gerada pelo especialista neural ({especialista}) e aprovada na auditoria de fatos/fontes.")
        else:
            resposta = resposta_verificada
            if gerador_neural.ativo and especialista:
                origem_resposta = "fallback_verificado"
                etapas_pensamento.append(f"Especialista neural ({especialista}) acionou o respaldo verificável por segurança de fatos/fontes.")
                rej = gerador_neural.ultima_rejeicao or {}
                registrar_caso_aprendizado(
                    prompt=texto,
                    acao=acao["name"],
                    dominio=especialista,
                    resposta_aprovada=resposta_verificada,
                    resposta_rejeitada=rej.get("texto"),
                    evidencia=rej.get("evidencia", ""),
                    motivo="fallback_auditoria",
                )
            else:
                origem_resposta = "pesquisa_web" if acao["name"] == "web_lookup" else "agente_verificado"
                etapas_pensamento.append(
                    "Resposta montada a partir da pesquisa, com o link da fonte."
                    if acao["name"] == "web_lookup"
                    else "Resposta montada pelo motor verificável de regras e fichas."
                )
    tempo_ms = int((time.perf_counter() - inicio_turno) * 1000)
    estado["_last_prompt"] = texto
    grafico = gerar_grafico_comparativo(acao, agente, estado, cartoes, cartoes_loja)
    estado.pop("_last_prompt", None)
    itens_atuais = itens_do_caso(estado) + list(cartoes_loja)
    pecas_no_carrinho = [p for i in estado.get("cart", []) if (p := buscar_por_id(itens_atuais, i))]
    alertas_carrinho = analisar_alertas_do_carrinho(pecas_no_carrinho)
    for oferta in cartoes_loja:
        if oferta.get("id") and oferta.get("price_brl") is not None:
            trend = registrar_preco_observado(
                oferta["id"], oferta.get("merchant"), oferta.get("model"), oferta["price_brl"]
            )
            if trend:
                oferta["price_trend"] = trend
    estado.setdefault("messages", []).extend(
        [
            {"role": "user", "text": texto},
            {
                "role": "assistant",
                "text": resposta,
                "origem_resposta": origem_resposta,
                "tempo_ms": tempo_ms,
                "etapas": etapas_pensamento,
                **({"especialista": especialista} if especialista else {}),
                **({"chart": grafico} if grafico else {}),
                "cards": (
                    [x["id"] for x in cartoes] if acao["name"] in ("suggest_gpu", "suggest_category") else []
                ),
                "retail_cards": cartoes_loja,
                "retail_links": acao.get("retail_links", []),
            },
        ]
    )
    estado["title"] = (
        texto[:45] if estado.get("title", "Novo caso") == "Novo caso" else estado["title"]
    )
    salvar_estado(cid, estado)
    return jsonify(
        answer=resposta,
        action=acao,
        cards=cartoes,
        state=estado,
        origem_resposta=origem_resposta,
        especialista=especialista,
        tempo_ms=tempo_ms,
        etapas=etapas_pensamento,
        chart=grafico,
        cart_alerts=alertas_carrinho,
    )


@app.post("/api/feedback")
def avaliar_resposta():
    dados = request.json
    cid = dados.get("conversation", "default")
    mensagem = dados.get("message", "")
    nota = int(dados.get("rating", 0))
    registrar_avaliacao(cid, mensagem, nota)
    if nota < 0:
        estado = estado_do_caso(cid)
        msgs = estado.get("messages", [])
        ultimo_user = next((m.get("text", "") for m in reversed(msgs) if m.get("role") == "user"), "")
        registrar_caso_aprendizado(
            prompt=ultimo_user or "turno_avaliado_negativamente",
            acao="feedback_negativo",
            dominio=None,
            resposta_aprovada="(aguardando revisão humana)",
            resposta_rejeitada=mensagem,
            motivo="feedback_negativo_usuario",
        )
    return jsonify(
        ok=True, note="Feedback salvo para revisão; não altera pesos automaticamente."
    )


if __name__ == "__main__":
    # A aplicação fica restrita ao computador local; mensagens de inicialização em português.
    import socket
    import sys
    from werkzeug.serving import make_server

    # No Windows, vários servidores podem ocupar a mesma porta em silêncio;
    # o mais antigo continua respondendo. Recusa iniciar se a porta já responde.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sonda:
        sonda.settimeout(0.5)
        if sonda.connect_ex(("127.0.0.1", 5000)) == 0:
            print("A porta 5000 já está em uso por outro servidor (provavelmente uma versão antiga do PClock Holmes).")
            print("Feche os outros terminais ou rode no PowerShell:")
            print("  Get-NetTCPConnection -LocalPort 5000 -State Listen | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force }")
            sys.exit(1)

    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    st = gerador_neural.status()
    modo = (
        f"ativo ({st['dispositivo']}, {len(st['dominios'])} especialistas)"
        if st["neural_ativo"]
        else f"inativo ({st['motivo_inativo']})"
    )
    print("PClock Holmes iniciado em http://127.0.0.1:5000")
    print(f"Conjunto neural: {modo}")
    print("Pressione Ctrl+C para encerrar o servidor local.")
    servidor_http = make_server("127.0.0.1", 5000, app, threaded=True)
    try:
        servidor_http.serve_forever()
    except KeyboardInterrupt:
        print("\nServidor local encerrado.")
        servidor_http.server_close()
