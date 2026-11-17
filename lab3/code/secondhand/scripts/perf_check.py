# -*- coding: utf-8 -*-
"""性能自测脚本：REQ-018 口径（1 万条商品 + 100 次关键词+分类查询）。

用法：``python -m secondhand.scripts.perf_check``（在 code 目录下执行）。
结果打印每次查询耗时与达标次数，可作为实验报告运行结果素材。
"""

from __future__ import annotations

import statistics
import tempfile
import time
from pathlib import Path

from secondhand.service.context import AppContext

_GOODS_TOTAL = 10_000
_QUERY_ROUNDS = 100
_SLA_SECONDS = 1.0


def _insert_goods(app: AppContext) -> None:
    """批量插入 1 万条已发布商品（跨 3 个分类，价格 1～200 元）。"""
    db = app.db
    row = db.query_one("SELECT id FROM user WHERE username = 'admin'")
    admin_id = int(row["id"])
    with db.immediate():
        for index in range(1, _GOODS_TOTAL + 1):
            category_id = (index % 3) + 1
            title = f"性能测试商品第{index}号"
            price_cents = 100 + (index * 7) % 19900
            db.execute(
                "INSERT INTO goods (seller_id, category_id, title, description,"
                " price_cents, status, created_at, updated_at)"
                " VALUES (?, ?, ?, '', ?, 'published',"
                " '2026-11-01T00:00:00', '2026-11-01T00:00:00')",
                (admin_id, category_id, title, price_cents),
            )


def main() -> None:
    """执行性能自测。"""
    tmp_dir = Path(tempfile.mkdtemp(prefix="secondhand_perf_"))
    app = AppContext(tmp_dir / "perf.db", seed=True)
    try:
        print(f"导入 {_GOODS_TOTAL} 条商品 ...")
        start = time.perf_counter()
        _insert_goods(app)
        print(f"导入完成，耗时 {time.perf_counter() - start:.2f}s")

        print(f"连续执行 {_QUERY_ROUNDS} 次「关键词 + 分类」查询 ...")
        times: list[float] = []
        passed = 0
        for round_no in range(1, _QUERY_ROUNDS + 1):
            # 让关键词命中的商品编号与该轮分类对齐（index % 3 == round % 3）
            category_id = (round_no % 3) + 1
            index = (round_no % 3) + 3 * ((round_no * 37) % 3333)
            keyword = f"第{index}号"
            begin = time.perf_counter()
            results = app.facade.search(keyword=keyword, category_id=category_id)
            elapsed = time.perf_counter() - begin
            ok = elapsed <= _SLA_SECONDS and len(results) > 0
            if ok:
                passed += 1
            times.append(elapsed)
            if round_no % 20 == 0:
                print(f"  第 {round_no:>3} 次：{elapsed * 1000:7.2f} ms"
                      f"（{'达标' if ok else '未达标'}，命中 {len(results)} 条）")
        print(f"统计：达标 {passed}/{_QUERY_ROUNDS} 次；"
              f"平均 {statistics.mean(times) * 1000:.2f} ms，"
              f"最大 {max(times) * 1000:.2f} ms")
        print(f"结论：REQ-018 要求 ≥95 次 1 秒内返回 →"
              f" {'通过' if passed >= 95 else '未通过'}")
    finally:
        app.close()


if __name__ == "__main__":
    main()
