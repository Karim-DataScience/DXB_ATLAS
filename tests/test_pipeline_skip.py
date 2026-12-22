import subprocess
import sys

HERE = __file__.rsplit("tests", 1)[0] + "src"


def test_skip_rejects_unknown_steps_without_running_anything():
    r = subprocess.run([sys.executable, HERE + "/run_pipeline.py", "--skip", "99_inconnue"], capture_output=True, text=True, timeout=60)
    assert r.returncode != 0 and "99_inconnue" in (r.stderr + r.stdout)
