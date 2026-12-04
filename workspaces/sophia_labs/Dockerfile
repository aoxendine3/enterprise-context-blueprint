# Sophia-Labs in its own container: the app, the checkers and (by default) the natural voice.
#   docker compose up        # app + a private Ollama model server, then open http://localhost:8765
FROM python:3.12-slim

ARG WITH_VOICE=1
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 SOPHIA_DATA=/data

RUN useradd --create-home --uid 10001 sophia && mkdir -p /data && chown sophia /data
WORKDIR /app
COPY requirements.txt requirements-voice.txt ./
RUN pip install --no-cache-dir -r requirements.txt \
 && if [ "$WITH_VOICE" = "1" ]; then pip install --no-cache-dir -r requirements-voice.txt; fi
COPY sophia_labs ./sophia_labs

USER sophia
EXPOSE 8765
VOLUME ["/data"]
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8765/api/status', timeout=4)"
CMD ["python", "-m", "sophia_labs", "--host", "0.0.0.0", "--no-browser"]
