import hmac
import logging
import os
from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session
from database import get_db
from models.user import User
from models.couple import Couple
from models.magazine import Magazine
from schemas.magazine import MagazineGenerate, MagazineOut
from services.magazine import generate_magazine_content
from auth import get_current_user

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/magazines", tags=["恋爱月刊"])


def get_couple(user_id: str, db: Session) -> Couple:
    couple = db.query(Couple).filter(
        (Couple.user1_id == user_id) | (Couple.user2_id == user_id)
    ).first()
    if not couple:
        raise HTTPException(400, "尚未配对")
    return couple


@router.get("", response_model=list[MagazineOut])
def list_magazines(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """获取月刊列表。"""
    couple = get_couple(current_user.id, db)
    magazines = db.query(Magazine).filter(
        Magazine.couple_id == couple.id
    ).order_by(Magazine.year.desc(), Magazine.month.desc()).all()
    return [MagazineOut.model_validate(m) for m in magazines]


@router.post("/generate", response_model=MagazineOut)
def generate_magazine(
    body: MagazineGenerate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """手动生成恋爱月刊（仅失败时可重试，最多3次）。"""
    couple = get_couple(current_user.id, db)

    # 查询该月所有记录
    existing_list = db.query(Magazine).filter(
        Magazine.couple_id == couple.id,
        Magazine.year == body.year,
        Magazine.month == body.month,
    ).all()

    # 已有成功记录 → 不能再生成
    success = next((m for m in existing_list if m.status == "success"), None)
    if success:
        raise HTTPException(400, "本月月刊已生成，不可重复生成")

    # 统计已尝试次数：失败记录会被删除重建，必须用 generate_count 累计，
    # 不能只数当前失败行数（否则每次重试都重置计数、绕过 3 次上限）。
    failed_count = max((m.generate_count or 0 for m in existing_list), default=0)
    if failed_count >= 3:
        raise HTTPException(400, "已尝试 3 次均失败，本月无法再生成")

    # 清除旧的失败记录
    for m in existing_list:
        db.delete(m)
    db.commit()

    try:
        content = generate_magazine_content(db, couple, int(body.year), int(body.month))

        magazine = Magazine(
            couple_id=couple.id,
            year=body.year,
            month=body.month,
            content=content,
            generate_count=failed_count + 1,
            status="success",
        )
        db.add(magazine)
        db.commit()
        db.refresh(magazine)

        return MagazineOut.model_validate(magazine)
    except Exception as e:
        logger.exception("生成月刊失败")
        # 记录失败
        failed = Magazine(
            couple_id=couple.id,
            year=body.year,
            month=body.month,
            content="生成失败",
            generate_count=failed_count + 1,
            status="failed",
        )
        db.add(failed)
        db.commit()
        raise HTTPException(500, "生成月刊失败，请稍后重试")


def require_internal_token(
    x_internal_token: str | None = Header(None, alias="X-Internal-Token"),
    authorization: str | None = Header(None),
) -> None:
    """内部任务鉴权：需配置 INTERNAL_API_TOKEN（或 ADMIN_API_TOKEN）。

    未配置或过短时一律拒绝（503），避免无鉴权触发全量生成、消耗 DeepSeek 额度。
    调用方通过 X-Internal-Token 头或 Authorization: Bearer 传入。
    """
    expected = os.getenv("INTERNAL_API_TOKEN") or os.getenv("ADMIN_API_TOKEN") or ""
    if len(expected) < 16:
        raise HTTPException(503, "内部任务令牌未配置，auto-generate 已禁用")
    provided = x_internal_token or ""
    if not provided and authorization and authorization.lower().startswith("bearer "):
        provided = authorization[7:].strip()
    if not provided or not hmac.compare_digest(provided, expected):
        raise HTTPException(401, "内部任务令牌无效")


MAX_AUTO_ATTEMPTS = 3


@router.post("/auto-generate", dependencies=[Depends(require_internal_token)])
def auto_generate_magazines(
    retry: bool = False,
    db: Session = Depends(get_db),
):
    """自动为所有情侣生成上月月刊（需内部令牌）。retry=true 时重试失败记录，
    但累计尝试达到 3 次后不再重试，retry 不能绕过上限。"""
    from datetime import datetime, timedelta

    today = datetime.now()
    first_of_month = today.replace(day=1)
    last_month = first_of_month - timedelta(days=1)
    year, month = last_month.year, last_month.month
    year_str = str(year)
    month_str = str(month).zfill(2)

    couples = db.query(Couple).all()
    generated = skipped = retried = errors = 0

    for couple in couples:
        existing = db.query(Magazine).filter(
            Magazine.couple_id == couple.id,
            Magazine.year == year_str,
            Magazine.month == month_str,
        ).first()

        if existing and existing.status == "success":
            skipped += 1
            continue
        attempts = (existing.generate_count or 0) if existing else 0
        if existing and existing.status == "failed" and (not retry or attempts >= MAX_AUTO_ATTEMPTS):
            skipped += 1
            continue

        try:
            if existing:
                db.delete(existing)
                db.commit()
            content = generate_magazine_content(db, couple, year, month)
            magazine = Magazine(
                couple_id=couple.id,
                year=year_str,
                month=month_str,
                content=content,
                generate_count=attempts + 1,
                status="success",
            )
            db.add(magazine)
            db.commit()
            generated += 1
            if existing:
                retried += 1
        except Exception as e:
            logger.warning(f"Auto generate magazine failed for couple {couple.id}: {e}")
            db.rollback()
            try:
                failed = Magazine(
                    couple_id=couple.id,
                    year=year_str,
                    month=month_str,
                    content="生成失败",
                    generate_count=attempts + 1,
                    status="failed",
                )
                db.add(failed)
                db.commit()
            except Exception:
                db.rollback()
            errors += 1

    return {
        "year": year,
        "month": month,
        "total_couples": len(couples),
        "generated": generated,
        "retried": retried,
        "skipped": skipped,
        "errors": errors,
    }


@router.get("/{magazine_id}", response_model=MagazineOut)
def get_magazine(
    magazine_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """获取月刊详情。"""
    couple = get_couple(current_user.id, db)
    magazine = db.query(Magazine).filter(
        Magazine.id == magazine_id,
        Magazine.couple_id == couple.id,
    ).first()
    if not magazine:
        raise HTTPException(404, "月刊不存在")
    return MagazineOut.model_validate(magazine)


@router.delete("/{magazine_id}")
def delete_magazine(
    magazine_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """删除月刊（仅允许删除失败的记录）。"""
    couple = get_couple(current_user.id, db)
    magazine = db.query(Magazine).filter(
        Magazine.id == magazine_id,
        Magazine.couple_id == couple.id,
    ).first()
    if not magazine:
        raise HTTPException(404, "月刊不存在")

    if magazine.status == "success":
        raise HTTPException(400, "已生成的月刊不可删除")

    db.delete(magazine)
    db.commit()
    return {"message": "已删除"}
