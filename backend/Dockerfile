FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# Un processus compromis ne doit pas être root dans le conteneur.
RUN useradd --create-home --uid 10001 app
USER app
# Un seul worker : les compteurs de débit et le rythme des embeddings vivent en mémoire.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--proxy-headers"]
