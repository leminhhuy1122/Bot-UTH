"""Run all backend test scripts in separate temporary copies of the demo DB.

Run from the repository with py -X utf8 tests/run_isolated.py.
No workspace .env, databases or API keys are copied to the test environment.
"""

import concurrent.futures
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

os.chdir(Path(__file__).resolve().parents[1])
with tempfile.TemporaryDirectory(prefix="uth-check-") as folder:
    temp = Path(folder) / "base"
    for p in [
        *Path("backend/app").rglob("*.py"),
        *Path("tests").glob("*.py"),
        *Path("docs").glob("*.json*"),
        *Path("docs").glob("*.csv"),
    ]:
        (temp / p).parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(p, temp / p)
    for d in ("frontend/src/data", "backend/data"):
        (temp / d).mkdir(parents=True, exist_ok=True)
    env = dict(
        os.environ,
        PYTHONUTF8="1",
        DATABASE_URL="sqlite://",
        DATABASE_URL_UNPOOLED="",
        RENDER="",
        RENDER_SERVICE_ID="",
        APP_ENV="test",
        JWT_SECRET_KEY=secrets.token_hex(32),
        OPENAI_API_KEY="",
        GROQ_API_KEY="",
        ANTHROPIC_AUTH_TOKEN="", GEMINI_API_KEY="",
        PYTHON_DOTENV_DISABLED="1",
    )

    def run(folder, args):
        return subprocess.run(
            [sys.executable, *args],
            cwd=folder,
            env=dict(env, PYTHONPATH=str(folder)),
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=240,
        )

    init = run(
        temp, ["-c", "from backend.app.main import app,init_database;init_database()"]
    )
    if init.returncode:
        print(init.stderr)
        sys.exit(1)

    def task(file):
        wd = Path(folder) / file.stem
        shutil.copytree(temp, wd)
        res = run(wd, [str(file.relative_to(temp))])
        out = res.stdout.strip().splitlines()
        print(file.name, "failed" if res.returncode else "ok", flush=True)
        print("\n".join(out if res.returncode else out[-3:]), flush=True)
        if res.returncode:
            print(res.stderr[-1000:], flush=True)
        return res.returncode

    files = [f for f in sorted((temp / "tests").glob("test_*.py"))]
    with concurrent.futures.ThreadPoolExecutor(4) as ex:
        sys.exit(int(any(list(ex.map(task, files)))))
