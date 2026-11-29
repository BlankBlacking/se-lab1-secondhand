# -*- coding: utf-8 -*-
"""预约服务：预约、取消、拒绝、确认、完成与候补递补。

对应实验二类图（图 2.3b）的 ReservationService 与预约状态机（图 2.4b）。
全部写操作在单个 BEGIN IMMEDIATE 事务内完成（REQ-020）：SQLite 同一时刻
只有一个写事务，进入事务即取得写锁，事务内“先读后判再写”等价于设计中
``SELECT ... FOR UPDATE`` 的锁行语义（REQ-012 的并发场景由锁 + 部分唯一
索引两道保险共同保证）。
"""

from __future__ import annotations

import sqlite3
import uuid
from typing import Optional

from secondhand.domain.entities import Reservation
from secondhand.domain.enums import (
    GoodsAction,
    GoodsStatus,
    LogAction,
    ReservationAction,
    ReservationStatus,
)
from secondhand.domain.errors import (
    AuthError,
    ConflictError,
    DomainError,
    IllegalTransitionError,
    NotFoundError,
    PermissionDeniedError,
)
from secondhand.domain.state_machine import GoodsStateMachine, ReservationStateMachine
from secondhand.repository.database import Database
from secondhand.repository.goods_repo import GoodsRepository
from secondhand.repository.reservation_repo import ReservationRepository
from secondhand.repository.user_repo import UserRepository
from secondhand.service.idempotency_service import IdempotencyService
from secondhand.service.log_service import LogService


class ReservationService:
    """预约与候补模块的业务规则。"""

    def __init__(
        self,
        db: Database,
        goods_repo: GoodsRepository,
        reservation_repo: ReservationRepository,
        user_repo: UserRepository,
        idempotency: IdempotencyService,
        log_service: LogService,
        clock,
    ):
        self._db = db
        self._goods = goods_repo
        self._reservations = reservation_repo
        self._users = user_repo
        self._idempotency = idempotency
        self._log = log_service
        self._clock = clock

    @staticmethod
    def new_request_id() -> str:
        """生成幂等请求号（REQ-013）。"""
        return uuid.uuid4().hex

    def reserve(
        self, buyer_id: int, goods_id: int, extra_contact: str = "", request_id: str = "",
        *, expected_status: GoodsStatus | None = None,
    ) -> dict:
        """买家发起预约；已有有效预约时加入候补（REQ-009、REQ-012、REQ-013、REQ-030）。

        返回结果快照 dict：``kind`` 为 ``reserved`` 或 ``waitlisted``；
        同一 request_id 重复提交时回放首次快照。
        """
        request_id = request_id or self.new_request_id()
        extra_contact = (extra_contact or "").strip() or None
        try:
            with self._db.immediate():
                replay = self._idempotency.try_begin(request_id)
                if replay is not None:
                    return replay
                snapshot = self._reserve_inner(
                    buyer_id, goods_id, extra_contact, request_id, expected_status
                )
                self._idempotency.complete(request_id, snapshot)
                self._log.record(
                    LogAction.RESERVE, buyer_id, "reservation",
                    snapshot.get("reservation_id"),
                )
                return snapshot
        except DomainError as exc:
            self._log.record_failure(LogAction.RESERVE, buyer_id, "goods", goods_id, exc)
            raise

    def cancel(self, user_id: int, reservation_id: int) -> None:
        """取消预约：待确认时买家可取消、卖家可拒绝；已确认后仅卖家可取消（REQ-010、REQ-021、REQ-035）。"""
        try:
            with self._db.immediate():
                reservation, goods = self._require_reservation_with_goods(reservation_id)
                if reservation.status is ReservationStatus.WAITING_CONFIRM:
                    if user_id == reservation.buyer_id:
                        target, action = ReservationStatus.CANCELLED, LogAction.CANCEL
                    elif user_id == goods.seller_id:
                        target, action = ReservationStatus.REFUSED, LogAction.REFUSE
                    else:
                        raise PermissionDeniedError("只有买卖双方可以取消/拒绝该预约")
                elif reservation.status is ReservationStatus.CONFIRMED:
                    if user_id != goods.seller_id:
                        raise PermissionDeniedError(
                            "卖家确认后只有卖家可以取消，买家不能单方取消"
                        )
                    target, action = ReservationStatus.CANCELLED, LogAction.CANCEL
                else:
                    raise IllegalTransitionError(
                        f"预约当前状态为「{reservation.status.label}」，不能取消"
                    )
                self._invalidate(reservation, goods, target)
                self._log.record(action, user_id, "reservation", reservation.id)
        except DomainError as exc:
            self._log.record_failure(
                LogAction.CANCEL, user_id, "reservation", reservation_id, exc
            )
            raise

    def refuse(self, seller_id: int, reservation_id: int) -> None:
        """卖家拒绝尚未确认的预约（REQ-010）。"""
        try:
            with self._db.immediate():
                reservation, goods = self._require_reservation_with_goods(reservation_id)
                if seller_id != goods.seller_id:
                    raise PermissionDeniedError("只有卖家可以拒绝预约")
                if reservation.status is not ReservationStatus.WAITING_CONFIRM:
                    raise IllegalTransitionError(
                        f"预约当前状态为「{reservation.status.label}」，不能拒绝"
                    )
                self._invalidate(reservation, goods, ReservationStatus.REFUSED)
                self._log.record(LogAction.REFUSE, seller_id, "reservation", reservation.id)
        except DomainError as exc:
            self._log.record_failure(
                LogAction.REFUSE, seller_id, "reservation", reservation_id, exc
            )
            raise

    def confirm(
        self, seller_id: int, reservation_id: int, seller_extra_contact: str = ""
    ) -> None:
        """卖家确认预约（REQ-011）。"""
        try:
            with self._db.immediate():
                reservation, goods = self._require_reservation_with_goods(reservation_id)
                if seller_id != goods.seller_id:
                    raise PermissionDeniedError("只有卖家可以确认预约")
                ReservationStateMachine.next(
                    reservation.status, ReservationAction.CONFIRM
                )
                self._reservations.update_status(
                    reservation.id, ReservationStatus.CONFIRMED, self._clock()
                )
                self._reservations.mark_confirmed(reservation.id, self._clock())
                contact = (seller_extra_contact or "").strip()
                if contact:
                    self._reservations.set_seller_extra_contact(reservation.id, contact)
                self._log.record(LogAction.CONFIRM, seller_id, "reservation", reservation.id)
        except DomainError as exc:
            self._log.record_failure(
                LogAction.CONFIRM, seller_id, "reservation", reservation_id, exc
            )
            raise

    def complete(self, buyer_id: int, reservation_id: int) -> None:
        """买家确认交易完成：预约与商品都进入完成态，候补整体失效（REQ-011、REQ-030）。"""
        try:
            with self._db.immediate():
                reservation, goods = self._require_reservation_with_goods(reservation_id)
                if buyer_id != reservation.buyer_id:
                    raise PermissionDeniedError("只有该预约的买家可以确认交易完成")
                ReservationStateMachine.next(
                    reservation.status, ReservationAction.COMPLETE
                )
                GoodsStateMachine.next(goods.status, GoodsAction.COMPLETE)
                now = self._clock()
                self._reservations.update_status(
                    reservation.id, ReservationStatus.COMPLETED, now
                )
                self._reservations.mark_completed(reservation.id, now)
                self._goods.update_status(goods.id, GoodsStatus.COMPLETED, now)
                self._goods.mark_completed(goods.id, now)
                self._reservations.void_waitlist(goods.id)
                self._log.record(LogAction.COMPLETE, buyer_id, "reservation", reservation.id)
        except DomainError as exc:
            self._log.record_failure(
                LogAction.COMPLETE, buyer_id, "reservation", reservation_id, exc
            )
            raise

    # ------------------------------------------------------------------ 查询

    def get_reservation(self, reservation_id: int) -> Optional[Reservation]:
        """按主键查询预约。"""
        return self._reservations.get(reservation_id)

    def list_by_buyer(self, buyer_id: int) -> list[Reservation]:
        """买家全部预约（含候补）。"""
        return self._reservations.list_by_buyer(buyer_id)

    def list_active_by_seller(self, seller_id: int) -> list[Reservation]:
        """卖家收到的有效预约。"""
        return self._reservations.list_active_by_seller(seller_id)

    def list_by_seller(self, seller_id: int) -> list[Reservation]:
        """卖家商品上的全部预约记录（含历史）。"""
        return self._reservations.list_by_seller(seller_id)

    def list_completed_by_user(self, user_id: int) -> list[Reservation]:
        """用户参与过的已完成交易（评价入口）。"""
        return self._reservations.list_completed_by_user(user_id)

    def list_by_goods(self, goods_id: int) -> list[Reservation]:
        """商品的全部预约记录。"""
        return self._reservations.list_by_goods(goods_id)

    # ------------------------------------------------------------------ 内部实现

    def _reserve_inner(
        self, buyer_id: int, goods_id: int, extra_contact: Optional[str], request_id: str,
        expected_status: GoodsStatus | None,
    ) -> dict:
        """预约核心逻辑：调用方必须已在写事务内。

        商品已发布 → 直接预约（商品转已预约）；商品已预约 → 加入候补队列
        （REQ-030）；其余状态一律拒绝。数据不一致（已发布却有有效预约 /
        已预约却没有有效预约）按冲突拒绝，不制造第二份不一致。
        """
        buyer = self._users.get(buyer_id)
        if buyer is None or buyer.is_cancelled:
            raise AuthError("账号不存在或已注销，请先登录")
        goods = self._goods.get(goods_id)
        if goods is None:
            raise NotFoundError("商品不存在")
        if expected_status is not None and goods.status is not expected_status:
            raise ConflictError(f"商品状态已变为「{goods.status.label}」，请核对后重新提交")
        if goods.seller_id == buyer_id:
            raise ConflictError("不能预约自己发布的商品")
        seller = self._users.get(goods.seller_id)
        if seller is None or seller.is_cancelled:
            raise NotFoundError("商品不存在")
        if not buyer.phone or not seller.phone:
            raise ConflictError("买卖双方必须都已填写联系方式才能预约")
        if goods.status is GoodsStatus.PUBLISHED:
            GoodsStateMachine.next(goods.status, GoodsAction.RESERVE)
            if self._reservations.find_active(goods_id) is not None:
                raise ConflictError("商品数据不一致：已发布商品存在有效预约")
            reservation_id = self._reservations.create(
                goods_id, buyer_id, ReservationStatus.WAITING_CONFIRM,
                request_id, self._clock(), extra_contact=extra_contact,
            )
            self._goods.update_status(goods_id, GoodsStatus.RESERVED, self._clock())
            return {
                "kind": "reserved",
                "reservation_id": reservation_id,
                "position": None,
                "message": "预约成功，等待卖家确认",
            }
        if goods.status is GoodsStatus.RESERVED:
            active = self._reservations.find_active(goods_id)
            if active is None:
                raise ConflictError("商品数据不一致：已预约商品没有有效预约")
            if active.buyer_id == buyer_id:
                raise ConflictError("您已有一条有效预约")
            position = self._reservations.next_position(goods_id)
            try:
                reservation_id = self._reservations.create(
                    goods_id, buyer_id, ReservationStatus.WAITLIST,
                    request_id, self._clock(), position=position, extra_contact=extra_contact,
                )
            except sqlite3.IntegrityError:
                raise ConflictError("您已在该商品的候补队列中，不能重复加入") from None
            return {
                "kind": "waitlisted",
                "reservation_id": reservation_id,
                "position": position,
                "message": f"商品已被预约，已加入候补队列，当前顺位 {position}",
            }
        raise IllegalTransitionError(
            f"商品当前状态为「{goods.status.label}」，不能预约"
        )

    def _invalidate(
        self,
        reservation: Reservation,
        goods,
        target: ReservationStatus,
    ) -> None:
        """预约失效并释放商品或递补候补（REQ-010、REQ-030、REQ-035）。"""
        ReservationStateMachine.next(
            reservation.status,
            ReservationAction.REFUSE if target is ReservationStatus.REFUSED
            else ReservationAction.CANCEL,
        )
        self._reservations.update_status(reservation.id, target, self._clock())
        first = self._reservations.first_waitlist(goods.id)
        if first is None:
            self._goods.update_status(goods.id, GoodsStatus.PUBLISHED, self._clock())
            return
        ReservationStateMachine.next(first.status, ReservationAction.PROMOTE)
        self._reservations.update_status(
            first.id, ReservationStatus.WAITING_CONFIRM, self._clock()
        )
        self._reservations.update_position(first.id, None)
        self._reservations.shift_positions(goods.id)
        # 商品保持“已预约”，等待卖家确认新递补的预约

    def _require_reservation_with_goods(self, reservation_id: int):
        """取预约及其商品，不存在时报错。"""
        reservation = self._reservations.get(reservation_id)
        if reservation is None:
            raise NotFoundError("预约不存在")
        goods = self._goods.get(reservation.goods_id)
        if goods is None:
            raise NotFoundError("商品不存在")
        return reservation, goods
