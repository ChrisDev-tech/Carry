"""Verify beginner startup, direct path input, settings controls and manual fitting restoration."""
import os
import pexpect
import tempfile
import time
from pathlib import Path

EXE = Path(__file__).resolve().parents[1] / "Carry"


def open_menu(env, cols):
    """Start an actual curses session and inspect its first compact frame."""
    proc = pexpect.spawn(str(EXE), ["--config"], env=env, encoding="utf8",
                         dimensions=(24, cols), timeout=10)
    proc.expect_exact("H Settings [Show]")
    first = proc.before
    proc.expect_exact("Q back")
    frame = first + proc.before
    for label in ("AutoFit", "B Chat Mode [OFF]", "Models |", "P paste GGUF path", "fixture.gguf"):
        assert label in frame, label
    for label in ("Thinking", "MTP", "Context window", "GPU layers", "Temperature",
                  "Compaction", "Engine", "Decisions", "Output limit", "Check updates", "Vision", "Verify changes"):
        assert label not in frame, label
    return proc, frame


def save_and_exit(proc):
    """Commit a menu draft, return to the shell, and exit Carry without loading a model."""
    proc.send("\n")
    proc.expect_exact("Carry > ")
    proc.sendline("/exit")
    proc.expect(pexpect.EOF)
    proc.close()
    assert proc.exitstatus == 0


def click(proc, x, y):
    """Send an xterm SGR mouse click at zero-based screen coordinates."""
    proc.send(f"\x1b[<0;{x + 1};{y + 1}M\x1b[<0;{x + 1};{y + 1}m")
    time.sleep(.3)  # Distinguish single clicks from a double-click in ncurses.


with tempfile.TemporaryDirectory() as d:
    data = Path(d) / "data"
    (data / "models").mkdir(parents=True)
    (data / "models/fixture.gguf").write_bytes(b"GGUF")
    prefs = data / "carry.settings"
    # A legacy manual profile must not force beginners to use obsolete hardware settings.
    prefs.write_text('"models/fixture.gguf"\ncontext=49152\nlayers=0\nwarmth=65\noutput-cap=64000\n'
                     'thinking=on\nshow-thinking=off\ndecisions=0\nengine-choice=llama\n'
                     'engine-profile=llama 49152 0 0\nengine-profile=auto 32768 0 1\n')
    env = dict(os.environ, HOME=d, CARRY_DATA=str(data), TERM="xterm")
    c, frame = open_menu(env, 120)
    try:
        assert "[ON]" in frame  # Active AutoFit, not the saved manual context.
        save_and_exit(c)
        text = prefs.read_text()
        for value in ("context=0", "layers=-1", "warmth=25", "output-cap=0", "thinking=on",
                      "show-thinking=off", "decisions=0", "verify=0", "engine-choice=llama",
                      "last-fit=llama 49152 0 65 64000", "engine-profile=auto 32768 0 1"):
            assert value in text, text
    finally:
        c.close(force=True)

    c, frame = open_menu(env, 80)
    try:
        # Clicking Settings opens the entire panel. R may be clicked as well.
        click(c, 8, 4)
        c.expect_exact("R Last settings")
        click(c, 30, 0)
        c.send("x")
        save_and_exit(c)
        text = prefs.read_text()
        for value in ("context=49152", "layers=0", "warmth=65", "output-cap=64000",
                      "engine-profile=auto 32768 0 1", "decisions=0", "verify=1"):
            assert value in text, text
    finally:
        c.close(force=True)

    # The existing Y key and /consult must edit the same portable setting.
    c, frame = open_menu(env, 80)
    try:
        c.send("hy")
        save_and_exit(c)
        assert "decisions=1" in prefs.read_text() and "consult=" not in prefs.read_text()
    finally:
        c.close(force=True)
    c = pexpect.spawn(str(EXE), ["/consult off"], env=env, encoding="utf8", timeout=10)
    try:
        c.expect_exact("Decision Mode OFF")
        c.expect(pexpect.EOF)
        assert "decisions=0" in prefs.read_text() and "consult=" not in prefs.read_text()
    finally:
        c.close(force=True)

    prior = prefs.read_text()
    c, frame = open_menu(env, 120)
    try:
        assert "[ON]" in frame
        c.send("hrxq")
        c.expect(pexpect.EOF)
        assert prefs.read_text() == prior
    finally:
        c.close(force=True)

    c, frame = open_menu(env, 80)
    try:
        # A hidden numeric hotkey still opens Settings and performs its original action.
        c.send("o")
        c.expect_exact("0 Auto, or 16000..200000 tokens")
        c.send("72000\n")
        c.send("h")
        save_and_exit(c)
        text = prefs.read_text()
        assert "verify=1" in text and "output-cap=72000" in text and "last-fit=llama 0 -1 25 72000" in text
    finally:
        c.close(force=True)

    c, frame = open_menu(env, 120)
    try:
        # Directly pasted absolute quoted path; no prior P key required.
        external = Path(d) / "model with spaces.gguf"
        external.write_bytes(b"GGUF")
        c.send('"' + str(external) + '"\n')
        c.expect_exact("model with spaces.gguf")
        save_and_exit(c)
        assert str(external) in prefs.read_text()
    finally:
        c.close(force=True)

    # Pasted input must survive scrolling off the last terminal row.
    long_model = Path(d) / ("folder-" + "x"*110) / "model with spaces.gguf"
    long_model.parent.mkdir()
    long_model.write_bytes(b"GGUF")
    c, frame = open_menu(env, 80)
    try:
        c.send("p")
        c.expect_exact("Path or name")
        c.sendline('"'+str(long_model)+'"')
        save_and_exit(c)
        assert str(long_model) in prefs.read_text()
    finally:
        c.close(force=True)

    c, frame = open_menu(env, 120)
    try:
        # Compact first model row starts at y=6; mouse can select the Local API.
        click(c, 3, 6)
        save_and_exit(c)
        assert prefs.read_text().startswith('"" 1234\n')
    finally:
        c.close(force=True)

    c, frame = open_menu(env, 80)
    try:
        # Expand, collapse, and select the GGUF via keyboard without losing access.
        c.send("hh")
        c.send("\x1bOB")
        save_and_exit(c)
        assert '"models/fixture.gguf"' in prefs.read_text()
    finally:
        c.close(force=True)

print("PASS: default compact AutoFit, preserved manual fit, R restore, inactive profile retention, direct quoted paste, hidden hotkeys, keyboard/mouse settings and draft cancellation.")
