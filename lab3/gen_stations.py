import argparse
import random
import sys

from common import DATA

DEFAULT_STATIONS = [10, 25, 50, 100, 200, 411]


def load_stations() -> list[tuple[str, float]]:
    path = DATA / "weather_stations.csv"
    stations: dict[str, float] = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            name, _, temp = line.rpartition(";")     
            try:
                stations.setdefault(name, float(temp))
            except ValueError:
                continue                             
    return list(stations.items())


def station_file(k: int):
    return DATA / f"measurements_st{k}.txt"


def generate(stations: list[tuple[str, float]], rows: int, path, seed: int) -> None:
    rnd = random.Random(seed)
    batch = 100_000
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        left = rows
        while left:
            k = min(batch, left)
            left -= k
            out = []
            for name, mean in rnd.choices(stations, k=k):
                value = round(rnd.gauss(mean, 10.0), 1)
                value = min(99.9, max(-99.9, value)) + 0.0     
                out.append(f"{name};{value:.1f}\n")
            f.write("".join(out))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--stations", type=int, nargs="+", default=DEFAULT_STATIONS)
    p.add_argument("--rows", type=lambda s: int(s.replace("_", "")), default=10_000_000)
    p.add_argument("--seed", type=int, default=12345)
    a = p.parse_args()

    all_stations = load_stations()
    order = all_stations[:]
    random.Random(a.seed).shuffle(order)
    for k in a.stations:
        if k > len(order):
            sys.exit(f"В weather_stations.csv только {len(order)} станций, запрошено {k}")
        path = station_file(k)
        print(f"{path.name}: {k} станций, {a.rows:_} строк ...", flush=True)
        generate(order[:k], a.rows, path, a.seed + k)


if __name__ == "__main__":
    main()
