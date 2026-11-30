FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# les données et les logs vivent dans des volumes, pas dans l'image
VOLUME ["/app/data", "/app/logs", "/app/reports"]
ENTRYPOINT ["python", "src/run_pipeline.py"]
