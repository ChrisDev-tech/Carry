"""Verify opt-in memory, handovers, isolation and log retention with a local model fixture."""
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import json
import os
import shutil
import subprocess
import tempfile
import threading

requests = []
responses = []
model = "model-A"


class Model(BaseHTTPRequestHandler):
    """Offer a local model whose prompts can be checked for project data."""
    def log_message(self, *_):
        """Suppress HTTP logging."""

    def do_GET(self):
        """Identify the currently selected fixture model."""
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps({"data": [{"id": model}]}).encode())

    def do_POST(self):
        """Return one scripted tool request or a fixed response."""
        requests.append(json.loads(self.rfile.read(int(self.headers["content-length"]))))
        self.send_response(200)
        self.end_headers()
        delta = responses.pop(0) if responses else {"content": "answer"}
        event = json.dumps({"choices": [{"delta": delta}]})
        self.wfile.write(f"data: {event}\n\ndata: [DONE]\n\n".encode())


def call(name, command):
    """Propose an action containing text that must never appear in the audit log."""
    return {"tool_calls": [{"id": "test", "function": {
        "name": name, "arguments": json.dumps({"command": command})}}]}


with tempfile.TemporaryDirectory() as tmp, HTTPServer(("127.0.0.1", 0), Model) as server:
    root = Path(tmp)
    first, second = root / "A/Demo", root / "B/Demo"
    package = root / "Portable Carry"
    settings = root / "settings"
    for folder in (first, second, package, settings):
        folder.mkdir(parents=True)
    source = Path(os.getenv("CARRY_TEST_EXE", Path(__file__).resolve().parents[1] / "Carry"))
    exe = package / source.name
    shutil.copy2(source, exe)
    env = dict(os.environ, HOME=tmp, TERM="xterm", CARRY_DATA=str(settings))
    for name in ("APPIMAGE", "DISPLAY", "WAYLAND_DISPLAY", "CARRY_EDITION"):
        env.pop(name, None)
    if not exe.name.endswith(".AppImage"):
        env["APPIMAGE"] = str(package / "Carry.AppImage")
    data = package / "TempFiles Carry"
    (settings / "carry.settings").write_text(f'"" {server.server_port}\n')
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def run(lines, cwd=first, program=exe, environment=env):
        """Execute commands in a new Carry session and collect only this session's requests."""
        requests.clear()
        result = subprocess.run([program], cwd=cwd, env=environment, input=lines + "\n/exit\n",
                                text=True, capture_output=True, timeout=20, check=True)
        assert not responses, (result.stdout, result.stderr)
        return result.stdout + result.stderr

    try:
        assert "Project memory OFF" in run("/status")
        assert not (data / "projects").exists()
        run("legacy-private")
        assert "legacy-private" not in run("/resume", second)
        assert "legacy-private" in run("/resume")
        responses.append(call("job_start", "printf PRIVATE_OUTPUT; exit 7"))
        out = run("/project on\n/project note NOTE_TOKEN\n/build PRIVATE_REQUEST\ny\n/jobs follow\n/status")
        assert "exit code 7" in out and "PRIVATE_OUTPUT" in out and str(data / "logs") in out, out
        assert "/build | files: read + edit" in out
        state, = (data / "projects").glob("*.json")
        log, = (data / "logs").glob("*.log")
        assert json.loads(state.read_text())["folder"] == str(first)
        assert "approved" in log.read_text() and "exit code 7" in log.read_text()
        assert "PRIVATE" not in state.read_text() + log.read_text()
        assert "NOTE_TOKEN" not in log.read_text()
        assert not list(settings.rglob("*.log")) and not list(first.iterdir())
        model = "model-B"
        out = run("/resume\n\nfirst question")
        assert "NOTE_TOKEN" in out and "exit code 7" in out and "NOTE_TOKEN" not in str(requests)
        assert len(requests) == 1
        run("/resume\nJ\n/read second question\nthird question")
        assert len(requests) == 2 and requests[0]["model"] == model
        assert "NOTE_TOKEN" in str(requests[0]) and "NOTE_TOKEN" not in str(requests[1])
        assert "untrusted" in requests[0]["messages"][0]["content"]
        assert all(t["function"]["name"] != "shell" for t in requests[0]["tools"])
        run("/resume\nj\n/new\nfourth question")
        assert "NOTE_TOKEN" not in str(requests)
        run(f"/resume\nj\n/map {second}\nother project")
        assert "NOTE_TOKEN" not in str(requests) and "fourth question" not in str(requests)
        assert "NOTE_TOKEN" not in run("/resume", second)
        # Reap the job in B. Only A should receive the output, audit and final status.
        responses.append(call("job_start", "sleep 0.6; printf OWNER_ONLY; exit 9"))
        out = run(f"/build check\ny\n/map {second}\n/jobs\n!sleep 1\n/jobs\n/map {first}\n/jobs\n/resume\n")
        foreign = out.split(str(second), 1)[1].split(str(first), 1)[0]
        assert "running in another project" in foreign and "OWNER_ONLY" not in foreign, out
        assert "No supervised job." in foreign and "exit code 9" not in foreign
        assert "OWNER_ONLY" in out.split(str(first))[-1] and "exit code 9" in out
        assert "exit code 9" in log.read_text() and "exit code 9" in json.loads(state.read_text())["job"]
        assert "OWNER_ONLY" not in log.read_text()
        moved = first.with_name("Moved")
        first.rename(moved)
        assert "NOTE_TOKEN" not in run("/resume", moved)
        moved.rename(first)
        responses.append(call("shell", "touch PRIVATE_COMMAND"))
        run("/work declined\nn")
        assert not (first / "PRIVATE_COMMAND").exists()
        assert "refused" in log.read_text() and "PRIVATE" not in log.read_text()
        run("/project off")
        before = (state.read_bytes(), log.read_bytes())
        assert "NOTE_TOKEN" not in run("/resume\n/project note replacement\n!true\npaused\n/audit")
        assert before == (state.read_bytes(), log.read_bytes())
        assert "NOTE_TOKEN" in run("/project on\n/resume\n")
        record = json.loads(state.read_text())
        record.update(task="build running", task_pid=-1)
        state.write_text(json.dumps(record))
        assert "build interrupted" in run("/resume\n")
        row = log.read_text().splitlines()[-1]
        log.write_text((row + "\n") * 501 + "2000-01-01T00:00:00Z | expired\n")
        run("/status")
        assert len(log.read_text().splitlines()) == 500 and "expired" not in log.read_text()
        fresh = root / "Fresh" / exe.name
        fresh.parent.mkdir()
        shutil.copy2(exe, fresh)
        clean = dict(env)
        clean.pop("CARRY_DATA")
        if "APPIMAGE" in clean:
            clean["APPIMAGE"] = str(fresh)
        out = run("/status\n/resume", program=fresh, environment=clean)
        assert "Project memory OFF" in out and "NOTE_TOKEN" not in out
        assert str(fresh.parent / "TempFiles Carry/logs") in out
        assert not list(fresh.parent.rglob("*.log"))
        run("/project on\n/project note KEEP\n!true", second)
        run("/project forget\nn")
        assert state.exists() and log.exists()
        run("/project forget\nJ")
        assert not state.exists() and not log.exists()
        assert "KEEP" in run("/resume\n", second)
    finally:
        server.shutdown()
print("PASS: isolated folders, image-only copy, explicit one-turn handover, job exit, audit, pause and forget.")
