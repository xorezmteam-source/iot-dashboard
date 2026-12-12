import argparse
import json
import math
import random
import time

import paho.mqtt.client as mqtt


def main():
    parser = argparse.ArgumentParser(description="Simulated Arduino UNO R4 WiFi MQTT publisher")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=1883)
    parser.add_argument("--interval", type=float, default=1.0)
    parser.add_argument("--count", type=int, default=0, help="0 = run forever")
    args = parser.parse_args()

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="arduino-simulator")
    client.connect(args.host, args.port, keepalive=60)
    client.loop_start()

    step = 0
    movement_total = 0
    buttons = ["BTN_1", "BTN_2", "NONE"]

    try:
        while args.count == 0 or step < args.count:
            temp = round(23.5 + 1.8 * math.sin(step / 5.0) + random.uniform(-0.2, 0.2), 2)
            humidity = round(47.0 + 3.0 * math.cos(step / 6.0), 2)
            distance = round(max(4.0, 45.0 + 25.0 * math.sin(step / 3.5)), 1)
            knob_raw = int((math.sin(step / 4.0) + 1.0) * 511.5)
            knob_pct = round(knob_raw / 1023.0 * 100.0, 1)
            motion = (step % 4 == 0)
            if motion:
                movement_total += 1
            btn_name = buttons[step % len(buttons)]
            btn_pressed = btn_name != "NONE"

            payloads = {
                "arduino/thermo": {"temperature": temp, "humidity": humidity, "unit": "C"},
                "arduino/distance": {"distance": distance, "unit": "cm"},
                "arduino/knob": {"value": knob_raw, "percent": knob_pct, "unit": "%"},
                "arduino/movement": {"detected": motion, "count": movement_total},
                "arduino/buttons": {"button": btn_name, "pressed": btn_pressed, "state": "pressed" if btn_pressed else "released"},
            }

            for topic, data in payloads.items():
                client.publish(topic, json.dumps(data), qos=0)

            step += 1
            print(f"[sim step={step}] published 5 sensor topics to {args.host}:{args.port}")
            time.sleep(args.interval)
    except KeyboardInterrupt:
        pass
    finally:
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()
