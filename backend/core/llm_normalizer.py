# core/llm_normalizer.py
import json
import time
import httpx
from pathlib import Path
from datetime import datetime

OLLAMA_URL = "http://localhost:11434/api/generate"
MODEL      = "qwen2.5:7b-instruct"

# Strict prompt — no interpretation, no cleaning, no modification
PROMPT = """You are a bank statement data extractor.

You will receive rows from a bank statement table as JSON.
Convert every transaction row into the standard format below.

Standard format:
- date: string, YYYY-MM-DD. IMPORTANT: format is YEAR-MONTH-DAY. Month is always 01-12. Example: 15th January 2026 = 2026-01-15
- description: string, copy the transaction description EXACTLY as it appears in the input. Do NOT modify, clean, shorten, or rephrase it in any way.
- amount: float, ALWAYS a positive number. Never use negative numbers. Never use + or - signs.
- type: "debit" or "credit" only

How to determine type:
- "Dr", "D", "-" near amount = debit
- "Cr", "C", "+", "cashback", "refund" near amount = credit
- EMI, purchase, payment made = debit
- Payment received, cashback = credit

Rules:
- SKIP rows that are column headers (contain words like DATE, DESCRIPTION, AMOUNT, BALANCE, TRANSACTION)
- SKIP completely empty rows
- SKIP rows with no date and no amount
- DO NOT skip any actual transaction row
- DO NOT add any field not listed above
- DO NOT modify description text in any way — copy it character for character
- amount must always be a positive float — strip any +, -, Dr, Cr symbols
- Return ONLY a valid JSON array. No explanation. No markdown. No code fences.

Input rows:
{rows}

JSON array:"""


def normalize_tables(filtered_path: str, output_dir: str = "outputs") -> str:
    tables = json.loads(Path(filtered_path).read_text(encoding="utf-8"))
    print(f"Loaded {len(tables)} tables")

    Path(output_dir).mkdir(exist_ok=True)
    all_transactions = []

    # Pre-warm Ollama before starting — sends a tiny request so the model
    # is loaded into memory before the real calls begin.
    # This is why first attempts always fail — model is not loaded yet.
    print("\nPre-warming Ollama (loading model into memory)...")
    _call_ollama("Say OK.", warmup=True)
    print("Model loaded. Starting extraction...\n")

    for t_idx, table in enumerate(tables):
        page = table["page"]
        rows = table["rows"]

        print(f"Table {t_idx+1}/{len(tables)} (Page {page}, {len(rows)} rows)...")

        rows_text    = json.dumps(rows, ensure_ascii=False)
        raw_response = _call_ollama(rows_text)

        # Save raw LLM output per table for debugging
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        Path(f"{output_dir}/llm_table_{t_idx+1}_{ts}.txt").write_text(
            raw_response, encoding="utf-8"
        )

        transactions = _parse_response(raw_response)
        print(f"  → {len(transactions)} transactions")
        all_transactions.extend(transactions)

        # Cool down between tables — not between retries
        if t_idx < len(tables) - 1:
            print("  Cooling down 10s...")
            time.sleep(10)

    final = _deduplicate(all_transactions)
    print(f"\nTotal after deduplication: {len(final)}")

    ts       = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_path = f"{output_dir}/transactions_final_{ts}.json"
    Path(out_path).write_text(
        json.dumps(final, indent=2, ensure_ascii=False),
        encoding="utf-8"
    )
    print(f"Final JSON → {out_path}")
    return out_path

def normalize_tables_in_memory(filtered_tables: list[dict]) -> list[dict]:
    """Takes filtered table list, returns transaction list — no disk writes."""
    print(f"Loaded {len(filtered_tables)} tables")
    all_transactions = []

    print("\nPre-warming Ollama...")
    _call_ollama("Say OK.", warmup=True)
    print("Model loaded. Starting extraction...\n")

    for t_idx, table in enumerate(filtered_tables):
        page = table["page"]
        rows = table["rows"]

        print(f"Table {t_idx+1}/{len(filtered_tables)} (Page {page}, {len(rows)} rows)...")

        rows_text = json.dumps(rows, ensure_ascii=False)
        raw_response = _call_ollama(rows_text)
        transactions = _parse_response(raw_response)

        print(f"  → {len(transactions)} transactions")
        all_transactions.extend(transactions)

        if t_idx < len(filtered_tables) - 1:
            print("  Cooling down 10s...")
            time.sleep(10)

    final = _deduplicate(all_transactions)
    print(f"\nTotal after deduplication: {len(final)}")
    return final

def _call_ollama(rows_text: str, warmup: bool = False, retries: int = 3) -> str:
    prompt = "Say OK." if warmup else PROMPT.format(rows=rows_text)

    # Longer timeout on first attempt — model may still be loading
    timeouts = [120.0, 300.0, 300.0, 300.0]

    for attempt in range(retries + 1):
        timeout_val = timeouts[attempt] if attempt < len(timeouts) else 300.0

        try:
            full_response = ""

            with httpx.stream(
                "POST", OLLAMA_URL,
                json={"model": MODEL, "prompt": prompt, "stream": True},
                timeout=httpx.Timeout(
                    connect=30.0,
                    read=timeout_val,
                    write=30.0,
                    pool=30.0
                )
            ) as response:
                response.raise_for_status()

                for line in response.iter_lines():
                    if not line:
                        continue
                    try:
                        chunk = json.loads(line)
                        token = chunk.get("response", "")
                        full_response += token
                        if not warmup:
                            # print(token, end="", flush=True)
                            pass
                        if chunk.get("done"):
                            break
                    except json.JSONDecodeError:
                        continue

            return full_response.strip()

        except httpx.ReadTimeout:
            print(f"\n  Timeout on attempt {attempt+1}/{retries+1} "
                  f"(read timeout was {timeout_val}s)")
            if attempt < retries:
                # Progressive wait: 30s, 60s, 90s
                wait = 30 * (attempt + 1)
                print(f"  Waiting {wait}s before retry...")
                time.sleep(wait)
            else:
                print("  All retries exhausted for this table.")

    return ""


def _parse_response(raw: str) -> list[dict]:
    cleaned = raw.strip()
    cleaned = cleaned.removeprefix("```json").removeprefix("```")
    cleaned = cleaned.removesuffix("```").strip()
    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, list):
            # Post-process: enforce amount always positive, remove time if slips through
            for t in parsed:
                if "amount" in t:
                    t["amount"] = abs(float(t["amount"]))
                t.pop("time", None)
                t.pop("balance", None)
            return parsed
        print("  Warning: model returned non-list")
    except (json.JSONDecodeError, ValueError) as e:
        print(f"  Parse error: {e}")
    return []


def _deduplicate(transactions: list[dict]) -> list[dict]:
    seen, unique = set(), []
    for t in transactions:
        key = (t.get("date"), t.get("amount"), t.get("type"), t.get("description"))
        if key not in seen:
            seen.add(key)
            unique.append(t)
    return unique


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("Usage: python core/llm_normalizer.py <tables_filtered_*.json>")
        sys.exit(1)

    normalize_tables(sys.argv[1])