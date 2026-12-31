"""Exercise the real Carry CLI and startup TUI with an uncooperative mock model."""
import http.server
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading

import pexpect

EXE = Path(__file__).resolve().parents[1] / "Carry"
requests = []
responses = []


class Model(http.server.BaseHTTPRequestHandler):
    """Serve queued direct replies and unsolicited tools, recording all requests."""
    def log_message(self, *_):
        pass

    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'{"data":[{"id":"fixture"}]}')

    def do_POST(self):
        """Return UTF-8 model output in both chat and agent mode."""
        body = json.loads(self.rfile.read(int(self.headers["content-length"])))
        requests.append(body)
        self.send_response(200)
        self.end_headers()
        assert responses, body
        delta = responses.pop(0)
        finish = "tool_calls" if "tool_calls" in delta else "stop"
        self.wfile.write(("data: " + json.dumps({"choices": [{"delta": delta,
                           "finish_reason": finish}]}, ensure_ascii=False) + "\n\ndata: [DONE]\n\n").encode())


def write_proposal(path):
    """Return a model action which must never run when Chat Mode is ON."""
    return {"tool_calls": [{"index": 0, "id": "test", "type": "function",
                            "function": {"name": "write_text", "arguments": json.dumps(
                                {"path": path, "content": "test content"})}}]}


with tempfile.TemporaryDirectory() as tmp, http.server.HTTPServer(("127.0.0.1", 0), Model) as server:
    root = Path(tmp)
    data = root / "data"
    data.mkdir()
    exe = root / "Carry"
    shutil.copy(EXE, exe)
    prefs = data / "carry.settings"
    prefs.write_text(f'"" {server.server_port}\ndecisions=0\nthinking=off\n')
    env = dict(os.environ, HOME=tmp, CARRY_DATA=str(data), TERM="xterm")
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        # Chat flag starts off; tool schemas return immediately when Chat is switched off.
        responses[:] = [
            {"content": "CHAT_ANSWER Hallo 👋! Alles oké?"},
            write_proposal("never.txt"),
            {"content": "TEXT_RETRY"},
            write_proposal("never2.txt"),
            write_proposal("never3.txt"),
            write_proposal("work.txt"),
            {"content": "WORK_DONE"},
        ]
        lines = ["/chat on", "explain a script", "explain another", "third question",
                 "/work forbidden", "!touch explicit.txt", "/chat off", "/work create report", "/exit"]
        run = subprocess.run([exe], cwd=root, env=env, input="\n".join(lines)+"\n",
                             text=True, capture_output=True, timeout=20)
        assert run.returncode == 0, (run.stdout, run.stderr)
        assert not responses, responses
        assert "CHAT_ANSWER Hallo 👋! Alles oké?" in run.stdout and "TEXT_RETRY" in run.stdout and "WORK_DONE" in run.stdout
        assert "tool proposal blocked" in run.stderr and "No text answer" in run.stderr
        assert "Carry [Chat] > " in run.stdout
        assert all("tools" not in req and "parallel_tool_calls" not in req for req in requests[:5])
        assert all(req["messages"][0]["role"] == "system" for req in requests[:5])
        assert any(m["role"] == "user" and m["content"] == "explain a script" for m in requests[2]["messages"])
        assert all("tools" in req for req in requests[5:])
        for name in ("never.txt", "never2.txt", "never3.txt", "explicit.txt"):
            assert not (root / name).exists(), name
        assert (root / "work.txt").read_text() == "test content"
        checkpoint = (data / "last-task.json").read_bytes()
        responses[:] = [{"content": "NEW_CHAT"}]
        requests.clear()
        run = subprocess.run([exe], cwd=root, env=env, input="/chat on\nquestion only\n/exit\n",
                             text=True, capture_output=True, timeout=20)
        assert "NEW_CHAT" in run.stdout and "tools" not in requests[0]
        assert (data / "last-task.json").read_bytes() == checkpoint
        responses[:] = [{"content": "DEFAULT_AGENT"}]
        requests.clear()
        run = subprocess.run([exe, "hello"], cwd=root, env=env,
                             text=True, capture_output=True, timeout=20)
        assert "DEFAULT_AGENT" in run.stdout and "tools" in requests[0]

        # Actual startup TUI: visible outside Settings, click toggles, keyboard works in /model.
        proc = pexpect.spawn(str(exe), ["--config"], cwd=str(root), env=env, encoding="utf8",
                             dimensions=(24, 100), timeout=10)
        try:
            proc.expect_exact("B Chat Mode [OFF]")
            proc.expect_exact("H Settings [Show]")
            proc.expect_exact("Q back")
            proc.send("\x1b[<0;8;4M\x1b[<0;8;4m")
            proc.send("\n")
            proc.expect_exact("Carry [Chat] > ")
            proc.sendline("/model")
            proc.expect_exact("B Chat Mode [ON]")
            proc.send("b\n")
            proc.expect_exact("Carry > ")
            proc.sendline("/exit")
            proc.expect(pexpect.EOF)
            proc.close()
            assert proc.exitstatus == 0
        finally:
            proc.close(force=True)
    finally:
        server.shutdown()
        worker.join(timeout=3)
print("PASS: Chat Mode defaults OFF, visible toggle, tool-free requests, blocked unsolicited actions, preserved checkpoint and restored agent execution.")
