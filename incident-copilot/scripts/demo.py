"""Small command line for the demo, so you never need to type curl or the token.

python -m scripts.demo fault connection_leak | bad_config | provider_outage | harmless_deploy
python -m scripts.demo status
python -m scripts.demo rollback
python -m scripts.demo reset
"""

import os
import sys

import httpx
from dotenv import load_dotenv


def main(args: list[str]) -> None:
    load_dotenv()
    headers = {"X-Admin-Token": os.getenv("ADMIN_TOKEN", "")}
    url = os.getenv("SHOP_URL", "http://127.0.0.1:8000")
    with httpx.Client(base_url=url, headers=headers, timeout=5) as client:
        match args:
            case ["fault", name]:
                print(client.post(f"/admin/faults/{name}").json())
            case ["status"]:
                m = client.get("/metrics").json()
                current = next(d for d in client.get("/deployments").json()
                               if not d["rolled_back_at"])
                print(f"version {current['version']}: {current['description']}")
                print(f"last {m['window_seconds']}s: {m['requests']} payments, "
                      f"{m['error_rate']:.0%} failed, p95 {m['p95_latency_ms']}ms, "
                      f"leaked connections {m['db_pool_leaked']}/{m['db_pool_size']}")
                print(f"errors: {m['errors_by_type'] or 'none'}")
            case ["rollback"]:
                current = next(d for d in client.get("/deployments").json()
                               if not d["rolled_back_at"])
                response = client.post("/admin/rollback",
                                       json={"from_version": current["version"]})
                print(response.json())
            case ["reset"]:
                print(client.post("/admin/reset").json())
            case _:
                print(__doc__)


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except httpx.ConnectError:
        print("The shop is not running. Start it with: python -m shop.app")
