import sys
import time
from itertools import islice
import math

BATCH = 100_000


def read_measurements(filename: str) -> tuple[dict, dict[str, float]]:
    city_stats: dict = {}
    phases = {"read": 0.0, "parse": 0.0, "agg": 0.0}
    clock = time.perf_counter
    with open(filename, encoding="utf-8") as f:
        while True:
            t0 = clock()
            lines = list(islice(f, BATCH))                    
            t1 = clock()
            phases["read"] += t1 - t0
            if not lines:
                break
            parts = [line.split(";") for line in lines]        
            stations = [p[0] for p in parts]
            temps = [float(p[1]) for p in parts]
            t2 = clock()
            phases["parse"] += t2 - t1
            for station, temperature in zip(stations, temps):  
                if station not in city_stats:
                    city_stats[station] = [temperature, temperature, temperature, 1]
                else:
                    s = city_stats[station]
                    if temperature < s[0]:
                        s[0] = temperature
                    if temperature > s[1]:
                        s[1] = temperature
                    s[2] += temperature
                    s[3] += 1
            phases["agg"] += clock() - t2
    return city_stats, phases


def print_sorted(city_stats: dict) -> None:
    for station in sorted(city_stats.keys()):
        low, high, total, count = city_stats[station]
        mean = math.floor(total / count * 10 + 0.5) / 10
        print(f"{station};{low:.1f};{mean:.1f};{high:.1f}")


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) != 2:
        print("ошибка: укажите путь к файлу.", file=sys.stderr)
        sys.exit(1)
    try:
        stats, phases = read_measurements(sys.argv[1])
    except FileNotFoundError:
        print("Файл не найден", file=sys.stderr)
        sys.exit(1)
    t0 = time.perf_counter()
    print_sorted(stats)
    sys.stdout.flush()
    phases["out"] = time.perf_counter() - t0
    print("PHASES " + " ".join(f"{k}={v:.6f}" for k, v in phases.items()), file=sys.stderr)


if __name__ == "__main__":
    main()
