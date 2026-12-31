# Pinned base image: a floating tag makes builds non-reproducible and can
# change behaviour under you overnight.
FROM python:3.12.7-alpine3.20

# Run as a dedicated non-root user. If the app is compromised, the attacker
# gets an unprivileged account inside an already-isolated container.
RUN addgroup -S app && adduser -S app -G app

WORKDIR /app
COPY app.py ./

USER app
EXPOSE 8080
ENV PORT=8080 PYTHONUNBUFFERED=1

# The orchestrator (Compose/Kubernetes) uses this to tell "process running"
# apart from "actually answering requests".
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
  CMD python3 -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8080/health', timeout=2).status == 200 else 1)"

CMD ["python3", "app.py"]
