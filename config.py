"""Application configuration — loads from .env or environment variables."""

import os
from dotenv import load_dotenv

load_dotenv()


def env_bool(name: str, default: bool = False) -> bool:
    """Read a conventional boolean environment variable."""
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


def env_int(name: str, default: int) -> int:
    """Read a positive integer setting without making startup fragile."""
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


class Settings:
    RAZORPAY_KEY_ID: str = os.getenv("RAZORPAY_KEY_ID", "rzp_test_placeholder")
    RAZORPAY_KEY_SECRET: str = os.getenv("RAZORPAY_KEY_SECRET", "placeholder_secret")
    RAZORPAY_WEBHOOK_SECRET: str = os.getenv("RAZORPAY_WEBHOOK_SECRET", "")
    # Note: RecoverX uses Gemini for AI diagnosis — OPENAI_API_KEY is not used.
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", os.getenv("GOOGLE_API_KEY", ""))
    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./recovery_agent.db")
    ENVIRONMENT: str = os.getenv("ENVIRONMENT", "development").lower()

    # Agent bounds
    MAX_RETRY_COUNT: int = 3
    PAYMENT_LINK_EXPIRY_HOURS: int = 24
    MIN_RECOVERY_AMOUNT_PAISE: int = 100  # Rs. 1
    # High-value recovery actions are held for merchant review.
    REQUIRE_APPROVAL_OVER_PAISE: int = env_int("REQUIRE_APPROVAL_OVER_PAISE", 500_000)  # Rs. 5,000

    # ── RecoverX: Fraud Safety Gates ─────────────────────────────────────────
    FRAUD_BLOCK_THRESHOLD: float = float(os.getenv("FRAUD_BLOCK_THRESHOLD", "0.60"))
    FRAUD_REVIEW_THRESHOLD: float = float(os.getenv("FRAUD_REVIEW_THRESHOLD", "0.40"))
    FRAUD_CAUTION_THRESHOLD: float = float(os.getenv("FRAUD_CAUTION_THRESHOLD", "0.20"))

    # ── RecoverX: Config file paths ───────────────────────────────────────────
    CONFIG_DIR: str = os.path.join(os.path.dirname(__file__), "config")
    DECLINE_CODES_YAML: str = os.path.join(CONFIG_DIR, "decline_codes.yaml")
    POLICY_YAML: str = os.path.join(CONFIG_DIR, "policy.yaml")
    COMPLIANCE_YAML: str = os.path.join(CONFIG_DIR, "compliance.yaml")

    # ── RecoverX: Quiet hours (IST) ───────────────────────────────────────────
    QUIET_HOURS_START: int = env_int("QUIET_HOURS_START", 21)
    QUIET_HOURS_END: int = env_int("QUIET_HOURS_END", 8)

    # ── RecoverX: Contact limits ──────────────────────────────────────────────
    MAX_SMS_PER_CASE: int = env_int("MAX_SMS_PER_CASE", 3)
    MAX_EMAIL_PER_CASE: int = env_int("MAX_EMAIL_PER_CASE", 5)
    MAX_WHATSAPP_PER_CASE: int = env_int("MAX_WHATSAPP_PER_CASE", 2)
    MAX_AUTOMATED_ATTEMPTS: int = env_int("MAX_AUTOMATED_ATTEMPTS", 5)

    # ── RecoverX: LLM ────────────────────────────────────────────────────────
    USE_GEMINI_DIAGNOSIS: bool = env_bool("USE_GEMINI_DIAGNOSIS", True)
    GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-1.5-flash")
    LLM_PROVIDER: str = os.getenv("LLM_PROVIDER", "gemini")  # 'gemini' or 'mock'

    # Feature flags
    USE_LLM_EXPLANATIONS: bool = env_bool("USE_LLM_EXPLANATIONS", False)
    USE_AI_ADVISOR: bool = env_bool("USE_AI_ADVISOR", False)
    AI_ADVISOR_MODEL: str = os.getenv("AI_ADVISOR_MODEL", "gemini-1.5-flash")  # Used by agent/advisor.py if USE_AI_ADVISOR=true
    # Runtime execution mode: "mock" (default for local development) or "test" (Razorpay Test Mode)
    # Note: Live mode is intentionally disabled in this repository for safety.
    RAZORPAY_MODE: str = os.getenv("RAZORPAY_MODE", "mock" if env_bool("MOCK_RAZORPAY", True) else "test").strip().lower()
    if RAZORPAY_MODE == "live":
        raise ValueError("Live mode is prohibited. This repository strictly supports only 'mock' and 'test' modes.")
    if RAZORPAY_MODE not in {"mock", "test"}:
        raise ValueError(f"Invalid RAZORPAY_MODE '{RAZORPAY_MODE}'. Supported values are 'mock' and 'test'.")

    MOCK_RAZORPAY: bool = (RAZORPAY_MODE == "mock")
    # Explicitly restricted to local/mock environments. Never enable this in production.
    ALLOW_TEST_WEBHOOK_BYPASS: bool = env_bool("ALLOW_TEST_WEBHOOK_BYPASS", MOCK_RAZORPAY)
    CORS_ORIGINS: list[str] = [
        origin.strip() for origin in os.getenv("CORS_ORIGINS", "http://127.0.0.1:8000,http://localhost:8000,http://localhost:5173").split(",")
        if origin.strip()
    ]
    # Set this in a shared/deployed environment. Empty intentionally keeps the
    # bundled local demo frictionless.
    DASHBOARD_API_KEY: str = os.getenv("DASHBOARD_API_KEY", "")
    # Local mock demos process the durable outbox immediately. Deployments set
    # this false and run `python -m agent.worker` separately.
    PROCESS_OUTBOX_INLINE: bool = env_bool("PROCESS_OUTBOX_INLINE", MOCK_RAZORPAY)


settings = Settings()
