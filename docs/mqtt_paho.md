# MQTT Communication in Python with Paho-MQTT (v2.x)

Paho-MQTT (`paho-mqtt>=2.0`) uses `CallbackAPIVersion.VERSION2` when instantiating `mqtt.Client`.

## Creating and Connecting a Client
```python
import paho.mqtt.client as mqtt

client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="iot-dashboard")
client.reconnect_delay_set(min_delay=1, max_delay=30)
client.on_connect = on_connect
client.on_disconnect = on_disconnect
client.on_message = on_message
client.connect_async(host, port, keepalive=60)
client.loop_start()
```
Using `connect_async()` with `loop_start()` ensures the Flask web server starts immediately and continues running even if the MQTT broker is temporarily offline.

## Callbacks (VERSION2 Signature)
- `on_connect(client, userdata, flags, reason_code, properties)`:
  Check `if reason_code == 0:` (or `not reason_code.is_failure`), then call `client.subscribe([(topic, 0) for topic in TOPICS])` inside `on_connect` so subscriptions are automatically restored after every reconnect.
- `on_disconnect(client, userdata, flags, reason_code, properties)`:
  Update connection status to `"disconnected"` and record disconnect reason without crashing. `loop_start()` handles automatic reconnection with exponential backoff.
- `on_message(client, userdata, msg)`:
  Decode `msg.payload.decode("utf-8")` inside a `try/except (UnicodeDecodeError, json.JSONDecodeError)` block. Validate that `msg.topic` is in the supported topics list before updating shared state.
