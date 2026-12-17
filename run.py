"""Локальный запуск без Docker. Остановка обоих сервисов — Ctrl+C."""

import subprocess
import sys
import time
import webbrowser
from pathlib import Path
from urllib.request import urlopen


def start():
    processes = []
    try:
        for module, port in (("main", 8000), ("reports", 8001)):
            processes.append(
                subprocess.Popen(
                    [
                        sys.executable,
                        "-m",
                        "uvicorn",
                        module + ":app",
                        "--port",
                        str(port),
                        "--no-access-log",
                    ],
                    cwd=Path(__file__).parent,
                )
            )
        opened = False
        while all(p.poll() is None for p in processes):
            time.sleep(0.5)
            if not opened:
                try:
                    for port in (8000, 8001):
                        with urlopen(
                            f"http://127.0.0.1:{port}/openapi.json", timeout=1
                        ):
                            pass
                except OSError:
                    continue
                webbrowser.open("http://127.0.0.1:8000")
                opened = True
        sys.exit("Один из сервисов завершился. Проверьте порты 8000 и 8001.")
    except KeyboardInterrupt:
        pass
    finally:
        for process in processes:
            if process.poll() is None:
                process.terminate()
            process.wait()


if __name__ == "__main__":
    start()
