"""配置加载
优先读 .env 文件，其次读系统环境变量
不依赖任何第三方库，复制到任何有 Python 3.10+ 的电脑都能运行
"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
MEMORY_DIR = DATA_DIR / "memory"
LOG_DIR = DATA_DIR / "logs"
OUT_DIR = ROOT / "out"
SAMPLES_DIR = ROOT / "samples"
WEB_DIR = ROOT / "web"


def _ensure_dirs() -> None:
    for d in (MEMORY_DIR, LOG_DIR, OUT_DIR):
        d.mkdir(parents=True, exist_ok=True)


def load_env() -> dict[str, str]:
    """读取项目根目录的 .env，不覆盖已存在的系统环境变量。"""
    env_path = ROOT / ".env"
    if env_path.exists():
        for raw in env_path.read_text(encoding="utf-8-sig").splitlines():  # 兼容带 BOM 的编辑器输出
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    return dict(os.environ)


_ensure_dirs()
ENV = load_env()

# 大模型配置（OpenAI 兼容端点）
LLM_API_KEY = ENV.get("LLM_API_KEY", "") or ENV.get("DEEPSEEK_API_KEY", "")
LLM_BASE_URL = ENV.get("LLM_BASE_URL", "https://api.deepseek.com/v1")
LLM_MODEL = ENV.get("LLM_MODEL", "deepseek-chat")
LLM_TIMEOUT = int(ENV.get("LLM_TIMEOUT", "60"))
LLM_INSECURE = ENV.get("LLM_INSECURE", "0") == "1"

# 本地 Web 服务
WEB_HOST = ENV.get("WEB_HOST", "127.0.0.1")
WEB_PORT = int(ENV.get("WEB_PORT", "8765"))

# MCP HTTP 传输（供扣子等不支持 stdio 的平台接入）
MCP_HTTP_HOST = ENV.get("MCP_HTTP_HOST", "127.0.0.1")
MCP_HTTP_PORT = int(ENV.get("MCP_HTTP_PORT", "8766"))
MCP_HTTP_TOKEN = ENV.get("MCP_HTTP_TOKEN", "")


def llm_ready() -> bool:
    return bool(LLM_API_KEY.strip())


def mode_label() -> str:
    return f"真实大模型（{LLM_MODEL}）" if llm_ready() else "本地规则引擎（未配置 API Key）"
