"""Чтение файлов поставщиков (XLSX, CSV) и сопоставление колонок с полями БД."""
import csv
import io
from pathlib import Path

from openpyxl import load_workbook

MAX_FILE_SIZE = 10 * 1024 * 1024   # 10 МБ: защита от случайной загрузки огромных файлов
HEADER_SEARCH_ROWS = 15            # шапка накладной может начинаться не с первой строки

# Поле БД -> варианты заголовков, встречающиеся у поставщиков (сравнение без регистра)
COLUMN_SYNONYMS = {
    "article":  ["артикул", "код", "код товара", "арт.", "арт", "артикул поставщика"],
    "name":     ["наименование", "номенклатура", "товар", "наименование товара"],
    "unit":     ["ед. изм.", "ед.изм.", "ед.", "ед", "единица", "единица измерения", "ед. изм"],
    "quantity": ["количество", "кол-во", "кол.", "кол", "количество, шт"],
    "category": ["категория", "группа", "группа товаров", "раздел"],
    "price":    ["цена", "цена, руб.", "цена за ед.", "цена руб", "цена с ндс"],
}
REQUIRED = ("article", "name", "quantity", "price")


class FileFormatError(Exception):
    """Файл нельзя прочитать как накладную: неверный тип, пустой, нет нужных колонок."""


def _norm(value):
    return " ".join(str(value).strip().lower().replace("ё", "е").split()) if value is not None else ""


def map_columns(header):
    """Возвращает {поле: индекс колонки}. Бросает FileFormatError, если нет обязательных."""
    mapping = {}
    for idx, title in enumerate(header):
        t = _norm(title)
        for field, names in COLUMN_SYNONYMS.items():
            if field not in mapping and t in names:
                mapping[field] = idx
    missing = [f for f in REQUIRED if f not in mapping]
    if missing:
        raise FileFormatError("Не найдены обязательные колонки: " + ", ".join(missing))
    return mapping


def _find_header(rows):
    """Ищет строку заголовков среди первых строк файла."""
    for i, row in enumerate(rows[:HEADER_SEARCH_ROWS]):
        try:
            return i, map_columns(row)
        except FileFormatError:
            continue
    raise FileFormatError(
        "Не найдена строка заголовков. Нужны колонки: Артикул, Наименование, Количество, Цена")


def _read_xlsx(data):
    try:
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:  # повреждённый или не-xlsx файл
        raise FileFormatError(f"Файл Excel повреждён или имеет другой формат: {exc}") from exc
    ws = wb.worksheets[0]
    return [list(r) for r in ws.iter_rows(values_only=True)]


def _read_csv(data):
    for enc in ("utf-8-sig", "cp1251"):
        try:
            text = data.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise FileFormatError("Не удалось определить кодировку CSV (ожидается UTF-8 или Windows-1251)")
    dialect = csv.Sniffer().sniff(text[:2048], delimiters=";,\t") if text.strip() else csv.excel
    return [row for row in csv.reader(io.StringIO(text), dialect)]


def read_rows(file_name, data):
    """Читает файл и возвращает список словарей {поле: значение, '_row': номер строки в файле}."""
    if len(data) == 0:
        raise FileFormatError("Файл пустой")
    if len(data) > MAX_FILE_SIZE:
        raise FileFormatError("Файл больше 10 МБ")
    ext = Path(file_name).suffix.lower()
    if ext == ".xlsx":
        rows = _read_xlsx(data)
    elif ext == ".csv":
        rows = _read_csv(data)
    else:
        raise FileFormatError("Поддерживаются только файлы .xlsx и .csv")
    header_idx, mapping = _find_header(rows)
    result = []
    for offset, row in enumerate(rows[header_idx + 1:], start=header_idx + 2):
        if all(c is None or str(c).strip() == "" for c in row):
            continue  # пустые строки в конце таблицы пропускаем
        item = {"_row": offset}
        for field, idx in mapping.items():
            item[field] = row[idx] if idx < len(row) else None
        result.append(item)
    return result
