import json
import os
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from hashlib import pbkdf2_hmac
from hmac import compare_digest
from secrets import token_hex
from tempfile import NamedTemporaryFile


@dataclass(frozen=True)
class Account:
    number: int
    login: str
    name: str
    role: str


ROLES = ("Администратор", "Менеджер", "Оператор")


def password_hash(salt, password):
    return pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 120_000).hex()


class LocalStore:
    def __init__(self, path):
        self.path = path
        if path.exists():
            self.data = json.loads(path.read_text(encoding="utf-8"))
        else:
            self.data = {}
        if "programs" not in self.data:
            names = dict.fromkeys(row["program"] for row in self.data.get("contracts", {}).get("rows", []))
            self.data["programs"] = {
                "next": len(names) + 1,
                "rows": [dict(number=i, name=name, description="") for i, name in enumerate(names, 1)],
            }
        for kind in ("people", "holders", "contracts", "clinics", "services", "cases"):
            self.data.setdefault(kind, {"next": 1, "rows": []})
        if "users" not in self.data:
            logins = ("admin", "manager", "operator")
            names = ("Воронова Анна Игоревна", "Соколов Павел Олегович", "Белова Мария Андреевна")
            legacy = zip(logins, names, ROLES)
            self.data["users"] = {"next": 4, "rows": [
                {"number": number, "login": login, "name": name, "role": role,
                 **self.password_fields("demo")}
                for number, (login, name, role) in enumerate(legacy, 1)
            ]}

    def authenticate(self, login, password):
        account = next((row for row in self.records("users") if row["login"] == login.casefold()), None)
        if account and compare_digest(account["digest"], password_hash(account["salt"], password)):
            return Account(account["number"], account["login"], account["name"], account["role"])
        return None

    def password_fields(self, password):
        salt = token_hex(16)
        return {"salt": salt, "digest": password_hash(salt, password)}

    def save_user(self, actor, number, login, name, role, password):
        self.require_admin(actor)
        login = login.strip().casefold()
        name = name.strip()
        if not login or any(c.isspace() for c in login) or not name:
            raise ValueError("Укажите ФИО и логин без пробелов.")
        if role not in ROLES:
            raise ValueError("Выберите роль пользователя.")
        if any(row["login"] == login and row["number"] != number for row in self.records("users")):
            raise ValueError("Такой логин уже используется.")
        current = self.find("users", number)
        if number == actor.number and (role != actor.role or login != actor.login or name != actor.name):
            raise ValueError("Для своей учётной записи можно изменить пароль.")
        if (password or current is None) and (len(password) < 8 or not password.strip()):
            raise ValueError("Введите пароль длиной от 8 символов.")
        credentials = self.password_fields(password) if password else {key: current[key] for key in ("salt", "digest")}
        self.save("users", dict(login=login, name=name, role=role, **credentials), number)

    def delete_user(self, actor, number):
        self.require_admin(actor)
        if number == actor.number:
            raise ValueError("Нельзя удалить свою учётную запись.")
        self.delete("users", number)

    def require_admin(self, actor):
        current = self.find("users", actor.number)
        if not current or current["role"] != ROLES[0]:
            raise ValueError("Действие доступно только администратору.")

    def records(self, kind):
        return self.data[kind]["rows"]

    def find(self, kind, number):
        return next((row for row in self.records(kind) if row["number"] == number), None)

    def balance(self, contract):
        paid = sum(Decimal(row["paid"]) for row in self.records("cases")
                   if row["contract_id"] == contract["number"])
        return Decimal(contract["amount"]) - paid

    def save(self, kind, fields, number=None):
        related = {}
        if kind == "cases":
            self.validate_case(fields)
        if kind == "contracts" and number is not None:
            cases = [row for row in self.records("cases") if row["contract_id"] == number]
            if cases and self.find("contracts", number)["person_id"] != fields["person_id"]:
                raise ValueError("У договора есть обращения. Изменить застрахованного нельзя.")
            if sum(Decimal(row["paid"]) for row in cases) > Decimal(fields["amount"]):
                raise ValueError("Страховая сумма меньше уже выплаченной суммы.")
            if any(not fields["start"] <= row["date"] <= fields["end"] for row in cases):
                raise ValueError("Выбранный срок исключает зарегистрированные страховые случаи.")
        if kind == "programs" and number is not None:
            old_name = self.find(kind, number)["name"]
            if old_name != fields["name"]:
                contracts = self.data["contracts"]
                related["contracts"] = {**contracts, "rows": [
                    {**row, "program": fields["name"]} if row["program"] == old_name else row
                    for row in contracts["rows"]
                ]}
        group = self.data[kind]
        rows = group["rows"]
        next_number = group["next"]
        if number is None:
            rows = [*rows, {"number": next_number, **fields}]
            next_number += 1
        else:
            rows = [{"number": number, **fields} if row["number"] == number else row for row in rows]
        self.commit(kind, rows, next_number, related)

    def validate_case(self, fields):
        contract = self.find("contracts", fields["contract_id"])
        if not (contract and self.find("clinics", fields["clinic_id"]) and self.find("services", fields["service_id"])):
            raise ValueError("Выберите договор, медицинскую организацию и вид услуги.")
        end = min(contract["end"], contract.get("terminated") or contract["end"], date.today().isoformat())
        if not contract["start"] <= fields["date"] <= end:
            raise ValueError("Дата обращения должна приходиться на срок действия договора.")
        cost, paid = Decimal(fields["cost"]), Decimal(fields["paid"])
        if cost <= 0 or paid < 0 or paid > cost:
            raise ValueError("Стоимость должна быть больше нуля. Оплата должна быть от нуля до стоимости услуги.")
        if paid > self.balance(contract):
            raise ValueError("Сумма оплаты превышает остаток по договору.")

    def delete(self, kind, number):
        if kind in ("people", "holders"):
            key = "person_id" if kind == "people" else "holder_id"
            if any(row[key] == number for row in self.records("contracts")):
                raise ValueError("Эта запись используется в договоре. Удаление недоступно.")
        if kind == "programs" and any(row["program"] == self.find(kind, number)["name"]
                                      for row in self.records("contracts")):
            raise ValueError("Программа используется в договоре. Удаление недоступно.")
        if kind in ("clinics", "services"):
            key = "clinic_id" if kind == "clinics" else "service_id"
            if any(row[key] == number for row in self.records("cases")):
                raise ValueError("Запись используется в страховом случае. Удаление недоступно.")
        rows = [row for row in self.records(kind) if row["number"] != number]
        self.commit(kind, rows, self.data[kind]["next"])

    def commit(self, kind, rows, next_number, related=None):
        updated = {**self.data, **(related or {}), kind: {"next": next_number, "rows": rows}}
        temporary = None
        try:
            with NamedTemporaryFile(dir=self.path.parent, delete=False, mode="w", encoding="utf-8") as file:
                temporary = file.name
                json.dump(updated, file, ensure_ascii=False, indent=2)
            os.replace(temporary, self.path)
        finally:
            if temporary and os.path.exists(temporary):
                os.unlink(temporary)
        self.data = updated
