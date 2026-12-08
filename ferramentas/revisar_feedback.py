"""Lista avaliações negativas pendentes e registra correções com evidência."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nucleo.coleta_aprendizado import FILA_APRENDIZADO
from nucleo.roteamento_especialistas import DOMINIOS_ESPECIALIZADOS


def pendentes(fila):
    registros = {}
    revisados = set()
    if not fila.exists():
        return registros
    for numero, texto in enumerate(fila.read_text(encoding="utf-8-sig").splitlines(), 1):
        try:
            row = json.loads(texto)
        except ValueError:
            continue
        if not isinstance(row, dict):
            continue
        if "aguardando revisão humana" in str(row.get("response", "")) and row.get("prompt") and row.get("rejected"):
            registros[numero] = row
        if row.get("reviewed_line"):
            revisados.add(row["reviewed_line"])
    return {n: row for n, row in registros.items() if n not in revisados}


def aprovar(fila, numero, resposta, evidencia, dominio):
    registro = pendentes(fila).get(numero)
    if not registro or not resposta.strip() or not evidencia.strip() or registro["rejected"] == resposta.strip():
        raise ValueError("A aprovação exige uma pendência, uma correção diferente e evidência.")
    revisado = {
        **registro, "dominio": dominio or registro["dominio"], "reviewed_line": numero,
        "response": resposta.strip(), "evidence": evidencia.strip(), "motivo": "feedback_revisado",
        "origem_dado": "feedback_com_correcao_revisada",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    with fila.open("a", encoding="utf-8") as destino:
        destino.write(json.dumps(revisado, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--fila", type=Path, default=FILA_APRENDIZADO)
    parser.add_argument("--aprovar", type=int)
    parser.add_argument("--resposta")
    parser.add_argument("--evidencia")
    parser.add_argument("--dominio", choices=DOMINIOS_ESPECIALIZADOS)
    args = parser.parse_args()
    if args.aprovar:
        if not args.resposta or not args.evidencia:
            parser.error("--aprovar exige --resposta e --evidencia.")
        aprovar(args.fila, args.aprovar, args.resposta, args.evidencia, args.dominio)
        print("Correção incluída no próximo lote de treino.")
    else:
        print(json.dumps(pendentes(args.fila), ensure_ascii=False, indent=2))
