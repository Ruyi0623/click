"""验证码服务（邮箱通道；短信通道尚未实现）。

安全约定：
- 登录验证码只能发送到账号已绑定的邮箱，由路由层从数据库查出后传入，
  本模块不接受“请求体任意邮箱”这一用法。
- 短信（阿里云）尚未接入：无绑定邮箱时明确报错，绝不静默吞掉发送失败。
- DEV_MODE 固定验证码仅在 APP_ENV 为 development/dev/test/local 时生效；
  若在其它环境（包括未设置 APP_ENV）开启 DEV_MODE，启动即报错拦截，
  避免生产误开导致任意账号免密登录。
"""
import hmac
import logging
import os
import secrets
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

import redis

logger = logging.getLogger(__name__)

SMTP_HOST = os.getenv("SMTP_HOST")
SMTP_PORT = int(os.getenv("SMTP_PORT", "465"))
SMTP_USER = os.getenv("SMTP_USER")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD")
SMTP_FROM = os.getenv("SMTP_FROM")

_APP_ENV = os.getenv("APP_ENV", "").strip().lower()
_DEV_ENVS = {"development", "dev", "test", "local"}
_dev_requested = os.getenv("DEV_MODE", "false").lower() == "true"
if _dev_requested and _APP_ENV not in _DEV_ENVS:
    raise RuntimeError(
        "DEV_MODE=true 仅允许在 APP_ENV=development/dev/test/local 时启用；"
        f"当前 APP_ENV={_APP_ENV or '(未设置)'}，已拒绝启动以防生产误开固定验证码。"
    )
DEV_MODE = _dev_requested
DEV_CODE = "123456"
if DEV_MODE:
    logger.warning("DEV_MODE 已启用（APP_ENV=%s）：验证码固定，仅供开发/测试。", _APP_ENV)

redis_client = redis.from_url(
    os.getenv("REDIS_URL", "redis://localhost:6379"),
    decode_responses=True,
)

MAX_VERIFY_ATTEMPTS = 5
CODE_TTL = 300


def _new_code() -> str:
    return DEV_CODE if DEV_MODE else str(secrets.randbelow(900000) + 100000)


def _smtp_configured() -> bool:
    return bool(SMTP_HOST and SMTP_USER and SMTP_PASSWORD and SMTP_FROM)


def send_email_code(to_email: str, code: str) -> bool:
    """发送邮箱验证码，成功返回 True。"""
    try:
        msg = MIMEMultipart()
        msg["From"] = SMTP_FROM
        msg["To"] = to_email
        msg["Subject"] = "咔哒 - 验证码"
        body = f"""
        <html>
        <body style="font-family: Arial, sans-serif; padding: 20px;">
            <h2 style="color: #ff6b81;">咔哒 - 验证码</h2>
            <p>您的验证码是：</p>
            <h1 style="color: #ff4757; font-size: 36px; letter-spacing: 5px;">{code}</h1>
            <p style="color: #666;">验证码 5 分钟内有效，请勿泄露给他人。</p>
            <hr style="border: 1px solid #eee;">
            <p style="color: #999; font-size: 12px;">此邮件由咔哒系统发送，请勿回复。</p>
        </body>
        </html>
        """
        msg.attach(MIMEText(body, "html", "utf-8"))
        with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=15) as server:
            server.login(SMTP_USER, SMTP_PASSWORD)
            server.sendmail(SMTP_FROM, to_email, msg.as_string())
        return True
    except Exception:
        logger.exception("发送验证码邮件失败")
        return False


def _deliver_and_store(store_key: str, limit_key: str, email: str | None) -> str:
    """先成功投递（或 DEV_MODE）再写入 Redis，避免存了却发不出的验证码。"""
    code = _new_code()
    if DEV_MODE:
        pass
    elif email:
        if not _smtp_configured():
            raise RuntimeError("邮箱验证码服务未配置（SMTP_*），无法发送验证码")
        if not send_email_code(email, code):
            raise RuntimeError("验证码邮件发送失败，请稍后重试")
    else:
        # 短信通道尚未实现（阿里云短信未接入），明确失败而非静默。
        raise ValueError(
            "短信验证码尚未实现：请先通过微信或账号密码登录并绑定邮箱，"
            "再使用绑定邮箱接收验证码"
        )
    redis_client.setex(store_key, CODE_TTL, code)
    redis_client.setex(limit_key, 60, "1")
    redis_client.delete(f"{store_key}:attempts")
    return code


def send_verification_code(phone: str, bound_email: str | None = None) -> str:
    """发送登录验证码。

    bound_email 必须是路由层从数据库查到的、与该手机号账号已绑定的邮箱；
    为 None 表示账号未绑定邮箱，此时（非 DEV_MODE）会明确报错。
    """
    return _deliver_and_store(f"sms:{phone}", f"sms:limit:{phone}", bound_email)


def send_bind_email_code(user_id: str, email: str) -> str:
    """向待绑定邮箱发送验证码（绑定前验证邮箱所有权）。"""
    email = email.strip().lower()
    return _deliver_and_store(
        f"bind-email:{user_id}:{email}",
        f"bind-email:limit:{user_id}",
        email,
    )


def _verify(store_key: str, code: str) -> bool:
    attempts_key = f"{store_key}:attempts"
    attempts = int(redis_client.get(attempts_key) or 0)
    if attempts >= MAX_VERIFY_ATTEMPTS:
        redis_client.delete(store_key)
        redis_client.delete(attempts_key)
        return False
    stored = redis_client.get(store_key)
    if stored and hmac.compare_digest(stored, code):
        redis_client.delete(store_key)
        redis_client.delete(attempts_key)
        return True
    redis_client.setex(attempts_key, CODE_TTL, attempts + 1)
    return False


def verify_code(phone: str, code: str) -> bool:
    """校验登录验证码，超过最大尝试次数后作废。"""
    return _verify(f"sms:{phone}", code)


def verify_bind_email_code(user_id: str, email: str, code: str) -> bool:
    return _verify(f"bind-email:{user_id}:{email.strip().lower()}", code)


def is_rate_limited(phone: str) -> bool:
    return redis_client.exists(f"sms:limit:{phone}") > 0


def is_bind_email_rate_limited(user_id: str) -> bool:
    return redis_client.exists(f"bind-email:limit:{user_id}") > 0
