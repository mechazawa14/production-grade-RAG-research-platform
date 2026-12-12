FROM python:3.14-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/app/model_cache \
    CUDA_VISIBLE_DEVICES=""

RUN apt-get update && apt-get install -y \
    libgomp1 \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements-docker.txt .

RUN pip install --upgrade pip

RUN pip install \
    --index-url https://download.pytorch.org/whl/cpu \
    torch==2.14.0+cpu

RUN pip install -r requirements-docker.txt \
    && pip check \
    && python -c "import torch; assert torch.version.cuda is None; print('CPU-only PyTorch:', torch.__version__)"

COPY . .

RUN mkdir -p /app/uploads /app/model_cache

EXPOSE 8000

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]