"""Импорт накладной поставщика: чтение -> проверка -> запись в БД одной транзакцией -> журнал."""
import logging
from dataclasses import dataclass, field
from datetime import date

from . import db
from .reader import FileFormatError, read_rows
from .validator import find_duplicates, validate_row

log = logging.getLogger("supply_import")


@dataclass
class ImportResult:
    import_id: int
    status: str                       # «Загружено», «Загружено с ошибками», «Отклонено»
    rows_total: int = 0
    rows_ok: int = 0
    errors: list = field(default_factory=list)   # [(номер строки или None, текст)]

    @property
    def rows_error(self):
        return len({r for r, _ in self.errors if r is not None})


def _log_import(conn, file_name, result):
    cur = conn.execute(
        "INSERT INTO import_log(file_name, rows_total, rows_ok, rows_error, status) VALUES (?,?,?,?,?)",
        (file_name, result.rows_total, result.rows_ok, result.rows_error, result.status))
    conn.executemany(
        "INSERT INTO import_error(import_id, row_no, message) VALUES (?,?,?)",
        [(cur.lastrowid, r, m) for r, m in result.errors])
    return cur.lastrowid


def import_invoice(conn, file_name, data, supplier_name, invoice_no, invoice_date,
                   skip_errors=True):
    """Загружает накладную. Строки с ошибками пропускаются (skip_errors) или отменяют весь импорт."""
    result = ImportResult(import_id=0, status="Отклонено")
    supplier_name = (supplier_name or "").strip()
    invoice_no = (invoice_no or "").strip()

    # 1. Проверка реквизитов накладной
    if not supplier_name:
        result.errors.append((None, "Не указан поставщик"))
    if not invoice_no:
        result.errors.append((None, "Не указан номер накладной"))
    if not isinstance(invoice_date, date):
        result.errors.append((None, "Не указана дата накладной"))
    elif invoice_date > date.today():
        result.errors.append((None, "Дата накладной не может быть в будущем"))

    # 2. Чтение файла
    rows = []
    if not result.errors:
        try:
            rows = read_rows(file_name, data)
        except FileFormatError as exc:
            result.errors.append((None, str(exc)))
    result.rows_total = len(rows)
    if not result.errors and not rows:
        result.errors.append((None, "В файле нет строк с товарами"))

    supplier_id = None
    if not result.errors:
        supplier_id = db.get_or_create_supplier(conn, supplier_name)
        conn.commit()
        if db.invoice_exists(conn, supplier_id, invoice_no):
            result.errors.append((None, f"Накладная № {invoice_no} этого поставщика уже загружена"))

    if result.errors:
        result.import_id = _log_import(conn, file_name, result)
        conn.commit()
        log.warning("Импорт %s отклонён: %s", file_name, result.errors[0][1])
        return result

    # 3. Проверка строк
    dups = find_duplicates(rows)
    clean = []
    for raw in rows:
        if raw["_row"] in dups:
            result.errors.append((raw["_row"], f"артикул повторяется (первый раз в строке {dups[raw['_row']]})"))
            continue
        row, errs = validate_row(raw)
        if errs:
            result.errors.extend((raw["_row"], e) for e in errs)
        else:
            clean.append(row)

    if result.errors and not skip_errors:
        result.status = "Отклонено"
        result.import_id = _log_import(conn, file_name, result)
        conn.commit()
        return result
    if not clean:
        result.status = "Отклонено"
        result.errors.append((None, "Нет ни одной корректной строки"))
        result.import_id = _log_import(conn, file_name, result)
        conn.commit()
        return result

    # 4. Запись в БД одной транзакцией
    with db.transaction(conn):
        result.status = "Загружено с ошибками" if result.errors else "Загружено"
        result.rows_ok = len(clean)
        import_id = _log_import(conn, file_name, result)
        cur = conn.execute(
            "INSERT INTO delivery(supplier_id, invoice_no, invoice_date, import_id) VALUES (?,?,?,?)",
            (supplier_id, invoice_no, invoice_date.isoformat(), import_id))
        delivery_id = cur.lastrowid
        items = []
        for row in clean:
            product_id = db.upsert_product(conn, supplier_id, row["article"], row["name"],
                                           row["unit"], str(row["price"]), row["category"])
            items.append((delivery_id, product_id, str(row["quantity"]), str(row["price"])))
        conn.executemany(
            "INSERT INTO delivery_item(delivery_id, product_id, quantity, price) VALUES (?,?,?,?)",
            items)
    result.import_id = import_id
    log.info("Импорт %s: %s, строк %d, загружено %d, ошибок %d",
             file_name, result.status, result.rows_total, result.rows_ok, result.rows_error)
    return result
