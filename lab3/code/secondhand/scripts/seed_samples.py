"""将课程演示样例写入独立的 SQLite 数据库。"""
from __future__ import annotations
import argparse
import json
from datetime import datetime
from pathlib import Path
from secondhand.service.context import AppContext
from secondhand.service.goods_service import _image_entry
from secondhand.service.password import hash_password
_CODE_DIR = Path(__file__).resolve().parents[2]
_SAMPLE_DIR = _CODE_DIR / "demo_data"
_SAMPLE_PASSWORD = "CampusDemo2026"
def _populate(app: AppContext, records: dict) -> None:
    with app.db.immediate():
        users = {}
        categories = {category.name: category.id for category in app.category_repo.list_all()}
        for index, account in enumerate(records["users"], start=1):
            password_hash, salt = hash_password(_SAMPLE_PASSWORD)
            name = account["username"]
            users[name] = app.user_repo.create(
                name, password_hash, salt, f"100000009{index:02d}",
                datetime.fromisoformat(account["created_at"]),
            )
        for item in records["goods"]:
            app.db.execute(
                "INSERT INTO goods (id, seller_id, category_id, title, description, price_cents,"
                " status, reject_reason, violation_reason, published_at, completed_at,"
                " created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (item["id"], users[item["seller"]], categories[item["category"]], item["title"],
                 item["description"], item["price_cents"], item["status"], item["reject_reason"],
                 item["violation_reason"], item["published_at"], item["completed_at"],
                 item["created_at"], item["updated_at"]),
            )
            image_path = _SAMPLE_DIR / "images" / item["image"]
            url, size, content_type = _image_entry(str(image_path))
            app.image_repo.add(item["id"], url, size, content_type, sort_no=1)
        for order in records["reservations"]:
            app.db.execute(
                "INSERT INTO reservation (id, goods_id, buyer_id, status, position, request_id,"
                " created_at, confirmed_at, completed_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (order["id"], order["goods_id"], users[order["buyer"]], order["status"],
                 order["position"], f"sample-snapshot-{order['id']}", order["created_at"],
                 order["confirmed_at"], order["completed_at"]),
            )
        for review in records["reviews"]:
            app.db.execute(
                "INSERT INTO review (reservation_id, reviewer_id, reviewee_id, score, comment,"
                " created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (review["reservation_id"], users[review["reviewer"]], users[review["reviewee"]],
                 review["score"], review["comment"], review["created_at"]),
            )
def main() -> None:
    """生成模拟数据和配图所用的数据库。"""
    parser = argparse.ArgumentParser(description="生成校园二手交易演示数据库")
    parser.add_argument("--db", type=Path, default=_CODE_DIR / "data" / "demo.db")
    destination = parser.parse_args().db.resolve()
    records = json.loads((_SAMPLE_DIR / "records.json").read_text(encoding="utf-8"))
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        destination.touch(exist_ok=False)
    except FileExistsError:
        parser.error(f"数据库已存在，请为 --db 指定新路径：{destination}")
    try:
        app = AppContext(destination, seed=True)
        try:
            _populate(app, records)
        finally:
            app.close()
    except BaseException:
        destination.unlink(missing_ok=True)
        raise
    print(f"已创建演示数据库：{destination}")
if __name__ == "__main__":
    main()
