import argparse
import os
import sys

import pandas as pd

from common import FIRST, LAB3, LAST, RESULTS, SIZES, monitor_process, require_file, version_script


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--size", default="10m", choices=list(SIZES))
    p.add_argument("--versions", nargs="+", default=[FIRST, LAST])
    p.add_argument("--interval", type=float, default=0.05)
    p.add_argument("--parallel", action="store_true")
    a = p.parse_args()
    rows, path = SIZES[a.size]
    require_file(path)

    jobs = [(v, [sys.executable, str(version_script(v)), str(path)], None) for v in a.versions]
    if a.parallel:
        n = os.cpu_count() or 1
        jobs.append((f"parallel-{n}", [sys.executable, str(LAB3 / "parallel" / "main.py"), str(path)],
                     {"WORKERS": str(n)}))
    frames = []
    for name, cmd, env in jobs:
        print(f"trace {name} ...", flush=True)
        monitor_process(cmd, a.interval, env)                 # прогрев
        wall, samples = monitor_process(cmd, a.interval, env)
        frames.append(pd.DataFrame(samples).assign(version=name, size=a.size, wall_s=wall))
        print(f"   {wall:.2f} с, {len(samples)} отсчётов")
    pd.concat(frames, ignore_index=True).to_csv(RESULTS / "trace.csv", index=False)


if __name__ == "__main__":
    main()
