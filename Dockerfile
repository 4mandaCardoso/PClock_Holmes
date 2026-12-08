# Dockerfile pronto para Hugging Face Spaces (porta 7860) e Docker local
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOST=0.0.0.0 \
    PORT=7860 \
    PCLOCK_NEURAL=1

# Instala Tesseract OCR (português + inglês) para leitura de imagens no Linux
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr \
    tesseract-ocr-por \
    && rm -rf /var/lib/apt/lists/*

# Usuário não-root (UID 1000) exigido pelo Hugging Face Spaces
RUN useradd -m -u 1000 user
WORKDIR /app

# Instala PyTorch CPU leve + dependências do projeto
COPY requisitos.txt /app/requisitos.txt
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu && \
    pip install --no-cache-dir -r requisitos.txt

# Copia o projeto completo (incluindo os modelos treinados em artefatos/pesos_publicados e nucleo/)
COPY --chown=user:user . /app

RUN mkdir -p /app/dados && chown -R user:user /app
USER user

EXPOSE 7860

CMD ["python", "servidor.py"]
