import random
import sys
import timeit
import tracemalloc
from dataclasses import dataclass

import pandas as pd

from common import RESULTS

N_VALUES = 1000     
NUMBER = 1000          
REPEAT = 15


class StatsClass:
    def __init__(self, v: float) -> None:
        self._min = self._max = self._sum = v
        self._count = 1

    def update(self, v: float) -> None:
        if v < self._min:
            self._min = v
        if v > self._max:
            self._max = v
        self._sum += v
        self._count += 1


class StatsSlotsPlain:
    __slots__ = ("_min", "_max", "_sum", "_count")

    def __init__(self, v: float) -> None:
        self._min = self._max = self._sum = v
        self._count = 1

    def update(self, v: float) -> None:
        if v < self._min:
            self._min = v
        if v > self._max:
            self._max = v
        self._sum += v
        self._count += 1


@dataclass
class StatsDataclass:
    min: float
    max: float
    sum: float
    count: int

    def update(self, v: float) -> None:
        if v < self.min:
            self.min = v
        if v > self.max:
            self.max = v
        self.sum += v
        self.count += 1


@dataclass(slots=True)
class StatsDataclassSlots:
    min: float
    max: float
    sum: float
    count: int

    def update(self, v: float) -> None:
        if v < self.min:
            self.min = v
        if v > self.max:
            self.max = v
        self.sum += v
        self.count += 1


METHODS = {
    "empty-loop": ("", "for v in values:\n    pass"),
    "list": ("s = [0.0, 0.0, 0.0, 0]",
             "for v in values:\n"
             "    if v < s[0]:\n        s[0] = v\n"
             "    if v > s[1]:\n        s[1] = v\n"
             "    s[2] += v\n    s[3] += 1"),
    "dict": ("s = {'min': 0.0, 'max': 0.0, 'sum': 0.0, 'count': 0}",
             "for v in values:\n"
             "    if v < s['min']:\n        s['min'] = v\n"
             "    if v > s['max']:\n        s['max'] = v\n"
             "    s['sum'] += v\n    s['count'] += 1"),
    "class": ("s = StatsClass(0.0)", "for v in values:\n    s.update(v)"),
    "class-slots": ("s = StatsSlotsPlain(0.0)", "for v in values:\n    s.update(v)"),
    "dataclass": ("s = StatsDataclass(0.0, 0.0, 0.0, 0)", "for v in values:\n    s.update(v)"),
    "dataclass-slots": ("s = StatsDataclassSlots(0.0, 0.0, 0.0, 0)", "for v in values:\n    s.update(v)"),
}

FACTORIES = {
    "list": lambda v: [v, v, v, 1],
    "dict": lambda v: {"min": v, "max": v, "sum": v, "count": 1},
    "class": lambda v: StatsClass(v),
    "class-slots": lambda v: StatsSlotsPlain(v),
    "dataclass": lambda v: StatsDataclass(v, v, v, 1),
    "dataclass-slots": lambda v: StatsDataclassSlots(v, v, v, 1),
}


def memory_per_object(factory, n: int = 10_000) -> float:
    values = [float(i) + 0.5 for i in range(n)]    
    tracemalloc.start()
    before = tracemalloc.take_snapshot()
    objs = [factory(v) for v in values]
    after = tracemalloc.take_snapshot()
    tracemalloc.stop()
    size = sum(s.size_diff for s in after.compare_to(before, "filename"))
    size -= sys.getsizeof(objs)                   
    return size / n


def main() -> None:
    rnd = random.Random(1)
    values = [round(rnd.uniform(-50, 50), 1) for _ in range(N_VALUES)]
    g = {**globals(), "values": values}
    rows = []
    for name, (setup, stmt) in METHODS.items():
        times = timeit.repeat(stmt, setup=setup, repeat=REPEAT, number=NUMBER, globals=g)
        for i, t in enumerate(times, 1):
            rows.append({"method": name, "repeat": i,
                         "ns_per_update": t / (NUMBER * N_VALUES) * 1e9})
        print(f"{name:16} min {min(times) / (NUMBER * N_VALUES) * 1e9:6.1f} нс", flush=True)
    df = pd.DataFrame(rows).assign(python=sys.version.split()[0])
    RESULTS.mkdir(exist_ok=True)
    df.to_csv(RESULTS / "micro.csv", index=False)

    mem = pd.DataFrame([{"method": k, "bytes_per_object": memory_per_object(f)}
                        for k, f in FACTORIES.items()])
    mem.to_csv(RESULTS / "micro_mem.csv", index=False)
    print(mem.to_string(index=False))


if __name__ == "__main__":
    main()
