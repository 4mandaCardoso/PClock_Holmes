# PClock Holmes — Execução Local

## 1. Preparar o ambiente (primeira vez)

Abra o PowerShell dentro da pasta do projeto e execute:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requisitos.txt
```

> Para aceleração em placa NVIDIA (CUDA), instale o PyTorch compatível com sua GPU conforme [pytorch.org](https://pytorch.org/get-started/locally/). Sem GPU dedicada, o conjunto neural funciona automaticamente em CPU.

## 2. Iniciar o servidor local

Antes de iniciar, feche qualquer terminal antigo que ainda esteja ocupando a porta `5000`. Depois execute:

```powershell
.\.venv\Scripts\python.exe servidor.py
```

Você verá apenas mensagens em português no terminal:

```text
PClock Holmes iniciado em http://127.0.0.1:5000
Conjunto neural: ativo (cuda, 5 especialistas)
Pressione Ctrl+C para encerrar o servidor local.
```

Abra **http://127.0.0.1:5000** no navegador (ou faça `Ctrl+F5` para limpar cache antigo).

- Para conferir o estado dos especialistas neurais: acesse **http://127.0.0.1:5000/api/status**.
- Para diagnosticar a GPU: `.\.venv\Scripts\python.exe ferramentas\diagnosticar_gpu.py`.
- Para rodar todos os testes automatizados: `.\.venv\Scripts\python.exe -m pytest -q`.
- Cada conversa mantém seu próprio histórico e carrinho em `dados/pclock_holmes.sqlite3`.
