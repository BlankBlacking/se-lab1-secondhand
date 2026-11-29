# 校园二手交易系统 · 实验三 软件实现与构建

> 课程：软件工程（实验三）　学号/姓名：241220143 / 王彦君
> 本目录是实验三提交包 `实验3_241220143_王彦君` 中的 `code/`，与实验一共用 GitHub 仓库
> [BlankBlacking/se-lab1-secondhand](https://github.com/BlankBlacking/se-lab1-secondhand)（本目录内容同步到仓库 `lab3/`）。

## 0. 一句话说明

把实验二的 11 张 UML 设计图实现为 **Python 3 标准库**的可运行软件：领域层（实体/枚举/状态机）、
仓储层（SQLite）、服务层（业务规则与事务）、接口层（ApplicationFacade 角色拦截）、
界面层（tkinter 桌面 GUI + 命令行 CLI）。核心功能仅使用标准库。安装 Pillow 后，桌面界面也可以预览 JPEG 商品图片。

## 1. 技术选型：为什么是 Python 标准库（与实验二设计的不一致说明）

实验二设计推荐 Spring Boot 3 + MySQL 8 + Vue 3。实验三任务书允许实现与设计不一致，本实现选择了
**Python 3 + SQLite + tkinter（全部标准库）**，理由与等价替换如下：

| 实验二设计 | 实验三实现 | 等价性说明 |
|---|---|---|
| Java 17 + Spring Boot 3 | Python 3.10+ 标准库 | 任务书允许选择 Python；无第三方依赖保证在任何机器上可直接运行 |
| MyBatis-Plus mapper 层 | `repository/`（SQL + 唯一索引落库） | 分层职责一致：仓储层只做数据访问，不写业务规则 |
| MySQL 8 生成列 `active_flag` + `UNIQUE(goods_id, active_flag)` | SQLite **部分唯一索引** `UNIQUE(goods_id) WHERE status IN ('待确认','已确认')` | 语义完全等价，都是“同一商品最多一条有效预约”的数据库兜底（REQ-012） |
| `SELECT ... FOR UPDATE` 行锁 | `BEGIN IMMEDIATE` 写事务 | SQLite 同一时刻只有一个写事务：进入事务即取得写锁，事务内“先读后判再写”等价于先锁后判（REQ-012/020） |
| `REQUIRES_NEW` 独立日志事务 | 业务失败回滚后，在自动提交模式下补记失败日志 | 业务回滚日志仍留痕（REQ-017） |
| 前端 Vue 3 H5 + 管理端 Web | tkinter 桌面应用 + 命令行 CLI | 任务书建议写桌面应用（便于实验四的测试分析）；GUI 与 CLI 共用同一 facade，角色拦截一致 |
| REST Controller + 角色拦截器 | `controller/facade.py` 会话 + 角色拦截 | “普通用户不能审核/查全站日志/看他人草稿”等 REQ-002 约束集中在此层 |

另有两处小的设计修正（README 必须如实说明，实验报告第二章也要写）：

1. **候补统一建模为预约的“候补中”状态**：类图把 WaitlistEntry 画成独立实体，实现时并入
   reservation 表（status=候补中，position=顺位），与预约状态图（图 2.4b 的 7 个状态）完全一致，
   递补即“候补中 → 待卖家确认”的状态转换，顺位压缩在同一个事务里完成（REQ-030）。
2. **价格以“分”为单位的整数存储**：等价于设计中的 `DECIMAL(10,2)`，输入层校验“>0 且最多两位小数”，
   避免浮点误差（REQ-014）。
3. **卖方另填联系方式**：类图只有 `Reservation.extraContact`（预约方），实现增加
   `seller_extra_contact`，卖家在确认预约时可另填，双方按 REQ-024 互相可见。

## 2. 目录结构（对应实验二包图 2.2 的分层约定）

```
code/
├── main.py                    # 入口：python main.py [--mode gui|cli|demo] [--db 路径]
├── requirements.txt           # 仅标准库，无第三方运行时依赖
├── .pylintrc                  # 代码风格检查配置（pylint）
├── secondhand/
│   ├── domain/                # 领域层：实体、枚举、状态机、领域异常（不依赖数据库）
│   │   ├── enums.py           #   商品7态/预约7态/角色/日志动作/验证码用途
│   │   ├── entities.py        #   9 个实体（对应类图 2.3a）+ 查询条件对象
│   │   ├── state_machine.py   #   GoodsStateMachine / ReservationStateMachine（转移表）
│   │   └── errors.py          #   领域异常层次
│   ├── repository/            # 仓储层（对应 mapper）：SQLite 表结构 + 唯一索引
│   │   ├── database.py        #   连接、BEGIN IMMEDIATE 事务、建表 DDL（含部分唯一索引）
│   │   ├── user_repo.py / category_repo.py / goods_repo.py / reservation_repo.py
│   │   └── aux_repos.py       #   评价/日志/验证码/幂等
│   ├── service/               # 服务层（事务边界在此层，对应类图 2.3b）
│   │   ├── auth_service.py    #   注册/登录锁定/短信验证/改手机号/注销
│   │   ├── goods_service.py   #   草稿→提交→审核→发布→下架/违规下架/修改重审/调整分类
│   │   ├── reservation_service.py  # 预约/取消/拒绝/确认/完成/候补递补/幂等
│   │   ├── contact_service.py #   联系方式可见性实时判定
│   │   ├── review_service.py  #   互评与综合评分
│   │   ├── search_service.py  #   组合查询 + 分类统计
│   │   ├── category_service.py / log_service.py / sms_service.py / idempotency_service.py
│   │   ├── password.py        #   PBKDF2 单向摘要
│   │   └── context.py         #   依赖装配（AppContext）
│   ├── controller/
│   │   └── facade.py          # 接口层：会话 + 角色拦截 + 视图映射
│   ├── ui/
│   │   ├── gui.py             # tkinter 桌面界面（登录/浏览/预约/审核/统计…）
│   │   └── console.py         # 命令行界面
│   └── scripts/
│       ├── demo.py            # 一键演示：完整业务流转（12 个 STEP）
│       └── perf_check.py      # REQ-018 性能自测：1 万条商品 + 100 次查询
└── tests/                     # unittest 单元测试，覆盖主要业务规则
```

## 3. 运行方法（Python 3.10+）

```powershell
cd code

# 1) 编译检查（Python 为字节码编译，py_compile/compileall 等价于“编译通过”）
python -m compileall -q secondhand main.py tests

# 2) 运行图形界面（桌面应用）
python main.py --mode gui

# 3) 运行命令行界面（无图形环境）
python main.py --mode cli

# 4) 一键演示：完整业务流转 + 每个步骤对应的 REQ 编号（运行结果素材）
python main.py --mode demo

# 5) 运行全部单元测试
python -m unittest discover -s tests -t . -v

# 6) 代码风格检查（pylint，需先 pip install pylint；本项目得分 9.97/10）
python -m pylint secondhand main.py --rcfile=.pylintrc

# 7) REQ-018 性能自测（1 万条商品 + 100 次关键词+分类查询）
python -m secondhand.scripts.perf_check
```

预置账号：管理员 `admin / admin123456`（不可通过注册页面获得）；普通用户请在界面注册
（Mock 短信网关会把验证码直接显示在界面/控制台上）。

在当前 Debian 云镜像中，图形模式使用带 Xft 字体支持的系统 Python，即
`/usr/bin/python3 main.py --mode gui`。桌面模式需要有效的 X11 显示，无图形会话时可使用 CLI。
如需预览 JPEG，可在运行 GUI 的 Python 环境安装 Pillow。

### 桌面操作

1. 访客可在商品市场搜索已发布商品并打开详情。通过详情登录后会返回该商品，可直接进入预约确认。
2. 登录买家通过「可加入候补」筛选找到已预约商品。提交成功后，「我的预约」会选中对应记录。
3. 卖家在「我的商品」填写商品信息，可以保存草稿或提交审核。管理员在「审核台」检查详情后处理。
4. 卖家在「收到的预约」确认、拒绝或取消预约。递补后，新的有效预约可查看双方联系方式。
5. 买家确认交易完成后，双方可从各自的预约页评价。管理员可按类型、操作者和日期范围查询日志。

## 3.2 查看模拟商品与交易

在 `code/` 目录中运行以下命令。脚本从 `demo_data/` 导入 8 个模拟账号、24 件带模拟配图的商品、14 条预约和 4 条评价，生成独立的演示数据库。

```powershell
python -m secondhand.scripts.seed_samples
python main.py --db data/demo.db
```

以 `demo_lin` 登录可查看买卖双方的预约记录。模拟用户共用密码 `CampusDemo2026`。管理员可用预置账号进入审核台。若数据库已存在，可以用 `--db` 指定一个新文件。复制或移动项目后，在新位置重新生成演示数据库，以便关联当地的图片路径。

## 4. 需求覆盖与测试口径

- 单元测试按实验一 35 条需求的**验收方法**逐条编写（`tests/test_*.py`），
  其中状态机测试直接对着 REQ-005 / REQ-030 的转换表穷举全部合法与非法转换。
- 并发测试（`tests/test_concurrency.py`）用两个线程 + 两个数据库连接同时预约同一商品，
  验证“恰好一条有效预约”与“同一 requestId 并发重放拿到同一结果快照”（REQ-012/013）。
- `perf_check.py` 按 REQ-018 口径导入 1 万条商品、连续 100 次关键词+分类查询，
  实测 **100/100 次在 1 秒内返回（平均 2.3 ms）**。
- 失败路径同样有测试：越权、非法状态转换、重复提交、候补重复加入、驳回缺原因等全部有断言。

## 5. 与实验二 UML 图的对应关系（报告第 1 章素材）

| UML 图 | 实现位置 |
|---|---|
| 类图 2.3a 领域实体 | `domain/entities.py` + `repository/database.py`（9 张表 + 唯一索引） |
| 类图 2.3b 服务与状态机 | `service/*.py` + `domain/state_machine.py` |
| 状态图 2.4a/2.4b | `GoodsStateMachine` / `ReservationStateMachine` 转移表 |
| 时序图 2.7a 预约与并发 | `ReservationService.reserve`（幂等→校验→写预约→改商品→记日志，单事务） |
| 时序图 2.7b 取消与递补 | `ReservationService._invalidate`（预约失效→递补/释放商品，单事务） |
| 组件图 7 模块 | service 层按模块拆分：M1 账号 / M2 商品审核 / M3 分类 / M4 查询统计 / M5 预约候补 / M6 评价 / M7 日志幂等 |
| 包图 2.2 分层 | `domain / repository / service / controller / ui` 目录一一对应 |
