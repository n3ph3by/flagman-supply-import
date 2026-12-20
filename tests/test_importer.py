from datetime import date, timedelta

from supply_import import db
from supply_import.importer import import_invoice

D = date(2026, 12, 10)


def run(conn, data, **kw):
    args = dict(file_name="n.xlsx", data=data, supplier_name="Поставщик 1", invoice_no="101",
                invoice_date=D)
    args.update(kw)
    return import_invoice(conn, **args)


def count(conn, table):
    return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def test_successful_import(conn, xlsx):
    res = run(conn, xlsx([("A-1", "Кран", "шт", 2, 100), ("A-2", "Сифон", "шт", 3, "50,5")]))
    assert res.status == "Загружено" and res.rows_ok == 2 and res.errors == []
    assert count(conn, "delivery_item") == 2
    total = conn.execute("SELECT SUM(quantity*price) FROM delivery_item").fetchone()[0]
    assert round(total, 2) == 351.5


def test_rows_with_errors_are_skipped_and_logged(conn, xlsx):
    res = run(conn, xlsx([("A-1", "Кран", "шт", 2, 100), ("", "Без артикула", "шт", 1, 10),
                          ("A-3", "Ноль", "шт", 0, 10)]))
    assert res.status == "Загружено с ошибками"
    assert res.rows_ok == 1 and res.rows_error == 2
    assert {r for r, _ in res.errors} == {3, 4}
    assert len(db.import_errors(conn, res.import_id)) == 2


def test_strict_mode_rejects_whole_file(conn, xlsx):
    res = run(conn, xlsx([("A-1", "Кран", "шт", 2, 100), ("", "Плохая", "шт", 1, 10)]), skip_errors=False)
    assert res.status == "Отклонено"
    assert count(conn, "delivery") == 0 and count(conn, "delivery_item") == 0


def test_repeat_invoice_is_rejected(conn, xlsx):
    data = xlsx([("A-1", "Кран", "шт", 2, 100)])
    assert run(conn, data).status == "Загружено"
    res = run(conn, data)
    assert res.status == "Отклонено" and "уже загружена" in res.errors[0][1]
    assert count(conn, "delivery_item") == 1


def test_same_invoice_number_other_supplier_allowed(conn, xlsx):
    data = xlsx([("A-1", "Кран", "шт", 2, 100)])
    run(conn, data)
    assert run(conn, data, supplier_name="Поставщик 2").status == "Загружено"


def test_duplicate_article_in_file(conn, xlsx):
    res = run(conn, xlsx([("A-1", "Кран", "шт", 2, 100), ("a-1", "Кран повтор", "шт", 1, 100)]))
    assert res.rows_ok == 1 and "повторяется" in res.errors[0][1]


def test_price_update_on_next_delivery(conn, xlsx):
    run(conn, xlsx([("A-1", "Кран", "шт", 2, 100)]))
    run(conn, xlsx([("A-1", "Кран шаровой", "шт", 1, 120)]), invoice_no="102")
    p = conn.execute("SELECT name, price FROM product").fetchall()
    assert len(p) == 1 and p[0]["price"] == 120 and p[0]["name"] == "Кран шаровой"


def test_missing_requisites(conn, xlsx):
    res = run(conn, xlsx([("A-1", "Кран", "шт", 2, 100)]), supplier_name=" ", invoice_no="", invoice_date=None)
    assert res.status == "Отклонено" and len(res.errors) == 3


def test_future_date_rejected(conn, xlsx):
    res = run(conn, xlsx([("A-1", "Кран", "шт", 2, 100)]), invoice_date=date.today() + timedelta(days=1))
    assert res.status == "Отклонено"


def test_broken_file_is_logged(conn):
    res = run(conn, b"garbage")
    assert res.status == "Отклонено"
    assert db.list_imports(conn)[0]["status"] == "Отклонено"


def test_transaction_rollback_on_db_error(conn, xlsx, monkeypatch):
    """Если запись в БД падает посередине, в базе не остаётся половины накладной."""
    calls = {"n": 0}
    real = db.upsert_product

    def flaky(*a, **kw):
        calls["n"] += 1
        if calls["n"] == 2:
            raise RuntimeError("сбой диска")
        return real(*a, **kw)
    monkeypatch.setattr(db, "upsert_product", flaky)
    try:
        run(conn, xlsx([("A-1", "Кран", "шт", 2, 100), ("A-2", "Сифон", "шт", 1, 50)]))
    except RuntimeError:
        pass
    assert count(conn, "delivery") == 0 and count(conn, "product") == 0
