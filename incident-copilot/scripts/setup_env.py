"""Creates .env with a random admin token. Never overwrites an existing .env."""

import secrets
from pathlib import Path

path = Path(".env")
if path.exists():
    print(".env already exists, leaving it unchanged.")
else:
    path.write_text(f"ADMIN_TOKEN={secrets.token_urlsafe(24)}\n", encoding="utf-8")
    print("Created .env with a random ADMIN_TOKEN (not shown).")
