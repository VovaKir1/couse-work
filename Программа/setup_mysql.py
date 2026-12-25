import ctypes
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from secrets import token_hex

import mysql.connector


RESOURCES = Path(__file__).resolve().parent
ROOT = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else RESOURCES
SERVER = ROOT / ".mysql"
SETTINGS = SERVER / "connection.json"
DEFAULT_BIN = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "MySQL/MySQL Server 8.0/bin"
HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
DEFAULT_PORT = 33317


def windows_short_path(path):
    buffer = ctypes.create_unicode_buffer(32768)
    size = ctypes.windll.kernel32.GetShortPathNameW(str(path), buffer, len(buffer))
    return Path(buffer.value) if 0 < size < len(buffer) else path


def connect(config):
    return mysql.connector.connect(
        host="127.0.0.1", port=config["port"], user=config["user"], password=config["password"],
        database="medical_insurance", charset="utf8mb4", connection_timeout=2,
    )


def ensure_server():
    mysql_bin = Path(os.environ.get("INSURANCE_MYSQL_BIN", DEFAULT_BIN))
    server = mysql_bin / "mysqld.exe"
    if not server.is_file():
        raise OSError("Не найден MySQL Server 8.0. Укажите каталог bin в INSURANCE_MYSQL_BIN.")
    SERVER.mkdir(exist_ok=True)
    server_path = windows_short_path(SERVER)
    datadir = SERVER / "data"
    init_file = SERVER / "initialize.sql"
    config = json.loads(SETTINGS.read_text(encoding="utf-8")) if SETTINGS.exists() else None
    log = SERVER / "mysql-error.log"
    base = [str(server), "--no-defaults", f"--basedir={mysql_bin.parent}", f"--datadir={server_path / 'data'}",
            f"--log-error={server_path / 'mysql-error.log'}"]
    if config is None:
        if (datadir / "mysql").exists():
            raise OSError("Найдена директория MySQL без connection.json. Проверьте конфигурацию проекта.")
        config = {"port": DEFAULT_PORT, "user": "insurance_app", "password": token_hex(24)}
        init_file.touch()
        SETTINGS.write_text(json.dumps(config), encoding="utf-8")
    if init_file.exists():
        schema = RESOURCES / "schema.sql"
        if not schema.is_file():
            schema = RESOURCES.parent / "База данных" / "schema.sql"
        init_sql = schema.read_text(encoding="utf-8")
        statements = [f"ALTER USER 'root'@'localhost' IDENTIFIED BY '{token_hex(24)}';"]
        statements.extend(" ".join(s.split()) + ";" for s in init_sql.split(";") if s.strip())
        statements.extend([
            f"CREATE USER IF NOT EXISTS 'insurance_app'@'127.0.0.1' IDENTIFIED BY '{config['password']}';",
            f"ALTER USER 'insurance_app'@'127.0.0.1' IDENTIFIED BY '{config['password']}';",
            "GRANT SELECT, INSERT, UPDATE, DELETE ON medical_insurance.* TO 'insurance_app'@'127.0.0.1';",
        ])
        init_file.write_text("\n".join(statements) + "\n", encoding="utf-8")
    if not (datadir / "mysql").exists():
        if not init_file.is_file():
            raise OSError("Файлы MySQL отсутствуют. Проверьте локальный каталог .mysql.")
        subprocess.run([*base, "--initialize-insecure"], check=True, creationflags=HIDDEN, timeout=90)
    try:
        with connect(config):
            pass
    except mysql.connector.Error as error:
        if error.errno not in (2002, 2003, 2013, 2055):
            raise OSError(f"Не удалось войти в MySQL (ошибка {error.errno}).") from error
        args = [*base, "--bind-address=127.0.0.1", f"--port={config['port']}", "--mysqlx=OFF",
                "--skip-name-resolve", "--innodb-buffer-pool-size=64M", "--skip-log-bin",
                f"--pid-file={server_path / 'server.pid'}"]
        if init_file.exists():
            args.append(f"--init-file={server_path / init_file.name}")
        with (SERVER / "startup.log").open("ab") as output:
            process = subprocess.Popen(args, cwd=SERVER, creationflags=HIDDEN, stdout=output, stderr=output)
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise OSError(f"MySQL завершился при запуске. Журнал: {log}")
            try:
                with connect(config):
                    break
            except mysql.connector.Error:
                time.sleep(0.4)
        else:
            raise OSError(f"MySQL не ответил на порту {config['port']}. Журнал: {log}")
    init_file.unlink(missing_ok=True)
    return config, mysql_bin


if __name__ == "__main__":
    try:
        ensure_server()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(error, file=sys.stderr)
        sys.exit(1)

