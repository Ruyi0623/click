"""基于 Redis 的固定窗口限频工具。

注意：只有在部署于可信反向代理之后且显式设置 TRUST_PROXY_HEADERS=true 时，
才采信 X-Forwarded-For；否则使用直连 IP，避免客户端伪造来源 IP 绕过限频。
"""
import logging
import os

from fastapi import HTTPException, Request

from database import redis_client

logger = logging.getLogger(__name__)


def client_ip(request: Request) -> str:
    if os.getenv("TRUST_PROXY_HEADERS", "false").lower() == "true":
        # 优先 X-Real-IP（由可信代理以 $remote_addr 覆盖写入）；
        # X-Forwarded-For 首项可被客户端伪造，只取最后一项（最近一跳代理追加）。
        real_ip = request.headers.get("x-real-ip", "").strip()
        if real_ip:
            return real_ip
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            return forwarded.split(",")[-1].strip()
    return request.client.host if request.client else "unknown"


def check_rate_limit(key: str, limit: int, window_seconds: int,
                     detail: str = "请求过于频繁，请稍后再试",
                     fail_open: bool = False) -> None:
    """计数并在超过 limit 时抛 429。窗口从首次计数起算。"""
    try:
        count = redis_client.incr(key)
        if count == 1:
            redis_client.expire(key, window_seconds)
    except Exception:
        logger.exception("限频检查失败 key=%s", key)
        if fail_open:
            return
        raise HTTPException(503, "服务暂时不可用，请稍后再试")
    if count > limit:
        raise HTTPException(429, detail)


def peek_rate_limit(key: str, limit: int,
                    detail: str = "尝试次数过多，请稍后再试",
                    fail_open: bool = False) -> None:
    """仅检查不计数（与 record_attempt 配合，用于失败才计数的场景）。"""
    try:
        count = int(redis_client.get(key) or 0)
    except Exception:
        logger.exception("限频检查失败 key=%s", key)
        if fail_open:
            return
        raise HTTPException(503, "服务暂时不可用，请稍后再试")
    if count >= limit:
        raise HTTPException(429, detail)


def record_attempt(key: str, window_seconds: int, fail_open: bool = False) -> None:
    try:
        count = redis_client.incr(key)
        if count == 1:
            redis_client.expire(key, window_seconds)
    except Exception:
        logger.exception("限频计数失败 key=%s", key)
        if not fail_open:
            raise HTTPException(503, "服务暂时不可用，请稍后再试")


def clear_rate_limit(key: str) -> None:
    try:
        redis_client.delete(key)
    except Exception:
        logger.warning("清除限频计数失败 key=%s", key)
