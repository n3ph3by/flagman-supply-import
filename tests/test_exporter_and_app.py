import csv
import io
from datetime import date

from openpyxl import load_workbook

from supply_import.app import create_app
from supply_import.exporter import export_csv, export_xlsx
from supply_import.importer import import_invoice


def load(conn, xlsx, inv="1", d=date(2026, 12, 5)):
    import_invoice(conn, "n.xlsx", xlsx([("A-1", "Кран", "шт", 2, 100), ("B-2", "Смеситель", "шт", 1, 2500)]),
                   "Поставщик 1", inv, d)


def test_export_xlsx_totals(conn, xlsx):
    load(conn, xlsx)
    data, n = export_xlsx(conn, "2026-12-01", "2026-12-31")
    ws = load_workbook(io.BytesIO(data)).active
    assert n == 2 and ws["A1"].value == "Дата"
    assert ws.cell(ws.max_row, 10).value == 2700


def test_export_period_filter(conn, xlsx):
    load(conn, xlsx, "1", date(2026, 11, 20))
    load(conn, xlsx, "2", date(2026, 12, 5))
    assert export_xlsx(conn, "2026-12-01", "2026-12-31")[1] == 2


def test_export_csv_opens_in_excel(conn, xlsx):
    load(conn, xlsx)
    data, _ = export_csv(conn, "2026-12-01", "2026-12-31")
    assert data.startswith(b"\xef\xbb\xbf")   # BOM, чтобы Excel понял UTF-8
    rows = list(csv.reader(io.StringIO(data.decode("utf-8-sig")), delimiter=";"))
    assert rows[0][0] == "Дата" and rows[1][-1] == "200,0"


def test_empty_period(conn):
    assert export_xlsx(conn, "2020-01-01", "2020-01-31")[1] == 0


def test_web_pages_open(tmp_path):
    app = create_app(str(tmp_path / "t.db"))
    client = app.test_client()
    for url in ("/", "/import", "/log", "/products", "/export.xlsx", "/export.csv"):
        assert client.get(url).status_code == 200, url


def test_web_import_flow(tmp_path, xlsx):
    app = create_app(str(tmp_path / "t.db"))
    client = app.test_client()
    resp = client.post("/import", data={
        "supplier": "Поставщик 1", "invoice_no": "7", "invoice_date": "2026-12-08", "skip_errors": "on",
        "file": (io.BytesIO(xlsx([("A-1", "Кран", "шт", 2, 100)])), "n.xlsx")},
        content_type="multipart/form-data")
    assert "Загружено." in resp.get_data(as_text=True)
    assert "Кран" in client.get("/products?q=кран").get_data(as_text=True)
