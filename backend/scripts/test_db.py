import os
import sys
import pyodbc


def try_connect(server: str, db: str, user: str, password: str, timeout: int = 5) -> tuple[bool, str]:
    conn_str = (
        f"DRIVER={{ODBC Driver 18 for SQL Server}};"
        f"SERVER={server};"
        f"DATABASE={db};"
        f"UID={user};"
        f"PWD={password};"
        f"Encrypt=yes;TrustServerCertificate=yes;"
        f"Connection Timeout={timeout};"
    )
    try:
        with pyodbc.connect(conn_str) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
                row = cur.fetchone()
                return True, f"Success (server={server}) SELECT 1 -> {row[0] if row else None}"
    except Exception as e:
        return False, f"Failed (server={server}) -> {type(e).__name__}: {e}"


def main() -> int:
    host = os.getenv("DB_HOST", "").strip()
    db = os.getenv("DB_NAME", "").strip()
    user = os.getenv("DB_USER", "").strip()
    password = os.getenv("DB_PASSWORD", "")

    print(f"Testing MSSQL connectivity with env: host='{host}', db='{db}', user='{user}'")
    if not (host and db and user and password):
        print("Missing one or more required env vars: DB_HOST, DB_NAME, DB_USER, DB_PASSWORD")
        return 2

    attempts = [host]
    # Also try default port 1433 explicitly if not already included
    if "," not in host and "\\" not in host:
        attempts.append(f"{host},1433")

    any_success = False
    for server in attempts:
        ok, msg = try_connect(server, db, user, password)
        print(msg)
        any_success = any_success or ok

    return 0 if any_success else 1


if __name__ == "__main__":
    sys.exit(main())
