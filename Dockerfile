FROM python:3.12-slim AS builder

WORKDIR /build
COPY scripts/compile_zh_db.py /build/scripts/compile_zh_db.py
COPY app/t2s_map.json /build/app/t2s_map.json
COPY data/zh_seed_*.jsonl.gz data/char_meta_seed.jsonl.gz data/stroke_seed.jsonl.gz /build/data/

RUN python /build/scripts/compile_zh_db.py \
    --seed-dir /build/data \
    --out /build/hanyu_dict.db \
    --t2s /build/app/t2s_map.json

FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=3000

COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY --from=builder /build/hanyu_dict.db /app/data/hanyu_dict.db
COPY main.py Procfile .python-version .env.example README.md /app/
COPY app/ /app/app/
COPY public/ /app/public/
COPY data/starter_hancards.json /app/data/starter_hancards.json

EXPOSE 3000
CMD ["python", "main.py"]
