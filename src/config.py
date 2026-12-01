"""Central configuration. Everything is read from environment variables / .env."""
import os

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:  # python-dotenv is optional
    pass


def _get(name: str, default=None):
    v = os.getenv(name)
    return v if v not in (None, "") else default


DATABASE_URL_ADMIN = _get("DATABASE_URL_ADMIN")
DATABASE_URL_RO = _get("DATABASE_URL_RO")

LLM_PROVIDER = _get("LLM_PROVIDER", "gemini").lower()
LLM_MODEL = _get("LLM_MODEL")  # None -> provider default (see src/llm.py)
GEMINI_API_KEY = _get("GEMINI_API_KEY")
GROQ_API_KEY = _get("GROQ_API_KEY")
OLLAMA_HOST = _get("OLLAMA_HOST", "http://localhost:11434")
LLM_RPM = float(_get("LLM_RPM", "10"))
LLM_TEMPERATURE = float(_get("LLM_TEMPERATURE", "0.0"))

APP_ROW_LIMIT = int(_get("APP_ROW_LIMIT", "100"))
QUERY_TIMEOUT_MS = int(_get("QUERY_TIMEOUT_MS", "10000"))
APP_RATE_LIMIT_PER_MIN = int(_get("APP_RATE_LIMIT_PER_MIN", "8"))
ALLOWED_ORIGINS = [o.strip() for o in _get("ALLOWED_ORIGINS", "*").split(",")]
MAX_QUESTION_CHARS = 300

EVAL_ROW_LIMIT = int(_get("EVAL_ROW_LIMIT", "100000"))
EVAL_TEMPERATURE = float(_get("EVAL_TEMPERATURE", "0.3"))

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULTS_DIR = os.path.join(ROOT, "results")
IMAGES_DIR = os.path.join(ROOT, "images")
