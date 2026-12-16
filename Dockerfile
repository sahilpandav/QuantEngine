FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY pyproject.toml README.md constraints.txt ./
COPY backend/ backend/
COPY quantengine/ quantengine/
COPY examples/sample_prices.csv examples/
RUN pip install --no-cache-dir -c constraints.txt ".[api]" && pip check
RUN useradd --create-home --uid 10001 researcher
USER researcher
EXPOSE 8000
HEALTHCHECK --interval=5s --timeout=4s --start-period=30s --retries=5 CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=3)"]
CMD ["python", "-m", "uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
