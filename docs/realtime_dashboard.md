# Real-Time Web Visualization with Flask & Fetch API

## Backend JSON Endpoints
Flask exposes both an HTML page (`GET /`) and JSON endpoints (`GET /api/sensors`, `GET /api/health`) using `flask.jsonify` and `flask.render_template`.

```python
@app.route("/")
def index():
    return render_template("index.html")

@app.route("/api/sensors")
def api_sensors():
    return jsonify(store.snapshot())
```

## Non-Refreshing Frontend Updates
Use `fetch("/api/sensors")` inside `setInterval(refreshDashboard, 1000)` in client-side JavaScript so sensor cards, connection status badges, and time-series charts update every second without reloading the page.

## Resilient Empty-State Rendering
When no sensor data has arrived yet or the MQTT broker is disconnected:
- `/api/sensors` still returns HTTP 200 with all 5 topics initialized (`data: null`, `status: "waiting"`).
- The UI displays a clear connection badge (`Connected`, `Connecting`, `Disconnected`) and "Waiting for sensor data..." placeholders.
