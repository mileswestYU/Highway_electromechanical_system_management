# 高速公路机电设备信息管理系统 · 数据处理与程序文件说明

**交通软件设计综合实验 · 项目四 · 第二版**  
本篇从代码角度说明数据在界面、Python 业务处理、网络连接与存储之间如何流转，重点是 [algorithm 目录](../../algorithm/) 下每个文件承担的工作。页面构成见 [前端说明](frontend.md)，PostgreSQL 建库与部署见 [后端说明](backend.md)，操作步骤见 [功能手册](function.md)。

**快速定位**　[数据路径](#paths) · [文件职责](#modules) · [数据字典](#model) · [命令和报文](#messages) · [同步与冲突](#sync) · [查询与统计](#rules) · [异常处理](#errors) · [测试与扩展](#tests)

<a id="paths"></a>
## 1. 先判断正在运行哪条数据路径

系统采用设备主表和养护明细表的一对多结构。每台设备可以有多条养护记录，一条养护记录只属于一台设备。第二版保留本地业务服务，同时加入远程账号、共享数据、版本同步与日志。

**理解源码的关键**　默认网页远程模式直接把服务端快照转换为页面数据。原生远程窗口会把快照写入内存 SQLite，再复用本地查询方法。只有本地模式日常读写项目目录中的 `data\traffic.db`。排查“数据库和页面数量不同”时，首先确认启动方式。

| 模式 | 写入路径 | 查询、筛选和呈现 | 持久化位置 |
| --- | --- | --- | --- |
| 默认远程网页 | Drawer → Bridge → Worker → RemoteService → 网关 → FastAPI | Worker 将快照交给 Vue，浏览、筛选和图表主要在页面完成 | PostgreSQL |
| 本地网页 | Drawer → Bridge → WebWindow.perform → Service → Database | WebWindow.refresh 读取 SQLite，页面对数组再处理 | `data\traffic.db` |
| 远程原生 | Editor → RemoteService.write → 网关 → FastAPI | apply_snapshot 更新内存库，原生窗口通过 Service 查询 | PostgreSQL，内存库仅供本次运行 |
| 本地原生 | Editor → Service → Database | 原生窗口调用 search、history、totals 等方法 | `data\traffic.db` |

`RemoteService` 继承 `Service` 并初始化内存数据库。默认网页模式虽然也创建该对象，但正常的远程快照由 `Worker.snapshot` 直接整理后发布。不要在磁盘 SQLite 中查找远程用户和最新共享台账。远程掉线时系统也不会将本地文件自动并入服务器。

<a id="modules"></a>
## 2. Python 文件逐项说明

### 2.1 [main.py](../../algorithm/main.py)　应用入口与资源生命周期

- `main()` 创建 QApplication，配置 Fusion 样式，根据 `--local` 选择本地或远程服务，根据 `--classic` 选择原生或网页窗口。
- 网页入口缺失时报告构建问题。远程原生模式通过 `sign_in()` 登录后再打开主窗口。默认远程网页模式由网页显示登录页。
- 本地模式创建 `Database()` 和 `Service(db)`。数据库无法打开时显示原因。事件循环结束后通过 `finally` 关闭服务或连接。
- 该文件决定使用哪套对象。若在错误的窗口或错误的数据目录看到结果，应从启动参数和运行的 EXE 位置查起。

### 2.2 [window.py](../../algorithm/window.py)　桌面窗口和消息分发

| 类或方法 | 输入和处理 | 输出或副作用 |
| --- | --- | --- |
| `LocalPage.acceptNavigationRequest` | 检查 URL 是否指向指定本地入口 | 限制主页面导航 |
| `Bridge.ready` | 页面已完成信号订阅 | 结束启动等待，发送初始快照和连接状态 |
| `Bridge.submit` | 命令名、JSON 字符串 | 通过 Qt 事件循环延后调用 perform |
| `Bridge.sync` | 手动同步请求 | 远程排队检查，本地重新读取 |
| `WebWindow.perform` | 按模式区分请求 | 远程转给 Worker，本地执行 demo、edit 或 delete |
| `WebWindow.enqueue` | 命令、载荷、当前待处理数 | 请求排队，有待处理任务时跳过重复 poll 或 sync |
| `WebWindow.finished` | 工作线程的结果字典 | 分发 report、snapshot、status、completed 和 reply |
| `WebWindow.refresh` | 当前服务数据库中的设备和养护 | 生成初始或本地页面数据，递增窗口本地版本 |
| `WebWindow.fallback / stop` | 渲染失败或应用退出 | 停定时器、通知工作线程关闭、等待退出，必要时进入原生界面 |

界面线程负责分发和显示。远程网页窗口为工作线程单独创建服务实例，防止跨线程操作同一个 QProcess 或 SQLite 连接。远程登录后启用约 5 秒的同步定时器，失去会话时停止。

### 2.3 [worker.py](../../algorithm/worker.py)　后台请求与结果整理

`Worker` 是移动到 QThread 中的 QObject。`run()` 在第一次收到任务时创建自己的 RemoteService，在该线程内完成连接与读写。单个工作线程按顺序消费命令，避免同一个 SSH 输入输出流上的请求与应答错位。

| 方法 | 处理职责 |
| --- | --- |
| `request(method, path, body, version)` | 成对调用 send 与 receive，返回网关响应的业务数据 |
| `execute(cmd, fields, result)` | 区分认证、报表查询、账号修改、设备养护写入和同步，必要时续期 |
| `snapshot(result)` | 携带已知版本，整理时间与排序，决定需要向页面发布哪些字段 |
| `run(cmd, payload)` | 反序列化 JSON、管理错误、清理失效会话，最后发出 done 信号 |
| `stop()` | 在所属线程关闭服务、释放临时资源并退出线程 |

登录成功后必须再取到首份快照。若首份快照失败，客户端清除本次本地会话状态，避免在无数据或错误身份下进入工作区。对已确认保存但后续读取失败的场景，保留写入成功信息，另行提示同步未完成。

### 2.4 [remote.py](../../algorithm/remote.py)　连接、会话和原生远程适配

1. **初始化**　`RemoteService.__init__` 建立内存数据库、QProcess 和临时目录，保存当前会话、用户、下一次续期时间等状态。
2. **准备连接**　`prepare_key()` 从 `data\remote` 读取本机授权文件，生成运行期间使用的临时副本并设置访问权限。`send()` 在需要时启动 OpenSSH，使用已知主机记录校验服务端。
3. **发送与接收**　每条请求编码为一行 JSON。单条请求最多 1,048,576 字节，含换行与序列化开销。进程启动等待约 2 秒，SSH 连接参数为 6 秒，发送后的应答等待约 10 秒。这些计时分属不同环节。
4. **账号处理**　`account()` 处理 health、register、login、refresh 和 logout。登录和续期成功后更新会话，并把下一次续期检查设在约 20 分钟后。退出时清理本地会话。`receive()` 收到已登录会话的 401 会触发 `clear_session()`。
5. **原生同步**　`attach()` 把服务连到原生窗口。定时器约每 200 毫秒检查一次状态，`next_poll` 控制正常请求间隔约 5 秒。`pending` 代表等待中的请求，避免把检查频率误认为网络请求频率。
6. **原生缓存**　`apply_snapshot()` 在事务中先清除养护、再清除设备，之后先插入设备、再插入养护。按 `(owner, id)` 保存行版本，使同号的设备和养护记录可区分。
7. **原生写入**　`write()` 根据 owner 和 row_id 选择路径与方法，提交前取得缓存中的版本。`save_equipment()`、`save_history()`、`remove()` 复用它。`close()` 停止轮询、关闭进程、清理临时目录和内存连接。

### 2.5 [services.py](../../algorithm/services.py)　本地业务规则

| 函数或方法 | 数据处理 | 典型失败 |
| --- | --- | --- |
| `clean(data, fields, required)` | 只提取指定字段，去除首尾空白，检查字段序列前 required 项 | 必填内容为空 |
| `date_text(value, fmt)` | 用 datetime 校验并生成统一日期或精确到秒的时间 | 日期不存在或格式错误 |
| `save_equipment(data, row_id)` | 校验前六项，编号大写，检查系统类别及投运日期，事务内写库 | 编号重复、非法系统 |
| `save_history(eid, data, row_id)` | 检查设备、前三项和时间，关联所属设备写库 | 未选择设备、设备不存在 |
| `remove(row_id, owner)` | 删除设备或指定设备下的养护记录 | 设备仍有关联历史 |
| `search / history` | 规范化查询条件并交给 Database | 排序字段不允许、记录已变更 |
| `options / totals` | 读取分类选项，汇总选定高速的设备数 | 未选高速时 totals 返回空集合 |
| `demo()` | 仅对空设备库批量加载 5 台设备和 2 条养护示例 | 非空设备库拒绝重复加载 |

本地服务依赖 `E_FIELDS`、`M_FIELDS` 的顺序。调整字段顺序时要同步检查必填段长度。远程网页写入采用 FastAPI 数据模型校验，单独修改本文件不会自动改变服务器规则。

### 2.6 [database.py](../../algorithm/database.py)　SQLite 数据访问

`ROOT` 在源码运行时指向项目根目录，打包运行时指向 EXE 所在目录。`DB_PATH` 由此得到 `data\traffic.db`，避免把持久化文件写入单文件程序的临时解压目录。传入 `:memory:` 时只创建内存库。

- `Database.__init__` 创建连接，使用 sqlite3.Row 按字段名读值，启用外键，按需创建两张表和两个组合索引。
- `equipment()` 组合编号、名称、高速和类型条件。查询值通过参数绑定，排序列只允许 equipment_no 或 name。
- `history()` 按设备 ID 过滤，再按时间和记录 ID 同方向排序。`choices()` 只允许从高速或类型字段提取去重列表。
- `totals()` 对选定高速分组计数；指定类型时直接计算该组合的数量，缺少匹配记录也能返回 0。
- `save()` 根据 owner 选择表，根据 row_id 判断插入或更新。新增返回自增主键，更新返回原主键。`delete()` 和更新操作检查影响行数，养护操作还必须匹配 equipment_id。

索引 `idx_group(highway, equipment_type)` 面向按高速和类型统计，`idx_time(equipment_id, maintained_at)` 面向单台设备历史查询。它们服务于 SQLite 查询，网页对内存数组的筛选不会调用这些索引。

### 2.7 [login.py](../../algorithm/login.py) 与 [ui.py](../../algorithm/ui.py)　原生兼容入口

`login.py` 的 `sign_in()` 构造原生对话框。`mode()` 切换登录和注册字段，`submit()` 检查重复密码后调用账号服务。登录成功才接受对话框，取消可结束启动。

`ui.py` 中 `Window` 组织四个业务页；`RecordTable` 将记录映射到表格；`Editor` 采集设备或养护字段并调用服务；`Distribution` 绘制分布并处理道路点击；`BridgeBanner` 绘制横幅。`reload_equipment`、`reload_history`、`stats`、`drill` 分别对应列表刷新、养护读取、分组和统计明细联动。原生窗口与远程接口共享权限规则，但控件布局和网页端不同。

### 2.8 测试、依赖与跨目录文件

| 文件 | 在系统中的作用 |
| --- | --- |
| [requirements.txt](../../algorithm/requirements.txt) | 桌面依赖范围 PySide6 大于等于 6.6 且低于 7。sqlite3 随 Python 提供，打包工具另装 |
| [test_app.py](../../algorithm/test_app.py) | 使用测试数据验证本地业务、持久化、查询、统计及原生窗口行为 |
| [test_worker.py](../../algorithm/test_worker.py) | 用模拟服务验证版本检查、并发冲突、断线和会话失效 |
| [store.ts](../../algorithm/frontend/src/store.ts) | 网页与 Python 消息边界，组织共享状态和行版本 |
| [Records.vue](../../algorithm/frontend/src/Records.vue)、[Chart.vue](../../algorithm/frontend/src/Chart.vue) | 完成网页查询、排序、分组、图表计算和明细跳转 |
| [gateway.py](../../algorithm/backend/gateway.py) | 受限 SSH 命令，检查允许的路径和方法，转换请求头及日志查询参数 |
| [api.py](../../algorithm/backend/api.py) | 设备与养护数据模型、快照、读写事务和版本检查 |
| [auth.py](../../algorithm/backend/auth.py)、[auth.sql](../../algorithm/backend/auth.sql) | 账号和会话结构、注册、登录、续期、退出及请求身份确认 |
| [management.py](../../algorithm/backend/management.py)、[management.sql](../../algorithm/backend/management.sql) | 用户维护、个人中心、日志查询，以及日志表、同步版本表和触发器 |
| [migrate.py](../../algorithm/backend/migrate.py) | 初次导入 SQLite 设备及养护数据或执行一致性验证 |
| [服务端依赖](../../algorithm/backend/requirements.txt)、[traffic-api.service](../../algorithm/backend/traffic-api.service) | 服务器 Python 依赖及后台服务启动配置 |

<a id="model"></a>
## 3. 数据字典与约束

### 3.1 设备表 EquipmentInfo

| 字段 | 界面含义 | 规则及用途 |
| --- | --- | --- |
| `id` | 内部设备 ID | 系统生成，关联养护，编辑编号时保持不变 |
| `equipment_no` | 设备编号 | 必填，去首尾空白并转大写，唯一 |
| `name` | 设备名称 | 必填，支持同名设备和包含查询 |
| `highway` | 所属高速 | 必填，统计分组键之一 |
| `system_category` | 所属系统 | 必填，监控、通信、收费三选一 |
| `equipment_type` | 设备类型 | 必填，与高速共同决定统计分组 |
| `location` | 安装位置 | 必填，可写桩号、方向、站点、车道 |
| `model`、`manufacturer` | 规格型号、生产厂家 | 可选 |
| `commissioned_on` | 投运日期 | 可选，采用年月日。远程空日期转为空值 |
| `status` | 运行状态 | 默认在用，常用值还有维修中、停用、报废 |
| `remarks` | 备注 | 可选，补充设备说明 |

### 3.2 养护表 MaintainInfo

| 字段 | 界面含义 | 规则及用途 |
| --- | --- | --- |
| `id` | 养护记录 ID | 系统生成，用于区分同一时间的记录 |
| `equipment_id` | 所属设备 | 外键指向 EquipmentInfo.id；有历史的设备不能直接删除 |
| `maintained_at` | 养护时间 | 必填，本地时间，精确到秒 |
| `kind` | 养护类别 | 必填，可填巡检、保养、维修、更换等 |
| `content` | 养护内容 | 必填，记录实际工作 |
| `operator` | 负责人 | 可选，业务负责人可以与录入账号不同 |
| `result` | 处理结果 | 可选，记录完工结果或仍待处理事项 |

设备编号用于业务识别，内部 ID 用于数据库关联，行版本用于并发控制。三者解决不同问题。账号日志的 actor 指登录操作人，不能直接用养护表中的 operator 替代。

### 3.3 远程附加数据

| 结构 | 保存内容 | 与客户端的关系 |
| --- | --- | --- |
| UserInfo | 用户名、姓名、部门、邮箱、角色、状态等 | 当前用户摘要驱动菜单和个人中心 |
| UserSession | 会话 ID、用户和到期时间 | 停用或改密会使已有会话失效 |
| OperationLog | 操作人、类别、目标、说明与时间 | 管理员按条件分页查看 |
| SyncRevision | 两张业务表共用的快照版本 | 远程轮询决定是否重发设备及养护数组 |

快照中的 `version` 是服务器查询时附带的行版本标识，当前实现取 PostgreSQL 的 `xmin` 文本。客户端只保存和回传该值，不把它当作业务编号或永久修改次数。

<a id="messages"></a>
## 4. 命令映射与一次完整写入

### 4.1 桌面命令对照

| 页面或内部命令 | 远程请求 | 返回后如何处理 |
| --- | --- | --- |
| `health` | GET /health | 登录页显示连接结果 |
| `register`、`login`、`logout` | POST /auth/register、/auth/login、/auth/logout | 注册后返回登录；登录取快照；退出清除数据 |
| 内部 `refresh` | POST /auth/refresh | 更新访问凭证，保留原会话 |
| `poll`、`sync` | GET /snapshot | 自动检查或手动检查台账 |
| `edit` | POST 新增或 PUT 更新 | 成功后取得 ID，检查新快照 |
| `delete` | DELETE 指定记录 | 在确认后执行，成功后检查新快照 |
| `users`、`access` | GET /users、PUT /users/{uid} | 获取用户列表，确认后更新角色和启用状态 |
| `profile`、`password` | PUT /auth/me、PUT /auth/password | 保存资料后读回摘要，改密成功清除会话 |
| `logs` | GET /logs | 网关将 keyword、action、page 编入查询参数 |
| `demo` | 仅在本地执行 | 加载固定样例并刷新本地列表 |

### 4.2 如何确定业务对象

网页用 0 表示“尚无记录 ID”或“没有所属设备”。本地 WebWindow 将相应的 0 转成 Python 的 None。下列 E、M 代表真实的正整数主键。

| owner | id | edit 命令 | delete 命令 |
| --- | --- | --- | --- |
| 0 | 0 | POST /equipment | 禁止 |
| 0 | E | PUT /equipment/E | DELETE /equipment/E |
| E | 0 | POST /equipment/E/maintenance | 禁止 |
| E | M | PUT /equipment/E/maintenance/M | DELETE /equipment/E/maintenance/M |

### 4.3 示例：修改设备 17 下的养护记录 42

以下为说明用虚构数据。网页向桥接层发出的命令为 `edit`，载荷可简化为以下内容。

```json
{
  "cmd": "edit",
  "id": 42,
  "owner": 17,
  "revision": 81,
  "version": "3057",
  "body": {
    "maintained_at": "2026-12-20 09:30:00",
    "kind": "巡检",
    "content": "检查摄像机供电和视频回传",
    "operator": "张工",
    "result": "供电与图像正常"
  }
}
```

1. 打开详情时，`store.action` 保存 ID、所属设备和原行版本。Drawer 复制记录，避免未提交的输入改变列表。
2. 保存时只提取养护字段，替换日期时间中的 T，若输入只到分钟则补秒。`submit` 把对象转为 JSON。
3. Bridge 将任务交给 Worker。Worker 选用 PUT 和路径 `/equipment/17/maintenance/42`，把 body 与行版本分别传给 RemoteService。
4. 网关把用户会话传给 API，并将版本 3057 作为 If-Match。服务器验证身份和角色，按设备与养护两个 ID 定位记录，锁定后比较行版本。
5. 匹配时更新记录，业务写入和操作日志在同一事务内完成。业务表触发器推进全局版本。若行版本已变化，返回冲突并停止本次更新。
6. Worker 以之前的全局版本 81 请求快照。只要业务版本变化，就重新取得两组数据，规范化时间并交给页面。页面更新历史列表和图形，表单收到成功回复后关闭。

本地网页走相同的表单入口，但由 `WebWindow.perform` 调用 `Service.save_history`，使用 SQLite 事务保存。此时判断的是窗口本地版本，不经过网关或远程日志表。

<a id="sync"></a>
## 5. 同步性能与并发控制

### 5.1 为什么需要两个版本

| 标识 | 作用范围 | 何时比较 | 解决的问题 |
| --- | --- | --- | --- |
| `revision` | 设备和养护两表的整体快照 | GET /snapshot 时由网关传入 X-Revision | 数据未变时减少网络传输 |
| `version` | 正在操作的单条记录 | 编辑、删除或调整账号时 | 避免用旧表单覆盖别人已经保存的内容 |

远程快照在可重复读事务内取得业务版本与记录。版本相同的响应只需提供未变化标记、当前版本和用户摘要。角色或姓名改变时，即便台账未变，也可以更新当前用户。若两者都没有改变，工作线程只需更新同步状态。

全局版本变化后仍会重新传输完整台账。它降低了空闲期间的重复传输量，数据规模扩大后仍需评估全量同步、JSON 序列化及图表重绘的成本。

### 5.2 两人同时编辑的推演

| 时间 | 客户端 A | 客户端 B | 系统结果 |
| --- | --- | --- | --- |
| 第一步 | 打开设备 17 | 打开设备 17 | 两个表单保留同一个版本 |
| 第二步 | 修改位置并保存 | 仍在录入备注 | 服务器提交新内容并改变行版本 |
| 第三步 | 已显示新位置 | 后台同步收到新台账 | B 的抽屉仍保留最初打开时的版本和输入 |
| 第四步 | 无操作 | 提交旧表单 | 服务端拒绝覆盖，B 需重新打开再合并修改 |

若 A 改的是另一台设备，B 所编辑记录的版本没有变化，B 可以正常提交。用户管理同样携带目标账号的行版本，减少两名管理员相互覆盖权限设置的风险。

### 5.3 认证、授权与日志

访问凭证有效期约 30 分钟，客户端正常在线时约 20 分钟后在后续请求前续期。数据库会话默认最长 8 小时。停用账号或修改密码会撤销相应会话，旧客户端在下一次受保护请求时发现失效。

设备和养护写入前再次检查操作人身份与权限。普通用户可查，维护人员可新增和修改，管理员可删除及调整他人权限。管理操作禁止修改自己。业务成功写入时记录操作人、动作、对象和说明，失败回滚不生成相应成功日志。

<a id="rules"></a>
## 6. 业务算法、数据迁移与性能

### 6.1 R1–R7 对应关系

| 需求 | 算法或校验 | 主要实现位置 |
| --- | --- | --- |
| R1 三系统设备资料 | 限定监控、通信、收费，校验六个必填字段 | Drawer、Service、API Equipment |
| R2 查重与确认 | 编号规范化，数据库保证唯一，删除前确认并检查关联历史 | Drawer、database、api |
| R3 信息查询 | 名称包含、编号精确，其他筛选条件取交集 | Records.devices、Database.equipment |
| R4 设备及养护增删改 | 按 owner 和 id 分派操作，外键保持父子关系 | Worker.execute、Service、Database、api |
| R5 同高速同类型数量 | 仅按设备行分组计数，不与养护明细连接后计数 | Records.groups、store.counts、Database.totals |
| R6 编号和名称排序 | 先筛选后排序，再切页；相同值按 ID 确定顺序 | Records.sort、Database.equipment |
| R7 养护时间排序 | 时间与 ID 共同决定顺序，界面可反向显示 | Worker.snapshot、Records.records、Database.history |

### 6.2 查询、排序与统计口径

- 网页名称查询使用字符串包含判断，编号先清理空白并转大写再精确比较。编号按文本排序，建议使用等宽数字，例如 JK-002 与 JK-010。
- 设备列表按编号或名称排序，同值按 ID 升序。每页 12 台，最后一页按剩余条数显示。重置筛选和切换排序是两个操作。
- 工作线程将时间统一为 `YYYY-MM-DD HH:mm:ss` 形式的养护时间字符串，固定宽度使日期前十位可以直接比较。起止日期都包含当天，月份取前七位。趋势图仅列有记录月份。
- 高速和设备类型以实际文本分组。相同含义的不同写法会拆成多组。状态和类别提供建议项，所属系统使用固定枚举。
- 设备占比等于该类型设备数除以当前统计表合计。养护次数按养护行数计，同一设备巡检三次使养护次数增加三次，设备数量保持不变。

设设备数为 N，匹配数为 K，养护记录数为 M，分组数为 G。在常见比较排序实现下，网页台账遍历与排序约为 O(N + K log K)，再取当前页。单设备历史过滤遍历 M 条记录。完整快照到达时，工作线程对养护记录排序约为 O(M log M)。使用 Map 累加并按数量排列分组约为 O(N + G log G)。这些是处理规模估计，不是实测响应时间。

### 6.3 从 SQLite 到 PostgreSQL 的一次性迁移

`backend/migrate.py` 以只读方式打开 SQLite，在一致视图中执行外键检查。它按设备、养护顺序读取字段和记录，并把日期与时间字符串转换为相应 Python 类型。导入前要求目标表为空，使用 COPY 逐行传送，之后按 ID 顺序逐列比对。

导入还会比较 SQLite 历史自增序号与现存最大 ID，选择二者较大值加一作为新起点，避免重新使用已删除编号。`--verify` 只比对，不执行导入及序列重置。远程库开始独立更新后，旧 SQLite 快照与线上结果可能自然分化。不要把该程序当作日常同步工具。操作前提及部署命令见 [后端说明](backend.md)。

<a id="errors"></a>
## 7. 错误处理与排查入口

| 现象 | 先查文件 | 如何判断 |
| --- | --- | --- |
| 登录页未出现 | main.py、window.py、前端 dist | 入口是否存在，WebChannel 是否就绪，是否进入原生回退 |
| 已连接但登录失败 | Auth.vue、remote.py、auth.py | 区分账号密码、停用、请求频率和会话状态 |
| 401 或 403 | auth.py、management.py | 前者多为身份或会话问题，后者检查当前操作权限 |
| 404 或 409 | api.py、management.py、Drawer.vue | 检查记录存在性、重复编号、关联历史、原行版本 |
| 422 | Drawer.vue、Account.vue、服务端模型 | 核对必填项、日期时间、邮箱、密码和请求字段 |
| 保存成功后仍是旧列表 | worker.py、window.py | 区分服务器已确认写入与后续快照是否成功 |
| 连接中断，提交结果未知 | remote.py、worker.py | 恢复后先查询台账或日志，避免重复新增 |
| 本地模式结果与线上不同 | main.py、database.py | 比较启动参数、运行目录和数据来源 |
| 统计结果与预期不符 | Records.vue、Chart.vue | 先核对全网、当前高速、类型筛选和分母 |

<a id="tests"></a>
## 8. 回归测试和扩展建议

在 Anaconda Prompt 中运行以下命令。

```bat
cd /d D:\a_traffic_software\algorithm
conda activate traffic
python -B -m unittest -v test_app test_worker
```

本次整理说明时重新运行了 13 项测试，均通过。

| 测试文件 | 数量 | 覆盖重点 |
| --- | --- | --- |
| test_app.py | 8 | 编号查重和查询、修改后重开、删除约束、分组计数、排序、无效值、空窗口表单、原生窗口联动 |
| test_worker.py | 5 | 条件快照和角色变化、过期记录不重试、缺版本禁止删除、保存后断线、撤销会话清空数据 |

这些测试主要验证本地业务、原生窗口和模拟通信。完整登录、SSH 网关、多人协作与打包程序需要另行做集成验收，可使用 [功能手册](function.md) 中的双客户端方案。

**扩展示例：给设备增加“管理单位”**。先确定是否必填和旧数据的默认值，再更新两种数据库结构及迁移策略。接着同步修改 E_FIELDS、本地校验、服务端模型、网页类型和表单字段白名单、原生编辑器及测试数据。最后验证旧记录能打开、新值能保存、另一端能读到、修改编号后养护仍然关联。仅改页面输入框会导致字段在后续环节被遗漏或拒绝。
