import pdfplumber
import json
import csv
from pathlib import Path
from datetime import datetime


def extract_tables(pdf_path: str, password: str = None, output_dir: str = "outputs") -> str:
    kwargs = {"password": password} if password else {}
    all_rows = []
    all_tables_raw = []

    with pdfplumber.open(pdf_path, **kwargs) as pdf:
        for page_num, page in enumerate(pdf.pages):
            print(f"Page {page_num + 1}...")
            tables = page.extract_tables()
            print(f"  Tables found: {len(tables)}")

            for t_idx, table in enumerate(tables):
                print(f"  Table {t_idx + 1}: {len(table)} rows")

                # Save raw table exactly as pdfplumber returns it
                all_tables_raw.append({
                    "page":  page_num + 1,
                    "table": t_idx + 1,
                    "rows":  table,
                })

                for row in table:
                    if row and any(cell for cell in row):
                        all_rows.append(row)

    Path(output_dir).mkdir(exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")

    # File 1: raw JSON — exact output from pdfplumber, nothing changed
    json_path = f"{output_dir}/tables_raw_{ts}.json"
    Path(json_path).write_text(
        json.dumps(all_tables_raw, indent=2, ensure_ascii=False),
        encoding="utf-8"
    )
    print(f"\nRaw JSON     → {json_path}")

    # File 2: flat CSV — all rows from all tables in one file
    csv_path = f"{output_dir}/tables_flat_{ts}.csv"
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        for row in all_rows:
            writer.writerow(row)
    print(f"Flat CSV     → {csv_path}")

    # File 3: readable text — for quick visual inspection in VS Code
    txt_path = f"{output_dir}/tables_readable_{ts}.txt"
    lines = []
    for table_info in all_tables_raw:
        lines.append(f"=== Page {table_info['page']} | Table {table_info['table']} ===")
        for row in table_info["rows"]:
            lines.append(" | ".join(str(cell or "").strip() for cell in row))
        lines.append("")
    Path(txt_path).write_text("\n".join(lines), encoding="utf-8")
    print(f"Readable TXT → {txt_path}")

    print(f"\nTotal rows extracted: {len(all_rows)}")
    return json_path

def extract_tables_to_memory(pdf_path: str, password: str = None) -> list[dict]:
    """Returns raw tables as a Python list — no disk writes."""
    kwargs = {"password": password} if password else {}
    all_tables_raw = []

    with pdfplumber.open(pdf_path, **kwargs) as pdf:
        for page_num, page in enumerate(pdf.pages):
            print(f"Page {page_num + 1}...")
            tables = page.extract_tables()
            print(f"  Tables found: {len(tables)}")

            for t_idx, table in enumerate(tables):
                print(f"  Table {t_idx + 1}: {len(table)} rows")
                all_tables_raw.append({
                    "page":  page_num + 1,
                    "table": t_idx + 1,
                    "rows":  table,
                })

    return all_tables_raw


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("Usage: python extract_tables.py <pdf_path> [password]")
        sys.exit(1)

    pdf_path = sys.argv[1]
    password = sys.argv[2] if len(sys.argv) > 2 else None

    extract_tables(pdf_path, password)