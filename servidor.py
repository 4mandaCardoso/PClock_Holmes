"""Servidor HTTP local do PClock Holmes: interface, conversas, carrinho e agente."""
import json
import logging
import os
import sys
import time
import uuid
import warnings
from datetime import datetime, timezone

warnings.filterwarnings("ignore", message=".*enable_nested_tensor.*")

from decimal import Decimal
from flask import Flask, g, jsonify, request, send_from_directory
from nucleo.agente import Agente, CAMPOS_DO_CATALOGO, NOMES_TOPICO_PT, normalizar_texto, pedido_tecnico
from nucleo.catalogo import buscar_por_id
from nucleo.banco import (
    conectar_banco,
    consultar_historico_preco,
    excluir_conversas_em_massa,
    gravar_atualizacao_varejo,
    ler_atualizacao_varejo,
    ler_latencias_chat,
    ler_estado,
    registrar_avaliacao,
    registrar_preco_observado,
    registrar_latencia_chat,
    salvar_estado,
)
from nucleo.coleta_aprendizado import registrar_caso_aprendizado
from nucleo.gerador_neural import GeradorNeuralEspecializado, dominio_da_acao
from nucleo.evidencia_online import consultar_ficha
from nucleo.evidencias import formatar_valor
from nucleo.metricas import MEDICAO, fase, resumir_latencias, tempos_ms
from nucleo.ofertas_carrinho import atualizar_ofertas, estado_da_oferta
from nucleo.recomendacoes import ordenar_compras
from nucleo.rede import consultar_em_paralelo
from nucleo.interpretador_estruturado import interpretador_ativo
from nucleo.motor_ollama import MotorOllamaLocal
from nucleo.pesquisa_web import extrair_termo_de_pesquisa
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
from nucleo.varejo import (
    FORA_DO_VAREJO_TECNICO, QUERIES, links_de_busca_das_lojas, oferta_em_escopo,
    selecionar_ofertas_do_carrinho,
)

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 128 * 1024
agente = Agente()
inicio_modelos = time.perf_counter()
gerador_neural = GeradorNeuralEspecializado()
tempo_carregamento_modelos = round((time.perf_counter() - inicio_modelos) * 1000, 2)
motor_ollama = MotorOllamaLocal()


@app.before_request
def iniciar_latencia_chat():
    if request.endpoint == "responder_chat":
        g.latencia_token = MEDICAO.set({"inicio": time.perf_counter(), "intervalos": [], "motores": {}})


@app.after_request
def salvar_latencia_chat(response):
    if request.endpoint == "responder_chat" and response.status_code == 200:
        medicao = MEDICAO.get()
        tempos = {**tempos_ms(medicao), "total": round((time.perf_counter() - medicao["inicio"]) * 1000, 2)}
        registrar_latencia_chat({"tempos_ms": tempos, "motores": medicao["motores"]})
    return response


@app.teardown_request
def finalizar_latencia_chat(_erro):
    token = g.pop("latencia_token", None)
    if token is not None:
        MEDICAO.reset(token)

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
    "top_catalog_answer": "Consulta ao topo de linha no catálogo oficial",
}


NOMES_TOPICOS_PT = {
    **NOMES_TOPICO_PT,
    "ssd": "armazenamento SSD",
    "psu": "fonte de alimentação",
}


def estado_do_caso(cid):
    return ler_estado(cid)


def itens_do_caso(estado):
    return agente.itens_do_caso(estado)


def estado_apresentado(estado):
    mensagens = []
    for msg in estado.get("messages", []):
        antigas = msg.get("retail_cards") or []
        atuais = [o for o in antigas if oferta_em_escopo(o)]
        if len(atuais) < len(antigas):
            msg = {**msg, "retail_cards": atuais, "chart": None}
            if not atuais:
                msg["text"] = "Os anúncios dessa consulta foram ocultados porque não identificam peças de informática ou eletrônica da categoria pedida. Faça uma nova busca no carrinho para conferir as ofertas atuais."
        mensagens.append(msg)
    return {**estado, "messages": mensagens}


def itens_apresentados_no_carrinho(itens, ids, atualizacoes):
    resultado = []
    for item_id in ids:
        peca = buscar_por_id(itens, item_id)
        if not peca:
            continue
        atualizacao = atualizacoes.get(item_id)
        comercial = None
        if atualizacao:
            oferta = atualizacao.get("offer") or atualizacao.get("last_offer")
            if oferta:
                comercial = {**oferta, **{key: atualizacao[key] for key in ("availability", "checked_at")}}
            else:
                comercial = {**(peca if peca.get("merchant") else {}),
                             **{key: atualizacao[key] for key in ("availability", "checked_at")}}
        elif peca.get("merchant"):
            comercial = peca
        alternativas = [a for a in (atualizacao or {}).get("alternatives", [])
                        if estado_da_oferta(a) == "in_stock"]
        estado_comercial = estado_da_oferta(comercial) if comercial else None
        resultado.append({**peca, "commercial": comercial, "stock_status": estado_comercial,
                          "alternatives": alternativas})
    return resultado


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
                db.execute("DELETE FROM retail_refresh WHERE case_id=?", (cid,))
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
    comercio = itens_apresentados_no_carrinho(itens, estado.get("cart", []), ler_atualizacao_varejo(cid))
    alertas = analisar_alertas_do_carrinho(carrinho)
    energia = calcular_consumo_e_gargalo(carrinho)
    return jsonify(state=estado_apresentado(estado), cart=carrinho, cart_commerce=comercio,
                   cart_alerts=alertas, power_summary=energia, cart_modes=MODOS_PROJETO)


@app.get("/api/catalog")
def catalogo():
    return jsonify(agente.items)


@app.get("/api/catalog/<item_id>/photo")
def foto_do_catalogo(item_id):
    peca = buscar_por_id(agente.items, item_id)
    if not peca:
        return jsonify(error="Peça não encontrada."), 404
    if peca.get("image_url"):
        return jsonify(image_url=peca["image_url"])
    return jsonify(image_url=consultar_ficha(peca, (), timeout=2)["foto"])


@app.post("/api/cart/refresh")
def atualizar_carrinho_online():
    dados = request.get_json(silent=True)
    cid = dados.get("conversation") if isinstance(dados, dict) else None
    if not isinstance(cid, str) or not cid:
        return jsonify(error="Informe uma conversa."), 400
    with conectar_banco() as db:
        if not db.execute("SELECT 1 FROM conversation WHERE id=?", (cid,)).fetchone():
            return jsonify(error="Caso não encontrado."), 404
    estado = estado_do_caso(cid)
    inicio = datetime.now(timezone.utc).isoformat()
    anteriores = ler_atualizacao_varejo(cid)
    itens = itens_do_caso(estado)
    pecas = [peca for item_id in estado.get("cart", []) if (peca := buscar_por_id(itens, item_id))]
    atualizacoes = atualizar_ofertas(pecas, agente.consultar_varejo)
    for item_id, dados in atualizacoes.items():
        anterior = anteriores.get(item_id, {})
        dados["last_offer"] = dados["offer"] or anterior.get("offer") or anterior.get("last_offer")
    gravar_atualizacao_varejo(cid, atualizacoes, inicio)
    for atualizacao in atualizacoes.values():
        if oferta := atualizacao.get("offer"):
            registrar_preco_observado(oferta["id"], oferta["merchant"], oferta["model"], oferta["price_brl"])
    return jsonify(ok=True, checked=len(atualizacoes))


@app.get("/api/metrics")
def metricas_chat():
    return jsonify(carregamento_especialistas_ms=tempo_carregamento_modelos if gerador_neural.ativo else None,
                   grupos=resumir_latencias(ler_latencias_chat()))


@app.post("/api/cart/search")
def buscar_ofertas_no_carrinho():
    dados = request.get_json(silent=True)
    if not isinstance(dados, dict):
        return jsonify(error="Informe uma categoria de informática ou eletrônica."), 400
    cid, categoria, termo = dados.get("conversation"), dados.get("category"), dados.get("query", "")
    if not isinstance(cid, str) or not isinstance(categoria, str) or categoria not in QUERIES:
        return jsonify(error="Selecione uma categoria de informática ou eletrônica."), 400
    if not isinstance(termo, str) or len(termo) > 100:
        return jsonify(error="Informe uma marca, um modelo ou um código de até 100 caracteres."), 400
    termo = termo.strip()
    if FORA_DO_VAREJO_TECNICO.search(normalizar_texto(termo)):
        return jsonify(error="Use o carrinho para peças de computador ou eletrônica."), 400
    with conectar_banco() as db:
        if not db.execute("SELECT 1 FROM conversation WHERE id=?", (cid,)).fetchone():
            return jsonify(error="Caso não encontrado."), 404
    inicio = datetime.now(timezone.utc).isoformat()
    if categoria == "cpu" and normalizar_texto(termo) in ("processador", "processador para computador", "cpu"):
        termo = ""
    if categoria == "gpu" and normalizar_texto(termo) in ("gpu", "placa de video", "placas de video"):
        termo = ""
    consultas = (None, "rtx", "radeon", "arc") if categoria == "gpu" and not termo else (termo or None,)
    resultados = consultar_em_paralelo({
        consulta: lambda consulta=consulta: agente.consultar_varejo(categoria, None, (), consulta)
        for consulta in consultas
    }, timeout=8)
    retornos = [resultados[consulta] for consulta in consultas if consulta in resultados]
    lojas = list(dict.fromkeys(loja for _, lojas_consultadas in retornos for loja in lojas_consultadas))
    verificadas = sorted(
        (o for ofertas, _ in retornos for o in ofertas if o.get("kind") == categoria
         and oferta_em_escopo(o) and estado_da_oferta(o) == "in_stock"),
        key=lambda o: Decimal(o["price_brl"]),
    )
    por_id = {}
    for oferta in verificadas:
        por_id.setdefault(oferta["id"], oferta)
    ofertas = selecionar_ofertas_do_carrinho(
        por_id.values(), por_modelo=bool(termo),
    )
    gravar_atualizacao_varejo(cid, {"busca_carrinho": {"offer": None, "alternatives": ofertas}}, inicio)
    return jsonify(offers=ofertas, stores=lojas,
                   retail_links=links_de_busca_das_lojas(categoria, termo=termo or None))


@app.get("/api/status")
def status_servidor():
    """Informa o motor ativo (Ollama local ou especialistas próprios) e o dispositivo em uso."""
    return jsonify({
        **gerador_neural.status(),
        **motor_ollama.status(),
        "interpretador_estruturado_ativo": interpretador_ativo() or motor_ollama.disponivel,
        "modo_ativo": "neural_proprio" if gerador_neural.ativo else "verificavel",
    })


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
    operacao = dados.get("operation")
    if not peca and operacao == "add":
        disponiveis = []
        for item_id, atualizacao in ler_atualizacao_varejo(cid).items():
            if item_id == "busca_carrinho" or item_id in estado["cart"]:
                disponiveis.extend(atualizacao["alternatives"])
                if atualizacao.get("offer"):
                    disponiveis.append(atualizacao["offer"])
        peca = buscar_por_id([o for o in disponiveis if estado_da_oferta(o) == "in_stock" and oferta_em_escopo(o)],
                             dados.get("item_id"))
        if peca:
            estado.setdefault("saved_retail_items", {})[peca["id"]] = peca
            itens.append(peca)
    if not peca:
        return jsonify(error="Produto ou conversa inválida"), 400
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


def complementar_ficha(produto, campos, resposta, prazo, lacuna_individual):
    limite = time.monotonic() + prazo
    ficha = consultar_ficha(produto, campos, timeout=min(2.5, prazo * 0.6))
    rotulos = list(dict.fromkeys(CAMPOS_DO_CATALOGO[campo][1] for campo in campos))
    confirmados = set()
    complementos = []
    for campo, fato in ficha["fatos"].items():
        _, rotulo, unidade = CAMPOS_DO_CATALOGO[campo]
        complementos.append(
            f"{produto['model']} — {rotulo} verificado na documentação oficial: {formatar_valor(fato['valor'], unidade)}.\n"
            f"Fonte: {fato['url']}\nConsultado em {ficha['consultado_em'][:10]}."
        )
        confirmados.add(rotulo)
    bloqueados = set()
    for conflito in ficha["conflitos"]:
        _, rotulo, _ = CAMPOS_DO_CATALOGO[conflito["campo"]]
        bloqueados.add(rotulo)
        complementos.append(
            f"{produto['model']} — a documentação oficial apresenta valores conflitantes para {rotulo}. "
            f"Fontes: {' e '.join(conflito['fontes'])}. Consulta: {ficha['consultado_em'][:10]}."
        )
    ausentes = [r for r in rotulos if r not in confirmados]
    if confirmados and lacuna_individual:
        original = f"Ainda não tenho dados verificados de {', '.join(rotulos)} para {produto['model']}."
        pendente = f"Ainda não tenho dados verificados de {', '.join(ausentes)} para {produto['model']}." if ausentes else ""
        resposta = resposta.replace(original, pendente).strip()
    termo = ' '.join(r for r in ausentes if r not in bloqueados)
    restante = limite - time.monotonic()
    if termo and restante > 0:
        variante = produto.get("mpn") or produto["variant"]
        consulta = f"{produto['model']} {termo} {variante}"[:120]
        achado = agente.pesquisar_web(consulta, timeout=restante)
        if achado:
            data = f"\nConsultado em {achado['consultado_em'][:10]}." if achado.get("consultado_em") else ""
            complementos.append(
                f"Complemento encontrado online para conferência: “{achado['titulo']}”.\n"
                f"{achado['resumo']}\nFonte online: {achado['url']}{data}"
            )
    return "\n\n".join([resposta, *complementos])


@app.post("/api/chat")
def responder_chat():
    """Recebe apenas mensagens de texto."""
    if request.mimetype == "multipart/form-data":
        return jsonify(error="O chat recebe apenas mensagens de texto."), 415
    dados = request.get_json(silent=True) or {}
    if not hasattr(dados, "get"):
        return jsonify(error="Mensagem inválida."), 400
    cid = dados.get("conversation", "default")
    texto = dados.get("text", "")
    if "image" in dados:
        return jsonify(error="O chat recebe apenas mensagens de texto."), 415
    if not isinstance(texto, str) or not texto.strip():
        return jsonify(error="Escreva uma mensagem."), 400
    if len(texto) > 12000:
        return jsonify(error="A mensagem está longa demais."), 400
    texto = texto.strip()
    inicio_turno = time.perf_counter()
    etapas_pensamento = []
    cartoes_loja = []
    em_pytest = bool(os.environ.get("PYTEST_CURRENT_TEST") or "pytest" in sys.modules)
    estado = estado_do_caso(cid)
    garantir_projetos(estado)
    with fase("interpretacao"):
        acao = agente.escolher_acao(texto, estado)
        if (acao["name"] == "clarify" and motor_ollama.disponivel
                and (len(texto.split()) >= 3 or estado.get("topic"))
                and not interpretador_ativo()):
            acao_ollama = motor_ollama.interpretar_pedido(texto, estado)
            if acao_ollama:
                acao = acao_ollama
    etapas_pensamento.append(f"Intenção identificada: {NOMES_ACOES_PT.get(acao['name'], acao['name'])}.")
    if acao.get("via_interpretador_estruturado"):
        etapas_pensamento.append(
            f"Interpretação estruturada ({motor_ollama.modelo or 'JSON validado'}) converteu o pedido livre em ação do agente local."
        )
    if estado.get("cart_mode") in MODOS_PROJETO:
        etapas_pensamento.append(f"Objetivo do carrinho ativo: {MODOS_PROJETO[estado['cart_mode']]}.")
    if estado.get("topic"):
        nome_topico = NOMES_TOPICOS_PT.get(estado["topic"], estado["topic"])
        etapas_pensamento.append(f"Assunto em memória no caso: {nome_topico}.")
    if estado.get("cart"):
        etapas_pensamento.append(f"Peças consideradas no carrinho: {len(estado['cart'])}.")
    resposta_verificada, cartoes = agente.executar_acao(acao, estado, texto)
    if acao["name"] in ("suggest_gpu", "suggest_category"):
        pecas_carrinho = [p for p in itens_do_caso(estado) if p["id"] in estado.get("cart", [])]
        cartoes = ordenar_compras(cartoes, agente.items, pecas_carrinho, estado,
                                  acao.get("criterio", "preco"), acao.get("marca"))
        if not cartoes and estado.get("cart") and not estado.get("gpu_purchase_pending"):
            resposta_verificada = "Não encontrei uma ficha apropriada considerando as peças do seu carrinho."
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
    if (acao["name"] in ("suggest_gpu", "suggest_category")
            and acao.get("criterio") != "recencia" and not estado.get("gpu_purchase_pending")
            and (not em_pytest or os.environ.get("PCLOCK_BUSCA_LOJAS_SUGESTAO") == "1")):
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
            uso_gpu = estado.get("usage_goal") in ("jogos", "Blender", "edição e design")
            if not termo_busca_extra and categoria_loja == "gpu" and (
                criterio in ("desempenho", "custo_beneficio") or uso_gpu or estado.get("resolution")
            ):
                with fase("externo"):
                    consultas = consultar_em_paralelo(
                        {familia: lambda familia=familia: agente.consultar_varejo(
                            categoria_loja, geracao_inferida, (), f"placa de video {familia}"
                        ) for familia in ("rtx", "rx", "arc")}, timeout=6.0
                    )
                combinadas = {o["id"]: o for ofertas, _ in consultas.values() for o in ofertas}
                ofertas_online = list(combinadas.values())
                lojas_consultadas = list(dict.fromkeys(loja for _, lojas in consultas.values() for loja in lojas))
            elif termo_busca_extra:
                ofertas_online, lojas_consultadas = agente.consultar_varejo(
                    categoria_loja, geracao_inferida, (), termo_busca_extra
                )
                if not ofertas_online:
                    ofertas_online, lojas_consultadas = agente.consultar_varejo(categoria_loja, geracao_inferida)
            else:
                ofertas_online, lojas_consultadas = agente.consultar_varejo(categoria_loja, geracao_inferida)
            ofertas_online = [o for o in ofertas_online if o.get("kind") == categoria_loja and oferta_em_escopo(o)]
            ofertas_online = ordenar_compras(ofertas_online, agente.items, pecas_carrinho, estado, criterio, marca)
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
                    f"Consultei opções em {lojas_txt} ({len(cartoes_loja)} ofertas abaixo, {rotulo_criterio}, com preço e link da loja)."
                    + nota_catalogo
                )
            else:
                etapas_pensamento.append("Links diretos das lojas anexados para conferência de preço e foto.")
                if lojas_consultadas:
                    resposta_verificada += "\n\nAs lojas consultadas não retornaram ofertas que atendam aos filtros aplicados."
    if acao["name"] in ("catalog_facts", "compare_catalog") and (
        not em_pytest or os.environ.get("PCLOCK_PESQUISA_WEB_AUTO") == "1"
    ):
        lacunas = acao.get("comparison_gaps", {})
        if acao["name"] == "catalog_facts" and acao.get("missing_keys"):
            lacunas = {acao["id"]: acao["missing_keys"]}
        limite_busca = time.monotonic() + 5.0
        for indice, (item_id, campos) in enumerate(lacunas.items()):
            produto = buscar_por_id(agente.items, item_id)
            restantes = len(lacunas) - indice
            prazo = max(0, (limite_busca - time.monotonic()) / restantes)
            if produto and prazo:
                resposta_verificada = complementar_ficha(produto, campos, resposta_verificada, prazo,
                                                          acao["name"] == "catalog_facts")
    if acao["name"] == "clarify" and (
        not em_pytest or os.environ.get("PCLOCK_PESQUISA_WEB_AUTO") == "1"
    ) and ("?" in texto or len(texto.split()) >= 3) and len(texto) >= 5:
        termo_auto = extrair_termo_de_pesquisa(texto)
        if termo_auto and len(termo_auto) >= 3 and pedido_tecnico(normalizar_texto(termo_auto)):
            achado_auto = agente.pesquisar_web(termo_auto)
            if achado_auto:
                acao = {"name": "web_lookup", "query": termo_auto, "web_result": achado_auto}
                estado["web_topic"] = achado_auto["titulo"]
                resposta_verificada = (
                    f"Encontrei esta referência sobre “{achado_auto['titulo']}”:\n\n"
                    f"{achado_auto['resumo']}\n\nFonte: {achado_auto['url']}"
                )
    if acao["name"] == "web_lookup":
        achado = acao.get("web_result")
        if achado and achado.get("origem_cache") == "banco_local":
            etapas_pensamento.append(
                f"Informação recuperada do banco local de conhecimento (web_knowledge): {achado['titulo']}."
            )
        else:
            etapas_pensamento.append(
                f"Pesquisa na internet por “{acao['query']}”: "
                + (f"página encontrada — {achado['titulo']}." if achado else "sem resultado ou sem conexão.")
            )
            if achado and achado.get("salvo_no_banco"):
                etapas_pensamento.append(
                    "Conteúdo relevante para hardware salvo automaticamente no banco local (web_knowledge)."
                )
    if acao["name"] == "search_retail" and acao.get("retail_checked") is not None:
        alvo = f" por “{acao['term']}”" if acao.get("term") else ""
        lojas = ", ".join(acao["retail_checked"]) or "nenhuma loja respondeu"
        etapas_pensamento.append(f"Consulta de preços em tempo real{alvo}: {lojas}.")
    acao_local = acao["name"] in {
        "greet", "introduce_user", "about_assistant", "acknowledge", "explain_concept", "explain_component",
        "out_of_domain", "ask_stop_code",
        "arduino_project", "compare_gpu_clearance", "compare_ram_ssd",
        "catalog_facts", "compare_catalog", "catalog_compare_needs_model", "suggest_gpu", "search_retail",
        "web_lookup", "clarify",
    } or (acao["name"] == "suggest_category" and cartoes_loja) or (
        acao["name"] == "diagnose_symptom" and acao.get("kind") == "hazard"
    )
    resposta_neural, especialista = (
        (None, None) if acao_local else gerador_neural.gerar(agente, texto, acao, estado, cartoes)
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
    tempos = tempos_ms(MEDICAO.get())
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
                "action_name": acao["name"],
                "origem_resposta": origem_resposta,
                "tempo_ms": tempo_ms,
                "tempos_ms": tempos,
                "etapas": etapas_pensamento,
                **({"especialista": especialista} if especialista else {}),
                **({"chart": grafico} if grafico else {}),
                "cards": (
                    [x["id"] for x in cartoes] if acao["name"] in ("suggest_gpu", "suggest_category") else []
                ),
                "card_recommendations": {p["id"]: p["recommendation"] for p in cartoes if p.get("recommendation")},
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
        state=estado_apresentado(estado),
        origem_resposta=origem_resposta,
        especialista=especialista,
        tempo_ms=tempo_ms,
        tempos_ms=tempos,
        etapas=etapas_pensamento,
        chart=grafico,
        cart_alerts=alertas_carrinho,
    )


@app.post("/api/feedback")
def avaliar_resposta():
    dados = request.get_json(silent=True) or {}
    cid = dados.get("conversation", "default")
    mensagem = dados.get("message", "")
    nota = dados.get("rating")
    if type(nota) is not int or nota not in (-1, 1) or not isinstance(mensagem, str) or not mensagem:
        return jsonify(error="Informe a resposta e marque 👍 ou 👎."), 400
    msgs = estado_do_caso(cid).get("messages", [])
    indice = dados.get("message_index")
    if indice is None:
        correspondencias = [i for i, msg in enumerate(msgs)
                            if msg.get("role") == "assistant" and msg.get("text") == mensagem]
        indice = correspondencias[0] if len(correspondencias) == 1 else None
    if indice is not None and (type(indice) is not int or not 0 < indice < len(msgs)
            or msgs[indice].get("role") != "assistant" or msgs[indice].get("text") != mensagem
            or msgs[indice - 1].get("role") != "user"):
        return jsonify(error="Resposta não encontrada neste caso."), 400
    if nota < 0:
        if indice is None:
            return jsonify(error="Não encontrei um turno único para revisar."), 400
        acao = msgs[indice].get("action_name", "feedback_negativo")
        registrar_caso_aprendizado(
            prompt=msgs[indice - 1]["text"],
            acao=acao,
            dominio=msgs[indice].get("especialista") or dominio_da_acao(acao),
            resposta_aprovada="(aguardando revisão humana)",
            resposta_rejeitada=mensagem,
            motivo="feedback_negativo_usuario",
        )
    registrar_avaliacao(cid, mensagem, nota)
    return jsonify(
        ok=True, note="Feedback salvo para revisão; não altera pesos automaticamente."
    )


if __name__ == "__main__":
    motor_ollama.aquecer_em_fundo()
    # A aplicação usa 127.0.0.1:5000 localmente e aceita HOST/PORT em Docker/Hugging Face Spaces.
    import socket
    from werkzeug.serving import make_server

    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "5000"))

    # No Windows, vários servidores podem ocupar a mesma porta em silêncio;
    # o mais antigo continua respondendo. Recusa iniciar se a porta já responde.
    if os.name == "nt":
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sonda:
            sonda.settimeout(0.5)
            if sonda.connect_ex(("127.0.0.1", port)) == 0:
                print(f"A porta {port} já está em uso por outro servidor (provavelmente uma versão antiga do PClock Holmes).")
                print("Feche os outros terminais ou rode no PowerShell:")
                print(f"  Get-NetTCPConnection -LocalPort {port} -State Listen | ForEach-Object {{ Stop-Process -Id $_.OwningProcess -Force }}")
                sys.exit(1)

    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    st = gerador_neural.status()
    modo = (
        f"ativo ({st['dispositivo']}, {len(st['dominios'])} especialistas)"
        if st["neural_ativo"]
        else f"inativo ({st['motivo_inativo']})"
    )
    st_ol = motor_ollama.status()
    modo_ol = f"ativo ({st_ol['ollama_modelo']})" if st_ol["ollama_ativo"] else f"inativo ({st_ol['ollama_motivo_inativo']})"
    print(f"PClock Holmes iniciado em http://{host}:{port}")
    print(f"Ollama local (NLU + redação auditada): {modo_ol}")
    print(f"Conjunto neural próprio (74/74): {modo}")
    print("Pressione Ctrl+C para encerrar o servidor.")
    servidor_http = make_server(host, port, app, threaded=True)
    try:
        servidor_http.serve_forever()
    except KeyboardInterrupt:
        print("\nServidor local encerrado.")
        servidor_http.server_close()
