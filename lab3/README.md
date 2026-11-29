# 实验三：软件实现与构建

本目录是实验三的代码交付物（实验报告单独提交 cslab-cms，不入库）。

| 子目录 | 内容 |
|---|---|
| `code/` | Python 3 实现，包含领域、仓储、服务、接口、界面和单元测试。运行方法、UML 与代码映射、实现差异见 [`code/README.md`](code/README.md) |

> 实现依据的 11 张 UML 图在实验二已提交，见 [`lab2/UML/`](../lab2/UML)，本目录不重复存放；
> 任务书要求的提交包（`实验3_学号_姓名.zip`）中仍会附带 `UML/` 目录（打包时从实验二复制）。

```powershell
cd code
python main.py --mode gui     # 桌面图形界面
python main.py --mode cli     # 命令行界面
python main.py --mode demo    # 一键演示完整业务流转
python -m unittest discover -s tests -t .   # 单元测试
```
