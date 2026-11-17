# 实验三：软件实现与构建

本目录是实验三的代码交付物（实验报告单独提交 cslab-cms，不入库）。

| 子目录 | 内容 |
|---|---|
| `code/` | Python 3 标准库实现：领域/仓储/服务/接口/界面五层 + 93 个单元测试用例。运行方法、UML→代码映射、与实验二设计的不一致说明见 [`code/README.md`](code/README.md) |

> 实现依据的 11 张 UML 图在实验二已提交，见 [`lab2/UML/`](../lab2/UML)，本目录不重复存放；
> 任务书要求的提交包（`实验3_学号_姓名.zip`）中仍会附带 `UML/` 目录（打包时从实验二复制）。

关键数字：源码 36 个文件 / 5405 行（不含空行注释 4618 行，远超任务书 1500 行要求）；
测试 11 个文件 / 93 个用例全部通过；pylint 风格检查 9.97/10；REQ-018 性能自测 100/100 次
在 1 秒内返回（平均 2.3 ms）。

```powershell
cd code
python main.py --mode gui     # 桌面图形界面
python main.py --mode cli     # 命令行界面
python main.py --mode demo    # 一键演示完整业务流转
python -m unittest discover -s tests -t .   # 单元测试
```
