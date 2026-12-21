"""Create local-only Compose secrets. Existing passwords are never replaced."""
from pathlib import Path
from secrets import token_urlsafe

directory = Path(__file__).resolve().parents[1] / ".secrets"
directory.mkdir(mode=0o700, exist_ok=True)
directory.chmod(0o700)
for name in ("admin_password", "app_password"):
    path = directory / name
    if not path.exists():
        with path.open("x", encoding="ascii") as output:
            output.write(token_urlsafe(36))
    # Compose bind mounts must be readable by each container's unprivileged UID.
    path.chmod(0o444)
print("Compose credentials ready.")
