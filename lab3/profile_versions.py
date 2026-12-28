import argparse
import pstats
import subprocess
import sys
from pathlib import Path

import pandas as pd

from common import BASE_ENV, RESULTS, SIZES, VERSIONS, require_file, version_script


def func_label(file: str, line: int, func: str) -> str:
    """Короткое имя функции для таблиц и тепловой карты."""
    if file == "~":                                    
        return func.replace("<method '", "").replace("' of '", " ").replace("' objects>", "") \
                   .replace("<built-in method ", "").replace(">", "")
    return f"{Path(file).name}:{func}"


def profile_to_frame(prof: Path, version: str) -> pd.DataFrame:
    stats = pstats.Stats(str(prof)).stats
    rows = []
    for (file, line, func), (cc, ncalls, tottime, cumtime, callers) in stats.items():
        rows.append({"version": version, "func": func_label(file, line, func),
                     "file": Path(file).name, "line": line, "ncalls": ncalls,
                     "tottime": tottime, "cumtime": cumtime})
    return pd.DataFrame(rows)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--size", default="10m", choices=list(SIZES))
    p.add_argument("--versions", nargs="+", default=VERSIONS)
    a = p.parse_args()
    rows, path = SIZES[a.size]
    require_file(path)
    out_dir = RESULTS / "prof"
    out_dir.mkdir(parents=True, exist_ok=True)
    frames = []
    for v in a.versions:
        prof = out_dir / f"{v}.prof"
        print(f"cProfile {v} на {path.name} ...", flush=True)
        subprocess.run([sys.executable, "-m", "cProfile", "-o", str(prof),
                        str(version_script(v)), str(path)],
                       stdout=subprocess.DEVNULL, check=True, env=BASE_ENV)
        frames.append(profile_to_frame(prof, v).assign(size=a.size, rows=rows))
    df = pd.concat(frames, ignore_index=True)
    df.to_csv(RESULTS / "profile.csv", index=False)
    top = df.sort_values("tottime", ascending=False).groupby("version").head(5)
    print(top[["version", "func", "ncalls", "tottime"]].to_string(index=False))


if __name__ == "__main__":
    main()
