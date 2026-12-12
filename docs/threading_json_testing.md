# JSON Processing, Thread Safety, and Pytest Testing

## Thread-Safe Sensor Store
Because `paho-mqtt` `loop_start()` runs in a background daemon thread while Flask handles HTTP requests on worker threads, protect all shared dictionaries and deques with `threading.Lock`:

```python
import json
import threading
from collections import deque

class SensorStore:
    def __init__(self, topics, history_limit=30):
        self._lock = threading.Lock()
        self._topics = set(topics)
        self._latest = {t: None for t in topics}
        self._history = {t: deque(maxlen=history_limit) for t in topics}
```

## Defensive JSON Decoding
Always guard payload decoding:
1. Decode bytes as UTF-8 (`payload.decode("utf-8")`).
2. Parse with `json.loads(...)`.
3. Require a JSON object (`isinstance(parsed, dict)`) and verify topic membership.
4. Increment `malformed_count` or `ignored_count` on invalid inputs instead of raising unhandled exceptions.

## Automated Testing with Pytest (Offline)
Unit tests must not require a live MQTT broker or Arduino:
- Call `process_mqtt_message(topic, payload_bytes)` directly in tests for valid, invalid UTF-8, invalid JSON, non-dict JSON, and unsupported topics.
- Use `app.test_client()` to test `GET /` and `GET /api/sensors` responses.
- Optionally mock `paho.mqtt.client.Client` with `unittest.mock.MagicMock` to verify connection/subscription logic.
