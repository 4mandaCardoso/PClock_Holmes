import json, sqlite3
from datetime import datetime, timezone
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
        connection.execute(
            "CREATE TABLE IF NOT EXISTS web_knowledge (termo_norm TEXT PRIMARY KEY, titulo TEXT NOT NULL, resumo TEXT NOT NULL, url TEXT NOT NULL, idioma TEXT, saved_at TEXT DEFAULT CURRENT_TIMESTAMP)"
        )
        connection.execute(
            "CREATE TABLE IF NOT EXISTS retail_refresh (case_id TEXT, item_id TEXT, checked_at TEXT, "
            "payload TEXT NOT NULL, PRIMARY KEY(case_id, item_id))"
        )
        connection.execute("CREATE TABLE IF NOT EXISTS chat_latency (id INTEGER PRIMARY KEY, payload TEXT NOT NULL)")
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
            c.execute("DELETE FROM retail_refresh")
            qtd = c.execute("DELETE FROM conversation").rowcount
            c.execute("DELETE FROM feedback")
            return qtd
        lista = [str(i) for i in (ids or []) if i]
        if not lista:
            return 0
        placeholders = ",".join("?" for _ in lista)
        c.execute(f"DELETE FROM retail_refresh WHERE case_id IN ({placeholders})", lista)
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



def consultar_conhecimento_web(termo_norm, validade_segundos=7 * 86400):
    """Recupera um resumo técnico previamente salvo no banco local (funciona offline)."""
    chave = (termo_norm or "").strip().casefold()
    if not chave:
        return None
    with conectar_banco() as c:
        row = c.execute(
            "SELECT titulo, resumo, url, idioma, saved_at FROM web_knowledge "
            "WHERE termo_norm=? AND CAST(strftime('%s', saved_at) AS INTEGER) >= "
            "CAST(strftime('%s','now') AS INTEGER) - ?",
            (chave, validade_segundos),
        ).fetchone()
    if not row:
        return None
    return {
        "titulo": row[0],
        "resumo": row[1],
        "url": row[2],
        "idioma": row[3] or "pt",
        "consultado_em": datetime.fromisoformat(row[4]).replace(tzinfo=timezone.utc).isoformat(),
        "origem_cache": "banco_local",
    }


def salvar_conhecimento_web(termo_norm, titulo, resumo, url, idioma="pt"):
    """Salva conhecimento técnico relevante para hardware na tabela web_knowledge."""
    chave = (termo_norm or "").strip().casefold()
    if not chave or not titulo or not resumo or not url:
        return False
    with conectar_banco() as c:
        c.execute(
            "INSERT INTO web_knowledge(termo_norm, titulo, resumo, url, idioma) VALUES(?,?,?,?,?) "
            "ON CONFLICT(termo_norm) DO UPDATE SET titulo=excluded.titulo, resumo=excluded.resumo, url=excluded.url, idioma=excluded.idioma, saved_at=CURRENT_TIMESTAMP",
            (chave, str(titulo)[:180], str(resumo)[:1200], str(url)[:400], str(idioma or "pt")[:10]),
        )
    return True


def gravar_atualizacao_varejo(cid, resultados, inicio):
    """Atualiza o retrato comercial sem regravar a conversa ou o carrinho."""
    with conectar_banco() as c:
        c.executemany(
            "INSERT INTO retail_refresh(case_id,item_id,checked_at,payload) "
            "SELECT ?,?,?,? WHERE EXISTS (SELECT 1 FROM conversation WHERE id=?) "
            "ON CONFLICT(case_id,item_id) DO UPDATE SET checked_at=excluded.checked_at,payload=excluded.payload "
            "WHERE excluded.checked_at >= retail_refresh.checked_at",
            [(cid, item_id, inicio, json.dumps(dados), cid) for item_id, dados in resultados.items()],
        )


def ler_atualizacao_varejo(cid):
    with conectar_banco() as c:
        rows = c.execute("SELECT item_id,payload FROM retail_refresh WHERE case_id=?", (cid,)).fetchall()
    return {item_id: json.loads(payload) for item_id, payload in rows}


def registrar_latencia_chat(medicao):
    with conectar_banco() as c:
        c.execute("INSERT INTO chat_latency(payload) VALUES (?)", (json.dumps(medicao),))
        c.execute("DELETE FROM chat_latency WHERE id <= (SELECT max(id) - 2000 FROM chat_latency)")


def ler_latencias_chat():
    with conectar_banco() as c:
        return [json.loads(row[0]) for row in c.execute("SELECT payload FROM chat_latency ORDER BY id")]
