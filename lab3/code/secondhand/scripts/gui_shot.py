# -*- coding: utf-8 -*-
"""GUI 截图工具：按窗口渲染到 PNG，作为报告《运行结果》素材。

使用 Win32 PrintWindow API（见 win_capture.py），不依赖窗口在屏幕上的
可见位置。脚本会先造一套演示数据（注册卖家/买家、发布商品、发起预约、
留下待审核商品），保证截图与实验二界面稿同风格、同内容。

用法：python -m secondhand.scripts.gui_shot
输出：docs/gui-01-登录页.png ~ gui-06-统计与日志.png
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from PIL import Image

from secondhand.domain.enums import CodePurpose
from secondhand.service.context import AppContext
from secondhand.ui.gui import GoodsDetailDialog, SecondhandApp


def _snapshot(root, path: str) -> None:
    root.update_idletasks()
    root.update()
    try:
        from secondhand.scripts.win_capture import capture_window

        width = root.winfo_width()
        height = root.winfo_height()
        capture_window(root.winfo_id(), width, height, path)
    except Exception as exc:  # noqa: BLE001 - 截图失败不阻断主流程
        print(f"截图失败（{path}）：{exc}")


def _make_images(tmp_dir: Path) -> list[str]:
    """生成 3 张演示图片（纯色块），供商品编辑/详情展示。"""
    paths = []
    for index, color in enumerate(((255, 107, 53), (59, 130, 246), (46, 158, 91))):
        path = tmp_dir / f"demo_img_{index + 1}.png"
        Image.new("RGB", (240, 180), color).save(path)
        paths.append(str(path))
    return paths


def _register(ctx: AppContext, username: str, phone: str) -> None:
    code = ctx.facade.send_code(phone, CodePurpose.REGISTER)
    ctx.facade.register(username, "pass123456", phone, code)


def _seed_data(db_path: Path, images: list[str]) -> None:
    """造一套与实验二界面稿口径一致的演示数据。"""
    admin = AppContext(db_path, seed=True)
    admin.facade.login("admin", "admin123456")
    seller = AppContext(db_path, seed=False)
    buyer1 = AppContext(db_path, seed=False)
    buyer2 = AppContext(db_path, seed=False)
    _register(seller, "seller_wang", "13800000001")
    _register(buyer1, "buyer_li", "13900000001")
    _register(buyer2, "buyer_zhao", "13900000002")

    def publish(title: str, price: str, category_id: int, imgs: list[str]) -> int:
        goods = seller.facade.save_draft(
            title=title, description="校园面交，成色如图。", price=price,
            category_id=category_id, image_paths=imgs,
        )
        seller.facade.submit_for_review(goods["id"])
        admin.facade.approve(goods["id"])
        return goods["id"]

    publish("九成新《代码大全（第2版）》", "25.50", 2, images[:2])
    goods2 = publish("罗技无线鼠标 M220", "19.90", 1, images[2:])
    publish("宿舍折叠小桌", "35.00", 3, [])
    # 买家一预约 → 已预约；买家二加入候补 → 顺位 1
    buyer1.facade.reserve(goods2, extra_contact="QQ 1234567")
    buyer2.facade.reserve(goods2)
    # 留下一件待审核商品给审核台
    pending = seller.facade.save_draft(
        title="八成新吉他（含琴包）", description="仅校内自提。", price="180.00",
        category_id=3, image_paths=[],
    )
    seller.facade.submit_for_review(pending["id"])
    for ctx in (admin, seller, buyer1, buyer2):
        ctx.close()


def main() -> None:
    """生成登录页、买家端、管理员端共 6 张截图。"""
    import tkinter as tk

    out_dir = Path(__file__).resolve().parents[3] / "docs"
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp_dir = Path(tempfile.mkdtemp(prefix="secondhand_shot_"))
    images = _make_images(tmp_dir)
    db_path = tmp_dir / "shot.db"
    _seed_data(db_path, images)

    app = AppContext(db_path, seed=False)
    root = tk.Tk()
    gui = SecondhandApp(root, app)
    _snapshot(root, str(out_dir / "gui-01-登录页.png"))

    # 买家界面
    buyer = AppContext(db_path, seed=False)
    buyer.facade.login("buyer_li", "pass123456")
    gui = SecondhandApp(root, buyer)
    gui._show_main()
    gui._refresh_market()
    _snapshot(root, str(out_dir / "gui-02-买家-浏览商品.png"))
    gui.notebook.select(gui.tabs["reservations"])
    gui._refresh_my_reservations()
    _snapshot(root, str(out_dir / "gui-03-买家-我的预约.png"))
    dialog = GoodsDetailDialog(root, gui, buyer.facade.goods_detail(2))
    _snapshot(dialog.window, str(out_dir / "gui-04-商品详情.png"))

    # 管理员界面
    admin = AppContext(db_path, seed=False)
    admin.facade.login("admin", "admin123456")
    gui = SecondhandApp(root, admin)
    gui._show_main()
    gui.notebook.select(gui.tabs["audit"])
    gui._refresh_audit()
    _snapshot(root, str(out_dir / "gui-05-管理员-审核台.png"))
    gui.notebook.select(gui.tabs["stats"])
    gui._refresh_stats()
    _snapshot(root, str(out_dir / "gui-06-统计与日志.png"))

    root.destroy()
    app.close()
    buyer.close()
    admin.close()
    print("截图完成 →", out_dir)


if __name__ == "__main__":
    main()
