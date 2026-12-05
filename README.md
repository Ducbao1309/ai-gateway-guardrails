# AegisGate — AI Gateway & Guardrails Proxy (Project 01)

> **CV Ecosystem — Chặng 1/3:** Lớp AI Proxy trung tâm (OpenAI-compatible) đứng trước các ứng dụng AI, cung cấp **Virtual Keys**, **Rate Limiting & Budget Control**, **PII & Prompt Injection Guardrails**, **Two-Tier Semantic Caching**, **Smart Routing & Auto-Fallback**, cùng **Prometheus + Grafana Observability** và **Next.js Admin Dashboard**.

Tài liệu kiến trúc chi tiết xem tại [docs/architecture.md](docs/architecture.md).

---

## Tính năng cốt lõi

- **OpenAI-Compatible API (`POST /v1/chat/completions`, `GET /v1/models`):** Tương thích với SDK OpenAI và các ứng dụng ở Chặng 2 & Chặng 3; hỗ trợ cả chế độ thường và streaming (SSE).
- **Virtual Key & Budget Control:** Cấp key nội bộ (`ag_live_...`), băm SHA-256 trước khi lưu DB, giới hạn RPM và hạn mức chi tiêu theo ngày (`daily_budget_usd`).
- **PII & Security Guardrails:** Tự động phát hiện và che/chặn Email, SĐT Việt Nam/Quốc tế, số thẻ tín dụng (kiểm tra Luhn), CCCD theo ngữ cảnh và API Keys/JWT lộ trong prompt; quét các mẫu Prompt Injection cơ bản.
- **Two-Tier Cache (Exact + Semantic):**
  - **L1 Exact Cache:** Tra cứu hash siêu nhanh (Redis hoặc In-Memory dev fallback).
  - **L2 Semantic Cache:** So khớp vector cosine similarity (pgvector trong production hoặc local cosine fallback khi dev không Docker) và hỗ trợ replay SSE chunk khi `stream=true`.
- **Smart Router & Auto-Fallback:** Định tuyến tự động (`auto` / `cost_saver` / `quality_first`) kèm Circuit Breaker chuyển sang provider dự phòng khi provider chính gặp lỗi `429`/`5xx`/timeout.
- **Observability & Admin UI:** Export metrics tại `/metrics` cho Prometheus + Grafana; giao diện quản trị Next.js gồm Overview, Virtual Keys, Guardrails Tester, Request Logs và Playground.

---

## Cấu trúc thư mục

```text
01-ai-gateway-guardrails/
├── .github/workflows/ci.yml       # CI pipeline (Ruff, Pytest, Next.js build)
├── apps/
│   ├── gateway/                   # Python FastAPI AI Gateway
│   │   ├── app/
│   │   │   ├── api/               # /v1/* (proxy) và /admin/* (management)
│   │   │   ├── core/              # config, security, metrics
│   │   │   ├── db/                # SQLAlchemy models & session
│   │   │   └── services/          # guardrails, cache, router, providers, billing
│   │   ├── benchmarks/            # Script đo cache hit rate & độ trễ
│   │   ├── tests/                 # Pytest suite
│   │   └── Dockerfile
│   └── dashboard/                 # Next.js App Router Admin Dashboard
│       ├── src/
│       └── Dockerfile
├── infra/
│   ├── nginx/nginx.conf           # Reverse proxy
│   ├── prometheus/prometheus.yml  # Scrape config
│   └── grafana/                   # Provisioned datasources & dashboard
├── docs/architecture.md           # Bản vẽ kỹ thuật chi tiết
├── docker-compose.yml             # Full stack với Postgres(pgvector), Redis, Prometheus, Grafana
├── .env.example
└── Makefile
```

---

## Khởi chạy nhanh (2 chế độ)

### Chế độ 1: Chạy trực tiếp trên máy (Không cần Docker — Dev/Test ngay)

Gateway tự động dùng **SQLite + In-Memory Store + Mock/Live Provider** khi chưa cấu hình PostgreSQL/Redis, giúp bạn code và test ngay lập tức.

1. **Chạy Backend Gateway (FastAPI):**
   ```powershell
   cd apps/gateway
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -e ".[dev]"
   pytest
   uvicorn app.main:app --reload --port 8000
   ```
   - Swagger API Docs: http://localhost:8000/docs
   - Prometheus Metrics: http://localhost:8000/metrics

2. **Chạy Frontend Dashboard (Next.js):**
   ```powershell
   cd apps/dashboard
   npm install
   npm run dev
   ```
   - Dashboard UI: http://localhost:3000

### Chế độ 2: Chạy Full Production Stack bằng Docker Compose

Yêu cầu đã cài Docker Desktop:

```powershell
Copy-Item .env.example .env
docker compose up --build -d
```

Các dịch vụ mặc định:
- Gateway + Dashboard (qua Nginx): `http://localhost`
- Gateway API trực tiếp: `http://localhost:8000`
- Dashboard trực tiếp: `http://localhost:3000`
- Prometheus: `http://localhost:9090`
- Grafana: `http://localhost:3001` (`admin` / `admin`)

---

## Kiểm thử & Benchmark cho CV

```powershell
# Chạy unit & integration tests
cd apps/gateway
pytest -v

# Chạy benchmark đo Cache Hit Rate & Latency (khi gateway đang chạy)
python benchmarks/run_benchmark.py
```
