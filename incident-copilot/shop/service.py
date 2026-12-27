"""The payment logic, including how each fault makes payments fail."""

import json
import random
import threading
import time
import uuid
from collections import deque
from pathlib import Path

from .deployments import GOOD_CONFIG, DeploymentStore, now

WINDOW_SECONDS = 20


class PaymentService:
    def __init__(self, data_dir: Path, clock=time.time):
        data_dir.mkdir(parents=True, exist_ok=True)
        self.log_path = data_dir / "shop.log"
        self.deployments = DeploymentStore(data_dir / "shop.db")
        self.clock = clock  # tests replace this to control time
        self.lock = threading.Lock()
        self.provider_down = False  # outside our system, so a rollback cannot fix it
        self.restart()

    def restart(self) -> None:
        """What happens on every deploy or rollback: the app starts with a fresh pool."""
        with self.lock:
            self.leaked = 0
            self.payment_count = 0
            self.recent = deque()  # (time, succeeded, latency_ms, error_type)

    def log(self, level: str, event: str, **fields) -> None:
        entry = {"time": now(), "level": level, "event": event,
                 "version": self.deployments.current()["version"], **fields}
        with self.log_path.open("a", encoding="utf-8") as file:
            file.write(json.dumps(entry) + "\n")

    def pay(self, amount: float, currency: str, email: str, note: str = "") -> bool:
        deployment = self.deployments.current()
        config = deployment["config"]
        payment_id = uuid.uuid4().hex[:10]

        with self.lock:
            self.payment_count += 1
            error, message = None, None
            latency = random.randint(80, 200)  # simulated, we do not really sleep

            if self.leaked >= config["DB_POOL_SIZE"]:
                error, latency = "PoolTimeout", 3000
                message = "Timed out after 3000ms waiting for a database connection"
            elif config["PROVIDER_URL"] != GOOD_CONFIG["PROVIDER_URL"]:
                error = "ProviderConnectionError"
                # Contains a fake key on purpose, to test secret redaction later.
                message = (f"Could not resolve host in {config['PROVIDER_URL']} "
                           "(api_key=sk_test_FAKE1234567890)")
            elif self.provider_down:
                error, latency = "ProviderUnavailable", random.randint(2000, 4000)
                message = "Provider returned HTTP 503 Service Unavailable"
            elif deployment["hidden_bug"] == "connection_leak" and self.payment_count % 2 == 0:
                self.leaked += 1  # this payment never gives its connection back

            self.recent.append((self.clock(), error is None, latency, error))
            fields = {"payment_id": payment_id, "amount": amount, "currency": currency,
                      "email": email, "latency_ms": latency,
                      "db_pool_in_use": min(self.leaked + 1, config["DB_POOL_SIZE"])}
            if note:
                fields["note"] = note  # written by the customer, so never trust it
            if error:
                self.log("ERROR", "payment_failed", error_type=error, message=message, **fields)
            else:
                self.log("INFO", "payment_succeeded", **fields)
        return error is None

    def metrics(self) -> dict:
        with self.lock:
            cutoff = self.clock() - WINDOW_SECONDS
            while self.recent and self.recent[0][0] < cutoff:
                self.recent.popleft()
            total = len(self.recent)
            failed = sum(1 for r in self.recent if not r[1])
            latencies = sorted(r[2] for r in self.recent)
            errors = {}
            for r in self.recent:
                if r[3]:
                    errors[r[3]] = errors.get(r[3], 0) + 1
            pool_size = self.deployments.current()["config"]["DB_POOL_SIZE"]
            return {
                "window_seconds": WINDOW_SECONDS,
                "requests": total,
                "failed": failed,
                "error_rate": round(failed / total, 3) if total else 0.0,
                "p95_latency_ms": latencies[int(0.95 * (total - 1))] if total else 0,
                "db_pool_leaked": min(self.leaked, pool_size),
                "db_pool_size": pool_size,
                "errors_by_type": errors,
            }

    # --- Faults -----------------------------------------------------------------

    def inject(self, fault: str) -> None:
        if fault == "provider_outage":
            self.provider_down = True
            return
        # The descriptions sound innocent, as real commit messages usually do.
        if fault == "connection_leak":
            self.deployments.deploy("Add audit logging to payment repository",
                                    hidden_bug="connection_leak")
        elif fault == "bad_config":
            self.deployments.deploy("Rotate payment provider settings",
                                    {"PROVIDER_URL": "https://api.payprovder.example"})
        elif fault == "harmless_deploy":  # a misleading clue for later evaluation
            self.deployments.deploy("Update receipt email template")
        else:
            raise ValueError(f"Unknown fault: {fault}")
        self.restart()

    def rollback(self, from_version: str) -> dict:
        deployment = self.deployments.rollback(from_version)
        self.restart()
        self.log("WARNING", "rollback", rolled_back=from_version)
        return deployment

    def reset(self) -> None:
        self.deployments.reset()
        self.provider_down = False
        self.restart()
        self.log_path.write_text("", encoding="utf-8")
