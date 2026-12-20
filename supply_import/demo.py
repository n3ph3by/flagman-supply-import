"""Заполняет БД тестовыми накладными из samples/ - для демонстрации и скриншотов."""
import sys
from datetime import date
from pathlib import Path

from . import db
from .importer import import_invoice

SAMPLES = Path(__file__).resolve().parents[1] / "samples"

if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else "supply.db"
    conn = db.connect(path)
    jobs = [("nakladnaya_ok.xlsx", "Поставщик № 1 (тестовые данные)", "А-1204", date(2026, 12, 8)),
            ("nakladnaya_drugie_kolonki.xlsx", "Поставщик № 2 (тестовые данные)", "117", date(2026, 12, 9)),
            ("nakladnaya_cp1251.csv", "Поставщик № 2 (тестовые данные)", "118", date(2026, 12, 10)),
            ("nakladnaya_s_oshibkami.xlsx", "Поставщик № 3 (тестовые данные)", "55/12", date(2026, 12, 11)),
            ("nakladnaya_ok.xlsx", "Поставщик № 1 (тестовые данные)", "А-1204", date(2026, 12, 8))]
    for f, sup, no, d in jobs:
        r = import_invoice(conn, f, (SAMPLES / f).read_bytes(), sup, no, d)
        print(f, r.status, r.rows_ok, r.rows_error)
