# Bản vẽ Kỹ thuật Chi tiết — Chặng 1: AegisGate (AI Gateway & Guardrails Proxy)

> **Vị trí trong CV Ecosystem:** Dự án 01 / 03 — Lớp AI Proxy trung tâm (OpenAI-compatible) đứng trước mọi ứng dụng AI. Chặng 2 (AI DevSecOps) và Chặng 3 (AI Chứng từ SME) đều gọi LLM thông qua gateway này.

---

## 1. Kiến trúc Tổng thể & Luồng Request

```mermaid
flowchart LR
    C["Client App / Chặng 2 & 3"] -->|"POST /v1/chat/completions (Virtual Key)"| N["Nginx Reverse Proxy"]
    N --> GW["FastAPI Gateway"]

    subgraph Pipeline["Request Processing Pipeline"]
        direction TB
        A["1. Auth & Virtual Key<br/>(SHA-256 + Cache)"] --> B["2. Rate Limit & Daily Budget<br/>(Redis / In-Memory)"]
        B --> C1["3. Input Guardrails<br/>(PII Redaction & Injection Check)"]
        C1 --> D1["4a. L1 Exact Cache<br/>(Hash Lookup)"]
        D1 -->|Miss| D2["4b. L2 Semantic Cache<br/>(Cosine Similarity >= 0.92)"]
        D1 -->|Hit| R["Response + SSE Replay"]
        D2 -->|Hit| R
        D2 -->|Miss| E["5. Smart Router & Circuit Breaker<br/>(Primary -> Fallback Chain)"]
    end

    GW --> Pipeline
    E -->|"Provider Adapter"| P1["OpenAI / Gemini / Groq / Mock"]
    P1 -->|"Stream / JSON"| F["6. Output Guardrails<br/>(De-anonymize PII if reversible)"]
    F --> R
    F -.->|"Async Background Task"| T["Telemetry & Billing Writer"]
    T --> PG[("PostgreSQL + pgvector / SQLite Dev")]
    T --> PM["Prometheus Metrics (/metrics)"]
    PM --> GF["Grafana Dashboard"]
    DASH["Next.js Admin Dashboard"] -->|"Admin REST API"| GW
```

### Luồng xử lý từng bước (`POST /v1/chat/completions`)

1. **Virtual Key Authentication:**
   - Client dùng Virtual Key (`ag_live_...`), không bao giờ cầm key gốc của OpenAI/Gemini.
   - Gateway băm SHA-256 để tra cứu `workspace_id`, `rpm_limit`, `daily_budget_usd`, `pii_mode`, `routing_policy`, `cache_enabled`.
2. **Rate Limit & Daily Budget Guard:**
   - Giới hạn RPM theo sliding window (Redis trong production, In-Memory fallback khi dev local).
   - Kiểm tra chi tiêu trong ngày (`daily_spend_usd < daily_budget_usd`). Vượt ngưỡng → trả `429` / `402` ngay lập tức.
3. **Input Guardrails (PII & Prompt Injection):**
   - Phát hiện Email, SĐT Việt Nam/Quốc tế, số thẻ tín dụng (kiểm tra bằng **thuật toán Luhn** để tránh bắt nhầm số thường), CCCD theo ngữ cảnh, API Keys/JWT (`sk-`, `ghp_`, `AIza`, `AKIA`, `eyJ...`).
   - Hỗ trợ 3 chế độ: `off`, `redact` (thay bằng placeholder `<<EMAIL_1>>` và có thể khôi phục ở response trả về cho client trong khi log DB vẫn giữ bản đã che), `block` (chặn request ngay với mã `400`).
   - Quét rủi ro Prompt Injection theo điểm heuristic + rule cấu hình được.
4. **Two-Tier Cache (L1 Exact + L2 Semantic):**
   - Bỏ qua cache nếu `temperature > 0.3` hoặc client gửi header `X-Cache-Bypass: true`.
   - **L1 Exact Cache:** Hash chuỗi `workspace_id + system_hash + model_tier + normalized_prompt`.
   - **L2 Semantic Cache:** Chuyển prompt thành vector 384 chiều, tìm bản ghi cùng `workspace_id` (cô lập multi-tenant tuyệt đối) có cosine similarity $\ge 0.92$ và chưa hết TTL.
   - Nếu `stream=true` mà cache HIT, Gateway replay lại thành các chunk SSE chuẩn OpenAI.
5. **Smart Router & Circuit Breaker Fallback:**
   - Khi `model="auto"`, Router phân tích độ dài và tín hiệu kỹ thuật/code trong prompt để chọn tier `fast` hoặc `strong` theo `routing_policy` (`auto`, `cost_saver`, `quality_first`).
   - Nếu provider chính lỗi (`429`, `5xx`, timeout), Circuit Breaker tăng bộ đếm lỗi, tạm cô lập provider đó trong `cooldown_seconds` và tự động chuyển sang provider dự phòng.
6. **Async Telemetry & Observability:**
   - Ghi nhận vào `request_logs`: `cache_status`, `routed_provider`, `routed_model`, `prompt_tokens`, `completion_tokens`, `estimated_cost_usd`, `saved_cost_usd`, `latency_ms`, `pii_redacted_types`, `fallback_used`.
   - Cập nhật Prometheus metrics tại `/metrics` để Grafana vẽ biểu đồ real-time.

---

## 2. Database Schema

```mermaid
erDiagram
    WORKSPACES ||--o{ VIRTUAL_KEYS : owns
    WORKSPACES ||--o{ SEMANTIC_CACHE_ENTRIES : isolates
    WORKSPACES ||--o{ REQUEST_LOGS : records
    VIRTUAL_KEYS ||--o{ REQUEST_LOGS : authenticates

    WORKSPACES {
        string id PK
        string name
        string slug UK
        datetime created_at
    }
    VIRTUAL_KEYS {
        string id PK
        string workspace_id FK
        string name
        string key_prefix
        string key_hash UK
        boolean is_active
        int rpm_limit
        float daily_budget_usd
        string pii_mode
        string routing_policy
        boolean cache_enabled
        datetime created_at
    }
    SEMANTIC_CACHE_ENTRIES {
        string id PK
        string workspace_id FK
        string cache_key_hash
        string system_hash
        text normalized_prompt
        json embedding_json
        string model_tier
        json response_payload
        int hit_count
        datetime expires_at
        datetime created_at
    }
    REQUEST_LOGS {
        string id PK
        string workspace_id FK
        string virtual_key_id FK
        string request_id UK
        string requested_model
        string routed_provider
        string routed_model
        string cache_status
        int status_code
        int prompt_tokens
        int completion_tokens
        float estimated_cost_usd
        float saved_cost_usd
        int latency_ms
        boolean fallback_used
        json pii_redacted_types
        text error_message
        datetime created_at
    }
```

---

## 3. Chiến lược Dual-Mode (Dev nhanh trên Windows & Production Docker)

- **Local Dev Mode (Mặc định):** Dùng `SQLite` (`aiosqlite`) + `InMemoryStateStore` + `LocalHashNgramEmbedder` + `MockProvider`. Chạy ngay với `uvicorn` và `pytest` không cần cài Postgres/Redis hay tốn API key thật.
- **Production / Docker Mode:** Cấu hình `DATABASE_URL=postgresql+asyncpg://...` (image `pgvector/pgvector:pg16`), `REDIS_URL=redis://redis:6379/0`, điền `OPENAI_API_KEY` / `GEMINI_API_KEY` / `GROQ_API_KEY` trong `.env`.
