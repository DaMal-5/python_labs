import math
import mmap
import os
import sys
from collections.abc import Iterable, Iterator

from stats import StationStats

READ = os.environ.get("READ", "lines")
CHUNK = int(float(os.environ.get("CHUNK_MB", "16")) * (1 << 20))
LOOP = os.environ.get("LOOP", "split")



def batches_lines(f) -> Iterator[Iterable[bytes]]:
    yield f                                 


def batches_chunks(f) -> Iterator[Iterable[bytes]]:
    tail = b""
    while True:
        block = f.read(CHUNK)
        if not block:
            break
        block = tail + block
        end = block.rfind(b"\n")            
        tail = block[end + 1:]
        yield block[:end].split(b"\n")       
    if tail:
        yield [tail]


def batches_mmap(f) -> Iterator[Iterable[bytes]]:
    with mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as mm:
        yield iter(mm.readline, b"")



def loop_split(batches, stats: dict) -> None:
    for batch in batches:
        for line in batch:
            parts = line.split(b";")
            station = parts[0]
            temperature = float(parts[1])
            if station not in stats:
                stats[station] = StationStats(temperature)
            else:
                stats[station].update(temperature)


def loop_partition(batches, stats: dict) -> None:
    for batch in batches:
        for line in batch:
            station, _, value = line.partition(b";")
            temperature = float(value)
            if station not in stats:
                stats[station] = StationStats(temperature)
            else:
                stats[station].update(temperature)


def loop_find(batches, stats: dict) -> None:
    for batch in batches:
        for line in batch:
            pos = line.find(b";")
            station = line[:pos]
            temperature = float(line[pos + 1:])
            if station not in stats:
                stats[station] = StationStats(temperature)
            else:
                stats[station].update(temperature)


def loop_int10(batches, stats: dict) -> None:
    for batch in batches:
        for line in batch:
            parts = line.split(b";")
            station = parts[0]
            temperature = int(parts[1].replace(b".", b""))  
            if station not in stats:
                stats[station] = StationStats(temperature)
            else:
                stats[station].update(temperature)


def loop_list(batches, stats: dict) -> None:
    for batch in batches:
        for line in batch:
            parts = line.split(b";")
            station = parts[0]
            temperature = float(parts[1])
            s = stats.get(station)
            if s is None:
                stats[station] = [temperature, temperature, temperature, 1]
            else:
                if temperature < s[0]:
                    s[0] = temperature
                if temperature > s[1]:
                    s[1] = temperature
                s[2] += temperature
                s[3] += 1


READERS = {"lines": batches_lines, "chunks": batches_chunks, "mmap": batches_mmap}
LOOPS = {"split": loop_split, "partition": loop_partition, "find": loop_find,
         "int10": loop_int10, "list": loop_list}


def format_stats(s) -> str:
    if LOOP == "int10":                   
        mean10 = (2 * s.sum + s.count) // (2 * s.count)  
        return f"{s.min / 10:.1f};{mean10 / 10:.1f};{s.max / 10:.1f}"
    if LOOP == "list":
        low, high, total, count = s
        mean = math.floor(total / count * 10 + 0.5) / 10
        return f"{low:.1f};{mean:.1f};{high:.1f}"
    return repr(s)


def read_measurements(filename: str) -> dict:
    stats: dict = {}
    with open(filename, "rb") as f:
        LOOPS[LOOP](READERS[READ](f), stats)
    return stats


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) != 2:
        print("ошибка: укажите путь к файлу.", file=sys.stderr)
        sys.exit(1)
    if READ not in READERS or LOOP not in LOOPS:
        print(f"ошибка: неизвестный вариант READ={READ} LOOP={LOOP}", file=sys.stderr)
        sys.exit(1)
    try:
        stats = read_measurements(sys.argv[1])
    except FileNotFoundError:
        print("Файл не найден", file=sys.stderr)
        sys.exit(1)
    for station in sorted(stats):
        print(f"{station.decode('utf-8')};{format_stats(stats[station])}")


if __name__ == "__main__":
    main()
