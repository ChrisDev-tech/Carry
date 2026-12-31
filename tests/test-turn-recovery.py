"""Check that failed Carry turns do not survive into the next model request."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading

exe = os.getenv("CARRY_TEST_EXE", str(Path(__file__).resolve().parents[1] / "Carry"))
requests = []
responses = []


class Model(BaseHTTPRequestHandler):
    """Serve scripted responses and keep the exact history of each request."""
    def log_message(self, *_):
        """Suppress ordinary HTTP logs."""

    def do_GET(self):
        """Present the fixture as a local chat model."""
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'{"data":[{"id":"test"}]}')

    def do_POST(self):
        """Simulate a server failure, context overflow, tool proposal or final reply."""
        requests.append(json.loads(self.rfile.read(int(self.headers["content-length"]))))
        item = responses.pop(0)
        if isinstance(item, int):
            self.send_response(item)
            self.end_headers()
            reason = "context_length_exceeded" if item == 400 else "fixture failure"
            self.wfile.write(json.dumps({"error": {"message": reason}}).encode())
            return
        self.send_response(200)
        self.end_headers()
        delta = {"content": item} if isinstance(item, str) else item
        event = json.dumps({"choices": [{"delta": delta}]})
        self.wfile.write(f"data: {event}\n\ndata: [DONE]\n\n".encode())


with tempfile.TemporaryDirectory() as tmp, HTTPServer(("127.0.0.1", 0), Model) as server:
    root = Path(tmp)
    data = root / "state"
    data.mkdir()
    (data / "carry.settings").write_text(f'"" {server.server_port}\n')
    env = dict(os.environ, HOME=tmp, CARRY_DATA=str(data), TERM="xterm")
    for key in ("DISPLAY", "WAYLAND_DISPLAY"):
        env.pop(key, None)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()

    def run(lines, events):
        """Run the actual CLI with a fresh conversation and deterministic responses."""
        requests.clear()
        responses[:] = events
        result = subprocess.run([exe], cwd=root, env=env, input=lines + "\n/exit\n",
                                text=True, capture_output=True, timeout=20, check=True)
        assert not responses and len(requests) == len(events), (result.stdout, result.stderr)
        return result

    sample = 'BEGIN\n' + 'a"🌳b\\c\n' * 520 + 'END'
    (root / "sample.txt").write_text(sample)
    read = {"tool_calls": [{"id": "read1", "function": {
        "name": "read_text", "arguments": '{"path":"sample.txt"}'}}]}
    try:
        # Keep a completed turn even if the failed request already compacted it away.
        result = run("prior\n/read inspect\n/resume\nnext", ["saved", read, 400, 500, "ok"])
        assert requests[3]["messages"][-1]["role"] == "tool"
        assert json.loads(requests[3]["messages"][-1]["content"])["data"] == sample
        assert [(m["role"], m["content"]) for m in requests[4]["messages"][1:]] == [
            ("user", "prior"), ("assistant", "saved"), ("user", "next")]
        assert "Status: incomplete" in result.stdout and "fixture failure" in result.stderr
        assert "BEGIN" not in result.stdout
        assert json.loads((data / "last-task.json").read_text())["status"] == "answered"

        for prefix in ("", "/read ", "/work ", "/build ", "/online "):
            result = run(prefix + "failed\n/resume\nnext", [500, "ok"])
            assert [m["content"] for m in requests[1]["messages"][1:]] == ["next"], prefix
            assert "Status: incomplete" in result.stdout, prefix

        result = run("/read inspect", [read, 400, 400, "ok"])
        original = json.loads(requests[1]["messages"][-1]["content"])
        size = len(sample)
        for retry in requests[2:]:
            msg = retry["messages"][-1]
            assert msg["role"] == "tool" and msg["tool_call_id"] == "read1"
            shortened = json.loads(msg["content"])
            text = shortened.pop("data")
            assert shortened == {k:v for k,v in original.items() if k != "data"}
            assert text.startswith("BEGIN") and text.endswith("END") and "shortened" in text
            assert len(text) < size
            size = len(text)
        assert result.stdout.count("[Carry] read_text") == 1
    finally:
        server.shutdown()
        worker.join()
print("PASS: failed scoped turns restore history and checkpoints, overflow keeps tool JSON valid without replay.")
