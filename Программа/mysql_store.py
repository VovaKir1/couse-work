import json
import os
import re
import subprocess
from datetime import date
from decimal import Decimal
from tempfile import NamedTemporaryFile, TemporaryDirectory
from pathlib import Path
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile

import mysql.connector

from setup_mysql import HIDDEN, connect
from storage import LocalStore, ROLES


COLUMNS = {
    "people": "number surname name patronymic birth sex phone address",
    "holders": "number kind company inn surname name patronymic birth sex phone address",
    "programs": "number name description",
    "clinics": "number name inn address phone",
    "services": "number name description",
    "users": "number login name role salt digest",
    "contracts": "number code holder_id person_id program start end amount terminated",
    "cases": "number contract_id clinic_id service_id date cost paid",
}


def decode_row(row):
    for key, value in row.items():
        if isinstance(value, Decimal):
            row[key] = f"{value:.2f}"
        elif isinstance(value, date):
            row[key] = value.strftime("%d.%m.%Y") if key == "birth" else value.isoformat()
        elif key == "birth" and value is None:
            row[key] = ""
    return row


def encode_row(kind, row):
    for key in COLUMNS[kind].split():
        value = row[key]
        if key == "birth":
            value = date.fromisoformat("-".join(reversed(value.split(".")))) if value else None
        yield value


def write_rows(cursor, kind, rows, update=False):
    if not rows:
        return
    fields = COLUMNS[kind].split()
    columns = ", ".join(f"`{field}`" for field in fields)
    placeholders = ", ".join(["%s"] * len(fields))
    if update:
        changes = ", ".join(f"`{field}`=%s" for field in fields[1:])
        packed = [list(encode_row(kind, row)) for row in rows]
        cursor.executemany(f"UPDATE `{kind}` SET {changes} WHERE number=%s",
                           [values[1:] + values[:1] for values in packed])
    else:
        cursor.executemany(f"INSERT INTO `{kind}` ({columns}) VALUES ({placeholders})",
                           [tuple(encode_row(kind, row)) for row in rows])


def read_data(cursor, sequences):
    data = {}
    for kind in COLUMNS:
        cursor.execute(f"SELECT * FROM `{kind}` ORDER BY number")
        data[kind] = {"next": sequences[kind], "rows": [decode_row(row) for row in cursor.fetchall()]}
    return data


def replace_data(cursor, data):
    for kind in reversed(COLUMNS):
        cursor.execute(f"DELETE FROM `{kind}`")
    for kind in COLUMNS:
        write_rows(cursor, kind, data[kind]["rows"])


def read_state(cursor):
    cursor.execute("SELECT revision, sequences FROM store_state WHERE id=1 FOR UPDATE")
    row = cursor.fetchone()
    return row["revision"], json.loads(row["sequences"])


def write_state(cursor, revision, data):
    sequences = {kind: data[kind]["next"] for kind in COLUMNS}
    cursor.execute("UPDATE store_state SET revision=%s, sequences=%s WHERE id=1",
                   (revision, json.dumps(sequences)))


def validate_backup(data):
    if not isinstance(data, dict) or set(data) != set(COLUMNS):
        raise ValueError("Неверная структура резервной копии.")
    for kind, columns in COLUMNS.items():
        group = data[kind]
        if not isinstance(group, dict) or not isinstance(group.get("rows"), list):
            raise ValueError("Неверная структура резервной копии.")
        numbers = set()
        for row in group["rows"]:
            if not isinstance(row, dict) or set(row) != set(columns.split()):
                raise ValueError("Неверные поля в резервной копии.")
            number = row["number"]
            if type(number) is not int or number < 1 or number in numbers:
                raise ValueError("Некорректный номер записи в резервной копии.")
            numbers.add(number)
        if type(group.get("next")) is not int or group["next"] <= max(numbers, default=0):
            raise ValueError("Неверная последовательность номеров в резервной копии.")
    users = data["users"]["rows"]
    if not any(row["role"] == ROLES[0] for row in users) or any(
        row["role"] not in ROLES or not isinstance(row["salt"], str) or not isinstance(row["digest"], str)
        or not re.fullmatch(r"[a-f0-9]{32}", row["salt"]) or not re.fullmatch(r"[a-f0-9]{64}", row["digest"])
        for row in users
    ):
        raise ValueError("Некорректные учётные записи в резервной копии.")


class MySQLStore(LocalStore):
    def __init__(self, config, mysql_bin, legacy_path):
        self.config = config
        self.mysql_bin = mysql_bin
        self.imported_counts = None
        with connect(config) as connection, connection.cursor(dictionary=True) as cursor:
            cursor.execute("INSERT IGNORE INTO store_state (id, revision, sequences) VALUES (1, 0, '{}')")
            revision, sequences = read_state(cursor)
            if not sequences:
                data = LocalStore(legacy_path).data
                replace_data(cursor, data)
                revision += 1
                write_state(cursor, revision, data)
                self.imported_counts = {kind: len(data[kind]["rows"]) for kind in COLUMNS}
            else:
                data = read_data(cursor, sequences)
            connection.commit()
        self.revision = revision
        self.data = data

    def commit(self, kind, rows, next_number, related=None):
        updated = {**self.data, **(related or {}), kind: {"next": next_number, "rows": rows}}
        old = {row["number"]: row for row in self.records(kind)}
        new = {row["number"]: row for row in rows}

        def persist(cursor):
            removed = old.keys() - new.keys()
            if removed:
                cursor.executemany(f"DELETE FROM `{kind}` WHERE number=%s", [(num,) for num in removed])
            write_rows(cursor, kind, [row for num, row in new.items() if num not in old])
            write_rows(cursor, kind, [row for num, row in new.items() if num in old and row != old[num]], update=True)
            # Program renames propagate to contracts through the foreign key.

        self.transaction(updated, persist)

    def transaction(self, updated, persist):
        try:
            with connect(self.config) as connection, connection.cursor(dictionary=True) as cursor:
                revision, _ = read_state(cursor)
                if revision != self.revision:
                    raise ValueError("Данные изменились в другом сеансе. Перезапустите программу.")
                persist(cursor)
                write_state(cursor, revision + 1, updated)
                connection.commit()
        except mysql.connector.IntegrityError as error:
            raise ValueError("MySQL отклонил изменение: проверьте связи и уникальность данных.") from error
        except mysql.connector.Error as error:
            raise OSError(f"Ошибка записи MySQL ({error.errno}).") from error
        self.revision = revision + 1
        self.data = updated

    def backup(self, actor, destination):
        self.require_admin(actor)
        destination = Path(destination)
        try:
            with TemporaryDirectory() as work:
                options = Path(work) / "mysql.cnf"
                options.write_text("[client]\nhost=127.0.0.1\n"
                                   f"port={self.config['port']}\nuser={self.config['user']}\n"
                                   f"password={self.config['password']}\n", encoding="ascii")
                with connect(self.config) as connection, connection.cursor(dictionary=True) as cursor:
                    revision, sequences = read_state(cursor)
                    if revision != self.revision:
                        raise ValueError("Данные изменились в другом сеансе. Перезапустите программу.")
                    data = read_data(cursor, sequences)
                    command = [str(self.mysql_bin / "mysqldump.exe"), f"--defaults-extra-file={options}",
                               "--single-transaction", "--skip-lock-tables", "--no-tablespaces",
                               "--skip-triggers", "--set-gtid-purged=OFF", "--default-character-set=utf8mb4",
                               "medical_insurance"]
                    dump = subprocess.run(command, capture_output=True, check=True, timeout=60, creationflags=HIDDEN).stdout
                    connection.rollback()
        except (mysql.connector.Error, subprocess.SubprocessError) as error:
            raise OSError("Не удалось выгрузить резервную копию MySQL.") from error
        temporary = None
        try:
            with NamedTemporaryFile(dir=destination.parent, delete=False) as file:
                temporary = Path(file.name)
            with ZipFile(temporary, "w", ZIP_DEFLATED) as archive:
                archive.writestr("backup.json", json.dumps({"version": 1, "data": data}, ensure_ascii=False))
                archive.writestr("medical_insurance.sql", dump)
            os.replace(temporary, destination)
        finally:
            if temporary:
                temporary.unlink(missing_ok=True)

    def restore(self, actor, source):
        self.require_admin(actor)
        try:
            with ZipFile(source) as archive:
                member = archive.getinfo("backup.json")
                if member.file_size > 64 * 1024 * 1024:
                    raise ValueError("Файл резервной копии слишком большой.")
                document = json.loads(archive.read(member))
            if not isinstance(document, dict) or document.get("version") != 1:
                raise ValueError("Неподдерживаемая версия резервной копии.")
            data = document["data"]
            validate_backup(data)
            self.transaction(data, lambda cursor: replace_data(cursor, data))
        except (BadZipFile, KeyError, TypeError, UnicodeError) as error:
            raise ValueError("Не удалось прочитать резервную копию.") from error
