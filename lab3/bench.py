"""Скрипт замеров производительности (части 1-2 задания lab3).

Каждая конфигурация запускается отдельным процессом через runner.py,
вывод отбрасывается. Перед серией -- один прогревочный запуск без
записи (файл попадает в кеш ОС). Для каждого запуска сохраняются
реальное время, user, sys, пиковая память и значения всех факторов.

Эксперименты (результаты -- в lab3/results/*.csv, длинный формат):

    uv run lab3/bench.py versions   # все версии x 1, 10, 100 млн строк  -> bench_versions.csv
    uv run lab3/bench.py variants   # варианты улучшений на 10 млн      -> bench_variants.csv
    uv run lab3/bench.py phases     # фазы, 1 и 10 млн строк             -> bench_phases.csv
    uv run lab3/bench.py stations   # число станций, 2 версии            -> bench_stations.csv
    uv run lab3/bench.py parallel   # (необязательно) число процессов   -> bench_parallel.csv
    uv run lab3/bench.py recheck --version v5-slots --size 10m   # повтор на защите

Общие ключи:
    --runs N     число запусков (по умолчанию 5; на 100 млн -- 3)
    --resume     пропускать уже измеренные конфигурации (если замер прервали);
                 без --resume запрошенные конфигурации перемеряются заново,
                 а строки остальных конфигураций в CSV сохраняются
    --sizes ...  ограничить размеры файлов (например: --sizes 1m 10m)
"""
import argparse
import os
import sys
from pathlib import Path

import pandas as pd

from common import (FIRST, LAB3, LAST, RESULTS, RUNS, RUNS_100M, SIZES, VERSIONS,
                    append_rows, monitor_process, now, require_file, run_measured,
                    version_script)

TUNED = LAB3 / "variants" / "tuned" / "main.py"
CHUNKS_MB = [0.0625, 0.25, 1, 4, 16, 64, 256]          # >= 5 значений параметра
LOOPS = ["split", "partition", "find", "int10", "list"]
STATIONS = [10, 25, 50, 100, 200, 411]

KEY_COLUMNS = ["version", "variant", "size", "stations", "workers"]


def file_info(size: str) -> tuple[int, Path, float]:
    rows, path = SIZES[size]
    require_file(path)
    return rows, path, path.stat().st_size / 2**20


def done_configs(csv_path: Path) -> tuple[set[tuple], list[str]]:
    """Уже измеренные конфигурации (для --resume) и столбцы-ключи."""
    if not csv_path.exists():
        return set(), KEY_COLUMNS
    df = pd.read_csv(csv_path, dtype=str).fillna("")
    keys = [c for c in KEY_COLUMNS if c in df.columns]
    return {tuple(r) for r in df[keys].itertuples(index=False)}, keys


def run_series(csv_path: Path, configs: list[dict], runs: int, resume: bool) -> None:
    """configs: список словарей с ключами
    script, path, env, runs (необязательно) и столбцами факторов."""
    def factors_of(cfg: dict) -> dict:
        return {k: v for k, v in cfg.items() if k not in ("script", "path", "env", "runs")}

    done, keys = done_configs(csv_path)
    if not resume and csv_path.exists():
        # перемеряем только запрошенные конфигурации: их старые строки удаляются,
        # остальные (например, другие размеры файла) сохраняются
        planned = {tuple(str(factors_of(c).get(k, "")) for k in keys) for c in configs}
        old = pd.read_csv(csv_path, dtype=str).fillna("")
        keep = [tuple(r) not in planned for r in old[keys].itertuples(index=False)]
        old[keep].to_csv(csv_path, index=False)
        done = set()
    for cfg in configs:
        factors = factors_of(cfg)
        key = tuple(str(factors.get(k, "")) for k in keys)
        if key in done:
            print(f"пропуск (уже есть): {factors}")
            continue
        n = cfg.get("runs", runs)
        print(f"{factors}  прогрев + {n} запусков", flush=True)
        run_measured(cfg["script"], [str(cfg["path"])], cfg.get("env"))      # прогрев
        rows = []
        for run in range(1, n + 1):
            r = run_measured(cfg["script"], [str(cfg["path"])], cfg.get("env"))
            print(f"   run {run}: {r['wall_s']:.3f} с, {r['max_rss_mb']:.1f} МБ", flush=True)
            rows.append({**factors, "run": run, **r, "timestamp": now()})
        append_rows(csv_path, rows)


def base_factors(version: str, size: str, variant: str = "") -> dict:
    rows, path, mb = file_info(size)
    return {"version": version, "variant": variant, "size": size, "rows": rows,
            "file_mb": round(mb, 3), "path": path}


def cmd_versions(a) -> None:
    configs = []
    for size in a.sizes or list(SIZES):
        for v in VERSIONS:
            cfg = base_factors(v, size)
            cfg["script"] = version_script(v)
            if size == "100m":
                cfg["runs"] = a.runs_100m
            configs.append(cfg)
    run_series(RESULTS / "bench_versions.csv", configs, a.runs, a.resume)


def cmd_variants(a) -> None:
    size = a.size
    configs = []

    def add(variant: str, read: str, chunk_mb: float | str, loop: str) -> None:
        cfg = base_factors(LAST, size, variant)
        cfg.update({"read": read, "chunk_mb": chunk_mb, "loop": loop, "script": TUNED,
                    "env": {"READ": read, "CHUNK_MB": str(chunk_mb or 16), "LOOP": loop}})
        configs.append(cfg)

    add("base", "lines", "", "split")                      # = v5-slots
    for mb in CHUNKS_MB:                                   # фактор 1: размер блока
        add(f"chunks-{mb:g}MB", "chunks", mb, "split")
    add("mmap", "mmap", "", "split")                       # фактор 2: способ чтения
    for loop in LOOPS[1:]:                                 # фактор 3: разбор и хранение
        add(f"loop-{loop}", "lines", "", loop)
    run_series(RESULTS / "bench_variants.csv", configs, a.runs, a.resume)


def cmd_phases(a) -> None:
    configs = []
    for size in a.sizes or ["1m", "10m"]:
        for v in VERSIONS:
            cfg = base_factors(v, size, "phases")
            cfg["script"] = LAB3 / "phases" / v / "main.py"
            configs.append(cfg)
    run_series(RESULTS / "bench_phases.csv", configs, a.runs, a.resume)


def cmd_stations(a) -> None:
    from gen_stations import station_file
    configs = []
    for k in a.stations:
        path = station_file(k)
        require_file(path)
        rows = sum(1 for _ in open(path, "rb"))
        for v in a.versions:
            configs.append({"version": v, "variant": "", "size": f"st{k}", "stations": k,
                            "rows": rows, "file_mb": round(path.stat().st_size / 2**20, 3),
                            "path": path, "script": version_script(v)})
    run_series(RESULTS / "bench_stations.csv", configs, a.runs, a.resume)


def cmd_parallel(a) -> None:
    """Параллельная версия: ресурсы дочерних процессов измеряются снаружи
    периодическим опросом psutil (раздел 5.4, последний абзац)."""
    rows_n, path, mb = file_info(a.size)
    script = LAB3 / "parallel" / "main.py"
    csv_path = RESULTS / "bench_parallel.csv"
    if not a.resume and csv_path.exists():
        csv_path.unlink()
    max_n = a.max_workers or os.cpu_count() or 1
    for n in range(1, max_n + 1):
        env = {"WORKERS": str(n)}
        cmd = [sys.executable, str(script), str(path)]
        print(f"workers={n}: прогрев + {a.runs} запусков", flush=True)
        monitor_process(cmd, env=env)
        out = []
        for run in range(1, a.runs + 1):
            wall, samples = monitor_process(cmd, env=env)
            s = pd.DataFrame(samples)
            out.append({"version": "parallel", "variant": "", "size": a.size, "workers": n,
                        "rows": rows_n, "file_mb": round(mb, 3), "run": run, "wall_s": wall,
                        "cpu_s": s["cpu_s"].max() if len(s) else float("nan"),
                        "max_rss_mb": s["rss_mb"].max() if len(s) else float("nan"),
                        "samples": len(s), "timestamp": now()})
            print(f"   run {run}: {wall:.3f} с", flush=True)
        append_rows(csv_path, out)


def cmd_recheck(a) -> None:
    """Повтор одной конфигурации на защите и сравнение с сохранённой медианой."""
    cfg = base_factors(a.version, a.size)
    script = version_script(a.version)
    run_measured(script, [str(cfg["path"])])
    new = pd.DataFrame([run_measured(script, [str(cfg["path"])]) for _ in range(a.runs)])
    saved = pd.read_csv(RESULTS / "bench_versions.csv")
    saved = saved[(saved["version"] == a.version) & (saved["size"] == a.size)]
    new_med, old_med = new["wall_s"].median(), saved["wall_s"].median()
    print(f"новые запуски: {', '.join(f'{x:.3f}' for x in new['wall_s'])}")
    print(f"медиана сейчас {new_med:.3f} с, сохранённая {old_med:.3f} с, "
          f"разница {100 * (new_med / old_med - 1):+.1f} %")
    q1, q3 = saved["wall_s"].quantile([0.25, 0.75])
    print(f"сохранённые: min {saved['wall_s'].min():.3f}, IQR [{q1:.3f}; {q3:.3f}], "
          f"max {saved['wall_s'].max():.3f}")
    append_rows(RESULTS / "recheck.csv", [{"version": a.version, "size": a.size, "run": i + 1,
                                           **r, "timestamp": now()}
                                          for i, r in new.iterrows()])


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ["versions", "variants", "phases", "stations", "parallel", "recheck"]:
        s = sub.add_parser(name)
        s.add_argument("--runs", type=int, default=RUNS)
        s.add_argument("--resume", action="store_true")
        if name in ("versions", "phases"):
            s.add_argument("--sizes", nargs="+", choices=list(SIZES))
            s.add_argument("--runs-100m", type=int, default=RUNS_100M)
        if name in ("variants", "parallel", "recheck"):
            s.add_argument("--size", default="10m", choices=list(SIZES))
        if name == "stations":
            s.add_argument("--stations", type=int, nargs="+", default=STATIONS)
            s.add_argument("--versions", nargs="+", default=[FIRST, LAST])
        if name == "parallel":
            s.add_argument("--max-workers", type=int, default=0)
        if name == "recheck":
            s.add_argument("--version", default=LAST, choices=VERSIONS)
    a = p.parse_args()
    globals()[f"cmd_{a.cmd}"](a)


if __name__ == "__main__":
    main()
