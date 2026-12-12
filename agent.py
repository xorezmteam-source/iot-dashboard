import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import requests
from bs4 import BeautifulSoup


# ---------------- Configuration ----------------

OLLAMA_URL = os.getenv("OLLAMA_API_BASE", "http://127.0.0.1:11434")
EMBED_MODEL = "nomic-embed-text"
CODING_MODEL = "ollama_chat/qwen2.5-coder:3b"

DATABASE = Path("knowledge.json")
CONTEXT = Path("rag_context.md")
DOCS_DIR = Path("docs")

CHUNK_SIZE = 1200
OVERLAP = 200
TOP_K = 4
MAX_ATTEMPTS = 3

# Application source files & automated tests
CODE_FILES = ["app.py", "mqtt_client.py", "templates/index.html"]
TEST_FILE = "test_app.py"
DEPENDENCIES = ["Flask", "paho-mqtt", "pytest"]

# MQTT broker connection parameters
MQTT_HOST = os.getenv("MQTT_HOST", "192.168.232.253")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
MQTT_TOPICS = [
    "arduino/thermo",
    "arduino/distance",
    "arduino/knob",
    "arduino/movement",
    "arduino/buttons",
]

# Development prompt template
DEFAULT_TASK_PROMPT = (
    f"Build and refine the Flask real-time IoT monitoring dashboard in {', '.join(CODE_FILES)} "
    f"connecting to MQTT broker {MQTT_HOST}:{MQTT_PORT} and subscribing to {', '.join(MQTT_TOPICS)}. "
    "Use thread-safe storage, handle malformed payloads gracefully, auto-reconnect on disconnect, "
    "stay operational with no sensor data, and update the UI via /api/sensors without page reload."
)

# Web + local technical documentation for RAG (Task 2)
DOCUMENTATION = [
    "https://docs.python.org/3.12/library/json.html",
    "https://docs.python.org/3.12/library/threading.html",
    "https://docs.python.org/3.12/tutorial/errors.html",
    "https://flask.palletsprojects.com/en/stable/quickstart/",
    "https://flask.palletsprojects.com/en/stable/testing/",
    "https://docs.pytest.org/en/stable/how-to/assert.html",
    "https://docs.pytest.org/en/stable/how-to/fixtures.html",
    "https://eclipse.dev/paho/files/paho.mqtt.python/html/client.html",
]

os.chdir(Path(__file__).resolve().parent)
os.environ["OLLAMA_API_BASE"] = OLLAMA_URL

IGNORE_LINES = [
    "knowledge.json",
    "rag_context.md",
    "__pycache__/",
    ".pytest_cache/",
    ".venv/",
    ".aider*",
]


# ---------------- Helpers ----------------

def run(command, show=True):
    result = subprocess.run(
        command, capture_output=True, text=True, errors="replace"
    )
    output = result.stdout + result.stderr
    if show:
        print(output)
    return result.returncode, output


def ensure_gitignore():
    path = Path(".gitignore")
    current = path.read_text(encoding="utf-8") if path.exists() else ""
    missing = [line for line in IGNORE_LINES if line not in current.splitlines()]
    if missing:
        with path.open("a", encoding="utf-8") as f:
            if current and not current.endswith("\n"):
                f.write("\n")
            f.write("\n".join(missing) + "\n")


def current_branch():
    code, out = run(["git", "branch", "--show-current"], show=False)
    return out.strip() if code == 0 and out.strip() else "main"


def find_aider_executable():
    found = shutil.which("aider")
    if found:
        return found
    wsl_venv_aider = Path("/home/xorezm/aider-ai/.venv/bin/aider")
    if wsl_venv_aider.exists():
        return str(wsl_venv_aider)
    return "aider"


# ---------------- Embeddings & RAG ----------------

def embed(texts):
    response = requests.post(
        OLLAMA_URL + "/api/embed",
        json={"model": EMBED_MODEL, "input": texts},
        timeout=300,
    )
    response.raise_for_status()
    return response.json()["embeddings"]


def _chunk_and_embed(source_name, text, records):
    chunks = [
        text[i:i + CHUNK_SIZE]
        for i in range(0, len(text), CHUNK_SIZE - OVERLAP)
    ]
    chunks = [c for c in chunks if len(c.strip()) > 50]

    for start in range(0, len(chunks), 16):
        batch = chunks[start:start + 16]
        vectors = embed(["search_document: " + c for c in batch])
        for chunk, vector in zip(batch, vectors):
            records.append(
                {"source": source_name, "text": chunk, "embedding": vector}
            )


def build_knowledge():
    records = []

    if DOCS_DIR.exists():
        for doc_path in sorted(DOCS_DIR.glob("*.md")):
            print("Indexing local doc:", doc_path.as_posix())
            text = doc_path.read_text(encoding="utf-8")
            _chunk_and_embed(doc_path.as_posix(), text, records)

    for url in DOCUMENTATION:
        print("Downloading:", url)
        try:
            response = requests.get(
                url,
                timeout=30,
                headers={"User-Agent": "Mozilla/5.0 IoT-RAG-Agent/1.0"},
            )
            response.raise_for_status()
        except requests.RequestException as exc:
            print(f"Warning: skipped {url} ({exc})")
            continue

        soup = BeautifulSoup(response.text, "html.parser")
        for tag in soup.select("script, style, nav, header, footer"):
            tag.decompose()

        main = soup.find("main") or soup.body
        if not main:
            continue
        text = main.get_text(" ", strip=True)
        _chunk_and_embed(url, text, records)

    DATABASE.write_text(json.dumps(records), encoding="utf-8")
    print("Indexed chunks:", len(records))


def retrieve(task, top_k=TOP_K):
    records = json.loads(DATABASE.read_text(encoding="utf-8"))
    query = np.array(embed(["search_query: " + task])[0])
    vectors = np.array([r["embedding"] for r in records])

    scores = (vectors @ query) / (
        np.linalg.norm(vectors, axis=1) * np.linalg.norm(query) + 1e-12
    )
    indexes = np.argsort(scores)[-top_k:][::-1]

    sections = ["# Retrieved Technical Documentation"]
    for index in indexes:
        record = records[index]
        score = float(scores[index])
        print(f"Retrieved ({score:.3f}): {record['source']}")
        sections.append(
            f"Source: {record['source']} (score: {score:.3f})\n\n{record['text']}"
        )

    CONTEXT.write_text("\n\n---\n\n".join(sections), encoding="utf-8")
    return [records[i]["source"] for i in indexes]


# ---------------- Testing ----------------

def test_project():
    py_files = [f for f in [*CODE_FILES, TEST_FILE] if f.endswith(".py")]
    code, output = run([sys.executable, "-m", "py_compile", *py_files])
    if code != 0:
        return code, output

    code, output = run([sys.executable, "-m", "pytest", "-v"])
    if code != 0:
        return code, output

    return run([
        sys.executable, "-c",
        "from app import app; "
        "c = app.test_client(); "
        "assert c.get('/').status_code == 200; "
        "assert c.get('/api/sensors').status_code == 200",
    ])


def tests_modified():
    code, out = run(["git", "diff", "--stat", "--", TEST_FILE], show=False)
    return bool(out.strip())


def rollback():
    run(["git", "checkout", "--", *CODE_FILES, TEST_FILE])
    print("Changes rolled back.")


# ---------------- Aider ----------------

def generate_code(task):
    aider_bin = find_aider_executable()
    return subprocess.run([
        aider_bin,
        "--model", CODING_MODEL,
        "--edit-format", "whole",
        "--map-tokens", "0",
        "--no-analytics",
        "--no-auto-commits",
        "--no-dirty-commits",
        "--disable-playwright",
        "--no-detect-urls",
        "--yes-always",
        "--read", str(CONTEXT),
        "--read", TEST_FILE,
        "--message", task,
        *CODE_FILES,
    ]).returncode


# ---------------- Main ----------------

def main():
    if "--index" in sys.argv:
        build_knowledge()
        return

    if "--retrieve" in sys.argv:
        idx = sys.argv.index("--retrieve")
        query = " ".join(sys.argv[idx + 1:]).strip() or DEFAULT_TASK_PROMPT
        if not DATABASE.exists():
            build_knowledge()
        retrieve(query)
        return

    if "--check" in sys.argv:
        code, _ = test_project()
        sys.exit(code)

    ensure_gitignore()

    code, status = run(
        ["git", "status", "--porcelain", "--untracked-files=no"], show=False
    )
    if code != 0 or status.strip():
        print("Start with a clean Git working tree (commit your changes).")
        return

    if not DATABASE.exists():
        build_knowledge()

    print("\nChecking existing project...")
    code, _ = test_project()
    if code != 0:
        print("Fix existing errors before starting.")
        return

    if "--task" in sys.argv:
        idx = sys.argv.index("--task")
        task = " ".join(sys.argv[idx + 1:]).strip()
    else:
        print(f"\nDefault prompt available (press Enter to use, or type custom task):\n{DEFAULT_TASK_PROMPT}\n")
        task = input("Enter development task: ").strip() or DEFAULT_TASK_PROMPT

    print("\nRetrieving documentation...")
    retrieve(task)

    prompt = (
        task
        + f"\nTarget MQTT broker: {MQTT_HOST}:{MQTT_PORT}"
        + f"\nRequired topics: {', '.join(MQTT_TOPICS)}"
        + "\nUse the retrieved documentation as reference."
        + "\nPreserve existing functionality."
        + "\nDo not modify the existing tests."
    )

    for attempt in range(1, MAX_ATTEMPTS + 1):
        print(f"\nAttempt {attempt}/{MAX_ATTEMPTS}")

        if generate_code(prompt) != 0:
            print("Aider execution failed.")
            rollback()
            return

        if tests_modified():
            print("Model modified the tests - not allowed.")
            rollback()
            return

        code, output = test_project()
        if code == 0:
            print("\nAll automated checks passed.")
            break

        prompt = (
            task
            + "\nCorrect the following errors:\n"
            + output[-4000:]
            + "\nDo not modify the existing tests."
        )
    else:
        print("Maximum correction attempts reached.")
        print("Changes were not pushed to GitHub.")
        if input("Roll back changes? (y/n): ").lower() == "y":
            rollback()
        return

    run(["git", "diff", "--", *CODE_FILES])

    code, changes = run(
        ["git", "status", "--porcelain", "--", *CODE_FILES], show=False
    )
    if code != 0 or not changes.strip():
        print("No changes to publish.")
        return

    answer = input("\nCommit and push changes to GitHub? (y/n): ")
    if answer.lower() != "y":
        print("Changes remain local.")
        return

    branch = current_branch()
    commands = [
        ["git", "add", *CODE_FILES],
        ["git", "commit", "-m", "RAG agent: " + task[:72]],
        ["git", "push", "origin", branch],
    ]

    for command in commands:
        code, _ = run(command)
        if code != 0:
            print("Git operation failed.")
            return

    print("Code pushed successfully.")
    print("Jenkins will detect the repository update.")


if __name__ == "__main__":
    main()
