"""
mock_microservices/main.py
==========================
Lanceur multi-processus pour démarrer simultanément les 3 microservices de démonstration.
"""

import multiprocessing
import signal
import sys
import time

import uvicorn


def run_users_service():
    uvicorn.run("mock_microservices.ms_users.main:app", host="0.0.0.0", port=8081, log_level="info")


def run_catalog_service():
    uvicorn.run("mock_microservices.ms_catalog.main:app", host="0.0.0.0", port=8082, log_level="info")


def run_pay_service():
    uvicorn.run("mock_microservices.ms_pay.main:app", host="0.0.0.0", port=8083, log_level="info")


def main():
    print("================================================================================")
    print("DEMARRAGE DES MOCK MICROSERVICES HETEROGENES (REST & SOAP)")
    print("  - ms_users   : http://127.0.0.1:8081 (REST)")
    print("  - ms_catalog : http://127.0.0.1:8082 (REST)")
    print("  - ms_pay     : http://127.0.0.1:8083 (SOAP)")
    print("================================================================================")

    processes = [
        multiprocessing.Process(target=run_users_service, name="ms_users_8081"),
        multiprocessing.Process(target=run_catalog_service, name="ms_catalog_8082"),
        multiprocessing.Process(target=run_pay_service, name="ms_pay_8083"),
    ]

    for p in processes:
        p.start()

    def handle_sigint(sig, frame):
        print("\nArret des mock microservices en cours...")
        for p in processes:
            p.terminate()
            p.join(timeout=2)
        sys.exit(0)

    signal.signal(signal.SIGINT, handle_sigint)
    signal.signal(signal.SIGTERM, handle_sigint)

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        handle_sigint(None, None)


if __name__ == "__main__":
    main()