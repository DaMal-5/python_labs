import os
import sys
from multiprocessing import Pool

from stats import StationStats

BLOCK = 16 << 20        


def split_file(filename: str, parts: int) -> list[tuple[int, int]]:
    """Границы частей [start, end), выровненные по символу '\\n'."""
    size = os.path.getsize(filename)
    bounds = [0]
    with open(filename, "rb") as f:
        for i in range(1, parts):
            f.seek(size * i // parts)
            f.readline()                   
            bounds.append(min(f.tell(), size))
    bounds.append(size)
    return [(a, b) for a, b in zip(bounds, bounds[1:]) if a < b]


def process_part(args: tuple[str, int, int]) -> dict[bytes, tuple[int, int, int, int]]:
    filename, start, end = args
    stats: dict[bytes, StationStats] = {}
    with open(filename, "rb") as f:
        f.seek(start)
        left = end - start
        tail = b""
        while left > 0:
            block = f.read(min(BLOCK, left))
            if not block:
                break
            left -= len(block)
            block = tail + block
            cut = block.rfind(b"\n")
            tail = block[cut + 1:]
            for line in block[:cut].split(b"\n"):
                parts = line.split(b";")
                station = parts[0]
                temperature = int(parts[1].replace(b".", b""))  
                if station not in stats:
                    stats[station] = StationStats(temperature)
                else:
                    stats[station].update(temperature)
    return {k: (s.min, s.max, s.sum, s.count) for k, s in stats.items()}


def from_tuple(t: tuple[int, int, int, int]) -> StationStats:
    s = StationStats(t[0])
    s._max, s._sum, s._count = t[1], t[2], t[3]
    return s


def read_measurements(filename: str, workers: int) -> dict[bytes, StationStats]:
    tasks = [(filename, a, b) for a, b in split_file(filename, workers)]
    result: dict[bytes, StationStats] = {}
    if workers == 1:
        partials = [process_part(t) for t in tasks]
    else:
        with Pool(workers) as pool:
            partials = pool.map(process_part, tasks)
    for part in partials:
        for station, t in part.items():
            if station in result:
                result[station].merge(from_tuple(t))
            else:
                result[station] = from_tuple(t)
    return result


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) != 2:
        print("ошибка: укажите путь к файлу.", file=sys.stderr)
        sys.exit(1)
    workers = int(os.environ.get("WORKERS", os.cpu_count() or 1))
    if not os.path.exists(sys.argv[1]):
        print("Файл не найден", file=sys.stderr)
        sys.exit(1)
    stats = read_measurements(sys.argv[1], workers)
    for station in sorted(stats):
        s = stats[station]
        mean10 = (2 * s.sum + s.count) // (2 * s.count)    
        print(f"{station.decode('utf-8')};{s.min / 10:.1f};{mean10 / 10:.1f};{s.max / 10:.1f}")


if __name__ == "__main__":
    main()
