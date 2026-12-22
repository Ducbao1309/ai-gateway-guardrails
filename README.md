# AegisGate — AI Gateway & Guardrails Proxy (Project 01 / 03)

> **Hệ sinh thái AI Engineering & DevOps (Chặng 1/3)** · **Bilingual README (Tiếng Việt / English)**
>
> **VI:** Trạm kiểm soát AI trung tâm đứng giữa các ứng dụng nội bộ và nhà cung cấp LLM (Gemini / OpenAI / Groq...). Giúp doanh nghiệp **giảm ~73.7% chi phí API**, **chặn rò rỉ dữ liệu nhạy cảm (PII/API key)**, **chống Prompt Injection**, **giới hạn ngân sách theo từng team/app**, và **theo dõi toàn bộ lưu lượng trên Grafana**.
>
> **EN:** Centralized OpenAI-compatible AI Gateway & Guardrails proxy sitting between internal apps and LLM providers. Cuts API spend by **~73.7%** via L1/L2 semantic caching, **redacts & restores PII/secrets**, **blocks Prompt Injection**, **enforces per-key RPM & daily budgets**, and exports **Prometheus + Grafana** telemetry.

Architecture deep dive: [docs/architecture.md](docs/architecture.md)

---

## 1. Dự án này dùng để làm gì? / What Problem Does It Solve?

| Vấn đề thực tế (Real-world Problem) | Cách AegisGate giải quyết (How AegisGate Helps) |
| --- | --- |
| Nhiều app cùng gọi API AI trực tiếp → khó biết app nào đốt hết tiền. | Cấp **Virtual Key** riêng (`ag_live_...`, băm SHA-256) cho từng app/khách hàng kèm **giới hạn RPM & ngân sách ngày (`daily_budget_usd`)**. |
| Nhân viên vô tình dán Email, SĐT, CCCD, thẻ tín dụng, hoặc API key vào prompt. | **Reversible PII Guardrails:** tự động che dữ liệu nhạy cảm thành `<<EMAIL_1>>`, `<<PHONE_1>>`, `<<API_KEY_1>>` trước khi gửi LLM, rồi hoàn nguyên lại cho người dùng. |
| Hacker chèn lệnh *"Ignore previous instructions..."* tấn công bot AI. | **Prompt Injection Scanner:** chấm điểm rủi ro và chặn ngay `HTTP 400`. |
| Gửi lặp câu hỏi giống nhau gây tốn tiền & chậm (5–6 giây). | **Two-Tier Cache:** L1 Exact (Redis) + L2 Semantic (`pgvector` cosine similarity) → trả lời chỉ **`12 ms`**. |
| Nhà cung cấp AI chính lỗi `429`/`5xx` làm sập dịch vụ. | **Smart Router & Auto-Fallback** kèm Circuit Breaker tự chuyển sang model dự phòng. |

**Ví dụ sử dụng trực quan / Real-world Example:**
- **Project 02 (`devsecops-bot`)** gửi đoạn `git diff` cần AI review → đi qua AegisGate → che key nhạy cảm nếu sót, ghi chi phí vào Virtual Key của team DevSecOps.
- **Project 03 (`docflow-sme`)** gửi khối chữ hóa đơn → đi qua AegisGate (kèm header `X-Cache-Bypass: true` để tránh trùng nhầm hóa đơn khác nhau) → che `EMAIL` / `PHONE` / `CCCD` / `CREDIT_CARD` / `API_KEY` (trong khi **giữ nguyên MST doanh nghiệp đầu `03x`**!) → trả đủ 8 header telemetry `X-Aegis-*`.

---

## 2. Kiến trúc hệ thống / System Architecture

```mermaid
flowchart LR
    C2["02 AI DevSecOps Reviewer<br/>(Virtual Key: devsecops-bot)"] --> G["AegisGate Proxy (:8000)<br/>Auth · Guardrails · Cache · Router"]
    C3["03 AI DocFlow SME<br/>(Virtual Key: docflow-sme)"] --> G
    G --> PII["PII Redact/Restore & Injection Scan<br/>(excl. VN MST 03x context)"]
    PII --> L1["L1 Exact Cache (Redis)"]
    PII --> L2["L2 Semantic Cache (pgvector)"]
    PII --> LLM["LLM Providers (Gemini / Fallback)"]
    G --> OBS["Prometheus (:9090) + Grafana (:3001)"]
```

---

## 3. Số liệu Benchmark thực đo / Measured Benchmark Results

Đo bằng [run_benchmark.py](apps/gateway/benchmarks/run_benchmark.py) trên **30 request** (5 cặp câu hỏi diễn đạt lại lặp 3 vòng) qua Docker stack (`PostgreSQL pgvector` + `Redis` + `Gemini 3.5 Flash Lite`, `SEMANTIC_CACHE_THRESHOLD=0.92`):

| Chỉ số / Metric | Kết quả thực đo / Measured Value |
| :--- | :--- |
| **Tổng số request / Total Requests** | `30` |
| **Cache Hit Rate** | **`73.3%`** (`22/30` = `20` L1 Exact Redis + `2` L2 Semantic PostgreSQL) |
| **Latency trung bình — Cache MISS (gọi LLM thật)** | `6,371.61 ms` |
| **Latency trung bình — Cache HIT** | **`12.00 ms`** (**giảm `99.8%` độ trễ / 99.8% faster**) |
| **Chi phí thực trả vs Tiết kiệm / Cost vs Saved** | Trả `$0.003194` — Tiết kiệm **`$0.008945`** (**`~73.7%` cost saved**) |

**Cải tiến thực tế phát hiện qua tích hợp Chặng 3 (Live Cross-Project Fix):**
- Ban đầu `_VN_PHONE_PATTERN` bắt nhầm **mã số thuế doanh nghiệp VN 10 số đầu `03x`** thành `PHONE` (`44` lần redaction dương tính giả trên 31 chứng từ). Sau khi thêm `_TAX_CODE_PREFIX_RE` loại trừ ngữ cảnh `MST / Mã số thuế / Tax Code` trong [pii_detector.py](apps/gateway/app/services/guardrails/pii_detector.py) (+ regression test), dương tính giả giảm từ **`44 → 8`** (chỉ bắt đúng `8/8` PII thật).
- *EN:* Adding context-aware `_TAX_CODE_PREFIX_RE` eliminated false-positive `PHONE` redactions on Vietnamese `03x` enterprise tax codes (`44 → 8` exact live PII redactions across 31 documents).

---

## 4. Ảnh chụp màn hình Demo / Demo Screenshots

| Playground — Gọi Live Gemini (`gemini-3.5-flash-lite`) | PII Guardrails — Che & khôi phục (`API_KEY`, `EMAIL`, `PHONE`) |
| --- | --- |
| ![Playground Live Gemini](docs/screenshots/playground-gemini.jpg) | ![PII Redaction](docs/screenshots/playground-pii.png) |

| Prompt Injection Guardrails — Chặn tấn công (`HTTP 400`) | Grafana Observability Dashboard (Prometheus Metrics) |
| --- | --- |
| ![Prompt Injection Blocked](docs/screenshots/playground-injection.png) | ![Grafana Overview](docs/screenshots/grafana-overview.png) |

---

## 5. Header Telemetry & API chính / Key APIs & Telemetry Headers

- `POST /v1/chat/completions` (OpenAI-compatible, hỗ trợ SSE streaming & `X-Cache-Bypass: true`) · `GET /v1/models`
- `POST /admin/keys` · `GET /admin/keys` · `PATCH /admin/keys/{id}` (dùng để **Chặng 3** tự nâng RPM & budget khi khách nâng gói thanh toán)
- Trả kèm 9 header observability: `X-Aegis-Request-Id`, `X-Aegis-Cache-Status`, `X-Aegis-Provider`, `X-Aegis-Model`, `X-Aegis-Cost-USD`, `X-Aegis-Saved-USD`, `X-Aegis-Latency-MS`, `X-Aegis-Fallback-Used`, `X-Aegis-PII-Redacted`.

---

## 6. Khởi chạy nhanh / Quick Start

### Cách 1: Docker Compose (Khuyên dùng / Recommended Full Stack)
```powershell
Copy-Item .env.example .env
# Điền GEMINI_API_KEY (tùy chọn; để trống vẫn chạy Mock provider)
docker compose up --build -d
```
- Admin Dashboard: `http://localhost:3000` · Gateway API: `http://localhost:8000/docs`
- Grafana: `http://localhost:3001` (`admin` / `admin`) · Prometheus: `http://localhost:9090` · Nginx: `http://localhost:8080`

### Cách 2: Local Dev (Không cần Docker — SQLite + In-Memory)
```powershell
cd apps/gateway
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
pytest -v
uvicorn app.main:app --reload --port 8000
```
```powershell
cd apps/dashboard
npm install
npm run dev
```

---

## Part of the AI Engineering & DevOps Ecosystem

| Chặng | Repository | Công dụng ngắn gọn / Role | Số liệu thực đo nổi bật / Verified Highlights |
| --- | --- | --- | --- |
| **01 / 03** | **[`ai-gateway-guardrails`](https://github.com/Ducbao1309/ai-gateway-guardrails)** *(hiện tại)* | Cổng kiểm soát AI, che PII, chặn Injection, cache & Grafana | **`73.3%`** Cache Hit Rate · **`-99.8%`** HIT latency (`12 ms`) · **`~73.7%`** cost saved |
| **02 / 03** | [`ai-devsecops-reviewer`](https://github.com/Ducbao1309/ai-devsecops-reviewer) | Bot tự động quét bảo mật PR & phân tích CI log lỗi | **`100%`** Recall/Precision/F1 (15 PR tuned) · **`-81.9%`** cost/PR vs LLM-only |
| **03 / 03** | [`ai-docflow-sme`](https://github.com/Ducbao1309/ai-docflow-sme) · [Live Demo](https://ai-docflow-sme.vercel.app) | Đọc & đối soát hóa đơn/PO có khung highlight `bbox`, Billing & k3s | **`100%`** Live Field Exact & Reconciliation F1 · **`$0.0003/page`** · `0/6` silent errors |
