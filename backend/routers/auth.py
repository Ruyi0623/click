from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile, File
from sqlalchemy.orm import Session
import os
from database import get_db
from models.user import User
from schemas.auth import (
    SendCodeRequest,
    LoginRequest,
    WxLoginRequest,
    PasswordLoginRequest,
    BindUsernameRequest,
    BindEmailCodeRequest,
    BindEmailRequest,
    UpdateProfileRequest,
    TokenResponse,
    UserProfile,
)
from services.sms import (
    DEV_MODE,
    is_bind_email_rate_limited,
    is_rate_limited,
    send_bind_email_code,
    send_verification_code,
    verify_bind_email_code,
    verify_code,
)
from utils.rate_limit import (
    check_rate_limit,
    clear_rate_limit,
    client_ip,
    peek_rate_limit,
    record_attempt,
)
from services.wechat import code2session
from utils.password import hash_password, verify_password
from auth import create_access_token, get_current_user

router = APIRouter(prefix="/auth", tags=["认证"])


# ──────────────────────────────────────────────
# 通用工具
# ──────────────────────────────────────────────

def _build_profile(user: User, db: Session) -> UserProfile:
    from models.couple import Couple
    has_couple = db.query(Couple).filter(
        (Couple.user1_id == user.id) | (Couple.user2_id == user.id)
    ).first() is not None
    return UserProfile(
        id=user.id,
        phone=user.phone,
        nickname=user.nickname,
        avatar_url=user.avatar_url,
        username=user.username,
        email=user.email,
        birthday=user.birthday,
        gender=user.gender,
        has_couple=has_couple,
        has_password=user.password_hash is not None,
    )


def _create_token(user: User) -> TokenResponse:
    token = create_access_token(user.id)
    return TokenResponse(access_token=token, user_id=user.id, nickname=user.nickname)


# ──────────────────────────────────────────────
# 微信登录
# ──────────────────────────────────────────────

@router.post("/wx-login", response_model=TokenResponse)
async def wx_login(body: WxLoginRequest, db: Session = Depends(get_db)):
    """微信小程序 wx.login() code 换取 JWT。首次登录自动创建用户。"""
    try:
        wx_data = await code2session(body.code)
    except ValueError as e:
        raise HTTPException(400, str(e))

    openid = wx_data["openid"]
    user = db.query(User).filter(User.wx_openid == openid).first()

    if not user:
        user = User(wx_openid=openid, nickname=f"用户{openid[-6:]}")
        db.add(user)
        db.commit()
        db.refresh(user)

    return _create_token(user)


# ──────────────────────────────────────────────
# 用户名+密码登录
# ──────────────────────────────────────────────

@router.post("/login-password", response_model=TokenResponse)
def login_password(body: PasswordLoginRequest, request: Request, db: Session = Depends(get_db)):
    """用户名+密码登录（失败限频：同一账号+IP 15 分钟内最多 10 次失败）。"""
    limit_key = f"login-password:fail:{body.username}:{client_ip(request)}"
    peek_rate_limit(limit_key, 10, "登录尝试次数过多，请15分钟后再试", fail_open=True)
    user = db.query(User).filter(User.username == body.username).first()
    if not user or not user.password_hash or not verify_password(body.password, user.password_hash):
        record_attempt(limit_key, 900, fail_open=True)
        raise HTTPException(400, "用户名或密码错误")
    clear_rate_limit(limit_key)
    return _create_token(user)


# ──────────────────────────────────────────────
# 手机号+验证码登录（保留兼容）
# ──────────────────────────────────────────────

@router.post("/send-code")
def send_code(body: SendCodeRequest, request: Request, db: Session = Depends(get_db)):
    """发送登录验证码。

    安全规则：验证码只发送到该手机号账号已绑定的邮箱，绝不发送到请求体
    中任意填写的邮箱（否则可用自己邮箱接管他人手机号账号）。账号不存在
    或未绑定邮箱时明确拒绝——短信通道尚未实现，不能用任意邮箱注册手机号。
    DEV_MODE（仅开发/测试环境）下保持固定验证码以便联调。
    """
    check_rate_limit(f"send-code:ip:{client_ip(request)}", 20, 3600,
                     "发送过于频繁，请稍后再试")
    check_rate_limit(f"send-code:phone:{body.phone}", 5, 3600,
                     "该手机号发送过于频繁，请稍后再试")
    if is_rate_limited(body.phone):
        raise HTTPException(429, "请60秒后重试")

    bound_email = None
    if not DEV_MODE:
        user = db.query(User).filter(User.phone == body.phone).first()
        if not user or not user.email:
            raise HTTPException(
                400,
                "该手机号未绑定邮箱，无法接收验证码；短信验证码尚未实现，"
                "请先通过微信或账号密码登录并绑定邮箱",
            )
        bound_email = user.email.strip().lower()
        if body.email and body.email != bound_email:
            raise HTTPException(400, "验证码只能发送到账号已绑定的邮箱")
    try:
        code = send_verification_code(body.phone, bound_email)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except RuntimeError as e:
        raise HTTPException(503, str(e))
    result = {"message": "验证码已发送"}
    if DEV_MODE:
        result["dev_code"] = code
    return result


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, request: Request, db: Session = Depends(get_db)):
    """手机号 + 验证码登录。

    非 DEV_MODE 下仅允许已存在账号登录（验证码已证明绑定邮箱所有权）；
    不再凭验证码自动注册新手机号账号，避免预注册他人手机号。
    """
    check_rate_limit(f"login-code:ip:{client_ip(request)}", 30, 900,
                     "登录尝试次数过多，请稍后再试")
    if not verify_code(body.phone, body.code):
        raise HTTPException(400, "验证码错误或已过期")

    user = db.query(User).filter(User.phone == body.phone).first()
    if not user:
        if not DEV_MODE:
            raise HTTPException(400, "该手机号尚未注册，请先通过微信或账号密码登录")
        nickname = body.nickname or f"用户{body.phone[-4:]}"
        user = User(phone=body.phone, nickname=nickname)
        db.add(user)
        db.commit()
        db.refresh(user)

    return _create_token(user)


# ──────────────────────────────────────────────
# 绑定操作
# ──────────────────────────────────────────────

@router.post("/bind-username")
def bind_username(
    body: BindUsernameRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """绑定用户名+密码，同时更新昵称和生日。"""
    existing = db.query(User).filter(
        User.username == body.username, User.id != current_user.id
    ).first()
    if existing:
        raise HTTPException(400, "用户名已被占用")

    current_user.username = body.username
    current_user.password_hash = hash_password(body.password)
    if body.nickname:
        current_user.nickname = body.nickname
    if body.birthday:
        current_user.birthday = body.birthday
    db.commit()
    return {"message": "绑定成功"}


@router.post("/bind-email/send-code")
def send_bind_email_code_endpoint(
    body: BindEmailCodeRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """向待绑定邮箱发送验证码（绑定前验证邮箱所有权）。"""
    check_rate_limit(f"bind-email:ip:{client_ip(request)}", 20, 3600,
                     "发送过于频繁，请稍后再试")
    if is_bind_email_rate_limited(current_user.id):
        raise HTTPException(429, "请60秒后重试")
    existing = db.query(User).filter(
        User.email == body.email, User.id != current_user.id
    ).first()
    if existing:
        raise HTTPException(400, "邮箱已被其他账号绑定")
    try:
        code = send_bind_email_code(current_user.id, body.email)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except RuntimeError as e:
        raise HTTPException(503, str(e))
    result = {"message": "验证码已发送"}
    if DEV_MODE:
        result["dev_code"] = code
    return result


@router.post("/bind-email")
def bind_email(
    body: BindEmailRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """绑定邮箱（需先向该邮箱发码并校验通过，邮箱格式由 schema 校验）。"""
    existing = db.query(User).filter(
        User.email == body.email, User.id != current_user.id
    ).first()
    if existing:
        raise HTTPException(400, "邮箱已被其他账号绑定")
    if not verify_bind_email_code(current_user.id, body.email, body.code):
        raise HTTPException(400, "验证码错误或已过期")

    current_user.email = body.email
    db.commit()
    return {"message": "绑定成功"}


# ──────────────────────────────────────────────
# 头像上传
# ──────────────────────────────────────────────

@router.post("/avatar")
async def upload_avatar(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """上传头像（复用相册校验：大小上限 + Pillow 内容验证 + 安全文件名 + 去 EXIF）。"""
    from services.storage import delete_file, save_avatar_file

    try:
        filename = await save_avatar_file(file, current_user.id)
    except ValueError as e:
        raise HTTPException(400, str(e))

    if current_user.avatar_url and "/avatars/" in current_user.avatar_url:
        old_filename = current_user.avatar_url.rsplit("/", 1)[-1]
        if old_filename and old_filename != filename:
            delete_file(f"avatars/{old_filename}")

    base_url = os.getenv("UPLOAD_BASE_URL", "")
    avatar_url = f"{base_url}/avatars/{filename}" if base_url else f"/uploads/avatars/{filename}"
    current_user.avatar_url = avatar_url
    db.commit()
    return {"avatar_url": avatar_url}


# ──────────────────────────────────────────────
# 用户信息
# ──────────────────────────────────────────────

@router.get("/me", response_model=UserProfile)
def get_me(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """获取当前用户信息。"""
    return _build_profile(current_user, db)


@router.put("/me")
def update_profile(
    body: UpdateProfileRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """更新用户资料（昵称、生日、性别）。"""
    if body.nickname is not None:
        current_user.nickname = body.nickname
    if body.birthday is not None:
        current_user.birthday = body.birthday
    if body.gender is not None:
        current_user.gender = body.gender
    db.commit()
    return {"message": "更新成功"}


@router.delete("/me")
def delete_account(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """注销账号。删除头像文件和用户记录。"""
    import logging
    from services.storage import delete_file

    logger = logging.getLogger(__name__)

    # 删除头像文件
    if current_user.avatar_url and "/uploads/" in current_user.avatar_url:
        try:
            key = current_user.avatar_url.split("/uploads/")[-1]
            delete_file(key)
        except Exception as e:
            logger.warning(f"Failed to delete avatar: {e}")

    db.delete(current_user)
    db.commit()
    return {"message": "账号已注销"}
