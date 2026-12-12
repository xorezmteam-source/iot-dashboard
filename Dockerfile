FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py mqtt_client.py ./
COPY templates ./templates

ENV MQTT_HOST=192.168.232.253
ENV MQTT_PORT=1883
ENV PORT=5000

EXPOSE 5000

CMD ["python", "app.py"]
