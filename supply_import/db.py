"""Слой данных: подключение к SQLite, схема БД и операции с таблицами."""
import sqlite3
from contextlib import contextmanager

SCHEMA = """
CREATE TABLE IF NOT EXISTS supplier (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    name    TEXT NOT NULL UNIQUE,
    inn     TEXT
);
CREATE TABLE IF NOT EXISTS product (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    supplier_id INTEGER NOT NULL REFERENCES supplier(id),
    article     TEXT NOT NULL,
    name        TEXT NOT NULL,
    unit        TEXT NOT NULL DEFAULT 'шт',
    category    TEXT NOT NULL DEFAULT 'Без категории',
    price       NUMERIC NOT NULL,
    UNIQUE (supplier_id, article)
);
CREATE TABLE IF NOT EXISTS delivery (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    supplier_id  INTEGER NOT NULL REFERENCES supplier(id),
    invoice_no   TEXT NOT NULL,
    invoice_date TEXT NOT NULL,
    import_id    INTEGER REFERENCES import_log(id),
    UNIQUE (supplier_id, invoice_no)
);
CREATE TABLE IF NOT EXISTS delivery_item (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    delivery_id INTEGER NOT NULL REFERENCES delivery(id) ON DELETE CASCADE,
    product_id  INTEGER NOT NULL REFERENCES product(id),
    quantity    NUMERIC NOT NULL CHECK (quantity > 0),
    price       NUMERIC NOT NULL CHECK (price >= 0)
);
CREATE TABLE IF NOT EXISTS import_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    file_name   TEXT NOT NULL,
    started_at  TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    rows_total  INTEGER NOT NULL DEFAULT 0,
    rows_ok     INTEGER NOT NULL DEFAULT 0,
    rows_error  INTEGER NOT NULL DEFAULT 0,
    status      TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS import_error (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    import_id  INTEGER NOT NULL REFERENCES import_log(id) ON DELETE CASCADE,
    row_no     INTEGER,
    message    TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_delivery_date ON delivery(invoice_date);
CREATE INDEX IF NOT EXISTS idx_item_delivery ON delivery_item(delivery_id);
"""


def connect(path):
    """Открывает БД, включает внешние ключи и создаёт схему при первом запуске."""
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    # LIKE в SQLite не учитывает регистр кириллицы, поэтому регистрируем свою функцию
    conn.create_function("lower_ru", 1, lambda s: s.lower() if isinstance(s, str) else s)
    conn.executescript(SCHEMA)
    return conn


@contextmanager
def transaction(conn):
    """Выполняет блок в одной транзакции: всё или ничего."""
    try:
        conn.execute("BEGIN")
        yield conn
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise


def get_or_create_supplier(conn, name, inn=None):
    row = conn.execute("SELECT id FROM supplier WHERE name = ?", (name,)).fetchone()
    if row:
        return row["id"]
    cur = conn.execute("INSERT INTO supplier(name, inn) VALUES (?, ?)", (name, inn))
    return cur.lastrowid


def list_suppliers(conn):
    return conn.execute("SELECT id, name, inn FROM supplier ORDER BY name").fetchall()


def invoice_exists(conn, supplier_id, invoice_no):
    row = conn.execute(
        "SELECT 1 FROM delivery WHERE supplier_id = ? AND invoice_no = ?",
        (supplier_id, invoice_no)).fetchone()
    return row is not None


def upsert_product(conn, supplier_id, article, name, unit, price, category='Без категории'):
    """Добавляет товар или обновляет название и цену существующего (ключ: поставщик + артикул)."""
    conn.execute(
        """INSERT INTO product(supplier_id, article, name, unit, price, category)
           VALUES (?, ?, ?, ?, ?, ?)
           ON CONFLICT(supplier_id, article)
           DO UPDATE SET name = excluded.name, unit = excluded.unit, price = excluded.price,
                         category = excluded.category""",
        (supplier_id, article, name, unit, price, category))
    return conn.execute(
        "SELECT id FROM product WHERE supplier_id = ? AND article = ?",
        (supplier_id, article)).fetchone()["id"]


def deliveries_for_period(conn, date_from, date_to, supplier_id=None):
    """Строки поставок за период (даты в формате ГГГГ-ММ-ДД включительно)."""
    sql = """SELECT d.invoice_date, d.invoice_no, s.name AS supplier, p.article, p.name, p.category,
                    p.unit, i.quantity, i.price, ROUND(i.quantity * i.price, 2) AS total
             FROM delivery_item i
             JOIN delivery d ON d.id = i.delivery_id
             JOIN supplier s ON s.id = d.supplier_id
             JOIN product p ON p.id = i.product_id
             WHERE d.invoice_date BETWEEN ? AND ?"""
    params = [date_from, date_to]
    if supplier_id:
        sql += " AND d.supplier_id = ?"
        params.append(supplier_id)
    sql += " ORDER BY d.invoice_date, d.invoice_no, p.article"
    return conn.execute(sql, params).fetchall()


def list_imports(conn, limit=50):
    return conn.execute(
        "SELECT * FROM import_log ORDER BY id DESC LIMIT ?", (limit,)).fetchall()


def import_errors(conn, import_id):
    return conn.execute(
        "SELECT row_no, message FROM import_error WHERE import_id = ? ORDER BY row_no",
        (import_id,)).fetchall()


def search_products(conn, text="", limit=200):
    like = f"%{text.strip().lower()}%"
    return conn.execute(
        """SELECT p.article, p.name, p.category, p.unit, p.price, s.name AS supplier
           FROM product p JOIN supplier s ON s.id = p.supplier_id
           WHERE lower_ru(p.article) LIKE ? OR lower_ru(p.name) LIKE ? OR lower_ru(p.category) LIKE ?
           ORDER BY p.category, p.name LIMIT ?""", (like, like, like, limit)).fetchall()
