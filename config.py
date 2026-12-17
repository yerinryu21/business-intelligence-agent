"""Central settings. Every value can be overridden with an environment variable."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
LOG_DIR = BASE_DIR / "logs"
DATA_DIR = BASE_DIR / "data"
LOG_DIR.mkdir(exist_ok=True)
DATA_DIR.mkdir(exist_ok=True)

# Retail Intelligence Platform (FastAPI). Change the port if the server runs elsewhere.
PLATFORM_URL = os.getenv("PLATFORM_URL", "http://localhost:8000").rstrip("/")

# Local model served by Ollama. llama3.1 and qwen2.5 support tool calling.
MODEL_NAME = os.getenv("BI_AGENT_MODEL", "llama3.1")
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")

# Maximum number of tool-call rounds allowed for a single goal.
MAX_TOOL_STEPS = int(os.getenv("BI_AGENT_MAX_STEPS", "8"))

# Seconds. LLM endpoints on the platform take 3-15 s, so they get a longer limit.
REQUEST_TIMEOUT_FAST = 20
REQUEST_TIMEOUT_LLM = 120


