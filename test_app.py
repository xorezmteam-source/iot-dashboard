import json
import threading

from app import create_app
from mqtt_client import TOPICS, SensorStore


def test_all_five_topics_payload_processing():
    store = SensorStore(host="127.0.0.1", port=1883)
    samples = {
        "arduino/thermo": b'{"temperature": 24.6, "humidity": 48.0, "unit": "C"}',
        "arduino/distance": b'{"distance": 35.2, "unit": "cm"}',
        "arduino/knob": b'{"value": 512, "percent": 50.0}',
        "arduino/movement": b'{"detected": true, "count": 2}',
        "arduino/buttons": b'{"button": "BTN_1", "pressed": true}',
    }

    for topic in TOPICS:
        assert store.process_message(topic, samples[topic]) is True

    snap = store.snapshot()
    assert snap["stats"]["total_messages"] == 5
    assert snap["stats"]["malformed_messages"] == 0
    assert snap["topics"]["arduino/thermo"]["primary_value"] == 24.6
    assert snap["topics"]["arduino/distance"]["primary_value"] == 35.2
    assert snap["topics"]["arduino/knob"]["primary_value"] == 50.0
    assert snap["topics"]["arduino/movement"]["primary_value"] == "Motion Detected"
    assert snap["topics"]["arduino/buttons"]["primary_value"] == "BTN_1: pressed"


def test_sensor_history_and_thread_safety():
    store = SensorStore(history_limit=5)

    def worker(offset):
        for i in range(10):
            payload = json.dumps({"temperature": 20.0 + offset + i}).encode("utf-8")
            store.process_message("arduino/thermo", payload)

    threads = [threading.Thread(target=worker, args=(idx,)) for idx in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    snap = store.snapshot()
    assert snap["stats"]["total_messages"] == 40
    assert snap["topics"]["arduino/thermo"]["message_count"] == 40
    assert len(snap["topics"]["arduino/thermo"]["history"]) == 5


def test_invalid_and_malformed_messages():
    store = SensorStore()

    assert store.process_message("arduino/thermo", b"\xff\xfe\xfd") is False
    assert store.process_message("arduino/thermo", b"{not valid json") is False
    assert store.process_message("arduino/thermo", b"   ") is False
    assert store.process_message("arduino/thermo", b"[1, 2, 3]") is False
    assert store.process_message("arduino/thermo", b"{}") is False
    assert store.process_message("arduino/thermo", None) is False

    snap = store.snapshot()
    assert snap["stats"]["total_messages"] == 0
    assert snap["stats"]["malformed_messages"] == 6
    assert snap["topics"]["arduino/thermo"]["latest"] is None


def test_unsupported_mqtt_topic_is_ignored():
    store = SensorStore()
    assert store.process_message("arduino/unknown", b'{"value": 123}') is False

    snap = store.snapshot()
    assert snap["stats"]["unsupported_topics"] == 1
    assert snap["stats"]["total_messages"] == 0
    assert "arduino/unknown" not in snap["topics"]


def test_flask_app_availability_without_broker():
    flask_app = create_app(start_mqtt=False, host="127.0.0.1", port=1883)
    client = flask_app.test_client()

    res = client.get("/")
    assert res.status_code == 200
    assert b"Real-Time IoT Monitoring Dashboard" in res.data


def test_json_api_responses():
    flask_app = create_app(start_mqtt=False, host="192.168.232.253", port=1883)
    store = flask_app.config["SENSOR_STORE"]
    store.set_connection_status("connected")
    store.process_message("arduino/distance", b'{"distance": 18.4, "unit": "cm"}')

    client = flask_app.test_client()

    sensors_res = client.get("/api/sensors")
    assert sensors_res.status_code == 200
    payload = sensors_res.get_json()
    assert payload["connection"]["status"] == "connected"
    assert payload["connection"]["host"] == "192.168.232.253"
    assert set(payload["topics"].keys()) == set(TOPICS)
    assert payload["topics"]["arduino/distance"]["primary_value"] == 18.4

    health_res = client.get("/api/health")
    assert health_res.status_code == 200
    health = health_res.get_json()
    assert health["status"] == "ok"
    assert health["mqtt_status"] == "connected"
    assert health["total_messages"] == 1
