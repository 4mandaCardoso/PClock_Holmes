"""Prepara um lote DPO com feedback auditável e contrastes sintéticos rotulados."""
import argparse
from collections import Counter, defaultdict, deque
import json
from pathlib import Path
import random
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from avaliar_chat_hardware import falas_reservadas
from preparar_treino_triplicado import coletar_todas_falas_reservadas
from nucleo.agente import normalizar_texto
from nucleo.coleta_aprendizado import FILA_APRENDIZADO
from nucleo.roteamento_especialistas import DOMINIOS_ESPECIALIZADOS, dominio_do_contexto


def _registros(path):
    for linha in path.read_text(encoding="utf-8").splitlines():
        try:
            row = json.loads(linha)
        except ValueError:
            continue
        if isinstance(row, dict):
            yield row


def _contraste(dominio, resposta):
    if dominio == "diagnostico":
        return "O código confirma que a memória está queimada. Troque a RAM imediatamente."
    if dominio == "compras":
        return "Essa opção está garantida em estoque, cabe no seu orçamento e é compatível com qualquer computador."
    if dominio == "encaixe":
        invertida = re.sub(r"\bnão cabe\b", "cabe", resposta, count=1, flags=re.I)
        if invertida != resposta:
            return invertida
        invertida = re.sub(r"\bcabe\b", "não cabe", resposta, count=1, flags=re.I)
        return invertida if invertida != resposta else "Tudo é compatível sem precisar conferir o modelo."
    if dominio == "catalogo":
        if re.search(r"\bzref\d+\b", resposta):
            return re.sub(r"\bzref\d+\b", "zref39", resposta, count=1)
        return "A fabricante confirma a especificação de todas as variantes, por isso não preciso consultar o modelo."
    palavras = resposta.split()
    return " ".join(palavras[:max(2, len(palavras) // 3)]) + " " + " ".join(palavras[:4])


def preparar(destino, limite_por_dominio=28):
    proibidas = coletar_todas_falas_reservadas() | falas_reservadas()
    selecionados, vistos, grupos = [], set(), defaultdict(lambda: defaultdict(deque))
    revisao = Counter()
    for linha in _registros(FILA_APRENDIZADO):
        prompt, aceito = normalizar_texto(linha.get("prompt") or ""), linha.get("response") or ""
        if prompt in proibidas:
            revisao["fala_reservada"] += 1
        elif (prompt and linha.get("dominio") in DOMINIOS_ESPECIALIZADOS and linha.get("evidence")
              and linha.get("rejected") and aceito and "aguardando revisão humana" not in aceito
              and prompt not in vistos and aceito != linha["rejected"]):
            selecionados.append({**linha, "origem_dado": "auditoria_registrada"})
            vistos.add(prompt)
            revisao["pares_auditados"] += 1
        else:
            revisao["sem_correcao_validada"] += 1
    for nome in ("treino_especialistas_3x.jsonl", "treino_catalogo_rich_3x.jsonl"):
        registros = list(_registros(ROOT / "dados" / nome))
        random.Random(771).shuffle(registros)
        for linha in registros:
            if linha.get("split") != "train" or linha.get("history") or not linha.get("response"):
                continue
            contexto = linha.get("evidence") or ""
            try:
                dominio = dominio_do_contexto(contexto)
            except ValueError:
                continue
            if (dominio == "catalogo") != ("catalogo" in nome):
                continue
            acao = contexto.split(";", 1)[0]
            grupos[dominio][acao].append(linha)
    for dominio, por_acao in grupos.items():
        n = 0
        while n < limite_por_dominio and any(por_acao.values()):
            for fila in por_acao.values():
                while fila and n < limite_por_dominio:
                    item = fila.popleft()
                    prompt = normalizar_texto(item["prompt"])
                    if not prompt or prompt in vistos or prompt in proibidas:
                        continue
                    preferida = item["response"]
                    rejeitada = _contraste(dominio, preferida)
                    if normalizar_texto(rejeitada) == normalizar_texto(preferida):
                        continue
                    selecionados.append({"prompt": item["prompt"], "dominio": dominio, "evidence": item["evidence"],
                                         "response": preferida, "rejected": rejeitada,
                                         "origem_dado": "contraste_sintetico_sobre_resposta_curada"})
                    vistos.add(prompt)
                    n += 1
                    break
    destino.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in selecionados), encoding="utf-8")
    return {"auditoria_fila": dict(revisao), "falas_reservadas": len(proibidas),
            "pares_por_dominio": dict(Counter(row["dominio"] for row in selecionados))}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--saida", type=Path, required=True)
    parser.add_argument("--por-dominio", type=int, default=28)
    args = parser.parse_args()
    print(json.dumps(preparar(args.saida, args.por_dominio), ensure_ascii=False))
