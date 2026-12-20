import pytest

from supply_import.reader import FileFormatError, map_columns, read_rows


def test_map_columns_synonyms():
    m = map_columns(["Код", "Номенклатура", "Группа", "Ед.", "Количество", "Цена, руб."])
    assert m == {"article": 0, "name": 1, "category": 2, "unit": 3, "quantity": 4, "price": 5}


def test_map_columns_missing_required():
    with pytest.raises(FileFormatError, match="price"):
        map_columns(["Артикул", "Наименование", "Кол-во"])


def test_read_xlsx_skips_title_and_empty_rows(xlsx):
    data = xlsx([("A-1", "Кран", "шт", 2, 100), (None, None, None, None, None), ("A-2", "Сифон", "шт", 1, 50)])
    rows = read_rows("n.xlsx", data)
    assert [r["article"] for r in rows] == ["A-1", "A-2"]
    assert rows[1]["_row"] == 4   # номер строки как в Excel: заголовок 1, пустая 3


def test_read_csv_cp1251_semicolon():
    data = "Артикул;Наименование;Кол-во;Цена\nA-1;Смеситель;3;1 200,50\n".encode("cp1251")
    rows = read_rows("n.csv", data)
    assert rows[0]["name"] == "Смеситель" and rows[0]["price"] == "1 200,50"


@pytest.mark.parametrize("name,data,msg", [
    ("n.xlsx", b"", "пустой"),
    ("n.pdf", b"%PDF", "только файлы"),
    ("n.xlsx", b"not a zip", "повреждён"),
    ("n.csv", "Колонка1;Колонка2\n1;2\n".encode(), "строка заголовков"),
], ids=["empty", "pdf", "broken_xlsx", "no_header"])
def test_bad_files(name, data, msg):
    with pytest.raises(FileFormatError, match=msg):
        read_rows(name, data)


def test_file_too_large(monkeypatch):
    import supply_import.reader as r
    monkeypatch.setattr(r, "MAX_FILE_SIZE", 10)
    with pytest.raises(FileFormatError, match="10 МБ"):
        read_rows("n.csv", b"x" * 11)
