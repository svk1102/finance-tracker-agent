# documents/management/commands/load_pdf.py
from django.core.management.base import BaseCommand
from pathlib import Path
from core.pdf_parser import extract_tables_to_memory
from core.tables_filter import filter_tables_in_memory
from core.llm_normalizer import normalize_tables_in_memory
from core.db_loader import load_transactions
from core.embedder import run_embedder

class Command(BaseCommand):
    help = "Process a PDF bank statement and load transactions into Postgres"

    def add_arguments(self, parser):
        parser.add_argument("pdf_path", type=str, help="Path to PDF file")
        parser.add_argument("--password", type=str, default=None, help="PDF password if encrypted")

    def handle(self, *args, **options):
        pdf_path = options["pdf_path"]
        password = options.get("password")

        if not Path(pdf_path).exists():
            self.stderr.write(f"File not found: {pdf_path}")
            return

        source_file = Path(pdf_path).name
        self.stdout.write(f"\n>>> Processing: {source_file}\n")

        # Step 1 — Extract
        self.stdout.write("Step 1/4 — Extracting tables from PDF...")
        raw_tables = extract_tables_to_memory(pdf_path, password)
        self.stdout.write(f"  {len(raw_tables)} raw tables extracted")

        # Step 2 — Filter
        self.stdout.write("\nStep 2/4 — Filtering non-transaction tables...")
        filtered = filter_tables_in_memory(raw_tables)
        self.stdout.write(f"  {len(filtered)} tables kept")

        if not filtered:
            self.stderr.write("No transaction tables found. Aborting.")
            return

        # Step 3 — Normalize via LLM
        self.stdout.write("\nStep 3/4 — Normalizing via LLM...")
        transactions = normalize_tables_in_memory(filtered)
        self.stdout.write(f"  {len(transactions)} transactions extracted")

        if not transactions:
            self.stderr.write("LLM returned no transactions. Aborting.")
            return

        # Step 4 — Load to DB
        self.stdout.write("\nStep 4/4 — Loading to Postgres...")
        inserted = load_transactions(transactions, source_file)

        # Step 5 — Embed transactions
        self.stdout.write("\nStep 5/5 — Generating embeddings...")
        embedded = run_embedder(source_file=source_file)
        self.stdout.write(self.style.SUCCESS(
            f"\n✓ Done. {inserted} transactions loaded, {embedded} embedded from {source_file}"
        ))