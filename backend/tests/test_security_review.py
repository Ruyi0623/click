"""2026-12-30 审查 P0/P1 的回归测试。"""
import io
from datetime import date, datetime
from unittest.mock import patch

import pytest
from PIL import Image

import routers.auth as auth_router
from models.capsule import Capsule
from models.collection import Collection
from models.couple import Couple
from models.magazine import Magazine
from models.photo import Photo
from models.user import User
from services.magazine import collect_monthly_data


def _make_user(db, phone, email=None, nickname="用户"):
    user = User(phone=phone, email=email, nickname=nickname)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def test_send_code_rejects_arbitrary_email(client, db, monkeypatch):
    """P0-1：验证码不能发到请求体任意邮箱，只能发到已绑定邮箱。"""
    _make_user(db, "13800138000", email="owner@example.com")
    monkeypatch.setattr(auth_router, "DEV_MODE", False)
    sent = {}
    monkeypatch.setattr(
        auth_router, "send_verification_code",
        lambda phone, bound_email=None: sent.update(phone=phone, email=bound_email) or "654321",
    )
    # 攻击者填受害者手机号 + 自己邮箱 -> 拒绝，且不发送
    r = client.post("/api/auth/send-code",
                    json={"phone": "13800138000", "email": "attacker@example.com"})
    assert r.status_code == 400
    assert sent == {}
    # 不填邮箱 -> 发到已绑定邮箱
    r = client.post("/api/auth/send-code", json={"phone": "13800138000"})
    assert r.status_code == 200
    assert sent["email"] == "owner@example.com"
    assert "dev_code" not in r.json()


def test_send_code_unbound_or_unknown_phone_rejected(client, db, monkeypatch):
    _make_user(db, "13800138000", email=None)
    monkeypatch.setattr(auth_router, "DEV_MODE", False)
    for phone in ("13800138000", "13900139000"):
        r = client.post("/api/auth/send-code",
                        json={"phone": phone, "email": "attacker@example.com"})
        assert r.status_code == 400


def test_bind_email_requires_code_and_valid_format(client, auth_headers):
    # 邮箱格式校验
    r = client.post("/api/auth/bind-email/send-code", headers=auth_headers,
                    json={"email": "not-an-email"})
    assert r.status_code == 422
    # 未发码直接绑定 -> 验证码错误
    r = client.post("/api/auth/bind-email", headers=auth_headers,
                    json={"email": "me@example.com", "code": "000000"})
    assert r.status_code == 400
    # 发码（DEV_MODE 固定码）后绑定成功
    r = client.post("/api/auth/bind-email/send-code", headers=auth_headers,
                    json={"email": "Me@Example.com"})
    assert r.status_code == 200
    r = client.post("/api/auth/bind-email", headers=auth_headers,
                    json={"email": "me@example.com", "code": "123456"})
    assert r.status_code == 200
    r = client.get("/api/auth/me", headers=auth_headers)
    assert r.json()["email"] == "me@example.com"


def test_auto_generate_requires_internal_token(client, monkeypatch):
    """P0-2：未配置令牌时拒绝；配置后无令牌/错令牌拒绝。"""
    monkeypatch.delenv("INTERNAL_API_TOKEN", raising=False)
    monkeypatch.delenv("ADMIN_API_TOKEN", raising=False)
    assert client.post("/api/magazines/auto-generate").status_code == 503
    monkeypatch.setenv("INTERNAL_API_TOKEN", "test-internal-token-0123456789")
    assert client.post("/api/magazines/auto-generate").status_code == 401
    assert client.post(
        "/api/magazines/auto-generate",
        headers={"X-Internal-Token": "wrong-token-wrong-token"},
    ).status_code == 401
    r = client.post(
        "/api/magazines/auto-generate",
        headers={"X-Internal-Token": "test-internal-token-0123456789"},
    )
    assert r.status_code == 200


def test_auto_generate_retry_cannot_bypass_cap(client, db, monkeypatch):
    """retry=true 也不能超过 3 次累计尝试上限。"""
    u1 = _make_user(db, "13800138000")
    u2 = _make_user(db, "13800138001")
    couple = Couple(user1_id=u1.id, user2_id=u2.id, start_date=date(2025, 1, 1))
    db.add(couple)
    db.commit()
    now = datetime.now()
    year = now.year if now.month > 1 else now.year - 1
    month = now.month - 1 if now.month > 1 else 12
    db.add(Magazine(couple_id=couple.id, year=str(year), month=str(month).zfill(2),
                    content="生成失败", generate_count=3, status="failed"))
    db.commit()
    monkeypatch.setenv("INTERNAL_API_TOKEN", "test-internal-token-0123456789")
    with patch("routers.magazine.generate_magazine_content") as mock_gen:
        r = client.post(
            "/api/magazines/auto-generate?retry=true",
            headers={"X-Internal-Token": "test-internal-token-0123456789"},
        )
    assert r.status_code == 200
    assert r.json()["generated"] == 0
    assert r.json()["skipped"] == 1
    mock_gen.assert_not_called()


def test_collect_monthly_data_excludes_unopened_capsules(db):
    """P0-3：未开启胶囊内容不进入月刊数据（不外发 DeepSeek）。"""
    u1 = _make_user(db, "13800138000")
    u2 = _make_user(db, "13800138001")
    couple = Couple(user1_id=u1.id, user2_id=u2.id, start_date=date(2025, 1, 1))
    db.add(couple)
    db.commit()
    db.add_all([
        Capsule(couple_id=couple.id, created_by=u1.id, content="已开启的内容",
                open_at=datetime(2026, 5, 1), is_opened=True,
                created_at=datetime(2026, 5, 2)),
        Capsule(couple_id=couple.id, created_by=u1.id, content="未开启的秘密",
                open_at=datetime(2030, 1, 1), is_opened=False,
                created_at=datetime(2026, 5, 3)),
    ])
    db.commit()
    data = collect_monthly_data(db, couple, 2026, 5)
    assert data["capsule_count"] == 2
    assert data["capsule_opened"] == 1
    assert [c["content"] for c in data["capsules"]] == ["已开启的内容"]


def test_collection_cover_and_photo_ownership(client, db, auth_headers):
    """P1：合集封面/照片移动不能引用其他情侣的资源。"""
    # 当前用户配对
    client.post("/api/auth/send-code", json={"phone": "13800138001"})
    r2 = client.post("/api/auth/login", json={"phone": "13800138001", "code": "123456"})
    headers2 = {"Authorization": f"Bearer {r2.json()['access_token']}"}
    code = client.post("/api/couple/generate", headers=auth_headers).json()["code"]
    client.post("/api/couple/confirm", headers=headers2, json={"code": code})
    # 其他情侣的照片与合集
    u3 = _make_user(db, "13800138002")
    u4 = _make_user(db, "13800138003")
    other = Couple(user1_id=u3.id, user2_id=u4.id, start_date=date(2025, 1, 1))
    db.add(other)
    db.commit()
    other_photo = Photo(couple_id=other.id, uploader_id=u3.id, file_key="x/y.jpg")
    other_collection = Collection(couple_id=other.id, name="他人的合集")
    db.add_all([other_photo, other_collection])
    db.commit()
    # 用他人照片作封面 -> 404
    r = client.post("/api/collections", headers=auth_headers,
                    json={"name": "我的合集", "cover_photo_id": other_photo.id})
    assert r.status_code == 404
    # 上传照片到他人合集 -> 404（在落盘前拦截）
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), "red").save(buf, format="PNG")
    r = client.post(
        "/api/photos", headers=auth_headers,
        files={"file": ("a.png", buf.getvalue(), "image/png")},
        data={"collection_id": other_collection.id},
    )
    assert r.status_code == 404
    # 列出他人合集照片 -> 404
    r = client.get(f"/api/photos?collection_id={other_collection.id}",
                   headers=auth_headers)
    assert r.status_code == 404


def test_avatar_upload_validation(client, auth_headers):
    """P1：头像伪装内容/超大文件被拒，正常图片按真实格式落盘。"""
    r = client.post("/api/auth/avatar", headers=auth_headers,
                    files={"file": ("evil.jpg", b"not an image", "image/jpeg")})
    assert r.status_code == 400
    buf = io.BytesIO()
    Image.new("RGB", (16, 16), "blue").save(buf, format="PNG")
    # 文件名伪装成 .php，扩展名应按真实格式生成
    r = client.post("/api/auth/avatar", headers=auth_headers,
                    files={"file": ("shell.php", buf.getvalue(), "image/png")})
    assert r.status_code == 200
    assert r.json()["avatar_url"].endswith(".png")
    assert "shell" not in r.json()["avatar_url"]


def test_password_login_rate_limit(client, db):
    from utils.password import hash_password
    user = _make_user(db, "13800138000")
    user.username = "alice"
    user.password_hash = hash_password("correct-password")
    db.commit()
    for _ in range(10):
        r = client.post("/api/auth/login-password",
                        json={"username": "alice", "password": "wrong-password"})
        assert r.status_code == 400
    r = client.post("/api/auth/login-password",
                    json={"username": "alice", "password": "correct-password"})
    assert r.status_code == 429


def test_pair_confirm_rate_limit(client, auth_headers):
    for _ in range(10):
        r = client.post("/api/couple/confirm", headers=auth_headers,
                        json={"code": "000000"})
        assert r.status_code == 400
    r = client.post("/api/couple/confirm", headers=auth_headers,
                    json={"code": "000000"})
    assert r.status_code == 429
