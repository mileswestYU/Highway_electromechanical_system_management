# 高速公路机电设备信息管理系统

一款面向高速公路监控、通信和收费设备的 Windows 桌面应用。可以从路网总览定位一台故障设备，查阅它的历史记录，登记维修结果，再回到统计页核对各路段的设备数量。

本项目来自「交通软件设计综合实验 · 项目四」。支持 **SQLite 本地独立运行** 和 **PostgreSQL 多人协作** 两种模式。第一次体验推荐使用 `--local`，无需服务器、SSH 密钥或登录账号。

[快速启动](#quickstart) · [功能手册](readme/version_2/function.md) · [前端说明](readme/version_2/frontend.md) · [数据处理](readme/version_2/algorithm.md) · [后端部署](readme/version_2/backend.md)

![路网总览，展示设备状态、高速分布、近期养护和月度趋势](readme/images/overview.png)

*截图为 5 条高速、50 台设备的课设演示场景，设备编号和养护内容已替换为示例。仓库不包含运行中的业务数据库。*

<a id="quickstart"></a>
## 快速启动

以下命令在 Windows PowerShell 中执行。推荐 Python 3.12、Node.js 22 和 npm 10。若已激活自己的 Python 环境，可直接使用该环境的 `python`。

### 1. 获取代码并安装桌面依赖

```powershell
git clone https://github.com/mileswestYU/Highway_electromechanical_system_management.git
cd Highway_electromechanical_system_management
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r algorithm\requirements.txt
```

### 2. 构建网页界面并运行

```powershell
npm.cmd --prefix algorithm/frontend ci
npm.cmd --prefix algorithm/frontend run build
.\.venv\Scripts\python.exe algorithm\main.py --local
```

构建会先检查 TypeScript 类型，再生成 `algorithm/frontend/dist`。桌面窗口从这里载入页面。修改 Vue 代码后，请重新执行构建命令。单独运行 Vite 的开发服务器无法提供 Qt 桌面通信接口。

**只想先试基础功能？** 安装完 Python 依赖后，可跳过 Node.js 和网页构建，直接使用原生兼容界面。

```powershell
.\.venv\Scripts\python.exe algorithm\main.py --local --classic
```

### 3. 用内置数据走一遍业务流程

1. 首次打开空库，点击 **加载演示数据**，得到 5 台设备和 2 条养护记录。
2. 进入 **设备台账**，按完整编号 `JK-001` 查询，点击该行的 **养护**。
3. 新增一条巡检记录，填写养护内容和处理结果，切换到时间轴查看先后顺序。
4. 在 **数量统计** 中选择甲高速和摄像机，应查到 2 台。点击 **查看明细** 返回对应台账。

新增养护不会增加设备台数，也不会自动修改设备运行状态。本地记录保存在 `data/traffic.db`，重新启动时继续使用。已有设备时，系统会隐藏演示数据加载入口。

## 功能概览

| 模块 | 主要功能 |
| --- | --- |
| 路网总览 | 查看设备总数、在用率、维修中设备、覆盖高速及近期养护 |
| 设备台账 | 设备建档、编号查重、名称与编号查询、多条件筛选、排序、分页和删除保护 |
| 维修养护 | 按设备登记巡检、保养、维修和更换记录，按日期或类别筛选，切换列表与时间轴 |
| 数量统计 | 按高速和设备类型分组，查看全网排名、系统分布及月度养护趋势，从图表进入明细 |
| 个人中心 | 注册与登录、修改个人资料、更新密码并注销旧会话 |
| 用户管理 | 区分普通用户、维护人员和管理员，支持启用、停用与角色调整 |
| 操作日志 | 管理员按关键字和操作类型分页查询成功操作 |

最后三项管理功能使用远程网页模式。普通用户可查询，维护人员可新增及修改业务记录，管理员还可删除记录、管理账号和查询日志。

## 系统架构

```mermaid
flowchart LR
    A[Vue 3 与 ECharts] <--> B[PySide6 / QWebChannel]
    B <-->|本地| C[Python 业务服务]
    C <--> D[(SQLite)]
    B <-->|远程| E[Qt 工作线程]
    E <-->|SSH| F[受限网关]
    F <--> G[FastAPI]
    G <--> H[(PostgreSQL)]
```

- **桌面端**使用 PySide6 启动 Qt WebEngine，Vue 3、TypeScript 和 ECharts 负责页面、表单和统计图。原生 QWidget 窗口可作为兼容入口。
- **远程同步**在独立线程中执行，空闲时约每 5 秒检查一次版本。业务数据变化时再下载完整台账。两个用户同时修改同一条记录时，服务器会拒绝过期版本的提交。
- **数据关系**采用设备与养护一对多结构。设备编号可修改，养护记录通过内部 ID 保持关联。有养护历史的设备不能直接删除。

## 运行模式与远程接入

| 传给 `algorithm/main.py` 或 EXE 的参数 | 界面与数据源 |
| --- | --- |
| `--local` | 网页界面，使用本地 SQLite |
| `--local --classic` | 原生界面，使用本地 SQLite |
| 无参数 | 网页界面，连接远程服务并登录 |
| `--classic` | 原生兼容界面，连接远程服务 |

远程模式需要自行部署服务。请先阅读 [后端部署说明](readme/version_2/backend.md)，包括文末的用户权限、操作日志和同步版本升级说明。服务端需要 PostgreSQL 16、FastAPI、登录与管理相关表、受限 SSH 网关，以及独立的服务凭据。

客户端需安装 OpenSSH，并在项目根目录或 EXE 所在目录准备以下文件。

```text
data/remote/
├── host.txt       # 服务器域名或 IPv4 地址，不带协议、端口或用户名
├── client_key     # 本机独立授权的 SSH 私钥
└── known_hosts    # 经核验的服务器主机公钥记录
```

也可通过环境变量 `TRAFFIC_SSH_HOST` 指定服务器，优先于 `host.txt`。客户端使用 `traffic-client` 账号和默认 SSH 端口。管理员需先在服务端授权客户端公钥。首位管理员注册时使用部署者提供的初始邀请码，普通用户注册留空即可。

```powershell
$env:TRAFFIC_SSH_HOST = "your-server.example.com"
.\.venv\Scripts\python.exe algorithm\main.py
```

本地库与远程库独立保存。首次数据迁移见 [迁移脚本](algorithm/backend/migrate.py)，不要将其用作日常同步。请勿提交私钥、数据库、备份、邀请码或生产配置。

## 代码结构

```text
algorithm/
├── main.py             桌面程序入口
├── window.py           WebEngine 窗口、页面与 Python 通信
├── worker.py           异步任务、同步和错误处理
├── remote.py           SSH 通道与远程会话
├── services.py         本地业务规则与演示数据
├── database.py         SQLite 建表、查询和持久化
├── ui.py / login.py    原生界面和登录窗口
├── frontend/           Vue 3、TypeScript、ECharts、Vite
├── backend/            FastAPI、认证、网关、迁移与部署文件
└── test_*.py           本地业务及工作线程测试
readme/version_2/       设计说明、后端部署与操作手册
```

## 测试与 Windows 打包

在项目根目录运行本地业务与工作线程测试。网络相关测试使用模拟服务，无需连接线上数据库。

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s algorithm -p "test_*.py" -v
```

完成前端构建后，可使用 PyInstaller 生成单文件桌面应用。

```powershell
.\.venv\Scripts\python.exe -m pip install pyinstaller
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm --onefile --windowed --name TrafficEquipment --add-data "algorithm/frontend/dist;frontend/dist" algorithm/main.py
.\dist\TrafficEquipment.exe --local
```

打包后的程序以 EXE 所在目录为数据根目录。首次执行上面的命令会使用 `dist/data/traffic.db`。远程部署时另行配置 `data/remote/`，不要将连接凭据打进 EXE。

## 进一步阅读

| 资料 | 适合查阅的内容 |
| --- | --- |
| [功能与操作手册](readme/version_2/function.md) | R1–R7 对照、双客户端验证、答辩演示和常见问题 |
| [前端设计与实现](readme/version_2/frontend.md) | 组件、路由、交互、图表计算和桌面通信 |
| [数据处理与程序文件](readme/version_2/algorithm.md) | 数据字典、命令分发、版本控制和测试覆盖 |
| [后端建设与部署](readme/version_2/backend.md) | PostgreSQL、数据迁移、FastAPI、SSH 网关和服务管理 |

登录页高速互通背景图片来自 [Unsplash 原图页面](https://unsplash.com/photos/top-view-of-road-with-cars-NtalqdgtqCg)。
