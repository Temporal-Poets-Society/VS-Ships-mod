"""Independent pieces of one job, on several cores. One set of workers serves the whole run; `warm` starts them beside the first
steps, as each takes a second to start."""
import concurrent.futures
import functools
import os
import pickle
import tempfile
import threading

WORKERS = min(8, (os.cpu_count() or 2) // 2)
_lock = threading.Lock()


@functools.cache
def _pool():
    return concurrent.futures.ProcessPoolExecutor(WORKERS)


def warm():
    def start():
        with _lock:
            concurrent.futures.wait([_pool().submit(os.getpid) for _ in range(WORKERS)])
    if WORKERS > 1:
        threading.Thread(target=start, daemon=True).start()


@functools.lru_cache(1)
def _thing(path):
    with open(path, "rb") as f:
        return pickle.load(f)


def _call(path, method, row):
    return getattr(_thing(path), method)(*row)


def spread(thing, method, rows):
    """[thing.method(*row) for row in rows]. Every worker has its own copy of `thing`: what the method changes in it is lost."""
    if WORKERS < 2 or len(rows) < 2:
        return [getattr(thing, method)(*r) for r in rows]
    f, path = tempfile.mkstemp(suffix=".pkl")
    try:
        with os.fdopen(f, "wb") as out:
            pickle.dump(thing, out, 5)
        with _lock:
            return list(_pool().map(_call, [path] * len(rows), [method] * len(rows), rows))
    finally:
        os.remove(path)
