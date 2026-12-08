"""Classifica opções de compra e conserva a origem de cada evidência."""
from decimal import Decimal, InvalidOperation

from .compatibilidade import verificar_compatibilidade
from .varejo import mesma_variante, ordenar_ofertas_por_criterio, pontuacao_desempenho_oferta


def _preco(item):
    try:
        valor = Decimal(str(item.get("price_brl")))
        return valor if valor.is_finite() and valor > 0 else None
    except InvalidOperation:
        return None


def ordenar_compras(opcoes, catalogo, carrinho, estado, criterio, marca=None):
    if not opcoes:
        return []
    gpu = opcoes[0]["kind"] == "gpu"
    teto = _preco({"price_brl": (estado.get("gpu_budget_brl") or
                               (estado.get("budget_brl") if not estado.get("planning") else None))
                               if gpu else estado.get("budget_brl")})
    uso = (estado.get("usage_goal") or "").casefold()
    resolucao = (estado.get("resolution") or "").casefold()
    minima = {"1080p": 60, "full hd": 60, "1440p": 76, "2160p": 92, "4k": 92}.get(resolucao)
    if minima is None and uso in {"jogos", "blender", "edição e design"}:
        minima = 60
    fontes = [p for p in carrinho if p["kind"] == "psu" and p.get("verification") == "verified" and p.get("watts")]
    comparaveis = [p for p in carrinho if p.get("verification") == "verified" and p["kind"] != opcoes[0]["kind"]]
    norm = []
    for item in opcoes:
        preco = _preco(item)
        if item.get("merchant") and (preco is None or (teto and preco > teto)):
            continue
        ficha = item if item.get("verification") == "verified" else next(
            (p for p in catalogo if p.get("verification") == "verified" and mesma_variante(p, item)), None
        )
        if marca and marca not in " ".join(str(x).casefold() for x in (item["model"], item.get("manufacturer", ""))):
            continue
        checks = [check for p in comparaveis for check in verificar_compatibilidade([ficha, p])["checks"]
                  if check["rule"] != "requires_related_parts"] if ficha else []
        if any(c["status"] == "incompatible" for c in checks):
            continue
        motivos = []
        confirmados = sum(c["status"] == "compatible" for c in checks)
        if ficha:
            motivos.extend(c["message"] for c in checks if c["status"] == "compatible")
        if gpu and fontes and ficha and ficha.get("recommended_psu_w"):
            fonte_w = min(p["watts"] for p in fontes)
            requerida = ficha["recommended_psu_w"]
            if fonte_w < requerida:
                continue
            motivos.append(f"Fonte do carrinho atende à recomendação nominal de {requerida} W")
            confirmados += 1
        elif gpu and any(p["kind"] == "psu" for p in carrinho):
            motivos.append("Potência recomendada para a variante e fonte precisam ser confirmadas")
        if gpu and any(p["kind"] == "case" for p in carrinho) and not any(
                c["status"] == "compatible" and c["rule"].startswith("gpu.length_mm") for c in checks):
            motivos.append("Encaixe no gabinete a confirmar")
        if teto and preco:
            motivos.append("Preço consultado dentro do orçamento")
        pontos = pontuacao_desempenho_oferta(item)[0] if gpu else 0
        adequado = minima is not None and pontos >= minima
        if minima is not None:
            alvo = resolucao or uso
            motivos.append(f"Faixa de desempenho estimada para {alvo}" if adequado else
                           f"Faixa de desempenho para {alvo} precisa ser confirmada")
        if not motivos:
            motivos.append("Oferta consultada na loja" if item.get("merchant") else "Ficha técnica do catálogo")
        resultado = {**item, "recommendation": motivos}
        if ficha and item.get("merchant") and ficha.get("source_url"):
            resultado["technical_url"] = ficha["source_url"]
        norm.append((confirmados, adequado, pontos, resultado))
    if not norm:
        return []
    comerciais = bool(opcoes[0].get("merchant"))
    if comerciais:
        ordinais = {o["id"]: i for i, o in enumerate(ordenar_ofertas_por_criterio(
            [o for _, _, _, o in norm], criterio=criterio
        ))}
    else:
        ordinais = {o["id"]: i for i, (_, _, _, o) in enumerate(norm)}
    norm.sort(key=lambda linha: (-linha[0], not linha[1],
                                 -linha[2] if not comerciais and criterio in ("desempenho", "custo_beneficio") else 0,
                                 ordinais.get(linha[3]["id"], len(ordinais))))
    return [opcao for _, _, _, opcao in norm]
