#!/usr/bin/env python3
"""Run the tests, then build dist/paisa-trail.zip (the installable skill)."""
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).parent
SKILL = ROOT / "skills" / "paisa-trail"
DIST = ROOT / "dist"
SKIP = {"__pycache__", ".DS_Store", ".pytest_cache"}


def main():
    r = subprocess.run([sys.executable, str(ROOT / "tests" / "test_pipeline.py")], capture_output=True, text=True)
    if r.returncode:
        print(r.stdout, r.stderr)
        sys.exit("Tests failed; not building.")
    DIST.mkdir(exist_ok=True)
    out = DIST / "paisa-trail.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(SKILL.rglob("*")):
            if f.is_file() and not SKIP & set(f.parts):
                z.write(f, Path("paisa-trail") / f.relative_to(SKILL))
        # The dashboard page ships inside the skill, so Claude can build the dashboard offline.
        z.write(ROOT / "assets" / "dashboard.html", Path("paisa-trail") / "assets" / "dashboard.html")
        z.write(ROOT / "assets" / "look.json", Path("paisa-trail") / "assets" / "look.json")
    print(f"Built {out.relative_to(ROOT)} ({out.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
