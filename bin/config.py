#!/usr/bin/env python3
"""统一配置：环境变量优先，其次使用仓库相对路径。"""
import os
import sys

BIN = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.environ.get("VA_ROOT", os.path.dirname(BIN)))
OUT = os.path.join(ROOT, "out")
LOGS = os.path.join(ROOT, "logs")
PWA = os.path.join(ROOT, "pwa")

REC = os.path.abspath(os.environ.get("VA_REC_DIR", os.path.expanduser("~/Recordings")))
CALL_DIR = os.path.join(REC, "Call")
VOIP_DIR = os.path.join(REC, "VoIP Recorder")

MODEL_DIR = os.path.abspath(os.environ.get("VA_MODEL_DIR", os.path.join(ROOT, "models")))
PYTHON = os.environ.get("VA_PYTHON", sys.executable)

LLM_BASE = os.environ.get("LLM_BASE", "https://api.deepseek.com/v1")
LLM_MODEL = os.environ.get("LLM_MODEL", "deepseek-chat")


def load_llm_key():
    """读取 LLM_KEY：环境变量优先，其次 VA_LLM_ENV / .env 文件。"""
    key = os.environ.get("LLM_KEY", "").strip()
    if key:
        return key
    env_file = os.environ.get("VA_LLM_ENV", os.path.join(ROOT, ".env"))
    if os.path.exists(env_file):
        for line in open(env_file, encoding="utf-8"):
            line = line.strip()
            if line.startswith("LLM_KEY="):
                return line.split("=", 1)[1].strip()
    return ""


def audio_kind(path):
    """按录音所在目录判断类型：call（电话）或 voip（网络通话）。"""
    p = os.path.abspath(path)
    return "voip" if p.startswith(VOIP_DIR + os.sep) or p == VOIP_DIR else "call"


def audio_rel(path):
    """录音相对 REC 的路径，用于网页播放接口。"""
    p = os.path.abspath(path)
    try:
        rel = os.path.relpath(p, REC)
    except ValueError:
        rel = os.path.basename(p)
    if rel.startswith(".."):
        return os.path.basename(p)
    return rel
