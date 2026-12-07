"""Model token pricing table and cost calculation."""

# Prices in USD per 1M tokens: (input_per_1m, output_per_1m)
MODEL_PRICING_PER_1M: dict[str, tuple[float, float]] = {
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.00),
    "gemini-3.5-flash-lite": (0.10, 0.40),
    "gemini-3.8-flash": (0.15, 0.60),
    "gemini-4-hydrogen": (1.25, 10.00),
    "gemini-2.5-flash": (0.15, 0.60),
    "gemini-2.5-pro": (1.25, 10.00),
    "qwen/qwen3.8-27b": (0.10, 0.30),
    "openai/gpt-oss-20b": (0.08, 0.25),
    "llama-3.1-8b-instant": (0.05, 0.08),
    "mock-fast": (0.10, 0.40),
    "mock-strong": (1.50, 6.00),
}


def calculate_cost_usd(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    """Estimate request cost in USD from token counts."""
    in_price, out_price = MODEL_PRICING_PER_1M.get(model, (0.50, 1.50))
    cost = (prompt_tokens / 1_000_000) * in_price + (completion_tokens / 1_000_000) * out_price
    return round(cost, 8)
