"""Safe demo load: keeps every CPU core busy for a fixed time, then stops by itself.

It only burns CPU in its own processes. It reads no files, touches no network,
and changes nothing on the system. Ctrl+C stops it early.

Usage: python3 scripts/demo_load.py [seconds]   (default 60)
"""
import os
import sys
import time
from multiprocessing import Process


def spin(seconds):
    end = time.time() + seconds
    while time.time() < end:
        pass


if __name__ == "__main__":
    seconds = int(sys.argv[1]) if len(sys.argv) > 1 else 60
    cores = os.cpu_count() or 1
    print(f"Busying {cores} CPU cores for {seconds}s (Ctrl+C to stop early)...")
    workers = [Process(target=spin, args=(seconds,)) for _ in range(cores)]
    for w in workers:
        w.start()
    try:
        for w in workers:
            w.join()
    except KeyboardInterrupt:
        for w in workers:
            w.terminate()
    print("Load stopped.")