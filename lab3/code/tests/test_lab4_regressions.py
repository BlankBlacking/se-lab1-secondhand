"""实验四：用真实 SQLite 会话回归价格、草稿原子性和评价类型。"""

import sqlite3
from pathlib import Path
from unittest.mock import patch

from secondhand.domain.errors import ValidationError
from tests.helpers import SecondhandTestCase, publish_goods, register


class DraftRegressionTest(SecondhandTestCase):
    """通过门面触发业务请求，从其他连接核对已提交状态。"""

    def setUp(self):
        super().setUp()
        self.seller = self.world.new_context()
        register(self.seller, "draft_lab4", "13800094001")

    def test_negative_fraction_cannot_replace_existing_price(self):
        draft = self.seller.facade.save_draft("旧标题", "", "9.90", 1)
        with self.assertRaises(ValidationError):
            self.seller.facade.save_draft("新标题", "", "-0.50", 1, goods_id=draft["id"])
        self.assertEqual(self.seller.facade.goods_detail(draft["id"]), draft)

    def test_huge_price_becomes_validation_error_on_write_and_search(self):
        too_large = "92233720368547758.08"
        with self.assertRaises(ValidationError):
            self.seller.facade.save_draft("电脑", "", too_large, 1)
        with self.assertRaises(ValidationError):
            self.seller.facade.search(price_max=too_large)
        self.assertEqual(self.seller.facade.my_goods(), [])

    def test_max_price_is_storable_and_searchable(self):
        largest = "92233720368547758.07"
        goods_id = publish_goods(self.seller, self.admin, price=largest)
        result = self.admin.facade.search(price_min=largest, price_max=largest)
        self.assertEqual([(row["id"], row["price_text"]) for row in result],
                         [(goods_id, largest)])

    def _image(self, name):
        path = Path(self.world.tmp.name) / name
        path.write_bytes(b"image placeholder")  # 此处只测试元数据写入
        return str(path)

    def test_new_draft_rolls_back_when_image_insert_fails(self):
        with patch.object(self.seller.image_repo, "add",
                          side_effect=sqlite3.OperationalError("写入中断")):
            with self.assertRaises(sqlite3.OperationalError):
                self.seller.facade.save_draft("新建", "", "1", 1, [self._image("new.png")])
        seller_id = self.seller.facade.current_user.id
        self.assertEqual(self.admin.goods_repo.list_by_seller(seller_id), [])

    def test_replacing_images_is_atomic_even_after_first_insert(self):
        old = self.seller.facade.save_draft("旧标题", "", "9", 1, [self._image("old.png")])
        goods_id = old["id"]
        before = self.admin.image_repo.list_by_goods(goods_id)
        # 只让第二次写入失败，检验第一张新图、旧图、标题、价格是否一起回滚。
        self.seller.db.execute(
            "CREATE TEMP TRIGGER fail_second BEFORE INSERT ON goods_image "
            "WHEN NEW.sort_no = 2 BEGIN SELECT RAISE(ABORT, '写入中断'); END"
        )
        with self.assertRaisesRegex(sqlite3.IntegrityError, "写入中断"):
            self.seller.facade.save_draft(
                "新标题", "改价", "99", 2,
                [self._image("first.png"), self._image("second.png")], goods_id
            )
        self.assertEqual(self.admin.image_repo.list_by_goods(goods_id), before)
        self.assertEqual(self.seller.facade.goods_detail(goods_id), old)
        # 回滚结束后，同一连接还能发起下一次写入。
        updated = self.seller.facade.save_draft("重试", "", "2", 1, goods_id=goods_id)
        self.assertEqual(updated["title"], "重试")


class ReviewRegressionTest(SecondhandTestCase):
    """REQ-025：评分必须是整数，不能依赖 Python 的跨类型相等。"""

    def test_invalid_types_do_not_consume_review_opportunity(self):
        seller = self.world.new_context()
        buyer = self.world.new_context()
        register(seller, "rating_lab4", "13800094002")
        register(buyer, "buyer_lab4", "13800094003")
        key = buyer.facade.reserve(publish_goods(seller, self.admin))["reservation_id"]
        seller.facade.confirm_reservation(key)
        buyer.facade.complete_reservation(key)
        for score in (True, 5.0, "3", None):
            with self.assertRaises(ValidationError):
                buyer.facade.review(key, score)
            self.assertFalse(buyer.facade.has_reviewed(key))
        buyer.facade.review(key, 5)
        self.assertEqual(buyer.facade.credit_text(seller.facade.current_user.id), "5.0")
