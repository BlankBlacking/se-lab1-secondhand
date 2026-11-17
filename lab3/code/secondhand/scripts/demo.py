# -*- coding: utf-8 -*-
"""一键演示：走通“注册 → 发布 → 审核 → 预约 → 候补 → 完成 → 评价”主流程。

输出即《代码的编译与运行结果》一节的运行记录素材：每个步骤先说明要验证
的 REQ 编号，再打印实际调用与结果。演示使用临时数据库，不污染默认库。
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from secondhand.domain.enums import CodePurpose, GoodsStatus, LogAction
from secondhand.service.context import AppContext


def _section(title: str) -> None:
    print()
    print("=" * 66)
    print(f"  {title}")
    print("=" * 66)


def _register(ctx: AppContext, username: str, phone: str):
    """用 Mock 短信完成一次注册并打印过程，返回用户对象。"""
    code = ctx.facade.send_code(phone, CodePurpose.REGISTER)
    print(f"  [Mock 短信] {phone} 收到验证码 {code}")
    user = ctx.facade.register(username, "pass123456", phone, code)
    print(f"  注册成功：{username}（{phone}）")
    return user


def run_demo(_app: AppContext) -> None:
    """执行完整演示流程。"""
    tmp_dir = Path(tempfile.mkdtemp(prefix="secondhand_demo_"))
    db_path = tmp_dir / "demo.db"

    admin = AppContext(db_path, seed=True)
    seller = AppContext(db_path, seed=False)
    buyer1 = AppContext(db_path, seed=False)
    buyer2 = AppContext(db_path, seed=False)

    _section("STEP 1  注册与登录（REQ-001、REQ-031）")
    _register(seller, "seller_wang", "13800000001")
    buyer1_user = _register(buyer1, "buyer_li", "13900000001")
    _register(buyer2, "buyer_zhao", "13900000002")
    admin.facade.login("admin", "admin123456")
    print("  管理员登录：admin（预置账号，不可通过注册获得）")

    _section("STEP 2  发布商品：草稿 → 提交审核 → 通过（REQ-003、REQ-004）")
    goods = seller.facade.save_draft(
        title="九成新《代码大全（第2版）》",
        description="计算机专业教材，无笔记，校内面交。",
        price="25.50",
        category_id=2,
    )
    goods_id = goods["id"]
    print(f"  草稿已保存：#{goods_id} {goods['title']} ￥{goods['price_text']}"
          f" [{goods['status_label']}]")
    seller.facade.submit_for_review(goods_id)
    print(f"  提交审核后状态：{seller.facade.goods_detail(goods_id)['status_label']}")
    admin.facade.approve(goods_id)
    print(f"  审核通过后状态：{seller.facade.goods_detail(goods_id)['status_label']}")

    _section("STEP 3  买家预约 / 候补（REQ-009、REQ-012、REQ-030）")
    result = buyer1.facade.reserve(goods_id, extra_contact="QQ 1234567")
    print(f"  买家一：{result['message']}（预约#{result['reservation_id']}）")
    result2 = buyer2.facade.reserve(goods_id)
    print(f"  买家二：{result2['message']}（预约#{result2['reservation_id']}）")
    print("  商品状态：",
          seller.facade.goods_detail(goods_id)["status_label"], "（保持已预约）")

    _section("STEP 4  联系方式可见性（REQ-024）")
    contact = buyer1.facade.contact_of(result["reservation_id"])
    print(f"  买家一看卖家：{contact['side']}手机号 {contact['phone']}"
          f"{'；其他联系方式 ' + contact['extra_contact'] if contact['extra_contact'] else ''}")
    try:
        buyer2.facade.contact_of(result["reservation_id"])
    except Exception as exc:  # noqa: BLE001 - 演示预期失败的路径
        print(f"  候补中的买家二查看 → 被拒绝：{exc}")

    _section("STEP 5  卖家确认 → 买家确认完成（REQ-011）")
    seller.facade.confirm_reservation(
        result["reservation_id"], seller_extra_contact="微信 seller_wang"
    )
    print("  卖家已确认，并另填联系方式")
    contact_after = buyer1.facade.contact_of(result["reservation_id"])
    print(f"  确认后买家一看卖家：手机号 {contact_after['phone']}"
          f"；其他联系方式 {contact_after['extra_contact']}")
    buyer1.facade.complete_reservation(result["reservation_id"])
    print("  买家确认交易完成 → 商品进入「交易完成」，候补队列整体失效（REQ-030）")
    print("  买家二候补状态：",
          next(r for r in buyer2.facade.my_reservations()
               if r["id"] == result2["reservation_id"])["status_label"])

    _section("STEP 6  双方互评与综合评分（REQ-025、REQ-026）")
    buyer1.facade.review(result["reservation_id"], 5, "卖家很好沟通")
    seller.facade.review(result["reservation_id"], 4, "买家很守时")
    card = seller.facade.goods_detail(goods_id)
    print(f"  买家给卖家 5 分，卖家给买家 4 分")
    print(f"  卖家综合评分（对外展示）：{card['seller_credit_text']}")
    print(f"  买家一综合评分：{seller.facade.credit_text(buyer1_user.id)}")

    _section("STEP 7  取消预约 → 候补自动递补（REQ-010、REQ-030、REQ-035）")
    goods2 = seller.facade.save_draft(
        title="无线鼠标（闲置）", description="罗技 M220，成色好。",
        price="19.90", category_id=1,
    )
    seller.facade.submit_for_review(goods2["id"])
    admin.facade.approve(goods2["id"])
    first = buyer1.facade.reserve(goods2["id"])
    print(f"  买家一预约：{first['message']}")
    second = buyer2.facade.reserve(goods2["id"])
    print(f"  买家二：{second['message']}")
    buyer1.facade.cancel_reservation(first["reservation_id"])
    promoted = buyer2.facade.my_reservations()
    promoted_status = next(
        r["status_label"] for r in promoted if r["id"] == second["reservation_id"]
    )
    print(f"  买家一取消后，买家二候补自动递补 → 状态：{promoted_status}，"
          f"顺位：{next(r['position'] for r in promoted if r['id'] == second['reservation_id'])}")
    print("  商品状态：",
          seller.facade.goods_detail(goods2["id"])["status_label"],
          "（有递补预约，保持已预约）")

    _section("STEP 8  卖家拒绝 → 商品回到已发布（REQ-010、REQ-035）")
    seller.facade.refuse_reservation(second["reservation_id"])
    print("  卖家拒绝递补预约")
    print("  商品状态：",
          seller.facade.goods_detail(goods2["id"])["status_label"], "（回到已发布）")

    _section("STEP 9  违规下架（REQ-007）")
    third = buyer1.facade.reserve(goods2["id"])
    print(f"  买家一重新预约：{third['message']}")
    admin.facade.violate(goods2["id"], "涉嫌虚假描述")
    print("  管理员违规下架 → 商品状态：",
          seller.facade.goods_detail(goods2["id"])["status_label"])
    print("  有效预约状态：",
          next(r["status_label"] for r in buyer1.facade.my_reservations()
               if r["id"] == third["reservation_id"]))

    _section("STEP 10  连续 5 次密码错误锁定 10 分钟（REQ-019）")
    for attempt in range(1, 7):
        try:
            seller.facade.login("seller_wang", "wrong-password")
        except Exception as exc:  # noqa: BLE001 - 演示预期失败的路径
            print(f"  第 {attempt} 次错误密码 → {exc}")
    try:
        seller.facade.login("seller_wang", "pass123456")
    except Exception as exc:  # noqa: BLE001 - 演示预期失败的路径
        print(f"  锁定期内正确密码登录 → {exc}")

    _section("STEP 11  分类统计与操作日志（REQ-016、REQ-017）")
    for row in admin.facade.stats():
        print(f"  分类「{row['category']}」：已发布 {row['published']} 件，"
              f"近 30 天完成 {row['completed_30d']} 件")
    reserve_logs = admin.facade.query_logs(action=LogAction.RESERVE)
    print(f"  按类型查询预约日志：共 {len(reserve_logs)} 条")
    for log in reserve_logs[:5]:
        print(f"    {log['time']} 操作者#{log['operator_id']} "
              f"{log['action']} → {log['result']}")

    _section("STEP 12  越权与非法转换拒绝（REQ-002、REQ-005、REQ-008）")
    try:
        buyer1.facade.approve(goods_id)
    except Exception as exc:  # noqa: BLE001 - 演示预期失败的路径
        print(f"  普通用户调用审核接口 → 被拒绝：{exc}")
    try:
        buyer1.facade.search("", None, "", "", GoodsStatus.DRAFT)
    except Exception as exc:  # noqa: BLE001 - 演示预期失败的路径
        print(f"  买家按「草稿」状态查询 → 被拒绝：{exc}")
    try:
        admin.facade.off_shelf(goods_id)
    except Exception as exc:  # noqa: BLE001 - 演示预期失败的路径
        print(f"  对「交易完成」商品下架 → 被拒绝：{exc}")

    print()
    print("演示完成。数据库文件：" + str(db_path))
    admin.close()
    seller.close()
    buyer1.close()
    buyer2.close()
