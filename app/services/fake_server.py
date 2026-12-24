"""Faux serveur du mode simulation : écrit des lignes de journal, rien d'autre."""

import itertools
import signal
import sys
import time


def _stop(*_args: object) -> None:
    print(f"[{time.strftime('%H:%M:%S')} INF] Server shutting down", flush=True)
    sys.exit(0)


def main() -> None:
    signal.signal(signal.SIGTERM, _stop)
    if hasattr(signal, "SIGBREAK"):
        signal.signal(signal.SIGBREAK, _stop)
    messages = (
        ("INF", "[SIMULATION] Starting update loop"),
        ("DBG", "[SIMULATION] AI traffic updated"),
        ("WRN", "[SIMULATION] Example warning"),
        ("INF", "[SIMULATION] Next session: Practice"),
    )
    for level, message in itertools.cycle(messages):
        print(f"[{time.strftime('%H:%M:%S')} {level}] {message}", flush=True)
        for _ in range(30):
            time.sleep(0.1)


if __name__ == "__main__":
    main()
