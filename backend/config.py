from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import SecretStr
from functools import lru_cache

MIN_SECRET_LENGTH = 32
# Values published in this repository, now or in earlier versions
PLACEHOLDER_SECRETS = {
    "dev-secret-change-in-prod",
    "your-jwt-secret-key-min-32-chars",
    "change-me-min-32-chars",
    "dev-encryption-key-32bytes-here!",
    "your-aes-256-encryption-key-32b!",
    "32-char-string-here!!",
}


def require_strong_secret(name: str, secret: SecretStr) -> str:
    """Return the secret's value, or raise without revealing it."""
    value = secret.get_secret_value().strip()
    if not value:
        problem = "is not set"
    elif value in PLACEHOLDER_SECRETS:
        problem = "is a published placeholder"
    elif len(value) < MIN_SECRET_LENGTH:
        problem = f"is shorter than {MIN_SECRET_LENGTH} characters"
    else:
        return value
    raise RuntimeError(f"{name} {problem}. Generate one with `openssl rand -hex 32` and set it in .env.")


class Settings(BaseSettings):
    # ─── App ─────────────────────────────────────────────────────────────
    app_name: str = "Investment Intelligence Platform"
    environment: str = "development"
    log_level: str = "INFO"
    debug: bool = False

    # ─── CORS ─────────────────────────────────────────────────────────────
    # Host port the frontend is served on; its localhost origins are always allowed
    frontend_port: int = 3000
    # Extra allowed origins, comma-separated (e.g. "https://app.example.com,http://192.168.1.10:3000")
    cors_origins: str = ""

    @property
    def cors_origin_list(self) -> list[str]:
        origins = {
            f"http://{host}:{port}"
            for host in ("localhost", "127.0.0.1")
            for port in {3000, self.frontend_port}
        }
        origins.update(o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip())
        return sorted(origins)

    # ─── Localisation ─────────────────────────────────────────────────────
    default_currency: str = "EUR"
    default_timezone: str = "Europe/Rome"

    # ─── Database ─────────────────────────────────────────────────────────
    database_url: str = "postgresql+asyncpg://invest:investpass@localhost:5432/investment_platform"

    # ─── Redis ────────────────────────────────────────────────────────────
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/1"
    cache_ttl_seconds: int = 300  # 5 minutes default

    # ─── Security ─────────────────────────────────────────────────────────
    jwt_secret_key: SecretStr = SecretStr("")
    jwt_algorithm: str = "HS256"
    jwt_expiry_minutes: int = 60 * 24  # 24 hours
    encryption_key: SecretStr = SecretStr("")

    # ─── AI ───────────────────────────────────────────────────────────────
    anthropic_api_key: SecretStr = SecretStr("")
    claude_model: str = "claude-opus-4-6"
    claude_max_tokens: int = 4096

    # OpenAI
    openai_api_key: SecretStr = SecretStr("")
    openai_model: str = "gpt-4o"

    # Google Gemini
    gemini_api_key: SecretStr = SecretStr("")
    # gemini_model = synthesis-quality model used when Gemini is the chosen provider
    gemini_model: str = "gemma-4-31b-it"

    # Mistral AI (La Plateforme — console.mistral.ai)
    mistral_api_key: SecretStr = SecretStr("")
    mistral_model: str = "mistral-large-latest"

    # Set AI_ADVISOR_DEBUG=true to log full LLM request/response payloads (inputs + outputs)
    ai_advisor_debug: bool = False

    # ─── Multi-agent models (Phase 3) ────────────────────────────────────
    # Specialist agents: Gemma 4 MoE (26B total / 4B active) — fast and free
    agent_model_cheap: str = "gemma-4-26b-a4b-it"
    # Synthesis agent uses best model: Claude Opus (claude provider) or gemini_model (gemini provider)
    agent_model_synthesis: str = "claude-opus-4-6"

    # ─── Local Ollama ─────────────────────────────────────────────────────
    # Ollama runs on the host machine; Docker services use host.docker.internal
    ollama_host: str = "http://host.docker.internal:11434"
    ollama_model: str = "gemma3:4b"            # pulled model name
    ollama_model_cheap: str = "gemma3:4b"      # for specialist agents
    # Fallback model if the primary isn't pulled yet
    ollama_model_fallback: str = "llama3.2:latest"

    # ─── LM Studio (local) ────────────────────────────────────────────────
    # LM Studio runs on the host with an OpenAI-compatible server
    # Enable: LM Studio → Local Server tab → Start Server, then load any model
    lmstudio_host: str = "http://host.docker.internal:1234"
    lmstudio_model: str = ""   # empty = auto-detect first loaded model

    # ─── Market Data ──────────────────────────────────────────────────────
    polygon_api_key: SecretStr = SecretStr("")
    coingecko_api_key: SecretStr = SecretStr("")
    alpha_vantage_api_key: SecretStr = SecretStr("")
    newsapi_key: SecretStr = SecretStr("")        # newsapi.org — for equity news

    # ─── Broker Integration ───────────────────────────────────────────────
    plaid_client_id: SecretStr = SecretStr("")
    plaid_secret: SecretStr = SecretStr("")
    plaid_env: str = "sandbox"

    snaptrade_client_id: SecretStr = SecretStr("")
    snaptrade_consumer_key: SecretStr = SecretStr("")

    # ─── Crypto Exchanges ─────────────────────────────────────────────────
    kraken_api_key: SecretStr = SecretStr("")
    kraken_api_secret: SecretStr = SecretStr("")
    coinbase_api_key: SecretStr = SecretStr("")
    coinbase_api_secret: SecretStr = SecretStr("")
    binance_api_key: SecretStr = SecretStr("")
    binance_api_secret: SecretStr = SecretStr("")

    def check_secrets(self) -> None:
        """Called at startup, not on import, so tools and tests can run without a .env."""
        require_strong_secret("JWT_SECRET_KEY", self.jwt_secret_key)
        require_strong_secret("ENCRYPTION_KEY", self.encryption_key)

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        case_sensitive=False,
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
