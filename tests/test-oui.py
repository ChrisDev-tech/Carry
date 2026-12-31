"""Offline OUI lookup accepts literal MAC forms and rejects malformed patterns."""
from pathlib import Path
import shutil
import subprocess
import tempfile

root=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as tmp:
    folder=Path(tmp)
    script=folder/"lookup.sh"
    shutil.copyfile(root/"oui/lookup.sh",script)
    (folder/"oui.txt").write_text("28-6F-B9   (hex)\t\tFixture Vendor\r\n")
    result=subprocess.run(["bash",script,"28:6f:b9:01:02:03","286FB9","286f.b901.0203","28-6F-B9","FF-FF-FF"],
                          text=True,capture_output=True,check=True)
    assert result.stdout.count("28-6F-B9 | Fixture Vendor")==4,result.stdout
    assert "FF-FF-FF | UNKNOWN" in result.stdout
    result=subprocess.run(["bash",script,".*"],text=True,capture_output=True)
    assert result.returncode==2 and "INVALID | UNKNOWN" in result.stdout
print("PASS: literal offline OUI lookup and invalid input handling.")
