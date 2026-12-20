"""Выгрузка поставок за период в Excel (XLSX) и CSV."""
import csv
import io
from decimal import Decimal

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from . import db

HEADERS = ["Дата", "№ накладной", "Поставщик", "Артикул", "Наименование", "Категория",
           "Ед.", "Количество", "Цена, руб.", "Сумма, руб."]
WIDTHS = [12, 14, 26, 14, 46, 18, 6, 12, 12, 14]


def _rows(conn, date_from, date_to, supplier_id=None):
    out = []
    for r in db.deliveries_for_period(conn, date_from, date_to, supplier_id):
        y, m, d = r["invoice_date"].split("-")
        out.append([f"{d}.{m}.{y}", r["invoice_no"], r["supplier"], r["article"], r["name"], r["category"],
                    r["unit"], float(r["quantity"]), float(r["price"]), float(r["total"])])
    return out


def export_xlsx(conn, date_from, date_to, supplier_id=None):
    rows = _rows(conn, date_from, date_to, supplier_id)
    wb = Workbook()
    ws = wb.active
    ws.title = "Поставки"
    ws.append(HEADERS)
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F4E79")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for r in rows:
        ws.append(r)
    total = sum(Decimal(str(r[9])) for r in rows)
    ws.append(["", "", "", "", "Итого", "", "", "", "", float(total)])
    ws.cell(ws.max_row, 5).font = Font(bold=True)
    ws.cell(ws.max_row, 10).font = Font(bold=True)
    for i, w in enumerate(WIDTHS, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w
    for row in ws.iter_rows(min_row=2, min_col=8, max_col=10):
        for c in row:
            c.number_format = "#,##0.00"
    ws.freeze_panes = "A2"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue(), len(rows)


def export_csv(conn, date_from, date_to, supplier_id=None):
    """CSV с разделителем «;» и кодировкой UTF-8 с BOM - так его правильно открывает Excel."""
    rows = _rows(conn, date_from, date_to, supplier_id)
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(HEADERS)
    for r in rows:
        w.writerow([str(v).replace(".", ",") if isinstance(v, float) else v for v in r])
    return buf.getvalue().encode("utf-8-sig"), len(rows)
