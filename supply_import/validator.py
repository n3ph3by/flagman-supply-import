"""Проверка строк накладной перед записью в БД."""
import re
from decimal import Decimal, InvalidOperation

ARTICLE_RE = re.compile(r"^[A-Za-zА-Яа-я0-9][A-Za-zА-Яа-я0-9.\-_/]{0,39}$")
UNITS = {"шт": "шт", "шт.": "шт", "м": "м", "м.": "м", "компл": "компл", "компл.": "компл",
         "уп": "уп", "уп.": "уп", "кг": "кг", "пара": "пара", "пог.м": "м"}
MAX_QUANTITY = Decimal("100000")
MAX_PRICE = Decimal("10000000")


def parse_decimal(value):
    """Число из ячейки: поддерживает запятую, пробелы-разделители тысяч и «руб.»."""
    if value is None:
        raise ValueError("пустое значение")
    if isinstance(value, (int, float, Decimal)):
        return Decimal(str(value))
    text = str(value).strip().lower().replace("руб.", "").replace("р.", "")
    text = text.replace("\u00a0", "").replace(" ", "").replace(",", ".")
    if not text:
        raise ValueError("пустое значение")
    try:
        return Decimal(text)
    except InvalidOperation:
        raise ValueError(f"«{value}» не является числом") from None


def validate_row(raw):
    """Возвращает (чистая_строка, []) или (None, [сообщения об ошибках])."""
    errors = []
    article = str(raw.get("article") or "").strip()
    name = " ".join(str(raw.get("name") or "").split())
    unit_raw = str(raw.get("unit") or "шт").strip().lower()
    category = " ".join(str(raw.get("category") or "").split()) or "Без категории"

    if not article:
        errors.append("не заполнен артикул")
    elif not ARTICLE_RE.match(article):
        errors.append(f"недопустимый артикул «{article}»")
    if not name:
        errors.append("не заполнено наименование")
    elif len(name) > 200:
        errors.append("наименование длиннее 200 символов")
    unit = UNITS.get(unit_raw)
    if unit is None:
        errors.append(f"неизвестная единица измерения «{unit_raw}»")

    try:
        qty = parse_decimal(raw.get("quantity"))
        if qty <= 0:
            errors.append("количество должно быть больше нуля")
        elif qty > MAX_QUANTITY:
            errors.append("количество больше 100 000 - проверьте строку")
    except ValueError as exc:
        qty = None
        errors.append(f"количество: {exc}")

    try:
        price = parse_decimal(raw.get("price"))
        if price < 0:
            errors.append("цена не может быть отрицательной")
        elif price > MAX_PRICE:
            errors.append("цена больше 10 000 000 - проверьте строку")
        price = price.quantize(Decimal("0.01"))
    except (ValueError, InvalidOperation) as exc:
        price = None
        errors.append(f"цена: {exc}")

    if errors:
        return None, errors
    return {"article": article, "name": name, "unit": unit, "category": category[:60],
            "quantity": qty, "price": price, "_row": raw.get("_row")}, []


def find_duplicates(rows):
    """Номера строк, где артикул уже встречался выше в этом же файле."""
    seen, dups = {}, {}
    for r in rows:
        art = str(r.get("article") or "").strip().upper()
        if not art:
            continue
        if art in seen:
            dups[r["_row"]] = seen[art]
        else:
            seen[art] = r["_row"]
    return dups
