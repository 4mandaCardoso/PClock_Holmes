"""Motor Ollama local (NLU estruturado + redação natural auditada sobre evidências verificadas).

Mantém os algoritmos simbólicos e neurais próprios do PClock Holmes como fonte de verdade:
- CSP/compatibilidade, catálogo oficial (42 itens / 22 GPUs), busca real em lojas,
  calculadora de Watts/gargalo, BM25, CNN de visão e auditoria de URLs/segurança.
- O Ollama atua em duas frentes quando disponível em 127.0.0.1:11434:
  1) Interpretar pedidos livres em português para JSON validado (NLU);
  2) Redigir respostas naturais e contextuais usando exclusivamente os fatos das ferramentas.
"""

from __future__ import annotations

import json
import os
import re
import sys
from threading import Lock, Thread
from time import monotonic
from urllib.request import Request, urlopen

from .agente import GPU_RECENTE, TERMO_DE_PRODUTO, extrair_criterio_e_marca, normalizar_texto
from .interpretador_estruturado import ACOES_PERMITIDAS, _extrair_objeto_json, validar_e_converter_json
from .projetos_carrinho import MODOS_PROJETO
from .metricas import informar_ollama, medir
from .varejo import links_de_busca_das_lojas

URL_RE = re.compile(r'https?://[^\s)\]>]+', re.IGNORECASE)
PROMPT_INTERPRETACAO = (
    'Classifique pedidos sobre computadores, periféricos e eletrônica. Use o contexto para completar pedidos curtos. '
    'Eletrodomésticos ou assuntos alheios usam out_of_domain. Retorne JSON com acao e só os campos aplicáveis. '
    'Ações: ' + ', '.join(sorted(ACOES_PERMITIDAS)) + '. '
    'categoria usa gpu, cpu, ram, ssd, psu, motherboard e outros códigos em inglês. '
    'Campos opcionais: categoria, criterio (desempenho, custo_beneficio, preco), marca, termo, '
    'orcamento_brl, uso, resolucao, inclui_monitor, sintoma (hazard, power, no_video, post, thermal). '
    'Em dúvida use {"acao":"clarify"}.'
)
PREFERENCIA_MODELOS = (
    'qwen3.5:4b-q4_K_M', 'qwen3.5:4b', 'qwen2.5:7b', 'qwen2.5:3b', 'llama3.2:3b', 'gemma3:4b', 'llama3.1', 'mistral', 'gemma3:1b',
)

PROMPT_REDACAO = (
    'Você é o PClock Holmes, assistente local especialista em hardware da Amanda Cardoso Lopes (UESC). '
    'Responda em português do Brasil natural, claro, prestativo e objetivo, mantendo o contexto da conversa.\n'
    'REGRAS INVIOLÁVEIS:\n'
    '1. Baseie-se APENAS nos fatos verificados, itens do carrinho e dados das ferramentas fornecidos abaixo.\n'
    '2. NUNCA invente preços, especificações técnicas, medidas em mm ou URLs que não estejam nos dados.\n'
    '3. Se houver uma URL oficial nos dados verificados, preserve-a exatamente como fornecida.\n'
    '4. Se houver alerta de risco elétrico/fumaça/bateria inchada, instrua a interromper o uso e desconectar.\n'
    '5. Não repita perguntas que o usuário já respondeu no histórico ou estado.\n'
    '6. Não mencione "dados verificados", "prompt", "JSON" ou "ferramentas internas"; fale naturalmente como um especialista.'
)


class MotorOllamaLocal:
    """Detecta e opera o servidor Ollama local sem bloquear o Modo Próprio (74/74)."""

    def __init__(self, base_url: str | None = None, modelo: str | None = None):
        self.base_url = (base_url or os.environ.get('PCLOCK_OLLAMA_URL') or 'http://127.0.0.1:11434').rstrip('/')
        self.modo_config = os.environ.get('PCLOCK_MODO', 'auto').strip().lower()
        self.modelo_forcado = modelo or os.environ.get('PCLOCK_OLLAMA_MODEL', '').strip() or None
        self.disponivel = False
        self.modelo: str | None = None
        self.modelos_instalados: list[str] = []
        self.motivo_inativo: str | None = None
        self._warmup_lock = Lock()
        self._ultimo_warmup = float("-inf")

        em_pytest = bool(os.environ.get('PYTEST_CURRENT_TEST') or 'pytest' in sys.modules)
        if self.modo_config == 'proprio':
            self.motivo_inativo = 'Desativado por PCLOCK_MODO=proprio.'
            return
        if em_pytest and os.environ.get('PCLOCK_OLLAMA_PERMITIR_PYTEST') != '1':
            self.motivo_inativo = 'Desativado automaticamente durante pytest.'
            return
        self.detectar()

    def detectar(self) -> bool:
        try:
            req = Request(f'{self.base_url}/api/tags', headers={'Accept': 'application/json'})
            with urlopen(req, timeout=1.5) as resp:
                dados = json.loads(resp.read(65536).decode('utf-8'))
            nomes = [m.get('name', '') for m in dados.get('models', []) if m.get('name')]
            self.modelos_instalados = nomes
            if not nomes:
                self.disponivel = False
                self.motivo_inativo = 'Ollama ativo, mas nenhum modelo baixado.'
                return False
            if self.modelo_forcado:
                for nome in nomes:
                    if nome.casefold() == self.modelo_forcado.casefold():
                        self.modelo = nome
                        break
                else:
                    self.disponivel = False
                    self.modelo = None
                    self.motivo_inativo = f'Modelo configurado ausente no Ollama: {self.modelo_forcado}.'
                    return False
            else:
                escolhido = next((n for pref in PREFERENCIA_MODELOS for n in nomes
                                  if n.casefold() == pref.casefold()), None)
                self.modelo = escolhido or nomes[0]
            self.disponivel = True
            self.motivo_inativo = None
            return True
        except Exception:
            self.disponivel = False
            self.modelo = None
            self.motivo_inativo = 'Servidor Ollama não encontrado em 127.0.0.1:11434.'
            return False

    def status(self) -> dict:
        return {
            'ollama_ativo': self.disponivel,
            'ollama_modelo': self.modelo,
            'ollama_modelos_instalados': self.modelos_instalados,
            'ollama_motivo_inativo': self.motivo_inativo,
            'modo_configurado': self.modo_config,
        }

    def precarregar(self):
        if not self.disponivel or not self.modelo:
            return False
        payload = {"model": self.modelo, "messages": [], "stream": False, "keep_alive": "15m",
                   "options": {"num_ctx": 1536}}
        req = Request(f"{self.base_url}/api/chat", data=json.dumps(payload).encode("utf-8"),
                      headers={"Content-Type": "application/json"})
        try:
            with urlopen(req, timeout=20) as resp:
                return json.loads(resp.read(65536)).get("done") is True
        except (OSError, ValueError, TypeError):
            return False

    def aquecer_em_fundo(self):
        if not self.disponivel:
            return
        with self._warmup_lock:
            agora = monotonic()
            if agora - self._ultimo_warmup < 30:
                return
            self._ultimo_warmup = agora
        Thread(target=self.precarregar, name="pclock-ollama-warmup", daemon=True).start()

    @medir("inferencia")
    def _chat(self, messages: list[dict], temperature: float = 0.2, num_predict: int = 220, timeout: float = 45.0,
              estruturado=False) -> str | None:
        if not self.disponivel or not self.modelo:
            return None
        corpo = json.dumps({
            'model': self.modelo,
            'stream': False,
            'keep_alive': '15m',
            'messages': messages,
            'options': {
                'temperature': temperature,
                'num_predict': num_predict,
                **({'num_ctx': 1536} if estruturado else {}),
            },
            **({'format': 'json'} if estruturado else {}),
            **({'think': False} if estruturado and self.modelo.casefold().startswith('qwen3.5:') else {}),
        }).encode('utf-8')
        try:
            req = Request(
                f'{self.base_url}/api/chat',
                data=corpo,
                headers={'Content-Type': 'application/json'},
                method='POST',
            )
            with urlopen(req, timeout=timeout) as resp:
                payload = json.loads(resp.read(131072).decode('utf-8'))
            informar_ollama(self.modelo, payload.get("load_duration"))
            return str((payload.get('message') or {}).get('content') or '').strip() or None
        except (OSError, ValueError, TypeError):
            if estruturado:
                self.aquecer_em_fundo()
            return None

    def interpretar_pedido(self, texto: str, estado: dict) -> dict | None:
        """Usa o Ollama exclusivamente para traduzir português livre em JSON estruturado validado."""
        if not self.disponivel or not texto or len(texto.strip()) < 4:
            return None
        resumo_estado = {
            'topic': estado.get('topic'),
            'cart_mode': estado.get('cart_mode'),
            'budget_brl': estado.get('budget_brl'),
            'planning': bool(estado.get('planning')),
            'qtd_itens_carrinho': len(estado.get('cart', [])),
            'ultima_consulta': estado.get('shopping_context'),
            'pedidos_anteriores': [str(msg.get('text', ''))[:220] for msg in estado.get('messages', [])[-6:]
                                   if msg.get('role') == 'user'][-2:],
        }
        bruto = self._chat(
            [
                {'role': 'system', 'content': PROMPT_INTERPRETACAO},
                {'role': 'user', 'content': f'Estado atual: {json.dumps(resumo_estado, ensure_ascii=False)}\nPedido: {texto}'},
            ],
            temperature=0.0,
            num_predict=72,
            timeout=4.0,
            estruturado=True,
        )
        obj = _extrair_objeto_json(bruto or '')
        acao = validar_e_converter_json(obj) if obj else None
        if not acao:
            return None
        plain = normalizar_texto(texto)
        if acao["name"] in ("suggest_gpu", "suggest_category"):
            criterio, marca = extrair_criterio_e_marca(plain)
            if criterio != "preco" or re.search(r"\b(?:mais barat[oa]|menor preco|mais em conta)\b", plain):
                acao["criterio"] = criterio
            if acao["name"] == "suggest_gpu" and GPU_RECENTE.search(plain):
                acao["criterio"] = "recencia"
            if marca:
                acao["marca"] = marca
        if acao["name"] == "search_retail":
            geracao = re.search(r"\bddr\s*([345])\b", plain)
            if geracao and acao["category"] == "ram":
                acao["generation"] = "DDR" + geracao[1]
            modelo = TERMO_DE_PRODUTO.search(plain)
            if modelo:
                acao["term"] = modelo[0]
            acao["retail_links"] = links_de_busca_das_lojas(
                acao["category"], acao["generation"], (), acao.get("term")
            )
        return acao

    def redigir_resposta(
        self,
        *,
        texto_usuario: str,
        acao: dict,
        resposta_verificada: str,
        estado: dict,
        itens_carrinho: list[dict],
        alertas_carrinho: list[dict],
        energia: dict | None,
        cartoes_loja: list[dict],
    ) -> str | None:
        """Redige uma resposta natural baseada nos fatos verificados e passa pela auditoria de fidelidade."""
        if not self.disponivel:
            return None
        nome_acao = acao.get('name', '')
        # Ações factuais exatas, matemáticas, de compatibilidade CSP e risco elétrico
        # preservam os algoritmos verificáveis e os especialistas próprios (74/74).
        if nome_acao in (
            'add_cart', 'compatibility', 'compare_gpu_clearance', 'catalog_facts',
            'compare_catalog', 'diagnose_error', 'inspect_cart', 'top_catalog_answer',
            'image_out_of_scope', 'image_error_unreadable', 'image_partial_hardware_label',
        ):
            return None
        if nome_acao == 'diagnose_symptom' and acao.get('kind') == 'hazard':
            return None

        mensagens: list[dict] = [{'role': 'system', 'content': PROMPT_REDACAO}]
        # Inclui os últimos 6 turnos da conversa para contexto real contínuo
        for msg in (estado.get('messages') or [])[-6:]:
            papel = 'user' if msg.get('role') == 'user' else 'assistant'
            conteudo = str(msg.get('text', '')).strip()
            if conteudo:
                mensagens.append({'role': papel, 'content': conteudo[:500]})

        bloco_dados = [f'Ação executada: {nome_acao}']
        if estado.get('cart_mode') in MODOS_PROJETO:
            bloco_dados.append(f'Objetivo do carrinho ativo: {MODOS_PROJETO[estado["cart_mode"]]}')
        if itens_carrinho:
            resumo_c = ', '.join(
                f"{p['model']}" + (f" (R$ {p['price_brl']})" if p.get('price_brl') else '')
                for p in itens_carrinho[:6]
            )
            bloco_dados.append(f'Itens no carrinho: {resumo_c}')
        if alertas_carrinho:
            bloco_dados.append('Alertas de compatibilidade no carrinho: ' + '; '.join(a['mensagem'] for a in alertas_carrinho))
        if energia:
            bloco_dados.append(f'Energia/gargalo: {energia["nota_energia"]}' + (f' {energia["gargalo"]}' if energia.get('gargalo') else ''))
        if cartoes_loja:
            top_ofertas = '; '.join(
                f"{o['merchant']}: {o['model'][:60]} por R$ {o['price_brl']}"
                for o in cartoes_loja[:5]
            )
            bloco_dados.append(f'Ofertas reais consultadas agora (já exibidas em cartões com foto abaixo): {top_ofertas}')
        bloco_dados.append(f'Fatos e orientação verificada pelas ferramentas:\n{resposta_verificada}')

        mensagens.append({
            'role': 'user',
            'content': (
                f'Mensagem atual do usuário: {texto_usuario}\n\n'
                + '\n'.join(bloco_dados)
                + '\n\nRedija a resposta final para o usuário em português natural, concisa e útil, '
                  'mantendo todos os fatos, alertas e URLs oficiais acima.'
            ),
        })

        gerada = self._chat(mensagens, temperature=0.35, num_predict=240, timeout=45.0)
        if not gerada:
            return None
        return auditar_saida_ollama(gerada, resposta_verificada, acao, estado)


def auditar_saida_ollama(gerada: str, resposta_verificada: str, acao: dict, estado: dict) -> str | None:
    """Garante que o Ollama não inventou URLs, não quebrou segurança e preservou fatos críticos."""
    if not gerada or len(gerada.strip()) < 15:
        return None
    limpa = gerada.strip()
    plain = normalizar_texto(limpa)
    urls_base = {u.rstrip('.,;:') for u in URL_RE.findall(resposta_verificada)}
    urls_geradas = {u.rstrip('.,;:') for u in URL_RE.findall(limpa)}
    # Proíbe qualquer URL inventada que não esteja nos fatos verificados
    if urls_geradas and not urls_geradas <= urls_base:
        return None
    # Se os fatos oficiais continham URLs e o Ollama omitiu, anexa a fonte oficial
    if urls_base and not urls_geradas:
        limpa = limpa + '\n\nFonte: ' + ' '.join(sorted(urls_base))
    nome = acao.get('name', '')
    if nome == 'diagnose_symptom' and acao.get('kind') == 'hazard':
        if not re.search(r'\b(?:interrompa|pare|desconecte|desligue)\b', plain):
            return None
        if re.search(r'\b(?:pode ligar|continue usando|volte a carregar)\b', plain):
            return None
    if nome == 'compare_gpu_clearance':
        nao_cabe_base = 'não cabe' in resposta_verificada.lower()
        nao_cabe_out = bool(re.search(r'\b(?:nao cabe|excede|excedem|nao entra|ultrapassa)\b', plain))
        if nao_cabe_base != nao_cabe_out:
            return None
    if nome == 'describe_goal' and 'includes_monitor' in estado:
        if re.search(r'inclui o monitor ou|so para o pc\?', plain):
            return None
    return limpa
