import os
from flask import Flask, jsonify, Response
from collections import defaultdict
from threading import Lock


class Counter:
    """Small self-contained Prometheus counter for this app's request metric."""

    def __init__(self, name, description, labelnames):
        self.name = name
        self.description = description
        self.labelnames = labelnames
        self.values = defaultdict(int)
        self.lock = Lock()

    def labels(self, **labels):
        key = tuple(labels[name] for name in self.labelnames)
        return _CounterChild(self, key)


class _CounterChild:
    def __init__(self, counter, key):
        self.counter = counter
        self.key = key

    def inc(self, amount=1):
        with self.counter.lock:
            self.counter.values[self.key] += amount


CONTENT_TYPE_LATEST = "text/plain; version=0.0.4; charset=utf-8"


def generate_latest():
    lines = [
        '# HELP http_requests_total Total HTTP requests',
        '# TYPE http_requests_total counter',
    ]
    with REQUEST_COUNT.lock:
        samples = list(REQUEST_COUNT.values.items())
    for labels, value in samples:
        label_text = ",".join(
            f'{name}="{str(item).replace(chr(92), chr(92) * 2).replace(chr(34), chr(92) + chr(34))}"'
            for name, item in zip(REQUEST_COUNT.labelnames, labels)
        )
        lines.append(f"{REQUEST_COUNT.name}{{{label_text}}} {value}")
    return ("\n".join(lines) + "\n").encode("utf-8")

app = Flask(__name__)

# Prometheus counter tracking requests by HTTP status code
REQUEST_COUNT = Counter(
    "http_requests_total",
    "Total HTTP requests",
    ["method", "endpoint", "status"]
)

APP_VERSION = os.getenv("APP_VERSION", "v1")
BUG_MODE = os.getenv("BUG_MODE", "false").lower() == "true"

@app.route("/")
def index():
    if BUG_MODE:
        REQUEST_COUNT.labels(method="GET", endpoint="/", status="500").inc()
        return jsonify({"error": "Internal Server Error", "version": APP_VERSION}), 500
    REQUEST_COUNT.labels(method="GET", endpoint="/", status="200").inc()
    return jsonify({"status": "ok", "version": APP_VERSION}), 200

@app.route("/health")
def health():
    return jsonify({"status": "healthy"}), 200

@app.route("/metrics")
def metrics():
    return Response(generate_latest(), mimetype=CONTENT_TYPE_LATEST)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)