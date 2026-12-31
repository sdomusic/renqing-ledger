FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends tzdata \
    && ln -snf /usr/share/zoneinfo/Asia/Shanghai /etc/localtime \
    && echo "Asia/Shanghai" > /etc/timezone \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY server.py index.html ./
RUN mkdir -p /app/data

ENV TZ=Asia/Shanghai
ENV HOST=0.0.0.0
ENV PORT=8767
ENV DB_PATH=/app/data/renqing.db

EXPOSE 8767
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8767/healthz', timeout=3)" || exit 1
CMD ["python3", "server.py"]
