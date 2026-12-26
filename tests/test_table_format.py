from helpers.table_format import format_table


def test_columns_below_a_one_cell_title_are_shown():
    table = format_table(
        ["Exportaciones por provincia"], [["provincia", "anio", "valor"], ["Azuay", "2024", "10"]]
    )

    assert table.splitlines()[-1].split(" | ")[1:] == ["2024", "10   "]


def test_trailing_empty_cells_add_no_column():
    assert format_table(["a", "b"], [["1", "2", ""]]) == "a | b\n--+--\n1 | 2"


def test_a_header_without_rows_is_still_a_table():
    assert format_table(["a", "b"], []) == "a | b\n--+--"
