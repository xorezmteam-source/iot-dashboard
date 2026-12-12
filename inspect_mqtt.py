import argparse
import json
import os
import sys
import time
from collections import defaultdict

import paho.mqtt.client as mqtt

DEFAULT_HOST = os.getenv("MQTT_HOST", "192.168.232.253")
DEFAULT_PORT = int(os.getenv("MQTT_PORT", "1883"))
TOPICS = [
    "arduino/thermo",
    "arduino/distance",
    "arduino/knob",
    "arduino/movement",
    "arduino/buttons",
]


def inspect_broker(host: str, port: int, duration: int) -> dict:
    report = {
        "broker": f"{host}:{port}",
        "connected": False,
        "topics": {t: {"count": 0, "samples": [], "schema": {}} for t in TOPICS},
        "malformed_messages": [],
    }

    def on_connect(client, userdata, flags, reason_code, properties):
        if reason_code == 0:
            report["connected"] = True
            print(f"[OK] Connected to MQTT broker at {host}:{port}")
            for topic in TOPICS:
                client.subscribe(topic, qos=0)
                print(f"  Subscribed to: {topic}")
        else:
            print(f"[ERROR] Connection rejected: {reason_code}")

    def on_message(client, userdata, msg):
        topic = msg.topic
        raw = msg.payload.decode("utf-8", errors="replace")
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            report["malformed_messages"].append({"topic": topic, "raw": raw, "error": str(exc)})
            print(f"[WARN] Non-JSON on {topic}: {raw!r}")
            return

        bucket = report["topics"].setdefault(topic, {"count": 0, "samples": [], "schema": {}})
        bucket["count"] += 1
        if len(bucket["samples"]) < 3:
            bucket["samples"].append(data)
        if isinstance(data, dict):
            for k, v in data.items():
                bucket["schema"][k] = type(v).__name__
        else:
            bucket["schema"]["_value"] = type(data).__name__

        print(f"[{topic}] {json.dumps(data)}")

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="mqtt-inspector")
    client.on_connect = on_connect
    client.on_message = on_message

    try:
        client.connect(host, port, keepalive=30)
    except OSError as exc:
        print(f"[ERROR] Could not reach MQTT broker {host}:{port}: {exc}")
        return report

    client.loop_start()
    deadline = time.monotonic() + duration
    try:
        while time.monotonic() < deadline:
            time.sleep(0.25)
    except KeyboardInterrupt:
        pass
    finally:
        client.loop_stop()
        client.disconnect()

    return report


def main():
    parser = argparse.ArgumentParser(description="Task 1: Inspect Arduino MQTT topics")
    parser.add_argument("--host", default=DEFAULT_HOST, help="MQTT broker host")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="MQTT broker port")
    parser.add_argument("--duration", type=int, default=10, help="Listen duration in seconds")
    parser.add_argument("--output", default="", help="Optional path to save JSON report")
    args = parser.parse_args()

    report = inspect_broker(args.host, args.port, args.duration)
    print("\n--- MQTT Investigation Summary ---")
    print(json.dumps(report, indent=2))
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)
    sys.exit(0 if report["connected"] else 1)


if __name__ == "__main__":
    main()
