import os

from flask import Flask, jsonify, render_template

from mqtt_client import (
    DEFAULT_MQTT_HOST,
    DEFAULT_MQTT_PORT,
    MQTTDashboardClient,
    SensorStore,
)


def create_app(start_mqtt: bool = False, host: str = None, port: int = None):
    mqtt_host = host or os.getenv("MQTT_HOST", DEFAULT_MQTT_HOST)
    mqtt_port = port or int(os.getenv("MQTT_PORT", str(DEFAULT_MQTT_PORT)))

    store = SensorStore(host=mqtt_host, port=mqtt_port)
    mqtt_service = MQTTDashboardClient(store=store, host=mqtt_host, port=mqtt_port)

    flask_app = Flask(__name__)
    flask_app.config["SENSOR_STORE"] = store
    flask_app.config["MQTT_CLIENT"] = mqtt_service

    @flask_app.route("/")
    def index():
        return render_template("index.html", mqtt_host=mqtt_host, mqtt_port=mqtt_port)

    @flask_app.route("/api/sensors")
    def api_sensors():
        return jsonify(store.snapshot())

    @flask_app.route("/api/health")
    def api_health():
        snap = store.snapshot()
        return jsonify(
            {
                "status": "ok",
                "mqtt_status": snap["connection"]["status"],
                "total_messages": snap["stats"]["total_messages"],
            }
        )

    if start_mqtt:
        mqtt_service.start()

    return flask_app


app = create_app(start_mqtt=False)


if __name__ == "__main__":
    live_app = create_app(start_mqtt=True)
    port = int(os.getenv("PORT", "5000"))
    live_app.run(host="0.0.0.0", port=port, debug=False, use_reloader=False)
