def verificar_compatibilidade(parts):
    """Retorna fatos e nunca supõe campo ausente."""
    cpu = next((p for p in parts if p["kind"] == "cpu"), None)
    board = next((p for p in parts if p["kind"] == "motherboard"), None)
    ram = next((p for p in parts if p["kind"] == "ram"), None)
    gpu = next((p for p in parts if p["kind"] == "gpu"), None)
    case = next((p for p in parts if p["kind"] == "case"), None)
    checks = []

    def comparar_pecas(label, a, b, rule):
        if a is None or b is None:
            checks.append(
                {
                    "status": "insufficient",
                    "rule": rule,
                    "values": [a, b],
                    "message": f"{label}: informação insuficiente.",
                }
            )
        elif a == b:
            checks.append(
                {
                    "status": "compatible",
                    "rule": rule,
                    "values": [a, b],
                    "message": f"{label}: {a} é compatível.",
                }
            )
        else:
            checks.append(
                {
                    "status": "incompatible",
                    "rule": rule,
                    "values": [a, b],
                    "message": f"{label}: {a} não corresponde a {b}.",
                }
            )

    if cpu and board:
        comparar_pecas(
            "Socket",
            cpu.get("socket"),
            board.get("socket"),
            "cpu.socket == motherboard.socket",
        )
    if ram and board:
        comparar_pecas(
            "Geração de RAM",
            ram.get("ram"),
            board.get("ram"),
            "ram.ram in motherboard.ram",
        )
    if gpu and case:
        length, maximum = gpu.get("length_mm"), case.get("gpu_max_length_mm")
        if length is None or maximum is None:
            checks.append(
                {
                    "status": "insufficient",
                    "rule": "gpu.length_mm <= case.gpu_max_length_mm",
                    "values": [length, maximum],
                    "message": "Comprimento físico da GPU ou limite do gabinete ausente.",
                }
            )
        elif length <= maximum:
            checks.append(
                {
                    "status": "compatible",
                    "rule": "gpu.length_mm <= case.gpu_max_length_mm",
                    "values": [length, maximum],
                    "message": f"No critério de comprimento nominal, {length} mm ≤ {maximum} mm. "
                    + case.get(
                        "clearance_note", "Confirme radiadores e obstáculos internos."
                    ),
                }
            )
        else:
            checks.append(
                {
                    "status": "incompatible",
                    "rule": "gpu.length_mm <= case.gpu_max_length_mm",
                    "values": [length, maximum],
                    "message": f"GPU de {length} mm excede limite de {maximum} mm.",
                }
            )
    if not checks:
        checks.append(
            {
                "status": "insufficient",
                "rule": "requires_related_parts",
                "values": [],
                "message": "Falta selecionar uma peça relacionada para verificar compatibilidade.",
            }
        )
    # Dados sem confirmação não sustentam uma conclusão definitiva.
    if any(p.get("verification") == "source_to_recheck" for p in parts):
        for result in checks:
            if result["status"] != "insufficient":
                result["status"] = "insufficient"
                result[
                    "message"
                ] += " Esta comparação depende de dados ainda não verificados na fonte oficial."
    if checks and all(c["status"] == "compatible" for c in checks):
        checks.append(
            {
                "status": "insufficient",
                "rule": "additional_checks_required",
                "values": [],
                "message": "As regras disponíveis passaram, mas BIOS, alimentação e outras condições aplicáveis ainda não foram verificadas.",
            }
        )
    overall = (
        "incompatible"
        if any(c["status"] == "incompatible" for c in checks)
        else (
            "insufficient"
            if any(c["status"] == "insufficient" for c in checks)
            else "compatible"
        )
    )
    return {"status": overall, "checks": checks}


def montagens_exaustivas(domains, budget=float("inf")):
    """Enumera combinações pequenas para conferir o resultado da DFS."""
    from itertools import product

    return [
        list(x)
        for x in product(*domains)
        if verificar_compatibilidade(list(x))["status"] != "incompatible"
        and (
            budget == float("inf")
            or (
                all(p.get("price_brl") is not None for p in x)
                and sum(p["price_brl"] for p in x) <= budget
            )
        )
    ]


def buscar_montagens(domains, budget=float("inf")):
    """Percorre domínios em profundidade e registra visitas e podas."""
    visited, pruned, solutions = [], [], []

    def buscar_em_profundidade(index, chosen, spent):
        visited.append([p["id"] for p in chosen])
        if spent > budget:
            pruned.append(
                {"chosen": [p["id"] for p in chosen], "why": "orçamento excedido"}
            )
            return
        result = verificar_compatibilidade(chosen)
        if result["status"] == "incompatible":
            pruned.append(
                {
                    "chosen": [p["id"] for p in chosen],
                    "why": next(
                        c["message"]
                        for c in result["checks"]
                        if c["status"] == "incompatible"
                    ),
                }
            )
            return
        if index == len(domains):
            solutions.append(chosen[:])
            return
        for candidato in domains[index]:
            if candidato.get("price_brl") is None and budget != float("inf"):
                pruned.append(
                    {
                        "chosen": [p["id"] for p in chosen] + [candidato["id"]],
                        "why": "preço desconhecido: orçamento não verificável",
                    }
                )
                continue
            buscar_em_profundidade(
                index + 1,
                chosen + [candidato],
                spent + (candidato.get("price_brl") or 0),
            )

    buscar_em_profundidade(0, [], 0)
    return {"solutions": solutions, "visited": visited, "pruned": pruned}
