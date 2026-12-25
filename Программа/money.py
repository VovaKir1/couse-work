import re
from decimal import Decimal


def parse_amount(value):
    raw = value.strip().replace(" ", "").replace(",", ".")
    if not re.fullmatch(r"[0-9]{1,14}(?:\.[0-9]{1,2})?", raw):
        raise ValueError("Введите сумму в рублях с точностью до копеек.")
    return Decimal(raw)


def format_amount(value):
    return f"{Decimal(value):,.2f}".replace(",", " ").replace(".", ",") + " ₽"
