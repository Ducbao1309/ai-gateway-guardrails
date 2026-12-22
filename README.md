# AegisGate — AI Gateway & Guardrails Proxy (Project 01)

> **CV Ecosystem — Chặng 1/3:** Lớp AI Proxy trung tâm (OpenAI-compatible) đứng trước các ứng dụng AI, cung cấp **Virtual Keys**, **Rate Limiting & Budget Control**, **PII & Prompt Injection Guardrails**, **Two-Tier Semantic Caching**, **Smart Routing & Auto-Fallback**, cùng **Prometheus + Grafana Observability** và **Next.js Admin Dashboard**.

Tài liệu kiến trúc chi tiết xem tại [docs/architecture.md](docs/architecture.md).

```mermaid
flowchart LR
    C2["02 AI DevSecOps Reviewer<br/>(Virtual Key: devsecops-bot)"] --> G["AegisGate Proxy (:8000)<br/>Guardrails + L1/L2 Cache + Router"]
    C3["03 AI DocFlow SME<br/>(Virtual Key: docflow-sme)"] --> G
    G --> L1["L1 Exact Cache (Redis)"]
    G --> L2["L2 Semantic Cache (pgvector)"]
    G --> LLM["LLM Providers (Gemini / Fallback)"]
    G --> OBS["Prometheus (:9090) + Grafana (:3001)"]
```

---

## Kết quả Benchmark thực đo (Docker Stack + Live Gemini API)

Đo bằng [run_benchmark.py](apps/gateway/benchmarks/run_benchmark.py) trên 30 request (5 cặp prompt diễn đạt lại lặp 3 vòng) qua stack Docker (`PostgreSQL` + `Redis` + `Gemini 3.5 Flash Lite`, `SEMANTIC_CACHE_THRESHOLD=0.92`):

| Chỉ số | Kết quả đo thực tế |
| :--- | :--- |
| **Tổng số request** | `30` |
| **Cache Hit Rate** | **`73.3%`** (`22/30` — gồm `20` L1 Exact Redis + `2` L2 Semantic PostgreSQL) |
| **Độ trễ trung bình (Cache MISS — gọi LLM thật)** | `6,371.61 ms` |
| **Độ trễ trung bình (Cache HIT)** | **`12.00 ms`** (**giảm `99.8%` độ trễ**) |
| **Chi phí thực trả vs Tiết kiệm được** | Trả `$0.003194` — Tiết kiệm **`$0.008945`** (**`~73.7%`** chi phí API) |

---

## Ảnh chụp màn hình Demo

### Playground — Gọi Live Gemini (`gemini-3.5-flash-lite`)
![Playground Live Gemini](docs/screenshots/playground-gemini.jpg)

### PII Guardrails — Che & khôi phục dữ liệu nhạy cảm (`API_KEY`, `EMAIL`, `PHONE`)
![PII Redaction](docs/screenshots/playground-pii.png)

### Prompt Injection Guardrails — Chặn tấn công trả HTTP 400
![Prompt Injection Blocked](docs/screenshots/playground-injection.png)

### Grafana Observability Dashboard (Prometheus Metrics)
![Grafana Overview](docs/screenshots/grafana-overview.png)

---

## Tính năng cốt lõi

- **OpenAI-Compatible API (`POST /v1/chat/completions`, `GET /v1/models`):** Tương thích với SDK OpenAI và các ứng dụng ở Chặng 2 & Chặng 3; hỗ trợ cả chế độ thường và streaming (SSE).
- **Virtual Key & Budget Control:** Cấp key nội bộ (`ag_live_...`), băm SHA-256 trước khi lưu DB, giới hạn RPM và hạn mức chi tiêu theo ngày (`daily_budget_usd`).
- **PII & Security Guardrails:** Tự động phát hiện và che/chặn Email, SĐT Việt Nam/Quốc tế (đã thêm `_TAX_CODE_PREFIX_RE` loại trừ ngữ cảnh `MST / Tax Code` đầu `03x` phát hiện từ benchmark live Chặng 3 — giảm dương tính giả `44 -> 8` PII thật), số thẻ tín dụng (kiểm tra Luhn), CCCD theo ngữ cảnh và API Keys/JWT lộ trong prompt; quét các mẫu Prompt Injection cơ bản.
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
- Gateway + Dashboard (qua Nginx): `http://localhost:8080`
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

---

## Part of the AI Engineering & DevOps Ecosystem

| Chặng | Repository | Vai trò | Số liệu thực đo nổi bật |
| --- | --- | --- | --- |
| **01 / 03** | **[`ai-gateway-guardrails`](https://github.com/Ducbao1309/ai-gateway-guardrails)** *(hiện tại)* | AI Gateway, PII/Injection Guardrails, L1/L2 Cache & Observability | `73.3%` Cache Hit Rate · `-99.8%` HIT latency (`12 ms`) · `~73.7%` cost saved |
| **02 / 03** | [`ai-devsecops-reviewer`](https://github.com/Ducbao1309/ai-devsecops-reviewer) | Multi-tenant PR Security Reviewer & CI Log Analyzer (Dogfooding Chặng 3) | `100%` Recall/Precision/F1 (15 PR tuned) · `-81.9%` cost/PR vs LLM-only |
| **03 / 03** | [`ai-docflow-sme`](https://github.com/Ducbao1309/ai-docflow-sme) | Document OCR Grounding, Decimal Rule Engine, Billing & k3s/Terraform | **`100%`** Live Field Exact & Reconciliation F1 · **`$0.0003/page`** · `0/6` silent errors |
