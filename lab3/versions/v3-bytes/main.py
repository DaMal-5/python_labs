import sys

from stats import StationStats


def read_measurements(filename: str) -> dict[str, StationStats]:
    city_stats: dict[str, StationStats] = {}
    with open(filename, "rb") as f:
        for line in f:
            parts = line.split(b";")
            station = parts[0].decode("utf-8")
            temperature = float(parts[1])

            if station not in city_stats:
                city_stats[station] = StationStats(temperature)
            else:
                city_stats[station].update(temperature)
    return city_stats


def print_sorted(city_stats: dict[str, StationStats]) -> None:
    for station in sorted(city_stats.keys()):
        print(f"{station};{city_stats[station]}")


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) != 2:
        print("ошибка: укажите путь к файлу.", file=sys.stderr)
        sys.exit(1)

    filename = sys.argv[1]

    try:
        stats = read_measurements(filename)
    except FileNotFoundError:
        print("Файл не найден", file=sys.stderr)
        sys.exit(1)

    print_sorted(stats)


if __name__ == "__main__":
    main()
