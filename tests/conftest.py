import io
import sys
from pathlib import Path

import pytest
from openpyxl import Workbook

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from supply_import import db  # noqa: E402


@pytest.fixture
def conn():
    """Каждый тест получает чистую БД в памяти - тесты независимы и не трогают рабочую базу."""
    c = db.connect(":memory:")
    yield c
    c.close()


def make_xlsx(rows, header=("Артикул", "Наименование", "Ед. изм.", "Кол-во", "Цена")):
    wb = Workbook(); ws = wb.active
    ws.append(list(header))
    for r in rows:
        ws.append(list(r))
    buf = io.BytesIO(); wb.save(buf)
    return buf.getvalue()


@pytest.fixture
def xlsx():
    return make_xlsx
