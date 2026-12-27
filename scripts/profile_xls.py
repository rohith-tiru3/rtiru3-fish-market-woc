"""Convert the two DuckDB -json results from profile_all.sql to Excel 97–2003."""

import json
import sys

import xlwt


def main():
    decoder = json.JSONDecoder()
    data = sys.stdin.read().strip()
    book = xlwt.Workbook()
    header = xlwt.easyxf(
        "font: bold on, colour white; pattern: pattern solid, fore_colour dark_blue;"
    )
    count = xlwt.easyxf(num_format_str="#,##0")
    percent = xlwt.easyxf(num_format_str="0.00%")
    for title in ("Summary", "Columns"):
        rows, end = decoder.raw_decode(data)
        data = data[end:].strip()
        sheet = book.add_sheet(title)
        sheet.set_panes_frozen(True)
        sheet.set_horz_split_pos(1)
        for col, key in enumerate(rows[0]):
            sheet.col(col).width = 256 * (24 if col < 2 else 20)
            sheet.write(0, col, key.replace("_", " ").title(), header)
            for index, row in enumerate(rows, 1):
                value = row[key]
                if key == "null_pct":
                    sheet.write(index, col, value / 100, percent)
                elif key in ("dataset", "column_name"):
                    sheet.write(index, col, value)
                else:
                    sheet.write(index, col, int(value), count)
    if data:
        raise ValueError("Unexpected additional query results")
    book.save(sys.argv[1])


if __name__ == "__main__":
    main()
