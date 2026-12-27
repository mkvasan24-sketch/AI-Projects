"""Sends fake payments.  Run with: python -m monitor.traffic"""

import os
import random
import time

import httpx
from dotenv import load_dotenv


def main() -> None:
    load_dotenv()
    url = os.getenv("SHOP_URL", "http://127.0.0.1:8000")
    print(f"Sending about 5 payments a second to {url}  (Ctrl+C to stop)")
    sent = failed = 0
    with httpx.Client(base_url=url, timeout=5) as client:
        while True:
            payment = {"amount": random.randint(100, 5000),
                       "email": f"user{random.randint(1, 50)}@example.com"}
            try:
                failed += client.post("/pay", json=payment).status_code != 200
            except httpx.HTTPError:
                failed += 1
            sent += 1
            if sent % 25 == 0:
                print(f"sent {sent}, failed {failed}")
            time.sleep(0.2)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
