from decimal import Decimal

import pytest

from supply_import.validator import find_duplicates, parse_decimal, validate_row


def row(**kw):
    base = {"article": "СМ-1021", "name": "Смеситель", "unit": "шт", "quantity": 2, "price": 100, "_row": 2}
    base.update(kw)
    return base


@pytest.mark.parametrize("text,expected", [
    ("3 450,00", Decimal("3450.00")), ("189,9", Decimal("189.9")), ("1\u00a0200", Decimal("1200")),
    ("250 руб.", Decimal("250")), (7120, Decimal("7120")), (12.5, Decimal("12.5")),
], ids=["comma", "short", "nbsp", "rub", "int", "float"])
def test_parse_decimal_formats(text, expected):
    assert parse_decimal(text) == expected


@pytest.mark.parametrize("bad", [None, "", "двести", "12,5,3"], ids=["none", "empty", "word", "two_commas"])
def test_parse_decimal_rejects(bad):
    with pytest.raises(ValueError):
        parse_decimal(bad)


def test_valid_row_is_normalized():
    clean, errs = validate_row(row(name="  Смеситель   для  кухни ", unit="Шт.", price="2 180,5"))
    assert errs == []
    assert clean["name"] == "Смеситель для кухни"
    assert clean["unit"] == "шт"
    assert clean["price"] == Decimal("2180.50")
    assert clean["category"] == "Без категории"


@pytest.mark.parametrize("field,value,message", [
    ("article", "", "не заполнен артикул"),
    ("article", "СМ 1021!", "недопустимый артикул"),
    ("name", "", "не заполнено наименование"),
    ("quantity", 0, "больше нуля"),
    ("quantity", -3, "больше нуля"),
    ("quantity", 100001, "больше 100 000"),
    ("price", -1, "отрицательной"),
    ("price", "abc", "цена"),
    ("unit", "ящик", "единица измерения"),
], ids=["no_article", "bad_article", "no_name", "qty_zero", "qty_negative", "qty_too_big",
        "price_negative", "price_text", "unknown_unit"])
def test_invalid_values(field, value, message):
    clean, errs = validate_row(row(**{field: value}))
    assert clean is None
    assert any(message in e for e in errs)


def test_boundary_values_pass():
    """Граничные значения: минимальное и максимальное допустимое количество, нулевая цена."""
    for q in (Decimal("0.001"), 100000):
        assert validate_row(row(quantity=q))[1] == []
    assert validate_row(row(price=0))[1] == []


def test_several_errors_in_one_row():
    _, errs = validate_row(row(article="", name="", quantity=0))
    assert len(errs) == 3


def test_find_duplicates_case_insensitive():
    rows = [{"article": "ab-1", "_row": 2}, {"article": "AB-1", "_row": 5}, {"article": "x", "_row": 6}]
    assert find_duplicates(rows) == {5: 2}
