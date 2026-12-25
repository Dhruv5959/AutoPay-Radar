"""Manage an isolated Windows MySQL instance for AutoPay Radar.

Use the installed MySQL binaries and a project-only data directory.
No changes to Windows services or the default MySQL instance are needed.

Run from the repository root:
    python -m src.mysql_local start
    python -m src.mysql_local console
    python -m src.mysql_local stop
"""

import argparse
import os
from pathlib import Path
import secrets
import socket
import subprocess
from tempfile import TemporaryDirectory
import time

import mysql.connector

from .config import ROOT

HOME = ROOT / "data/mysql_05a"
STORE = HOME / "server"
BIN = Path(os.environ.get("AUTOPAY_MYSQL_BIN", r"C:\Program Files\MySQL\MySQL Server 8.0\bin"))
HOST = "127.0.0.1"
PORT = 3307
SCHEMA = "autopay_radar"
ACCOUNT = "radar_local"
TOKEN = HOME / "local.dpapi"


def protect(password: str) -> bytes:
    import win32crypt

    return win32crypt.CryptProtectData(
        password.encode(), "AutoPay local MySQL", None, None, None, 0
    )


def password() -> str:
    import win32crypt

    return win32crypt.CryptUnprotectData(TOKEN.read_bytes(), None, None, None, 0)[1].decode()


def connect():
    """Connect only to this project's server and verify its actual data directory."""
    db = mysql.connector.connect(
        host=HOST,
        port=PORT,
        user=ACCOUNT,
        password=password(),
        connection_timeout=5,
        allow_local_infile=False,
        charset="utf8mb4",
    )
    with db.cursor() as cur:
        cur.execute("SELECT @@datadir, @@port")
        directory, port = cur.fetchone()
    if Path(directory).resolve() != STORE.resolve() or port != PORT:
        db.close()
        raise RuntimeError("Wrong MySQL instance. Check the project data directory and port.")
    return db


def running() -> bool:
    with socket.socket() as client:
        client.settimeout(1)
        return client.connect_ex((HOST, PORT)) == 0


def start() -> None:
    """Initialize once, then start the server on loopback without a service install."""
    if os.name != "nt":
        raise RuntimeError("Use the external local connection option on non-Windows systems.")
    if running():
        if not TOKEN.is_file():
            raise RuntimeError(f"Port {PORT} is occupied. No changes made.")
        with connect():
            print(f"AutoPay MySQL is already running on {HOST}:{PORT}")
        return
    server = BIN / "mysqld.exe"
    if not server.is_file():
        raise FileNotFoundError("Set AUTOPAY_MYSQL_BIN to the installed MySQL bin directory.")
    HOME.mkdir(parents=True, exist_ok=True)
    if STORE.is_symlink() or STORE.resolve().parent != HOME.resolve():
        raise RuntimeError("Expected a project-local data directory.")
    base = [
        str(server),
        "--no-defaults",
        f"--basedir={BIN.parent}",
        f"--datadir={STORE}",
        "--secure-file-priv=NULL",
        "--local-infile=OFF",
        "--skip-log-bin",
    ]
    first = not STORE.exists()
    if first:
        if TOKEN.exists():
            raise RuntimeError("Existing local settings found without their database.")
        # Normal MySQL initialization generates an expired random administrator password.
        # Keep console output private. The project uses a separate, scoped account.
        result = subprocess.run(
            base + ["--initialize", "--console"],
            capture_output=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        if result.returncode:
            errors = [
                s for s in result.stderr.decode(errors="replace").splitlines() if "[ERROR]" in s
            ]
            raise RuntimeError("Initialization failed. " + "\n".join(errors))
        with TOKEN.open("xb") as out:
            out.write(protect(secrets.token_urlsafe(32)))
    if not TOKEN.exists() or not (STORE / "auto.cnf").is_file():
        raise RuntimeError("Incomplete project server. Do not reuse a different data directory.")
    args = base + [
        f"--bind-address={HOST}",
        f"--port={PORT}",
        "--mysqlx=OFF",
        f"--log-error={HOME / 'server.err'}",
        f"--pid-file={HOME / 'server.pid'}",
        "--skip-name-resolve",
        "--innodb-buffer-pool-size=64M",
        "--performance-schema=OFF",
        "--max-connections=15",
    ]
    with TemporaryDirectory(dir=HOME) as staging:
        if first:
            # MySQL consumes this file before accepting connections. Only on first startup.
            setup = Path(staging) / "setup.sql"
            account = f"'{ACCOUNT}'@'{HOST}'"
            setup.write_text(
                f"CREATE USER {account} IDENTIFIED BY '{password()}';\n"
                f"GRANT SELECT, INSERT, CREATE, REFERENCES, CREATE VIEW, SHOW VIEW ON "
                f"`autopay\\_radar`.* TO {account};\n"
                f"GRANT SHUTDOWN ON *.* TO {account};\n",
                encoding="ascii",
            )
            args.append(f"--init-file={setup}")
        process = subprocess.Popen(
            args,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            cwd=HOME,
            creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP,
        )
        for _ in range(120):
            if process.poll() is not None:
                raise RuntimeError("MySQL exited. Check data/mysql_05a/server.err locally.")
            if running():
                with connect():
                    print(f"AutoPay MySQL ready at {HOST}:{PORT}")
                return
            time.sleep(0.5)
        raise TimeoutError("MySQL did not become ready within one minute.")


def stop() -> None:
    """Shut down only the server whose port and data directory we checked."""
    if not running():
        return
    with connect() as db, db.cursor() as cur:
        cur.execute("SHUTDOWN")
    for _ in range(120):
        if not running() and not (HOME / "server.pid").exists():
            return
        time.sleep(0.25)
    raise TimeoutError("Project MySQL is still shutting down.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["start", "stop", "console"])
    action = parser.parse_args().action
    if action == "start":
        start()
        return
    if action == "stop":
        stop()
        return
    if not running():
        raise RuntimeError("Run python -m src.mysql_local start first.")
    connect().close()
    # No password in command-line arguments or shell history.
    with TemporaryDirectory(dir=HOME) as staging:
        option = Path(staging) / "client.ini"
        option.write_text(f"[client]\npassword={password()}\n", encoding="ascii")
        raise SystemExit(
            subprocess.call(
                [
                    str(BIN / "mysql.exe"),
                    f"--defaults-file={option}",
                    "--protocol=TCP",
                    "-h",
                    HOST,
                    "-P",
                    str(PORT),
                    "-u",
                    ACCOUNT,
                    SCHEMA,
                ]
            )
        )


if __name__ == "__main__":
    main()
