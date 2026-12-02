# Multi-architecture container for Linux AMD64 and ARM64 (including many AWS Graviton VPSes)
FROM python:3.11-slim
WORKDIR /app

ARG XRAY_VERSION=26.11.9
ENV XRAY_LOCATION_ASSET=/usr/local/bin/xray
ENV PATH="/usr/local/bin/xray:${PATH}"
ENV PORT=8080
ENV DATA_DIR=/data

RUN apt-get update && apt-get install -y --no-install-recommends nginx wget unzip procps curl ca-certificates && \
    rm -rf /etc/nginx/sites-enabled/* /etc/nginx/conf.d/* && \
    mkdir -p /usr/local/bin/xray /run /var/log/nginx /data && \
    arch="$(dpkg --print-architecture)" && \
    case "$arch" in \
      amd64) xarch=64; xsha=b651f7e1d9966ee2c1b1ee1bf8b52c72771824d3065dce96bbc8bcc19ed95f82 ;; \
      arm64) xarch=arm64-v8a; xsha=64ed6858982a7f5eb85d88b811089063bd4f17561f4c8f44e0f1dc8e6f6430be ;; \
      *) echo "Unsupported CPU architecture: $arch"; exit 1 ;; \
    esac && \
    wget -q "https://github.com/XTLS/Xray-core/releases/download/v${XRAY_VERSION}/Xray-linux-${xarch}.zip" -O /tmp/xray.zip && \
    echo "$xsha  /tmp/xray.zip" | sha256sum -c - && \
    unzip -q /tmp/xray.zip -d /usr/local/bin/xray && \
    chmod +x /usr/local/bin/xray/xray && rm -f /tmp/xray.zip && \
    apt-get clean && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE 8080
VOLUME ["/data"]
CMD ["python", "entrypoint.py"]
