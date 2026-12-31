"""Optional local PostgreSQL for development inside a private directory."""

import subprocess
import sys
from pathlib import Path

base = Path(__file__).resolve().parent
data = base / ".pg"
binary = next(Path(sys.prefix).glob("lib/python*/site-packages/pgserver/pginstall/bin"))
data.mkdir(mode=0o700, exist_ok=True)


def run(name, *args, **kw):
    return subprocess.run([binary / name, *args], **kw)


if not (data / "PG_VERSION").exists():
    run(
        "initdb",
        "-D",
        data,
        "--locale=C",
        "-E",
        "UTF8",
        "-U",
        "dev",
        "--auth-local=trust",
        "--auth-host=reject",
        check=True,
    )
    with (data / "postgresql.conf").open("a") as file:
        file.write(f"\nlisten_addresses = ''\nunix_socket_directories = '{data}'\n")
# Probe the socket first. Process IDs can differ across Cloud namespaces.
probe = run("pg_isready", "-h", data, "-U", "dev", "-d", "postgres", capture_output=True)
if probe.returncode == 2 and run("pg_ctl", "-D", data, "status", capture_output=True).returncode:
    run("pg_ctl", "-D", data, "-l", data / "log", "start", check=True)
