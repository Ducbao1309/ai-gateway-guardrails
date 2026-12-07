# Bản vẽ Kỹ thuật Chi tiết — Chặng 1: AegisGate (AI Gateway & Guardrails Proxy)

> **Vị trí trong CV Ecosystem:** Đây là **Dự án 01 / 03 (Chặng 1)** — Lớp **AI Gateway trung tâm** (OpenAI-compatible). Toàn bộ kiến trúc, pipeline và database bên dưới là của **Chặng 1**; còn các ứng dụng khách (Playground, Chặng 2, Chặng 3) chỉ đóng vai trò **Client gọi API vào Chặng 1**.

---

## 1. Kiến trúc & Luồng Request của Chặng 1 (`AegisGate`)

```mermaid
flowchart TD
    CLIENT["Client Apps (Playground / Chặng 2 / Chặng 3)"] -->|"POST /v1/chat/completions (Virtual Key)"| NG["Nginx Reverse Proxy (:8080)"]
    DASH["Next.js Admin Dashboard (:3000)"] -->|"Admin REST API (/admin/*)"| GW["FastAPI AI Gateway (:8000)"]
    NG --> GW

    subgraph PIPELINE["Chặng 1 Request Processing Pipeline"]
        direction TB
        S1["1. Auth & Virtual Key (SHA-256)"] --> S2["2. Rate Limit (RPM) & Daily Budget"]
        S2 --> S3["3. Input Guardrails (Prompt Injection + PII Redact)"]
        S3 --> S4A["4a. L1 Exact Cache (Redis / RAM)"]
        S4A -->|"Hit"| OUT["6. Output Guardrails + SSE Replay"]
        S4A -->|"Miss"| S4B["4b. L2 Semantic Cache (384-d Cosine >= 0.92)"]
        S4B -->|"Hit"| OUT
        S4B -->|"Miss"| S5["5. Smart Router & Circuit Breaker"]
    end

    GW --> S1
    S5 -->|"OpenAI-Compat HTTP"| LLM["Gemini (3.5-flash-lite) / Groq (qwen3.8-27b) / OpenAI / Mock"]
    LLM -->|"Response"| OUT
    OUT --> CLIENT
    OUT -.->|"Async Log & Metrics"| DB[("PostgreSQL (:5433) / SQLite Dev")]
    OUT -.->|"Export Metrics"| PM["Prometheus (:9090) -> Grafana (:3001)"]
```

### Luồng xử lý từng bước bên trong Chặng 1 (`POST /v1/chat/completions`)

1. **Virtual Key Authentication ([security.py](../apps/gateway/app/core/security.py), [gateway_pipeline.py](../apps/gateway/app/services/gateway_pipeline.py)):**
   - Client gửi header `Authorization: Bearer ag_live_...` (không bao giờ giữ API key gốc của Gemini/Groq/OpenAI).
   - Gateway băm SHA-256 để tra cứu bảng `virtual_keys` lấy `workspace_id`, `rpm_limit`, `daily_budget_usd`, `pii_mode`, `routing_policy`, `cache_enabled`.
2. **Rate Limit & Daily Budget Guard ([rate_limiter.py](../apps/gateway/app/services/billing/rate_limiter.py)):**
   - Kiểm tra giới hạn request/phút (RPM) theo cửa sổ 60 giây (lưu trên **Redis** trong Docker, tự fallback về **In-Memory** khi dev local).
   - Kiểm tra chi tiêu trong ngày (`daily_spend_usd < daily_budget_usd`). Vượt ngưỡng trả ngay `429` (RPM) hoặc `402` (vượt ngân sách).
3. **Input Guardrails — Prompt Injection & PII ([injection_scanner.py](../apps/gateway/app/services/guardrails/injection_scanner.py), [pii_detector.py](../apps/gateway/app/services/guardrails/pii_detector.py)):**
   - Chấm điểm rủi ro Prompt Injection (`ignore previous instructions`, `reveal system prompt`, `bypass safety`, ...); đạt ngưỡng `>= 0.75` chặn ngay với `HTTP 400`.
   - Quét Email, SĐT Việt Nam/Quốc tế, số thẻ tín dụng (kiểm tra **thuật toán Luhn** để tránh bắt nhầm), CCCD theo ngữ cảnh, API Keys/JWT (`sk-`, `ghp_`, `AIza`, `AKIA`, `eyJ...`).
   - Áp dụng `pii_mode`: `off`, `redact` (che vĩnh viễn), `redact_reversible` (che thành `<<EMAIL_1>>` khi gửi LLM rồi khôi phục lại cho client ở bước 6), hoặc `block` (chặn `400`).
4. **Two-Tier Cache: L1 Exact + L2 Semantic ([cache_manager.py](../apps/gateway/app/services/cache/cache_manager.py), [embedder.py](../apps/gateway/app/services/cache/embedder.py)):**
   - Bỏ qua cache nếu `temperature > 0.3`, có header `X-Cache-Bypass: true`, hoặc request chứa PII nhạy cảm.
   - **L1 Exact Cache:** Băm SHA-256 `(workspace_id | model_tier | system_hash | normalized_prompt)` tra trực tiếp trên Redis (`HIT_EXACT`).
   - **L2 Semantic Cache:** Chuyển prompt thành vector 384 chiều bằng `LocalHashNgramEmbedder`, tìm bản ghi cùng `workspace_id` + `model_tier` + `system_hash` có cosine similarity >= `0.92` (`HIT_SEMANTIC`) và ghi ngược lên L1.
5. **Smart Router & Circuit Breaker Fallback ([model_router.py](../apps/gateway/app/services/router/model_router.py), [openai_compat.py](../apps/gateway/app/services/providers/openai_compat.py)):**
   - Khi `model="auto"`, Router phân loại `fast` hoặc `strong` theo độ dài/từ khóa kỹ thuật và `routing_policy`; khi client chỉ định model cụ thể (`gemini-*`, `qwen/*`, `gpt-*`), ưu tiên đúng provider đó trước.
   - Nếu provider chính gặp lỗi (`429`, `5xx`, timeout `15s`), Circuit Breaker tăng bộ đếm lỗi, tạm cô lập provider trong `cooldown_seconds` và tự động fallback sang provider tiếp theo (`Gemini` -> `Groq` -> `Mock`).
6. **Output Guardrails, Telemetry & Observability ([pricing.py](../apps/gateway/app/services/billing/pricing.py), [metrics.py](../apps/gateway/app/core/metrics.py)):**
   - Nếu `pii_mode == "redact_reversible"`, khôi phục placeholder về giá trị gốc trong câu trả lời trả về client; nếu `stream=true`, replay qua SSE chunks.
   - Lưu log vào bảng `request_logs`, cập nhật chi phí/tiền tiết kiệm vào Redis/DB, và xuất Prometheus metrics tại `/metrics` cho Grafana vẽ biểu đồ.

---

## 2. Database Schema (Chặng 1)

```mermaid
erDiagram
    WORKSPACES ||--o{ VIRTUAL_KEYS : owns
    WORKSPACES ||--o{ PROVIDER_CONFIGS : configures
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
    PROVIDER_CONFIGS {
        string id PK
        string workspace_id FK
        string provider_name
        text encrypted_api_key
        int priority
        boolean is_enabled
        json model_mapping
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
        float injection_risk_score
        text error_message
        datetime created_at
    }
```

---

## 3. Chiến lược Dual-Mode (Dev nhanh trên Windows & Production Docker)

- **Local Dev Mode (Mặc định):** Dùng `SQLite` (`aiosqlite`) + `InMemory` store + `LocalHashNgramEmbedder` + `MockProvider` (hoặc key thật trong `apps/gateway/.env`). Chạy ngay với `uvicorn` (`:8000`) và `pytest` không cần Docker.
- **Production / Docker Mode:** Cấu hình `DATABASE_URL=postgresql+asyncpg://...` (`pgvector/pgvector:pg16`, cổng host `5433`), `REDIS_URL=redis://redis:6379/0`, điền `GEMINI_API_KEY` / `GROQ_API_KEY` / `OPENAI_API_KEY` trong `.env`. Đầy đủ Nginx (`:8080`), Dashboard (`:3000`), Prometheus (`:9090`), Grafana (`:3001`).
