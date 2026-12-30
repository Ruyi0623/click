"""图片上传存储：相册与头像共用同一套校验。

校验要点：大小上限、Pillow 内容验证、按真实图片格式（而非用户文件名）
决定扩展名、UUID 安全文件名、重编码去除 EXIF（含定位信息）。
"""
import os
import uuid
from io import BytesIO
from pathlib import Path

from fastapi import UploadFile
from PIL import Image, ImageOps

UPLOAD_DIR = os.getenv("UPLOAD_DIR", "./uploads")
UPLOAD_BASE_URL = os.getenv("UPLOAD_BASE_URL", "http://localhost:8000/uploads")
MAX_FILE_SIZE = 10 * 1024 * 1024  # 相册 10MB
MAX_AVATAR_SIZE = 5 * 1024 * 1024  # 头像 5MB

# Pillow 识别出的真实格式 -> 安全扩展名
FORMAT_EXTENSIONS = {
    "JPEG": ".jpg",
    "PNG": ".png",
    "GIF": ".gif",
    "WEBP": ".webp",
    "BMP": ".bmp",
}
AVATAR_FORMATS = {"JPEG", "PNG", "GIF", "WEBP"}

Path(UPLOAD_DIR).mkdir(parents=True, exist_ok=True)


def _validate_and_reencode(content: bytes, max_size: int,
                           allowed_formats: set) -> tuple[bytes, str, int, int]:
    """校验图片并重编码（去 EXIF），返回 (字节, 扩展名, 宽, 高)。"""
    if len(content) > max_size:
        raise ValueError(f"文件大小超过限制（最大 {max_size // 1024 // 1024}MB）")
    if not content:
        raise ValueError("文件为空")
    try:
        probe = Image.open(BytesIO(content))
        probe.verify()
        img = Image.open(BytesIO(content))
        img.load()
    except Exception:
        raise ValueError("文件内容不是有效的图片格式")
    fmt = (img.format or "").upper()
    if fmt not in allowed_formats:
        raise ValueError(f"不支持的图片格式: {fmt or '未知'}")
    # 按 EXIF 方向摆正后重编码，不携带 EXIF/定位等元数据
    img = ImageOps.exif_transpose(img)
    width, height = img.size
    out = BytesIO()
    if fmt == "JPEG":
        img.convert("RGB").save(out, format="JPEG", quality=90)
    elif fmt == "GIF":
        img.save(out, format="GIF")
    elif fmt == "WEBP":
        img.save(out, format="WEBP", quality=90)
    elif fmt == "BMP":
        img.save(out, format="BMP")
    else:  # PNG
        img.save(out, format="PNG")
    return out.getvalue(), FORMAT_EXTENSIONS[fmt], width, height


async def save_upload_file(file: UploadFile, couple_id: str) -> dict:
    """保存上传的图片，生成缩略图，返回文件信息。"""
    content = await file.read(MAX_FILE_SIZE + 1)
    data, ext, width, height = _validate_and_reencode(
        content, MAX_FILE_SIZE, set(FORMAT_EXTENSIONS)
    )
    filename = f"{uuid.uuid4().hex}{ext}"
    thumb_filename = f"{uuid.uuid4().hex}_thumb{ext}"
    couple_dir = Path(UPLOAD_DIR) / couple_id
    couple_dir.mkdir(parents=True, exist_ok=True)
    file_path = couple_dir / filename
    thumb_path = couple_dir / thumb_filename
    file_path.write_bytes(data)

    thumb_key = None
    try:
        with Image.open(BytesIO(data)) as img:
            img.thumbnail((400, 400))
            if img.format == "JPEG" or ext == ".jpg":
                img.convert("RGB").save(thumb_path, format="JPEG", quality=85)
            else:
                img.save(thumb_path)
            thumb_key = f"{couple_id}/{thumb_filename}"
    except Exception:
        thumb_filename = None

    return {
        "file_key": f"{couple_id}/{filename}",
        "thumbnail_key": thumb_key,
        "width": width,
        "height": height,
        "url": f"{UPLOAD_BASE_URL}/{couple_id}/{filename}",
        "thumbnail_url": f"{UPLOAD_BASE_URL}/{couple_id}/{thumb_filename}" if thumb_filename else None,
    }


async def save_avatar_file(file: UploadFile, user_id: str) -> str:
    """保存头像（与相册相同的校验），返回头像文件名。"""
    content = await file.read(MAX_AVATAR_SIZE + 1)
    data, ext, _w, _h = _validate_and_reencode(content, MAX_AVATAR_SIZE, AVATAR_FORMATS)
    # user_id 来自 JWT 对应数据库记录，仍做字符过滤避免路径拼接风险
    safe_user = "".join(c for c in user_id if c.isalnum() or c in "-_")
    filename = f"avatar_{safe_user}_{uuid.uuid4().hex[:12]}{ext}"
    avatars_dir = Path(UPLOAD_DIR) / "avatars"
    avatars_dir.mkdir(parents=True, exist_ok=True)
    (avatars_dir / filename).write_bytes(data)
    return filename


def delete_file(file_key: str):
    """删除文件（限制在 UPLOAD_DIR 内，防止路径穿越）。"""
    base = Path(UPLOAD_DIR).resolve()
    file_path = (base / file_key).resolve()
    if base not in file_path.parents and file_path != base:
        return
    if file_path.exists() and file_path.is_file():
        file_path.unlink()
