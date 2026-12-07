import json, sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "dados" / "pclock_holmes.sqlite3"


@contextmanager
def conectar_banco():
    """Cria tabelas, gerencia a transação e fecha a conexão mesmo em caso de erro."""
    with closing(sqlite3.connect(DB)) as connection, connection:
        connection.execute(
            "CREATE TABLE IF NOT EXISTS conversation (id TEXT PRIMARY KEY, state TEXT NOT NULL)"
        )
        connection.execute(
            "CREATE TABLE IF NOT EXISTS feedback (id INTEGER PRIMARY KEY, conversation_id TEXT, message TEXT, rating INTEGER, created_at TEXT DEFAULT CURRENT_TIMESTAMP)"
        )
        connection.execute(
            "CREATE TABLE IF NOT EXISTS price_history (id INTEGER PRIMARY KEY, item_id TEXT NOT NULL, merchant TEXT, model TEXT, price_brl REAL NOT NULL, observed_at TEXT DEFAULT CURRENT_TIMESTAMP)"
        )
        yield connection


def ler_estado(cid):
    """Recupera o estado do caso; um caso novo começa com carrinho vazio."""
    with conectar_banco() as c:
        row = c.execute("SELECT state FROM conversation WHERE id=?", (cid,)).fetchone()
        return json.loads(row[0]) if row else {"cart": [], "selected_id": None}


def salvar_estado(cid, state):
    """Grava o estado serializado para o ID específico da conversa."""
    with conectar_banco() as c:
        c.execute(
            "INSERT INTO conversation(id,state) VALUES(?,?) ON CONFLICT(id) DO UPDATE SET state=excluded.state",
            (cid, json.dumps(state)),
        )


def registrar_avaliacao(cid, message, rating):
    """Registra feedback para revisão, sem alterar pesos do modelo."""
    with conectar_banco() as c:
        c.execute(
            "INSERT INTO feedback(conversation_id,message,rating) VALUES(?,?,?)",
            (cid, message, rating),
        )



def excluir_conversas_em_massa(ids=None, todas=False):
    """Apaga múltiplas conversas selecionadas (ou todas) junto com seus feedbacks."""
    with conectar_banco() as c:
        if todas:
            qtd = c.execute("DELETE FROM conversation").rowcount
            c.execute("DELETE FROM feedback")
            return qtd
        lista = [str(i) for i in (ids or []) if i]
        if not lista:
            return 0
        placeholders = ",".join("?" for _ in lista)
        qtd = c.execute(f"DELETE FROM conversation WHERE id IN ({placeholders})", lista).rowcount
        c.execute(f"DELETE FROM feedback WHERE conversation_id IN ({placeholders})", lista)
        return qtd


def registrar_preco_observado(item_id, merchant, model, price_brl):
    """Salva o preço observado no SQLite e devolve a tendência em relação à leitura anterior."""
    try:
        valor = float(price_brl)
    except (TypeError, ValueError):
        return None
    with conectar_banco() as c:
        anterior_row = c.execute(
            "SELECT price_brl FROM price_history WHERE item_id=? ORDER BY id DESC LIMIT 1",
            (item_id,),
        ).fetchone()
        c.execute(
            "INSERT INTO price_history(item_id, merchant, model, price_brl) VALUES(?,?,?,?)",
            (item_id, str(merchant or ""), str(model or "")[:180], valor),
        )
        total = c.execute(
            "SELECT COUNT(*) FROM price_history WHERE item_id=?",
            (item_id,),
        ).fetchone()[0]
    if anterior_row is None:
        return {"observacoes": total, "anterior": None, "variacao_brl": 0.0, "direcao": "primeira"}
    anterior = float(anterior_row[0])
    diff = round(valor - anterior, 2)
    direcao = "caiu" if diff < -0.01 else ("subiu" if diff > 0.01 else "estavel")
    return {"observacoes": total, "anterior": anterior, "variacao_brl": diff, "direcao": direcao}


def consultar_historico_preco(item_id, limite=20):
    """Devolve as últimas leituras de preço registradas para um item."""
    with conectar_banco() as c:
        rows = c.execute(
            "SELECT merchant, model, price_brl, observed_at FROM price_history WHERE item_id=? ORDER BY id DESC LIMIT ?",
            (item_id, limite),
        ).fetchall()
    return [
        {"merchant": m, "model": mod, "price_brl": float(p), "observed_at": dt}
        for m, mod, p, dt in rows
    ]
