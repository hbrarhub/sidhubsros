FROM python:3.12-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends fonts-crosextra-carlito && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV FLASK_APP=app.app:app
ENV PYTHONUNBUFFERED=1
CMD ["bash","-lc","flask init-db && gunicorn -w 2 -b 0.0.0.0:8000 'app.app:app'"]
