# FinSight — Privacy-Preserving Personal Finance RAG Agent

> Ask questions about your bank statements in plain English. Everything runs locally — your financial data never leaves your machine.

<!-- ![Demo Placeholder](https://placehold.co/800x400/0d0f12/4fffb0?text=Demo+GIF+goes+here) -->

---

## What it does

Upload a bank statement PDF and ask questions like:

- *"How much did I spend on Swiggy last month?"*
- *"Show me all debits above ₹5,000"*
- *"What are my total UPI payments in January?"*

FinSight parses the PDF, normalises the data via a local LLM, stores embeddings in PostgreSQL, and routes your question to the right retrieval strategy — semantic search, SQL aggregation, or a hybrid of both.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                        INGESTION PIPELINE                   │
│                                                             │
│  PDF Upload → Extract Tables → Filter → LLM Normalise       │
│      (pdfplumber)                  (qwen2.5:7b via Ollama)  │
│                                        ↓                    │
│                              Load to PostgreSQL             │
│                                        ↓                    │
│                         Generate Embeddings (nomic-embed)   │
│                                        ↓                    │
│                              Store in pgvector              │
│                                                             │
│  Progress streamed to frontend via SSE (Redis ↔ Celery)     │
└─────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────┐
│                         QUERY PIPELINE                      │
│                                                             │
│  User Question                                              │
│       ↓                                                     │
│  Semantic Cache Check (pgvector similarity ≥ 0.88)          │
│       ↓ miss                                                │
│  Query Router (LLM classifies: semantic / analytical /      │
│                                hybrid)                     │
│       ↓                                                     │
│  ┌─────────────┬──────────────────┬───────────────┐         │
│  │  Semantic   │   Analytical     │    Hybrid     │         │
│  │  pgvector   │   SQL aggregate  │  Both paths   │         │
│  │  cosine sim │   + date/type    │  combined     │         │
│  └─────────────┴──────────────────┴───────────────┘         │
│       ↓                                                     │
│  LLM Reasoning Generation (qwen2.5:7b via Ollama)           │
│       ↓                                                     │
│  Response → Store in Semantic Cache                         │
└─────────────────────────────────────────────────────────────┘
```

---

## Key Engineering Decisions

### 1. Local-only inference (privacy-first)
All LLM calls and embedding generation run via [Ollama](https://ollama.ai) on localhost. No API keys, no external service calls. Financial data never leaves the machine. This is the core architectural constraint — every other decision flows from it.

### 2. Semantic query cache backed by pgvector
Cache keys are **question embeddings**, not question strings. This means paraphrased questions hit the same cache entry:

> *"how much did I spend on food?"* and *"what did I spend on food?"* → same cache hit

Entity extraction guards against false positives — structurally similar questions about different merchants (Uber vs Zomato) are never incorrectly matched. Cache is invalidated on every new PDF upload since the transaction set changes.

Why pgvector over Redis? Redis has no vector similarity search. Exact string key matching is insufficient for semantically equivalent but lexically different questions.

### 3. pgvector over a dedicated vector database
Avoids introducing a separate service (Chroma, Pinecone). pgvector on the existing PostgreSQL instance handles both relational queries (SQL aggregations) and vector similarity search — enabling hybrid queries in a single DB round trip with one connection pool and one backup strategy.

### 4. Three-mode query router
Not all finance questions are semantic searches. *"Total spend in January"* is a SQL aggregation; applying vector search to it produces wrong results. The LLM classifies each question before choosing the retrieval path:

| Mode | When | Retrieval |
|------|------|-----------|
| Semantic | Merchant/description search | pgvector cosine similarity |
| Analytical | Totals, counts, averages | SQL aggregation with filters |
| Hybrid | Merchant + calculation | Semantic search → SQL SUM |

### 5. SSE progress streaming via Redis
The Celery worker and the SSE endpoint never share memory — they communicate only through Redis. The worker writes step progress to Redis; the Django SSE endpoint polls and streams events to the frontend. Decoupled by design.

---

## Tech Stack

| Layer | Technology |
|-------|------------|
| Backend | Python 3.10, Django 4.x, Django REST Framework |
| Database | PostgreSQL + pgvector extension |
| Task queue | Celery + Redis |
| Local AI | Ollama — qwen2.5:7b-instruct (LLM), nomic-embed-text (embeddings, 768 dims) |
| PDF parsing | pdfplumber |
| Frontend | React 18, TypeScript, Vite, React Router |
| HTTP client | Axios |

---

## Project Structure

```
finance-agent/
├── backend/
│   ├── core/
│   │   ├── pdf_parser.py          # pdfplumber table extraction
│   │   ├── filter_tables.py       # row cleaning and repair
│   │   ├── llm_normalizer.py      # LLM-based schema normalisation
│   │   ├── db_loader.py           # bulk insert to PostgreSQL
│   │   ├── embedder.py            # nomic-embed-text via Ollama
│   │   ├── query_router.py        # semantic / analytical / hybrid routing
│   │   └── semantic_cache.py      # pgvector-backed semantic cache
│   ├── documents/                 # PDF ingestion Django app
│   │   ├── models.py              # Transaction model
│   │   ├── views.py               # upload + SSE + chat endpoints
│   │   └── tasks.py               # Celery pipeline task
│   ├── chat/                      # Chat domain Django app
│   │   └── models.py              # QueryCache model
│   ├── finance_agent/             # Django project settings
│   └── manage.py
├── frontend/
│   ├── src/
│   │   ├── api/client.ts          # typed API calls
│   │   ├── components/
│   │   │   └── ProgressBar.tsx    # SSE-powered step progress bar
│   │   ├── pages/
│   │   │   ├── UploadPage.tsx     # drag-and-drop upload + live progress
│   │   │   └── ChatPage.tsx       # conversation history + tabbed answers
│   │   └── types/index.ts         # shared TypeScript interfaces
│   └── vite.config.ts
└── samples/
    └── sample_statement_data.pdf  # fictional demo dataset (150 transactions)
```

---

## Local Setup

### Prerequisites

- Python 3.10+
- Node.js 18+
- PostgreSQL 14+ with pgvector extension
- Redis 6+
- [Ollama](https://ollama.ai) installed and running

### 1. Pull Ollama models

```bash
ollama pull qwen2.5:7b-instruct
ollama pull nomic-embed-text
```

### 2. Set up PostgreSQL

```sql
CREATE DATABASE finance_agent;
CREATE EXTENSION IF NOT EXISTS vector;
```

### 3. Backend setup

```bash
cd backend
python -m venv venv

# Windows
venv\Scripts\activate

# macOS/Linux
source venv/bin/activate

pip install -r requirements.txt
```

Copy the example environment file and fill in your values:

```bash
cp .env.example .env
```

```bash
# .env
DJANGO_SECRET_KEY=your-secret-key-here
DJANGO_DEBUG=True
DB_NAME=finance_agent
DB_USER=postgres
DB_PASSWORD=your-password
DB_HOST=localhost
DB_PORT=5432
REDIS_URL=redis://localhost:6379/0
OLLAMA_BASE_URL=http://localhost:11434
SEMANTIC_CACHE_THRESHOLD=0.88
```

Run migrations and start Django:

```bash
python manage.py migrate
python manage.py runserver
```

### 4. Start Celery (new terminal, venv activated)

```bash
# Windows — prefork does not work on Windows
celery -A finance_agent worker --pool=solo --loglevel=info

# macOS/Linux
celery -A finance_agent worker --loglevel=info
```

### 5. Frontend setup

```bash
cd frontend
npm install
npm run dev
```

Visit `http://localhost:5173`

---

## API Endpoints

### `POST /api/upload/`
Upload a PDF bank statement. Returns a `job_id` for progress tracking.

```json
// Response
{ "job_id": "abc-123" }
```

### `GET /api/upload/{job_id}/progress/`
SSE stream. Emits progress events for each pipeline step.

```json
{
  "step": 3,
  "total_steps": 5,
  "label": "Normalising via LLM...",
  "percentage": 50,
  "status": "processing"
}
```

### `POST /api/chat/`
Submit a natural language question.

```json
// Request
{ "question": "How much did I spend on Swiggy?" }

// Response
{
  "answer": {
    "reasoning": "You spent ₹8,420 across 18 Swiggy orders.",
    "query_type": "hybrid"
  },
  "transactions": [...],
  "meta": { "total_results": 18, "total_amount": 8420.0 },
  "cache_hit": false
}
```

---

## Demo

Load the sample dataset (`samples/sample_statement_data.pdf`) to get started. It contains 150 realistic transactions across 3 months including Swiggy, Zomato, Uber, Ola, Amazon, Flipkart, Netflix, Spotify, Zepto, and IRCTC.

Suggested queries to explore:

```
How much did I spend on food delivery?
Show me all Uber trips in January
What are my total debits in February?
How much did I spend on subscriptions?
Show me transactions above ₹3000
What was my biggest single purchase?
```

---

## Why local inference?

Bank statements contain some of the most sensitive personal data that exists — merchant names, amounts, and dates reveal your location patterns, health decisions, relationships, and lifestyle. Sending this to a cloud API, even a reputable one, requires trusting their data retention and usage policies.

Running inference locally via Ollama means the privacy guarantee is architectural, not contractual.

---

## Limitations

- **Inference latency**: CPU inference on a 7B model adds ~3-5 seconds per query. On a GPU instance this drops to under 1 second.
- **PDF format support**: Tested on standard Indian bank statement formats. Unusual table layouts may require parser adjustments.
- **Small context window**: Very large PDFs (500+ transactions) may need chunked normalisation.