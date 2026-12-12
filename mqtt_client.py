import datetime
import json
import os
import threading
from collections import deque

import paho.mqtt.client as mqtt

DEFAULT_MQTT_HOST = os.getenv("MQTT_HOST", "192.168.232.253")
DEFAULT_MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))

TOPICS = (
    "arduino/thermo",
    "arduino/distance",
    "arduino/knob",
    "arduino/movement",
    "arduino/buttons",
)

TOPIC_META = {
    "arduino/thermo": {"title": "Thermometer & Humidity", "default_unit": "°C"},
    "arduino/distance": {"title": "Ultrasonic Distance", "default_unit": "cm"},
    "arduino/knob": {"title": "Rotary Knob", "default_unit": "%"},
    "arduino/movement": {"title": "Motion / Movement", "default_unit": ""},
    "arduino/buttons": {"title": "Push Buttons", "default_unit": ""},
}


def _utc_now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _extract_primary(topic: str, data: dict):
    """Extract a primary numeric/status value and display unit from a sensor dict."""
    if topic == "arduino/thermo":
        for key in ("temperature", "temp", "t", "celsius", "value"):
            if key in data:
                return data[key], data.get("unit", "°C")
    elif topic == "arduino/distance":
        for key in ("distance", "dist", "cm", "value"):
            if key in data:
                return data[key], data.get("unit", "cm")
    elif topic == "arduino/knob":
        for key in ("percent", "value", "knob", "angle", "raw"):
            if key in data:
                unit = data.get("unit", "%" if key == "percent" else "")
                return data[key], unit
    elif topic == "arduino/movement":
        for key in ("detected", "movement", "motion", "active", "state", "value"):
            if key in data:
                val = data[key]
                if isinstance(val, bool):
                    return ("Motion Detected" if val else "Clear"), ""
                return val, ""
    elif topic == "arduino/buttons":
        if "button" in data and "state" in data:
            return f"{data['button']}: {data['state']}", ""
        if "button" in data and "pressed" in data:
            state = "pressed" if data["pressed"] else "released"
            return f"{data['button']}: {state}", ""
        for key in ("state", "pressed", "button", "value"):
            if key in data:
                return data[key], ""

    for key, val in data.items():
        if key != "unit":
            return val, data.get("unit", TOPIC_META.get(topic, {}).get("default_unit", ""))
    return None, ""


class SensorStore:
    """Thread-safe store for Arduino MQTT sensor telemetry and broker status."""

    def __init__(self, host: str = DEFAULT_MQTT_HOST, port: int = DEFAULT_MQTT_PORT, history_limit: int = 30):
        self._lock = threading.Lock()
        self._topics = set(TOPICS)
        self._history_limit = history_limit

        self._connection = {
            "status": "disconnected",
            "host": host,
            "port": port,
            "last_error": None,
            "last_connected_at": None,
            "reconnect_count": 0,
        }

        self._sensors = {
            topic: {
                "topic": topic,
                "title": TOPIC_META[topic]["title"],
                "latest": None,
                "primary_value": None,
                "primary_unit": TOPIC_META[topic]["default_unit"],
                "updated_at": None,
                "message_count": 0,
                "history": deque(maxlen=history_limit),
            }
            for topic in TOPICS
        }

        self._stats = {
            "total_messages": 0,
            "malformed_messages": 0,
            "unsupported_topics": 0,
            "last_malformed_error": None,
        }
        self._events = deque(maxlen=25)

    def set_connection_status(self, status: str, error: str = None, reconnect_increment: bool = False):
        with self._lock:
            self._connection["status"] = status
            if error is not None:
                self._connection["last_error"] = error
            elif status == "connected":
                self._connection["last_error"] = None
                self._connection["last_connected_at"] = _utc_now_iso()
            if reconnect_increment:
                self._connection["reconnect_count"] += 1

    def process_message(self, topic: str, payload) -> bool:
        """Validate, parse, and store a raw MQTT message. Returns True if accepted."""
        if topic not in self._topics:
            with self._lock:
                self._stats["unsupported_topics"] += 1
                self._events.appendleft(
                    {"ts": _utc_now_iso(), "level": "warn", "topic": topic, "message": "Ignored unsupported topic"}
                )
            return False

        if payload is None:
            return self._record_malformed(topic, "Empty payload (None)")

        try:
            if isinstance(payload, (bytes, bytearray)):
                text = payload.decode("utf-8")
            elif isinstance(payload, str):
                text = payload
            else:
                return self._record_malformed(topic, f"Unsupported payload type: {type(payload).__name__}")
        except UnicodeDecodeError as exc:
            return self._record_malformed(topic, f"Invalid UTF-8 payload: {exc}")

        text = text.strip()
        if not text:
            return self._record_malformed(topic, "Empty payload string")

        try:
            parsed = json.loads(text)
        except json.JSONDecodeError as exc:
            return self._record_malformed(topic, f"Invalid JSON: {exc}")

        if not isinstance(parsed, dict) or not parsed:
            return self._record_malformed(topic, "Payload must be a non-empty JSON object")

        ts = _utc_now_iso()
        primary_value, primary_unit = _extract_primary(topic, parsed)

        with self._lock:
            entry = self._sensors[topic]
            entry["latest"] = parsed
            entry["primary_value"] = primary_value
            entry["primary_unit"] = primary_unit
            entry["updated_at"] = ts
            entry["message_count"] += 1
            entry["history"].append(
                {
                    "ts": ts,
                    "value": primary_value if isinstance(primary_value, (int, float)) else None,
                    "payload": parsed,
                }
            )
            self._stats["total_messages"] += 1
            self._events.appendleft(
                {"ts": ts, "level": "ok", "topic": topic, "message": json.dumps(parsed)}
            )
        return True

    def _record_malformed(self, topic: str, reason: str) -> bool:
        with self._lock:
            self._stats["malformed_messages"] += 1
            self._stats["last_malformed_error"] = f"{topic}: {reason}"
            self._events.appendleft(
                {"ts": _utc_now_iso(), "level": "error", "topic": topic, "message": reason}
            )
        return False

    def snapshot(self) -> dict:
        with self._lock:
            topics_out = {}
            for topic in TOPICS:
                item = self._sensors[topic]
                topics_out[topic] = {
                    "topic": item["topic"],
                    "title": item["title"],
                    "latest": dict(item["latest"]) if item["latest"] is not None else None,
                    "primary_value": item["primary_value"],
                    "primary_unit": item["primary_unit"],
                    "updated_at": item["updated_at"],
                    "message_count": item["message_count"],
                    "history": list(item["history"]),
                }
            return {
                "server_time": _utc_now_iso(),
                "connection": dict(self._connection),
                "stats": dict(self._stats),
                "topics": topics_out,
                "events": list(self._events),
            }


class MQTTDashboardClient:
    """Manages Paho-MQTT background subscription and automatic reconnection."""

    def __init__(self, store: SensorStore, host: str = DEFAULT_MQTT_HOST, port: int = DEFAULT_MQTT_PORT):
        self.store = store
        self.host = host
        self.port = port
        self._client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id=f"iot-dashboard-{os.getpid()}",
        )
        self._client.reconnect_delay_set(min_delay=1, max_delay=30)
        self._client.on_connect = self._on_connect
        self._client.on_disconnect = self._on_disconnect
        self._client.on_message = self._on_message
        self._started = False

    def _on_connect(self, client, userdata, flags, reason_code, properties):
        is_ok = (reason_code == 0) or (hasattr(reason_code, "is_failure") and not reason_code.is_failure)
        if is_ok:
            self.store.set_connection_status("connected")
            client.subscribe([(topic, 0) for topic in TOPICS])
        else:
            self.store.set_connection_status("disconnected", error=f"Connect refused: {reason_code}")

    def _on_disconnect(self, client, userdata, flags, reason_code, properties):
        is_clean = (reason_code == 0) or (hasattr(reason_code, "is_failure") and not reason_code.is_failure)
        error_msg = None if is_clean else f"Disconnected ({reason_code}), reconnecting..."
        self.store.set_connection_status(
            "disconnected",
            error=error_msg,
            reconnect_increment=not is_clean,
        )

    def _on_message(self, client, userdata, msg):
        self.store.process_message(msg.topic, msg.payload)

    def start(self):
        if self._started:
            return
        self._started = True
        self.store.set_connection_status("connecting")
        try:
            self._client.connect_async(self.host, self.port, keepalive=60)
            self._client.loop_start()
        except Exception as exc:
            self.store.set_connection_status("disconnected", error=str(exc))

    def stop(self):
        if not self._started:
            return
        self._started = False
        try:
            self._client.loop_stop()
            self._client.disconnect()
        except Exception:
            pass
