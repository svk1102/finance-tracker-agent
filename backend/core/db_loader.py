# core/db_loader.py
import logging
from datetime import datetime
from pathlib import Path
from documents.models import Transaction

logger = logging.getLogger(__name__)

DATE_FORMATS = [
    "%Y-%m-%d",   # YYYY-MM-DD — already correct
    "%d/%m/%Y",   # DD/MM/YYYY
    "%d-%m-%Y",   # DD-MM-YYYY
    "%d/%m/%y",   # DD/MM/YY
    "%d-%m-%y",   # DD-MM-YY
    "%m/%d/%Y",   # MM/DD/YYYY (some banks)
]

def parse_date(date_str: str) -> str:
    date_str = date_str.strip().strip('"')
    
    for fmt in DATE_FORMATS:
        try:
            parsed = datetime.strptime(date_str, fmt)
            # Sanity check — year must be reasonable
            if parsed.year < 2000 or parsed.year > 2100:
                continue
            return parsed.strftime("%Y-%m-%d")
        except ValueError:
            continue

    # Last resort — detect YYYY-DD-MM by checking if month > 12
    parts = date_str.split("-")
    if len(parts) == 3 and len(parts[0]) == 4:
        try:
            year, second, third = parts
            # If second part > 12, it must be day not month
            if int(second) > 12:
                swapped = f"{year}-{third}-{second}"
                return datetime.strptime(swapped, "%Y-%m-%d").strftime("%Y-%m-%d")
        except (ValueError, IndexError):
            pass

    raise ValueError(f"Unrecognized date format: '{date_str}'")


def load_transactions(transactions: list[dict], source_file: str) -> int:
    if not transactions:
        logger.warning("No transactions to load.")
        return 0

    existing = set(
        Transaction.objects.filter(source_file=source_file).values_list(
            "date", "amount", "type", "description"
        )
    )

    to_create = []
    skipped = 0
    date_errors = 0

    for tx in transactions:
        # Normalize date deterministically — never trust LLM date formatting
        try:
            normalized_date = parse_date(tx["date"])
        except ValueError as e:
            logger.error(f"Skipping transaction due to date error: {e} | tx: {tx}")
            date_errors += 1
            continue

        key = (normalized_date, tx["amount"], tx["type"], tx["description"])
        if key in existing:
            skipped += 1
            continue

        to_create.append(Transaction(
            date=normalized_date,
            description=tx["description"],
            amount=tx["amount"],
            type=tx["type"],
            source_file=source_file,
        ))

    if to_create:
        Transaction.objects.bulk_create(to_create)

    logger.info(f"Inserted: {len(to_create)} | Skipped duplicates: {skipped} | Date errors: {date_errors}")
    print(f"Inserted: {len(to_create)} | Skipped duplicates: {skipped} | Date errors: {date_errors}")
    return len(to_create)