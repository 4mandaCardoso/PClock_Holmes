"""Atualiza as ofertas do carrinho sem alterar as peças selecionadas."""
from datetime import datetime, timedelta, timezone

from .rede import consultar_em_paralelo
from .varejo import QUERIES, consultar_anuncio_salvo, mesma_variante, oferta_em_escopo, preco_valido_ate


VALIDADE_OFERTA = timedelta(minutes=30)


def estado_da_oferta(oferta, agora=None):
    if not oferta:
        return "unknown"
    agora = agora or datetime.now(timezone.utc)
    instante = oferta.get("checked_at") or oferta.get("observed_at")
    try:
        visto = datetime.fromisoformat(instante)
        if visto.tzinfo is None:
            visto = visto.replace(tzinfo=timezone.utc)
        if agora - visto > VALIDADE_OFERTA or not preco_valido_ate(oferta.get("price_valid_until"), agora):
            return "stale"
    except (TypeError, ValueError):
        return "stale"
    return oferta.get("availability", "in_stock")


def atualizar_ofertas(itens, buscar, prazo=8):
    tarefas = {}
    for item in itens:
        item_id, kind = item["id"], item["kind"]
        if kind not in QUERIES:
            continue
        if item.get("merchant"):
            tarefas[(item_id, "direta")] = lambda item=item: consultar_anuncio_salvo(item)
        termo = item.get("ean") or item.get("mpn") or item["model"]
        tarefas[(item_id, "variante")] = lambda kind=kind, termo=termo: buscar(kind, None, (), str(termo))
        tarefas[(item_id, "categoria")] = lambda kind=kind: buscar(kind, None, (), None)
    # Reaproveita a consulta genérica quando o carrinho contém peças da mesma categoria.
    for item in itens:
        chave = (item["id"], "categoria")
        if chave in tarefas:
            tarefas.setdefault((item["kind"], "categoria"), tarefas.pop(chave))
    achados = consultar_em_paralelo(tarefas, prazo)
    agora = datetime.now(timezone.utc).isoformat()
    resultado = {}
    for item in itens:
        item_id = item["id"]
        direta = achados.get((item_id, "direta"))
        variantes, lojas_variante = achados.get((item_id, "variante"), ([], []))
        categoria, lojas_categoria = achados.get((item["kind"], "categoria"), ([], []))
        candidatos = {oferta["id"]: oferta for oferta in (*variantes, *categoria)
                      if oferta_em_escopo(oferta) and oferta.get("kind") == item["kind"]}
        direta_valida = [
            oferta for oferta in (direta or [])
            if oferta_em_escopo(oferta) and mesma_variante(item, oferta)
            and ((not item.get("seller_id") and not item.get("seller"))
                 or (item.get("seller_id") and item["seller_id"] == oferta.get("seller_id"))
                 or (not item.get("seller_id") and item["seller"] == oferta.get("seller")))
        ]
        if item.get("merchant"):
            oferta = min(direta_valida, key=lambda row: float(row["price_brl"]), default=None)
            status = "in_stock" if oferta else ("unavailable" if direta is not None else "unknown")
        else:
            exatas = [o for o in candidatos.values() if mesma_variante(item, o)]
            oferta = min(exatas, key=lambda row: float(row["price_brl"]), default=None)
            status = "in_stock" if oferta else ("not_found" if lojas_variante or lojas_categoria else "unknown")
        alternativas = [
            {**opcao, "match": "exact" if mesma_variante(item, opcao) else "category"}
            for opcao in candidatos.values()
            if opcao["id"] != item_id and (not oferta or opcao["id"] != oferta["id"])
        ]
        alternativas.sort(key=lambda row: (row["match"] != "exact", float(row["price_brl"])))
        resultado[item_id] = {"availability": status, "checked_at": agora, "offer": oferta,
                              "alternatives": alternativas[:3]}
    return resultado
