import json
import re
from pathlib import Path
from datetime import datetime

DATE_PATTERNS = [
    r'\d{2}/\d{2}/\d{4}',   # DD/MM/YYYY
    r'\d{2}-\d{2}-\d{4}',   # DD-MM-YYYY
    r'\d{2}/\d{2}/\d{2}',   # DD/MM/YY
    r'\d{2}-\d{2}-\d{2}',   # DD-MM-YY
    r'\d{4}-\d{2}-\d{2}',   # YYYY-MM-DD
]

DATE_REGEX = re.compile("|".join(DATE_PATTERNS))


def row_has_date(row: list) -> bool:
    """Returns True if any cell in the row contains a date."""
    for cell in row:
        if cell and DATE_REGEX.search(str(cell).strip()):
            return True
    return False


def table_has_date(table: dict) -> bool:
    """Returns True if at least one row in the table contains a date."""
    for row in table.get("rows", []):
        if row_has_date(row):
            return True
    return False


def filter_tables(input_path: str, output_dir: str = "outputs") -> str:
    raw = json.loads(Path(input_path).read_text(encoding="utf-8"))

    total_before = len(raw)
    filtered     = [t for t in raw if table_has_date(t)]
    total_after  = len(filtered)

    print(f"Tables before : {total_before}")
    print(f"Tables removed: {total_before - total_after}")
    print(f"Tables kept   : {total_after}")

    # Show which tables were kept and removed for verification
    print("\nTable summary:")
    for t in raw:
        kept   = t in filtered
        status = "KEPT   " if kept else "REMOVED"
        rows   = len(t.get("rows", []))
        print(f"  {status} — Page {t['page']} Table {t['table']} ({rows} rows)")

    Path(output_dir).mkdir(exist_ok=True)
    ts       = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_path = f"{output_dir}/tables_filtered_{ts}.json"

    Path(out_path).write_text(
        json.dumps(filtered, indent=2, ensure_ascii=False),
        encoding="utf-8"
    )
    print(f"\nFiltered JSON → {out_path}")
    return out_path

def filter_tables_in_memory(raw_tables: list[dict]) -> list[dict]:
    """Takes raw table list, returns filtered list — no disk writes."""
    total_before = len(raw_tables)
    filtered = [t for t in raw_tables if table_has_date(t)]
    total_after = len(filtered)

    print(f"Tables before : {total_before}")
    print(f"Tables removed: {total_before - total_after}")
    print(f"Tables kept   : {total_after}")

    for t in raw_tables:
        kept = t in filtered
        status = "KEPT   " if kept else "REMOVED"
        rows = len(t.get("rows", []))
        print(f"  {status} — Page {t['page']} Table {t['table']} ({rows} rows)")

    return filtered

if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("Usage: python filter_tables.py <tables_raw_*.json>")
        sys.exit(1)

    filter_tables(sys.argv[1])