FROM python:3.11-slim

WORKDIR /app

# Install dependencies
RUN pip install --no-cache-dir fastapi uvicorn[standard]

# Copy app
COPY app.py .

# Health check
HEALTHCHECK --interval=10s --timeout=5s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:9102/health').read()"

# Run service
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "9102"]
