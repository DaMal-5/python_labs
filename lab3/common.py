import csv
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import psutil

LAB3 = Path(__file__).resolve().parent          
ROOT = LAB3.parent                         
DATA = ROOT / "data"
RESULTS = LAB3 / "results"
FIGURES = LAB3 / "figures"

VERSIONS = ["v1-dict", "v2-class", "v3-bytes", "v4-rawbytes", "v5-slots"]
FIRST, LAST = VERSIONS[0], VERSIONS[-1]

SIZES = {
    "1m": (1_000_000, DATA / "measurements_1m.txt"),
    "10m": (10_000_000, DATA / "measurements_10m.txt"),
    "100m": (100_000_000, DATA / "measurements_100m.txt"),
}

RUNS = 5          
RUNS_100M = 3     

BASE_ENV = {**os.environ, "PYTHONIOENCODING": "utf-8"}


def version_script(version: str) -> Path:
    return LAB3 / "versions" / version / "main.py"


def require_file(path: Path) -> None:
    if not path.exists():
        sys.exit(f"Нет файла {path}. Сгенерируйте его (см. гайд, шаг подготовки данных).")


def run_measured(script: Path, args: list[str], env: dict | None = None) -> dict:
    """Один запуск скрипта через runner.py как отдельного процесса.

    Возвращает реальное время, user/sys и пиковую память; при ненулевом
    коде возврата бросает RuntimeError.
    """
    cmd = [sys.executable, str(LAB3 / "runner.py"), str(script), *args]
    start = time.perf_counter()
    r = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                       text=True, encoding="utf-8", errors="replace",
                       env={**BASE_ENV, **(env or {})})
    wall = time.perf_counter() - start
    if r.returncode != 0:
        raise RuntimeError(f"{script} завершился с кодом {r.returncode}:\n{r.stderr}")
    runner_line = [ln for ln in r.stderr.splitlines() if ln.startswith("RUNNER ")][-1]
    _, user, sys_, peak = runner_line.split()
    extra = [ln for ln in r.stderr.splitlines() if ln.startswith("PHASES ")]
    result = {"wall_s": wall, "user_s": float(user), "sys_s": float(sys_),
              "max_rss_mb": int(peak) / 2**20}
    if extra: 
        for item in extra[-1].split()[1:]:
            key, value = item.split("=")
            result[f"{key}_s"] = float(value)
    return result


def monitor_process(cmd: list[str], interval: float = 0.05, env: dict | None = None) -> tuple[float, list[dict]]:

    start = time.perf_counter()
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                            env={**BASE_ENV, **(env or {})})
    samples: list[dict] = []
    try:
        ps = psutil.Process(proc.pid)
    except psutil.Error:
        ps = None
    while proc.poll() is None and ps is not None:
        try:
            procs = [ps, *ps.children(recursive=True)]
            cpu = rss = 0.0
            alive = 0
            for p in procs:
                try:
                    t = p.cpu_times()
                    cpu += t.user + t.system
                    rss += p.memory_info().rss
                    alive += 1
                except psutil.Error:
                    pass                    
            samples.append({"t": time.perf_counter() - start, "cpu_s": cpu,
                            "rss_mb": rss / 2**20, "nproc": alive})
        except psutil.Error:
            break
        time.sleep(interval)
    _, err = proc.communicate()
    wall = time.perf_counter() - start
    if proc.returncode != 0:
        raise RuntimeError(f"{cmd} завершился с кодом {proc.returncode}:\n{err.decode(errors='replace')}")
    return wall, samples


def append_rows(path: Path, rows: list[dict]) -> None:
    """Дописывает строки в CSV (создаёт файл с заголовком при необходимости)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    new_file = not path.exists()
    fields = list(rows[0].keys())
    if not new_file:
        with open(path, encoding="utf-8") as f:
            fields = next(csv.reader(f))
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        if new_file:
            w.writeheader()
        w.writerows(rows)


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")
