"""实验四集成组：四会话、共享 SQLite、无替身的完整交易生命周期。"""

from secondhand.domain.enums import GoodsStatus, LogAction, ReservationStatus
from secondhand.domain.errors import IllegalTransitionError
from tests.helpers import SecondhandTestCase, register


class MarketplaceJourneyTest(SecondhandTestCase):
    """覆盖账号、分类、草稿审核、查询、预约候补、联系、评价、日志和统计。"""

    def test_waitlist_to_completed_trade(self):
        seller = self.world.new_context()
        first = self.world.new_context()
        second = self.world.new_context()
        owner = register(seller, "it_owner", "13800094101")
        register(first, "it_first", "13800094102")
        buyer = register(second, "it_next", "13800094103")

        self.admin.facade.add_category("课程图书")
        category = next(c for c in seller.facade.list_categories(enabled_only=True)
                        if c["name"] == "课程图书")
        cid = category["id"]
        item = seller.facade.save_draft("编译原理", "有少量笔记", "20.01", cid)
        gid = item["id"]
        seller.facade.submit_for_review(gid)
        self.assertEqual(first.facade.search(keyword="编译"), [])
        self.admin.facade.approve(gid)
        found = first.facade.search(keyword="编译", category_id=cid, price_max="20.01")
        self.assertEqual([(g["id"], g["price_cents"]) for g in found], [(gid, 2001)])

        r1 = first.facade.reserve(gid, request_id="first-order")
        self.assertEqual(first.facade.reserve(gid, request_id="first-order"), r1)
        r2 = second.facade.reserve(gid, request_id="next-order")
        self.assertEqual((r2["kind"], r2["position"]), ("waitlisted", 1))
        rid = r2["reservation_id"]
        with self.assertRaises(IllegalTransitionError):
            second.facade.contact_of(rid)
        first.facade.cancel_reservation(r1["reservation_id"])
        promoted = second.facade.my_reservations()[0]
        self.assertEqual((promoted["id"], promoted["status"], promoted["position"]),
                         (rid, ReservationStatus.WAITING_CONFIRM.value, None))
        self.assertEqual(second.facade.contact_of(rid)["phone"], owner.phone)
        self.assertEqual(seller.facade.contact_of(rid)["phone"], buyer.phone)
        with self.assertRaises(IllegalTransitionError):
            first.facade.contact_of(r1["reservation_id"])

        seller.facade.confirm_reservation(rid)
        second.facade.complete_reservation(rid)
        self.assertEqual(seller.facade.goods_detail(gid)["status"], GoodsStatus.COMPLETED.value)
        self.assertEqual(second.facade.my_reservations()[0]["status"],
                         ReservationStatus.COMPLETED.value)
        with self.assertRaises(IllegalTransitionError):
            second.facade.contact_of(rid)
        second.facade.review(rid, 5, "书况属实")
        self.assertEqual(seller.facade.my_profile()["credit_text"], "5.0")
        stat = next(row for row in self.admin.facade.stats() if row["category_id"] == cid)
        self.assertEqual((stat["published"], stat["completed_30d"]), (0, 1))
        logs = self.admin.facade.query_logs(action=LogAction.COMPLETE, operator_id=buyer.id)
        self.assertEqual([(row["target_id"], row["result"]) for row in logs], [(rid, "成功")])
        self.assertEqual(len(self.admin.facade.query_logs(action=LogAction.RESERVE)), 2)
