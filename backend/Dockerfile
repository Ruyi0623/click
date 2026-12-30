FROM python:3.12-slim

WORKDIR /app

# 替换 Debian 软件源为清华镜像（加速国内下载）
RUN sed -i 's|deb.debian.org|mirrors.tuna.tsinghua.edu.cn|g' /etc/apt/sources.list.d/debian.sources

# 安装系统依赖
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    default-libmysqlclient-dev \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple

COPY . .

# 非 root 运行。注意：已有 upload_data 卷若为 root 所有，
# 升级前需在服务器上 chown 卷内文件给 appuser（uid 10001），否则上传会失败。
RUN groupadd -g 10001 appuser \
    && useradd -u 10001 -g appuser -d /app -s /usr/sbin/nologin appuser \
    && mkdir -p uploads \
    && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --retries=5 --start-period=20s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/health', timeout=3)"

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
