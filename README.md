# Real-Time IoT Monitoring Dashboard (RAG Agent + Flask + MQTT + Jenkins CI/CD)

## Project Files
- `agent.py` — RAG-enabled AI coding agent (Ollama `nomic-embed-text` + `qwen2.5-coder:3b` + Aider)
- `inspect_mqtt.py` — Task 1 MQTT broker & topic schema inspector
- `mqtt_client.py` — Thread-safe `SensorStore` and auto-reconnecting Paho-MQTT client
- `app.py` — Flask web server (`/`, `/api/sensors`, `/api/health`)
- `templates/index.html` — Auto-updating real-time IoT dashboard UI
- `test_app.py` — Offline Pytest unit test suite
- `mock_arduino_publisher.py` — Local Arduino MQTT simulator for offline demos
- `Dockerfile`, `requirements.txt`, `Jenkinsfile` — Container & CI/CD configuration

## Quick Commands (WSL `Ubuntu-26.04`)

### 1. Inspect MQTT Broker (Task 1)
University broker:
```bash
/home/xorezm/aider-ai/.venv/bin/python inspect_mqtt.py --host 192.168.232.253 --port 1883 --duration 10
```
Local Mosquitto test broker:
```bash
/home/xorezm/aider-ai/.venv/bin/python mock_arduino_publisher.py --host 127.0.0.1 --count 10
/home/xorezm/aider-ai/.venv/bin/python inspect_mqtt.py --host 127.0.0.1 --port 1883 --duration 5
```

### 2. Rebuild RAG Index & Run Coding Agent (Task 2 & 3)
```bash
/home/xorezm/aider-ai/.venv/bin/python agent.py --index
/home/xorezm/aider-ai/.venv/bin/python agent.py
```

### 3. Run Automated Tests (Task 5)
```bash
/home/xorezm/aider-ai/.venv/bin/pytest -v
```

### 4. Run Dashboard in Docker (Task 6)
Against campus Arduino broker:
```bash
docker build -t iot-monitoring-dashboard:latest .
docker rm -f iot-monitoring-dashboard || true
docker run -d --name iot-monitoring-dashboard -p 5000:5000 -e MQTT_HOST=192.168.232.253 -e MQTT_PORT=1883 iot-monitoring-dashboard:latest
```
Against local Mosquitto broker on the same machine:
```bash
docker run -d --name iot-monitoring-dashboard -p 5000:5000 -e MQTT_HOST=host.docker.internal -e MQTT_PORT=1883 iot-monitoring-dashboard:latest
```
Open `http://localhost:5000` in your browser.
