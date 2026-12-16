# -*- coding: utf-8 -*-
"""商品服务：草稿 → 提交 → 审核 → 发布 → 下架/违规下架的完整生命周期。

对应实验二类图（图 2.3b）的 GoodsService 与商品状态机（图 2.4a）。
每个公开方法持有一个 BEGIN IMMEDIATE 写事务（REQ-020），状态转换全部
经 :class:`GoodsStateMachine` 校验，关键操作记日志（REQ-017）。
"""

from __future__ import annotations

import mimetypes
from pathlib import Path
from typing import Optional

from secondhand.domain.entities import Goods
from secondhand.domain.enums import GoodsAction, GoodsStatus, LogAction, ReservationStatus
from secondhand.domain.errors import (
    DomainError,
    IllegalTransitionError,
    NotFoundError,
    PermissionDeniedError,
    ValidationError,
)
from secondhand.domain.state_machine import GoodsStateMachine
from secondhand.repository.category_repo import CategoryRepository
from secondhand.repository.database import Database
from secondhand.repository.goods_repo import GoodsImageRepository, GoodsRepository
from secondhand.repository.reservation_repo import ReservationRepository
from secondhand.service.log_service import LogService

_MAX_IMAGES = 12
_MAX_IMAGE_BYTES = 5 * 1024 * 1024
_ALLOWED_IMAGE_EXTS = {".jpg", ".jpeg", ".png"}


def _image_entry(path: str) -> tuple[str, int, str]:
    """校验一张图片文件，返回 (url, size_bytes, content_type)。"""
    file = Path(path)
    if not file.is_file():
        raise ValidationError(f"图片文件不存在：{path}")
    ext = file.suffix.lower()
    if ext not in _ALLOWED_IMAGE_EXTS:
        raise ValidationError(f"图片格式仅支持 jpg/png：{path}")
    size = file.stat().st_size
    if size > _MAX_IMAGE_BYTES:
        raise ValidationError(f"单张图片不能超过 5MB：{path}")
    content_type = mimetypes.guess_type(file.name)[0] or (
        "image/jpeg" if ext == ".jpg" else "image/png"
    )
    return str(file), size, content_type


class GoodsService:
    """商品与审核模块的业务规则。"""

    def __init__(
        self,
        db: Database,
        goods_repo: GoodsRepository,
        image_repo: GoodsImageRepository,
        category_repo: CategoryRepository,
        reservation_repo: ReservationRepository,
        log_service: LogService,
        clock,
    ):
        self._db = db
        self._goods = goods_repo
        self._images = image_repo
        self._categories = category_repo
        self._reservations = reservation_repo
        self._log = log_service
        self._clock = clock

    # ------------------------------------------------------------------ 卖家操作

    def save_draft(
        self,
        seller_id: int,
        goods_id: Optional[int],
        title: str,
        description: str,
        price_cents: int,
        category_id: int,
        image_paths: list[str],
    ) -> Goods:
        """新建草稿或编辑草稿：草稿只对发布者本人可见（REQ-003）。"""
        title, description = self._validate_content(title, description, price_cents)
        if len(image_paths) > _MAX_IMAGES:
            raise ValidationError(f"一件商品最多 {_MAX_IMAGES} 张图片")
        # 文件检查放在写锁外；分类、草稿和所有图片元数据在同一事务中处理。
        images = [_image_entry(path) for path in image_paths]
        with self._db_immediate():
            self._validate_category(category_id, require_enabled=True)
            now = self._clock()
            if goods_id is None:
                new_id = self._goods.create(
                    seller_id, category_id, title, description, price_cents, now
                )
            else:
                goods = self._require_seller_goods(seller_id, goods_id)
                if goods.status is not GoodsStatus.DRAFT:
                    raise IllegalTransitionError(
                        f"商品当前状态为「{goods.status.label}」，只有草稿可以直接编辑"
                    )
                self._goods.update_content(
                    goods_id, title, description, price_cents, category_id, now
                )
                new_id = goods_id
            self._images.save_all(new_id, images)
            goods = self._goods.get(new_id)
            if goods is None:
                raise NotFoundError("商品保存失败")
            return goods

    def submit(self, seller_id: int, goods_id: int) -> None:
        """草稿提交审核：不能跳过审核直接发布（REQ-004）。"""
        try:
            with self._db_immediate():
                goods = self._require_seller_goods(seller_id, goods_id)
                self._require_complete_content(goods)
                GoodsStateMachine.next(goods.status, GoodsAction.SUBMIT)
                self._goods.update_status(goods_id, GoodsStatus.PENDING, self._clock())
                self._goods.clear_reject_reason(goods_id)
                self._log.record(LogAction.SUBMIT, seller_id, "goods", goods_id)
        except DomainError as exc:
            self._log.record_failure(LogAction.SUBMIT, seller_id, "goods", goods_id, exc)
            raise

    def withdraw(self, seller_id: int, goods_id: int) -> None:
        """待审核期间卖家撤回为草稿（REQ-004）。"""
        try:
            with self._db_immediate():
                goods = self._require_seller_goods(seller_id, goods_id)
                GoodsStateMachine.next(goods.status, GoodsAction.WITHDRAW)
                self._goods.update_status(goods_id, GoodsStatus.DRAFT, self._clock())
                self._log.record(LogAction.WITHDRAW, seller_id, "goods", goods_id)
        except DomainError as exc:
            self._log.record_failure(LogAction.WITHDRAW, seller_id, "goods", goods_id, exc)
            raise

    def off_shelf(self, seller_id: int, goods_id: int) -> None:
        """卖家下架：仅限已发布且无有效预约（REQ-006）。"""
        try:
            with self._db_immediate():
                goods = self._require_seller_goods(seller_id, goods_id)
                GoodsStateMachine.next(goods.status, GoodsAction.OFF_SHELF)
                if self._reservations.find_active(goods_id) is not None:
                    raise IllegalTransitionError("商品存在有效预约，不能下架")
                self._goods.update_status(goods_id, GoodsStatus.OFF_SHELF, self._clock())
                self._log.record(LogAction.OFF_SHELF, seller_id, "goods", goods_id)
        except DomainError as exc:
            self._log.record_failure(LogAction.OFF_SHELF, seller_id, "goods", goods_id, exc)
            raise

    def modify(
        self,
        seller_id: int,
        goods_id: int,
        title: str,
        description: str,
        price_cents: int,
        category_id: int,
        image_paths: list[str],
    ) -> Goods:
        """已发布商品修改内容（价格/描述/图片/分类）→ 重新审核（REQ-022）。"""
        title, description = self._validate_content(title, description, price_cents)
        self._validate_category(category_id, require_enabled=True)
        images = [_image_entry(path) for path in image_paths]
        if len(images) > _MAX_IMAGES:
            raise ValidationError(f"一件商品最多 {_MAX_IMAGES} 张图片")
        try:
            with self._db_immediate():
                goods = self._require_seller_goods(seller_id, goods_id)
                if goods.status is not GoodsStatus.PUBLISHED:
                    raise IllegalTransitionError(
                        f"商品当前状态为「{goods.status.label}」，不能执行“修改后重新审核”"
                    )
                if self._reservations.find_active(goods_id) is not None:
                    raise IllegalTransitionError("商品存在有效预约，不能修改内容")
                GoodsStateMachine.next(goods.status, GoodsAction.MODIFY)
                self._goods.update_content(
                    goods_id, title, description, price_cents, category_id, self._clock()
                )
                self._images.save_all(goods_id, images)
                self._goods.update_status(goods_id, GoodsStatus.PENDING, self._clock())
                self._log.record(LogAction.MODIFY, seller_id, "goods", goods_id)
        except DomainError as exc:
            self._log.record_failure(LogAction.MODIFY, seller_id, "goods", goods_id, exc)
            raise
        updated = self._goods.get(goods_id)
        if updated is None:
            raise NotFoundError("商品不存在")
        return updated

    # ------------------------------------------------------------------ 管理员操作

    def approve(self, admin_id: int, goods_id: int) -> None:
        """审核通过：待审核 → 已发布（REQ-004）。"""
        try:
            with self._db_immediate():
                goods = self._require_goods(goods_id)
                GoodsStateMachine.next(goods.status, GoodsAction.APPROVE)
                self._goods.update_status(goods_id, GoodsStatus.PUBLISHED, self._clock())
                self._goods.mark_published(goods_id, self._clock())
                self._log.record(LogAction.APPROVE, admin_id, "goods", goods_id)
        except DomainError as exc:
            self._log.record_failure(LogAction.APPROVE, admin_id, "goods", goods_id, exc)
            raise

    def reject(self, admin_id: int, goods_id: int, reason: str) -> None:
        """驳回：必须填写原因，商品回到草稿并保留原因（REQ-004）。"""
        try:
            with self._db_immediate():
                reason = (reason or "").strip()
                if not reason:
                    raise ValidationError("驳回必须填写原因")
                goods = self._require_goods(goods_id)
                GoodsStateMachine.next(goods.status, GoodsAction.REJECT)
                self._goods.update_status(goods_id, GoodsStatus.DRAFT, self._clock())
                self._goods.set_reject_reason(goods_id, reason)
                self._log.record(LogAction.REJECT, admin_id, "goods", goods_id)
        except DomainError as exc:
            self._log.record_failure(LogAction.REJECT, admin_id, "goods", goods_id, exc)
            raise

    def violate(self, admin_id: int, goods_id: int, reason: str) -> None:
        """违规下架：已发布/已预约可执行，同时作废有效预约与候补队列（REQ-007）。"""
        try:
            with self._db_immediate():
                reason = (reason or "").strip()
                if not reason:
                    raise ValidationError("违规下架必须填写原因")
                goods = self._require_goods(goods_id)
                GoodsStateMachine.next(goods.status, GoodsAction.VIOLATE)
                active = self._reservations.find_active(goods_id)
                if active is not None:
                    self._reservations.update_status(
                        active.id, ReservationStatus.VOID, self._clock()
                    )
                self._reservations.void_waitlist(goods_id)
                self._goods.update_status(
                    goods_id, GoodsStatus.VIOLATION_OFF, self._clock()
                )
                self._goods.set_violation_reason(goods_id, reason)
                self._log.record(LogAction.VIOLATE, admin_id, "goods", goods_id)
        except DomainError as exc:
            self._log.record_failure(LogAction.VIOLATE, admin_id, "goods", goods_id, exc)
            raise

    def adjust_category(self, admin_id: int, goods_id: int, category_id: int) -> None:
        """管理员调整分类：已发布商品回到待审核（REQ-029）。"""
        self._validate_category(category_id, require_enabled=False)
        try:
            with self._db_immediate():
                goods = self._require_goods(goods_id)
                if goods.status is GoodsStatus.RESERVED:
                    raise IllegalTransitionError(
                        "商品存在有效预约，请先处理该预约，再调整分类"
                    )
                GoodsStateMachine.next(goods.status, GoodsAction.MODIFY)
                self._goods.update_category(goods_id, category_id, self._clock())
                self._goods.update_status(goods_id, GoodsStatus.PENDING, self._clock())
                self._log.record(LogAction.ADJUST_CATEGORY, admin_id, "goods", goods_id)
        except DomainError as exc:
            self._log.record_failure(
                LogAction.ADJUST_CATEGORY, admin_id, "goods", goods_id, exc
            )
            raise

    # ------------------------------------------------------------------ 通用查询

    def get_goods(self, goods_id: int) -> Optional[Goods]:
        """按主键查询商品。"""
        return self._goods.get(goods_id)

    def list_by_seller(self, seller_id: int) -> list[Goods]:
        """卖家名下全部商品（REQ-008）。"""
        return self._goods.list_by_seller(seller_id)

    # ------------------------------------------------------------------ 内部工具

    def _db_immediate(self):
        """写事务入口（REQ-020）。"""
        return self._db.immediate()

    def _require_goods(self, goods_id: int) -> Goods:
        goods = self._goods.get(goods_id)
        if goods is None:
            raise NotFoundError("商品不存在")
        return goods

    def _require_seller_goods(self, seller_id: int, goods_id: int) -> Goods:
        goods = self._require_goods(goods_id)
        if goods.seller_id != seller_id:
            raise PermissionDeniedError("只能操作自己发布的商品")
        return goods

    @staticmethod
    def _validate_content(title: str, description: str, price_cents: int) -> tuple[str, str]:
        title = (title or "").strip()
        description = (description or "").strip()
        if not title:
            raise ValidationError("标题不能为空")
        if price_cents <= 0:
            raise ValidationError("价格必须大于 0")
        return title, description

    def _validate_category(self, category_id: int, require_enabled: bool) -> None:
        category = self._categories.get(category_id)
        if category is None:
            raise ValidationError("分类不存在")
        if require_enabled and not category.enabled:
            raise ValidationError("只能选择启用中的分类")

    def _require_complete_content(self, goods: Goods) -> None:
        """提交审核前的内容完整性检查（REQ-003、REQ-004）。"""
        if not goods.title.strip():
            raise ValidationError("标题不能为空")
        if goods.price_cents <= 0:
            raise ValidationError("价格必须大于 0")
