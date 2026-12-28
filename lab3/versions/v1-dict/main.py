import math
import sys


def read_measurements(filename: str) -> dict[str, list[float]]:
    city_stats: dict[str, list[float]] = {}
    with open(filename, encoding="utf-8") as f:
        for line in f:
            parts = line.split(";")
            station = parts[0]
            temperature = float(parts[1])

            if station not in city_stats:
                city_stats[station] = [temperature, temperature, temperature, 1]
            else:
                stats = city_stats[station]
                if temperature < stats[0]:
                    stats[0] = temperature
                if temperature > stats[1]:
                    stats[1] = temperature
                stats[2] += temperature
                stats[3] += 1
    return city_stats


def round_half_up(value: float) -> float:
    return math.floor(value * 10 + 0.5) / 10


def print_sorted(city_stats: dict[str, list[float]]) -> None:
    for station in sorted(city_stats.keys()):
        low, high, total, count = city_stats[station]
        mean = round_half_up(total / count)
        print(f"{station};{low:.1f};{mean:.1f};{high:.1f}")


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
