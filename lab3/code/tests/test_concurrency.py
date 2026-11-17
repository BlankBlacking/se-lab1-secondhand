# -*- coding: utf-8 -*-
"""并发单元测试：两名买家同时预约同一商品（REQ-012、REQ-013、REQ-020）。

SQLite 的 BEGIN IMMEDIATE 写事务保证同一时刻只有一个写事务：后到的事务
等到先到的事务提交后再“先读后判”，因此并发预约要么成功、要么进入候补，
绝不会出现两条有效预约；数据库部分唯一索引是最后一道防线。
"""

from __future__ import annotations

import threading
import unittest

from tests.helpers import SecondhandTestCase, publish_goods, register


class ConcurrencyTest(SecondhandTestCase):
    """REQ-012：并发预约同一商品只有一人成功取得有效预约。"""

    def test_two_buyers_race_reserve(self):
        """两名买家同时提交 → 恰好一条有效预约，另一人进入候补。"""
        seller = self.world.new_context()
        register(seller, "cc_seller", "13800101001")
        goods_id = publish_goods(seller, self.admin, title="并发商品")
        buyer_ids = []
        for index in range(2):
            ctx = self.world.new_context()
            register(ctx, f"cc_buyer{index}", f"1390010100{index}")
            buyer_ids.append(ctx)
        barrier = threading.Barrier(2)
        results: list[dict] = []
        errors: list[Exception] = []

        def worker(ctx):
            try:
                barrier.wait(timeout=10)
                results.append(ctx.facade.reserve(goods_id))
            except Exception as exc:  # noqa: BLE001 - 收集并发异常
                errors.append(exc)

        threads = [threading.Thread(target=worker, args=(ctx,)) for ctx in buyer_ids]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=30)

        self.assertEqual(errors, [])
        kinds = sorted(result["kind"] for result in results)
        self.assertEqual(kinds, ["reserved", "waitlisted"])
        # 数据库层面恰好一条有效预约
        active = self.world.admin.db.query_all(
            "SELECT COUNT(*) AS n FROM reservation"
            " WHERE goods_id = ? AND status IN ('waiting_confirm', 'confirmed')",
            (goods_id,),
        )
        self.assertEqual(int(active[0]["n"]), 1)
        # 商品状态与有效预约一致（REQ-015、REQ-020）
        row = self.world.admin.db.query_one(
            "SELECT status FROM goods WHERE id = ?", (goods_id,)
        )
        self.assertEqual(row["status"], "reserved")

    def test_concurrent_same_request_id_replays(self):
        """同一 requestId 并发提交 → 双方拿到同一结果快照（REQ-013）。"""
        seller = self.world.new_context()
        register(seller, "ci_seller", "13800101003")
        goods_id = publish_goods(seller, self.admin, title="并发幂等商品")
        ctx_a = self.world.new_context()
        ctx_b = self.world.new_context()
        register(ctx_a, "ci_buyer_a", "13900101004")
        register(ctx_b, "ci_buyer_b", "13900101005")
        request_id = "concurrent-request-1"
        barrier = threading.Barrier(2)
        results: list[dict] = []
        errors: list[Exception] = []

        def worker(ctx):
            try:
                barrier.wait(timeout=10)
                results.append(
                    ctx.reservation_service.reserve(
                        ctx.facade.current_user.id, goods_id, "", request_id
                    )
                )
            except Exception as exc:  # noqa: BLE001 - 收集并发异常
                errors.append(exc)

        threads = [
            threading.Thread(target=worker, args=(ctx,)) for ctx in (ctx_a, ctx_b)
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=30)

        self.assertEqual(errors, [])
        # 两个线程拿到的是同一份快照（同一预约编号）
        ids = {result["reservation_id"] for result in results}
        self.assertEqual(len(ids), 1)
        rows = self.world.admin.db.query_all(
            "SELECT COUNT(*) AS n FROM reservation WHERE request_id = ?",
            (request_id,),
        )
        self.assertEqual(int(rows[0]["n"]), 1)


if __name__ == "__main__":
    unittest.main()
