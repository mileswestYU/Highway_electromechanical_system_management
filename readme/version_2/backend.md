# 高速公路机电设备信息管理系统后端建设与客户端接入说明

**课程项目**　交通软件设计综合实验 · 项目四  
**实施记录**　2026 年 12 月 23 日完成的远程版。文中的部署版本、迁移数量和测试结果均对应本次实施。  
**阅读索引**　[总体设计](#architecture) · [数据库建设](#database) · [数据迁移](#migration) · [接口实现](#api) · [部署与接入](#deploy) · [同步机制](#sync) · [实验结果](#tests) · [报告素材](#report)

## 1. 建设背景与实验目标

首版系统使用 PySide6 构建桌面界面，Python 业务层完成编号规范化、必填项校验和养护记录管理，SQLite 文件 `data/traffic.db` 保存台账。将程序和数据库复制到两台电脑后，每台电脑各自保存一份数据。例如，养护人员在一端登记巡检结果后，另一端的管理人员仍可能看到旧记录。

为使多个操作窗口共享同一份台账，本次将设备和养护记录迁移至服务器上的 PostgreSQL，通过 FastAPI 统一处理读写。桌面端保留路网总览、设备台账、维修养护和数量统计四个页面。实验重点包括历史数据完整性、跨客户端可见性、并发修改保护，以及 Windows 打包后的连接能力。

### 1.1 实施阶段与验收依据

| 阶段 | 主要工作 | 验收依据 |
| --- | --- | --- |
| 环境准备 | 验证 SSH、系统资源、软件源和端口，安装 PostgreSQL 16 | 本地 SQL 查询成功，数据库实例在线 |
| 数据建模 | 创建专用库、角色、两张业务表、约束及索引 | 应用角色可读写，重复编号和违规删除被拦截 |
| 数据迁移 | 获取一致性快照，转换字段类型，修正自增序列 | 提交前后对两张表按主键逐行逐字段比对 |
| 接口部署 | 编写 FastAPI、安装依赖、注册系统服务 | 身份认证、读写、统计及健康检查通过 |
| 客户端接入 | 添加受限 SSH 网关、内存缓存、轮询和版本校验 | 两个独立连接互相看到修改，冲突保存被拒绝 |
| 发布验证 | 重新打包并启动两个 Windows 实例 | 两个实例均建立连接，服务端持续读取两张表 |

<a id="architecture"></a>

## 2. 总体设计与数据流

### 2.1 技术选型

| 组件 | 实施版本或配置 | 在本项目中的作用 |
| --- | --- | --- |
| Windows 客户端 | Python 3.12.16、PySide6 6.12.1、Conda 环境 `traffic` | 复用原有表单、图表、表格和事件处理 |
| 服务器 | Ubuntu 24.04.4 LTS、2 核、约 3.6 GiB 内存 | 运行网关、Web 服务和数据库。部署前可用磁盘约 38 GiB |
| PostgreSQL | 16.16、UTF-8、Asia/Shanghai | 集中存储、事务提交、外键约束、并发更新控制 |
| FastAPI / Pydantic | 0.168.4 / 2.14.4 | 定义路由、请求模型、类型校验与错误响应 |
| Uvicorn / Psycopg | 0.58.0 / 3.3.10 | 提供 ASGI 服务，通过参数化 SQL 访问 PostgreSQL |
| OpenSSH / systemd | SSH 端口 22、Linux 系统服务 | 加密传输、限制桌面端可执行的操作、开机启动和故障重启 |
| PyInstaller | 6.22.3，单文件窗口模式 | 将桌面端和 Qt 依赖打包为 Windows 可执行程序 |

选择 PostgreSQL 的主要依据是多端共享和并发更新需求。迁移时只有 54 台设备，单机 SQLite 已能处理该规模。引入服务器后，系统获得集中约束与事务管理能力，同时增加了网络延迟、凭据管理和服务维护成本。

### 2.2 部署架构

```mermaid
flowchart LR
    subgraph PC["Windows 桌面端（每个实例独立）"]
        UI["PySide6 界面"] --> RS["RemoteService"]
        RS <--> RAM[("内存 SQLite")]
        RS <--> SSH["QProcess / OpenSSH"]
    end
    subgraph Server["Ubuntu 服务器"]
        GW["受限命令 gateway.py"] <-->|"HTTP + Bearer，127.0.0.1:8416"| API["FastAPI / Uvicorn"]
        API <-->|"Psycopg，127.0.0.1:5432"| PG[("PostgreSQL traffic_db")]
    end
    SSH <-->|"SSH 22，逐行 JSON"| GW
```

**图 1　远程版系统部署结构。** 客户端通过 SSH 进程的标准输入和输出交换消息。服务器按公钥配置启动固定网关，网关再访问本机 HTTP 服务。应用端口 8416 和数据库端口 5432 均绑定到服务器回环地址。图中的 SSH 连接承载应用消息，桌面端无需直接建立 PostgreSQL 连接。

### 2.3 三处数据的关系

| 数据位置 | 生命周期 | 读写行为 |
| --- | --- | --- |
| 服务器 PostgreSQL 的 `traffic_db` | 持久保存 | 远程模式的权威数据源。各客户端向同一服务提交变更 |
| 每个远程客户端的 `:memory:` SQLite | 随进程创建和释放 | 收到完整快照后在事务内重建缓存，为查询、排序、汇总和图表提供数据 |
| 项目目录的 `data/traffic.db` | 本机文件 | 初次迁移的数据源，也是 `--local` 模式的独立数据库 |

初次迁移是一次性导入。以后在本地模式下新增的记录仅写入本地文件。远程模式中的“立即同步”读取服务器快照，不能用它上传本地文件。这个区别决定了答辩时应使用哪套数据，也决定了备份范围。

### 2.4 代码组织与职责

| 文件 | 核心类或函数 | 主要作用 |
| --- | --- | --- |
| [main.py](../../algorithm/main.py) | `main` | 按启动参数选择远程服务或本地服务，退出时释放资源 |
| [ui.py](../../algorithm/ui.py) | `Window.refresh`、`Editor.save`、`Window.delete` | 响应界面操作，展示同步状态，执行删除确认和页面刷新 |
| [services.py](../../algorithm/services.py) | `Service` | 提供本地业务处理和公共查询方法。远程子类复用查询方法 |
| [database.py](../../algorithm/database.py) | `Database`、`E_FIELDS`、`M_FIELDS` | 定义 SQLite 表结构、字段顺序、明细查询和分组统计 |
| [remote.py](../../algorithm/remote.py) | `RemoteService` | 管理 SSH 子进程、同步周期、版本字典、缓存更新和远程提交 |
| [migrate.py](../../algorithm/backend/migrate.py) | `normalize`、`migrate` | 转换日期时间，批量导入，检查一致性，校正自增序列 |
| [api.py](../../algorithm/backend/api.py) | `authenticate`、`connection`、`snapshot`、`write`、`check_version` | 身份校验、请求事务、快照、增删改查和冲突检测 |
| [gateway.py](../../algorithm/backend/gateway.py) | `forward` | 校验请求路径与方法，添加服务令牌及版本头，转发响应 |
| [requirements.txt](../../algorithm/backend/requirements.txt) | 后端依赖清单 | 记录服务器端四个直接依赖的版本 |
| [traffic-api.service](../../algorithm/backend/traffic-api.service) | systemd 单元 | 定义运行用户、数据库连接参数、启动命令及重启策略 |

<a id="database"></a>

## 3. PostgreSQL 安装与数据库设计

### 3.1 检查环境和安装数据库

通过 SSH 登录 Ubuntu 管理账号后，检查操作系统、剩余内存、磁盘空间、sudo 权限、数据库软件包和端口占用。部署前 5432、3306 均空闲。先模拟安装，再从 Ubuntu 软件源安装 PostgreSQL 16 服务端和客户端。以下命令用于说明初装过程，已有实例可直接使用检查命令。

```bash
cat /etc/os-release
free -h
df -h /var
sudo apt-get update
apt-get -s install postgresql-16 postgresql-client-16
sudo apt-get install postgresql-16 postgresql-client-16
pg_lsclusters
systemctl is-active postgresql@16-main
systemctl is-enabled postgresql
sudo -u postgres psql -X -c "SELECT version(), current_database(), current_user;"
sudo -u postgres psql -X -c "SHOW listen_addresses;"
```

安装程序创建了 `16/main` 实例，数据目录为 `/var/lib/postgresql/16/main`。部署时 `pg_lsclusters` 显示 `online`，服务状态为 `active`，自启动状态为 `enabled`，本地连接执行 `SELECT 1+1` 返回 2。

### 3.2 项目库、角色与运行身份

| 身份 | 类型 | 职责与权限 |
| --- | --- | --- |
| `postgres` | 数据库管理员 | 首次建库、创建角色、执行授权及受控迁移 |
| `traffic_owner` | PostgreSQL 非登录角色 | 拥有项目数据库和表，可执行结构变更与序列校正 |
| `traffic_app` | PostgreSQL 登录角色 | 连接项目库，访问 public 模式，读写业务表并使用自增序列 |
| `traffic-api` | Linux 服务账号 | 启动 Uvicorn，读取数据库连接凭据和 API 令牌 |
| `traffic-client` | Linux 受限 SSH 账号 | 用指定公钥登录后执行网关命令，向 API 发送允许的业务请求 |

以下 SQL 依据实际建库过程整理，适用于全新实例的 `psql` 会话。角色名和表名与项目一致。创建数据库需在事务块外执行。密码通过交互命令设置，报告中省略凭据值。

```sql
CREATE ROLE traffic_owner NOLOGIN;
CREATE ROLE traffic_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE;
\password traffic_app
CREATE DATABASE traffic_db OWNER traffic_owner TEMPLATE template0 ENCODING 'UTF8';
\connect traffic_db
SET ROLE traffic_owner;
REVOKE ALL ON DATABASE traffic_db FROM PUBLIC;
GRANT CONNECT ON DATABASE traffic_db TO traffic_app;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO traffic_app;
```

### 3.3 概念结构与数据字典

一台设备可有零条或多条养护记录，每条养护记录必须归属于一台设备。系统用内部主键关联，允许管理人员更改业务编号。以摄像机更换编号为例，原有巡检记录仍通过相同的 `equipment_id` 归属到该设备。

```mermaid
erDiagram
    EquipmentInfo ||--o{ MaintainInfo : "记录养护历史"
    EquipmentInfo {
        bigint id PK
        text equipment_no
        text name
        text highway
        text system_category
        text equipment_type
        text location
        text model
        text manufacturer
        date commissioned_on
        text status
        text remarks
    }
    MaintainInfo {
        bigint id PK
        bigint equipment_id FK
        timestamp maintained_at
        text kind
        text content
        text operator
        text result
    }
```

**图 2　设备与养护记录的实体关系。** 两表分别有 12 和 7 个业务存储字段。快照中的 `version` 由查询时读取的 PostgreSQL 系统列生成。

| 表 | 字段 | 含义和规则 |
| --- | --- | --- |
| EquipmentInfo | id | 设备内部标识，自增主键，迁移允许指定原值 |
| EquipmentInfo | equipment_no | 业务编号，去首尾空格并转大写后唯一 |
| EquipmentInfo | name、highway | 设备名称、所属高速。名称允许重复，高速作为统计分组条件 |
| EquipmentInfo | system_category、equipment_type | 系统限监控、通信、收费三类。类型指摄像机、ETC 天线等具体设备类别 |
| EquipmentInfo | location | 安装位置，记录桩号、站点、方向或车道 |
| EquipmentInfo | model、manufacturer、commissioned_on | 型号、生产厂家、投运日期。缺失日期保存为 NULL |
| EquipmentInfo | status、remarks | 运行状态与备注。总览对运行状态分组计数 |
| MaintainInfo | id、equipment_id | 养护记录主键、所属设备外键 |
| MaintainInfo | maintained_at | 发生时间，按本地年月日时分秒存储，约定使用上海时间 |
| MaintainInfo | kind、content | 养护类别和具体工作内容，接口要求非空 |
| MaintainInfo | operator、result | 负责人及处理结果，可选 |

### 3.4 逻辑表、约束和索引

下列建表语句接续 3.2 节的 `traffic_owner` 会话。PostgreSQL 对未加引号的标识符会折叠大小写，SQL 中保留双引号以匹配任务书指定的两张表名。

```sql
BEGIN;
CREATE TABLE "EquipmentInfo" (
    id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    equipment_no text NOT NULL CHECK (btrim(equipment_no) <> ''),
    name text NOT NULL,
    highway text NOT NULL,
    system_category text NOT NULL CHECK (system_category IN ('监控','通信','收费')),
    equipment_type text NOT NULL,
    location text NOT NULL,
    model text,
    manufacturer text,
    commissioned_on date,
    status text,
    remarks text
);
CREATE UNIQUE INDEX equipment_no_unique
    ON "EquipmentInfo" (upper(btrim(equipment_no)));
CREATE INDEX idx_group ON "EquipmentInfo" (highway, equipment_type);

CREATE TABLE "MaintainInfo" (
    id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    equipment_id bigint NOT NULL REFERENCES "EquipmentInfo"(id) ON DELETE RESTRICT,
    maintained_at timestamp(0) without time zone NOT NULL,
    kind text NOT NULL,
    content text NOT NULL,
    operator text,
    result text
);
CREATE INDEX idx_time ON "MaintainInfo" (equipment_id, maintained_at);
GRANT SELECT, INSERT, UPDATE, DELETE
    ON "EquipmentInfo", "MaintainInfo" TO traffic_app;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO traffic_app;
COMMIT;
RESET ROLE;
```

- **编号查重。** 接口将编号统一为大写。数据库表达式唯一索引在两个客户端同时新增相同编号时仍能拦截重复提交。
- **历史保护。** 删除设备时，界面先向用户确认，数据库再检查外键。若仍有养护记录，删除被拒绝，历史记录得到保留。
- **统计与时间索引。** `idx_group` 对应按高速筛选并按类型分组的查询，`idx_time` 对应单台设备的历史排序。实际是否使用索引取决于数据量和执行计划，本次未测量索引带来的耗时变化。

<a id="migration"></a>

## 4. SQLite 数据迁移与一致性校验

### 4.1 导入前准备

1. 使用 SQLite 只读连接检查 `PRAGMA integrity_check` 和 `PRAGMA foreign_key_check`。本次完整性结果为 `ok`，外键检查返回零行。
2. 利用 Python 的 `sqlite3.Connection.backup()` 获取一致性副本，保留原数据文件。通过 SFTP 上传临时快照和迁移脚本。
3. 在服务器安装 Python 虚拟环境和 Psycopg。将快照置于 `/opt/traffic-api/snapshot.db`，限制为迁移账号可读。迁移完成、接口验证并再次比对后清理该临时文件。
4. 使用拥有表结构变更权限的角色运行迁移。日常应用角色仅有数据读写和序列使用权限，校正自增起点需要表所有者权限。

### 4.2 迁移算法

| 顺序 | 实现 | 原因 |
| --- | --- | --- |
| 1 | SQLite 以 `mode=ro` 打开并执行 `BEGIN`，再次检查外键 | 保持源数据读取一致，提前发现孤立记录 |
| 2 | PostgreSQL 开启事务并对两表取得 `SHARE ROW EXCLUSIVE` 锁 | 防止导入和核对期间发生并发写入 |
| 3 | 按设备表、养护表的顺序处理。检查目标表是否为空 | 先建立被引用的设备。发现目标已有数据时终止，事务回滚 |
| 4 | 读取 SQLite 字段顺序，按 id 排序，调用 `normalize` | 日期字符串转为 date，空日期转 NULL，养护时间转为 datetime |
| 5 | 通过 Psycopg 的 `COPY ... FROM STDIN` 和 `write_row` 写入 | 批量传输，保留原主键及外键 |
| 6 | 用相同字段顺序和主键顺序读回目标行，比较转换后的元组列表 | 即使总数相同，也能发现关联错误、日期异常和内容错位 |
| 7 | 重设两张表的 identity 起点，全部成功后提交，再以 `--verify` 独立复核 | 后续插入可继续分配新 ID，复核可验证已提交的数据 |

自增起点按 `max(SQLite 历史序列值, 现存最大 ID) + 1` 计算。设备有 54 行，最大 ID 为 55，序列值也为 55，因此下一次新增从 56 开始。若用记录数加一，会得到已存在的 55。养护表下一次新增从 6 开始。接口测试实际取得了设备 ID 56 和养护 ID 6。删除测试记录后序列继续向前分配，主键出现间隔属于正常现象。

### 4.3 复现实验的命令

下列命令假设第 6 节的虚拟环境已准备好，快照和脚本也已就位。首次导入只适用于空目标表。已有业务数据时，选用第二条命令与同一时间点的快照核对。`--verify` 仍会获取表锁，应选择业务空闲时段执行。

```bash
cd /opt/traffic-api
sudo -u postgres env PGDATABASE=traffic_db PGOPTIONS=-crole=traffic_owner \
  ./venv/bin/python -B migrate.py snapshot.db

sudo -u postgres env PGDATABASE=traffic_db PGOPTIONS=-crole=traffic_owner \
  ./venv/bin/python -B migrate.py snapshot.db --verify
```

### 4.4 迁移结果

| 核对项 | SQLite 快照 | PostgreSQL 提交后 | 结果 |
| --- | ---: | ---: | --- |
| 设备记录 | 54 行 × 12 列 | 54 行 × 12 列 | 类型转换后逐字段相同 |
| 养护记录 | 5 行 × 7 列 | 5 行 × 7 列 | 归属设备、时间、文本均一致 |
| 覆盖高速 | 7 条 | 7 条 | 一致 |
| 设备类型 | 11 类 | 11 类 | 一致 |

初始数据中监控 23 台、通信 14 台、收费 17 台，合计 54 台。共有 3 台设备关联了 5 条养护记录。高速分布为京沪 13 台、京港澳 12 台、京藏 10 台、京哈 8 台、大广 7 台、甲高速 3 台、乙高速 1 台。后两条属于早期演示数据，报告引用时应说明样本含示例记录。

<a id="api"></a>

## 5. FastAPI 接口设计与业务实现

### 5.1 从桌面表单到数据库事务

以“给摄像机增加一条巡检记录”为例，界面保存当前设备的内部 ID 和表单值。客户端将设备 ID 放在请求路径中，将养护时间、类别、内容、负责人、处理结果放在请求体中。网关核对方法与路径，附加 Bearer 令牌后转发至 FastAPI。

1. `authenticate` 读取 Authorization 头，通过 `compare_digest` 比较服务令牌。缺少有效凭据时返回 401。
2. Pydantic 的 `Maintenance` 模型校验请求。类别和内容须为非空文本，时间精确到秒。带时区偏移或非零微秒的时间会被拒绝。项目统一按上海本地时间填写。
3. `connection` 使用 Psycopg 创建请求级连接，连接超时为 4 秒。写入与约束检查在同一事务中完成。正常退出时提交，异常退出时回滚。
4. `add_record` 将路径中的设备 ID 作为外键交给 `write`。后者从模型取得字段名，通过 `sql.Identifier` 处理标识符，用占位符绑定值，执行 `INSERT ... RETURNING *`。
5. PostgreSQL 检查设备是否存在。成功时接口返回 201 和完整养护行，客户端利用新 ID 定位记录，并重新拉取快照。若另一端已经删除该设备，外键约束拒绝写入，接口返回 409。

设备提交使用 `Equipment` 模型。编号、名称、高速、系统、类型、安装位置均为必填项。模型去除字符串首尾空白、规范化编号，并将空投运日期转换为 NULL。两类模型都拒绝额外字段。编辑使用 PUT，调用方应提交完整表单，缺省的可选字段会采用模型默认值。

### 5.2 路由清单与实际调用方式

下表中 `eid` 是设备主键，`mid` 是养护记录主键。HTTP 路由由服务器本机的 FastAPI 提供。桌面端经网关读取快照，并调用六项写操作。表中的其他 GET 接口可供服务器本机联调和后续开发使用。

| 方法 | 路径 | 参数与返回内容 | 桌面网关 |
| --- | --- | --- | --- |
| GET | `/health` | 执行 SELECT 1，成功返回健康状态 | 仅服务端检查 |
| GET | `/snapshot` | 返回设备数组、养护数组及逐行版本 | 允许 |
| GET | `/equipment` | number 精确匹配，name 包含匹配，highway、kind 分类筛选，order 和 desc 控制排序 | 本机接口 |
| GET | `/equipment/{eid}` | 获取单台设备详情，查无记录时返回 404 | 本机接口 |
| POST | `/equipment` | 新增设备，返回新行和主键 | 允许 |
| PUT | `/equipment/{eid}` | 按主键更新设备资料 | 允许 |
| DELETE | `/equipment/{eid}` | 删除设备并返回被删除的 ID | 允许 |
| GET | `/equipment/{eid}/maintenance` | 读取该设备的历史，desc 默认 true | 本机接口 |
| POST | `/equipment/{eid}/maintenance` | 为指定设备创建养护记录 | 允许 |
| PUT | `/equipment/{eid}/maintenance/{mid}` | 同时核对设备 ID 和养护 ID，更新养护内容 | 允许 |
| DELETE | `/equipment/{eid}/maintenance/{mid}` | 同时核对两个 ID 后删除养护记录 | 允许 |
| GET | `/totals` | road 必填，kind 可选，按类型统计或返回指定类型总数 | 本机接口 |
| GET | `/options/{field}` | 对 highway 或 equipment_type 去重并排序 | 本机接口 |

### 5.3 一次完整请求的报文示例

下例用假设的设备主键 12 说明数据格式。桌面端发送一行 JSON，实际传输时以换行符结束。网关将 method、path 和 body 转为本机 HTTP 请求。示例中的设备、内容和时间用于演示接口格式。

```json
{"method":"POST","path":"/equipment/12/maintenance","body":{"maintained_at":"2026-12-23 10:15:00","kind":"巡检","content":"检查摄像机供电","operator":"实验员","result":"供电正常"},"version":null}
```

成功时网关把 HTTP 状态和响应体封装到同一行 JSON 中。以下为示意返回值。

```json
{"status":201,"data":{"id":101,"equipment_id":12,"maintained_at":"2026-12-23T10:15:00","kind":"巡检","content":"检查摄像机供电","operator":"实验员","result":"供电正常"}}
```

客户端写入缓存前把日期和时间之间的 `T` 换为空格，以匹配 Qt 编辑器的时间格式。修改和删除时，客户端从最近一次快照中查找目标记录的版本，并在消息中附上 `version`。网关将其转成 `If-Match` 请求头。

### 5.4 关键 SQL 及设计理由

下列查询可在项目库中复核台账数据。示例用固定值便于课堂演示，程序运行时使用参数绑定。

```sql
-- 设备编号规范化后精确匹配
SELECT id, equipment_no, name, highway, location
FROM "EquipmentInfo"
WHERE upper(btrim(equipment_no)) = upper(btrim('jk-001'));

-- 按高速和设备类型汇总，避免多次养护使设备被重复计数
SELECT equipment_type, count(*) AS total
FROM "EquipmentInfo"
WHERE highway = 'G2 京沪高速'
GROUP BY equipment_type
ORDER BY equipment_type;

-- 根据设备编号追溯养护记录，时间相同时以记录 ID 决定显示顺序
SELECT e.equipment_no, m.maintained_at, m.kind, m.content, m.result
FROM "EquipmentInfo" AS e
JOIN "MaintainInfo" AS m ON m.equipment_id = e.id
WHERE e.equipment_no = 'JK-001'
ORDER BY m.maintained_at DESC, m.id DESC;

-- 检查是否存在无法关联到设备的养护记录，期望为 0
SELECT count(*) AS orphan_count
FROM "MaintainInfo" AS m
LEFT JOIN "EquipmentInfo" AS e ON e.id = m.equipment_id
WHERE e.id IS NULL;
```

数量统计包含台账中的所有运行状态。选择某个具体类型时，接口直接对该高速、该类型执行 COUNT，即使没有匹配设备也返回 0。选择“全部类型”时按类型分组，仅列出实际出现的类型。两种统计方式的差别体现在零值如何展示。

### 5.5 错误处理

| 状态 | 本项目中的触发条件 | 客户端处理 |
| --- | --- | --- |
| 200 / 201 | 查询、更新、删除成功 / 新增成功 | 读取返回值，写操作后请求最新快照 |
| 401 | 网关令牌缺失或校验失败 | 检查服务与网关的令牌来源和读取权限 |
| 404 | 记录已删除，或养护记录与设备不匹配 | 刷新清单，重新核对记录所属设备 |
| 409 | 重复编号、外键冲突或记录版本变化 | 根据错误提示修正编号、核查养护历史或重新打开记录 |
| 422 | 字段缺失、日期错误、非法系统类别等 | 保留编辑窗口，核对必填项及类型 |
| 502 / 503 | 网关转发失败或数据库请求异常 | 进入重试流程，恢复后核对提交是否已经生效 |

<a id="deploy"></a>

## 6. 服务器部署与客户端授权

### 6.1 部署顺序和目录

实际部署先安装 PostgreSQL、创建表和角色，再准备 Python 虚拟环境和迁移脚本，完成数据迁移后启动 API。新增桌面同步功能时，继续部署 `gateway.py`、快照接口和冲突检查。以下是部署完成后的主要位置。

| 服务器路径 | 用途 |
| --- | --- |
| `/opt/traffic-api/` | 放置 api.py、gateway.py、migrate.py、requirements.txt 和 venv |
| `/etc/traffic-api/pgpass` | 供应用连接 PostgreSQL 的密码文件，属主为 traffic-api，权限 600 |
| `/etc/traffic-api/token` | API 与网关共同读取的随机令牌，属主 root、所属组 traffic-api，权限 640 |
| `/etc/systemd/system/traffic-api.service` | 后端系统服务单元 |
| `/var/lib/traffic-client/.ssh/authorized_keys` | 客户端公钥，以及针对每把公钥设置的受限命令 |
| `/var/lib/postgresql/16/main` | PostgreSQL 实例数据目录，由数据库服务管理 |

### 6.2 准备 Python 环境和运行账号

以下是新环境的部署命令示例。假设管理员已通过 SFTP 将后端文件上传至个人暂存目录 `~/traffic-stage`，并已按第 3 节建立数据库。已部署的服务器可直接执行 6.4 节的检查命令。

```bash
sudo apt-get install python3-venv
sudo install -d -m 755 /opt/traffic-api
sudo install -m 644 ~/traffic-stage/{api.py,gateway.py,migrate.py,requirements.txt} /opt/traffic-api/
sudo python3 -m venv /opt/traffic-api/venv
sudo /opt/traffic-api/venv/bin/pip install -r /opt/traffic-api/requirements.txt
sudo useradd --system --no-create-home --shell /usr/sbin/nologin traffic-api
sudo install -d -o root -g traffic-api -m 750 /etc/traffic-api
```

本次部署在管理员目录准备了专用的 `~/.traffic_pgpass` 文件。文件格式为 `主机:端口:数据库:用户名:密码`，前四项依次为 `127.0.0.1`、`5432`、`traffic_db` 和 `traffic_app`。服务独立读取自己的受限副本。令牌在初装时由服务器生成，重新生成后需协调 API 和已有网关会话重新加载。

```bash
sudo install -o traffic-api -m 600 ~/.traffic_pgpass /etc/traffic-api/pgpass
sudo sh -c 'umask 077; openssl rand -hex 32 > /etc/traffic-api/token'
sudo chgrp traffic-api /etc/traffic-api/token
sudo chmod 640 /etc/traffic-api/token
```

### 6.3 注册 Uvicorn 服务

```bash
sudo install -m 644 ~/traffic-stage/traffic-api.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now traffic-api
```

服务单元将工作目录设为 `/opt/traffic-api`，由 `traffic-api` 运行虚拟环境内的 Uvicorn，入口为 `api:app`。连接信息来自 PGHOST、PGPORT、PGDATABASE、PGUSER 和 PGPASSFILE。服务依赖 PostgreSQL 实例启动，异常退出后等待 3 秒重启。配置还启用独立临时目录、只读系统目录保护和禁止提升权限。只更新 Python 源文件时，重启 `traffic-api` 即可使新代码生效。

### 6.4 检查服务与连接

```bash
systemctl is-active postgresql@16-main traffic-api
systemctl is-enabled traffic-api
ss -ltn | grep -E ':(5432|8416) '
sudo journalctl -u traffic-api -n 40 --no-pager
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8416/health
```

无令牌访问健康接口时应返回 401。还需验证授权访问和实际数据库查询。下面的命令在服务器本机通过标准输入向 curl 提供授权头，输出健康结果。

```bash
sudo -u traffic-api sh -c 'printf "Authorization: Bearer %s\n" "$(cat /etc/traffic-api/token)"' \
  | curl -fsS -H @- http://127.0.0.1:8416/health
```

本次授权请求返回 `{"status":"ok"}`。仅凭服务进程显示 active，无法判断数据库凭据和 SQL 执行情况，因此验收时同时记录服务状态、健康检查和一项真实业务查询。

### 6.5 接入受限 SSH 网关

服务器为客户端创建独立的 `traffic-client` 系统账号，主目录为 `/var/lib/traffic-client`，加入 `traffic-api` 组以读取令牌。授权文件由管理员维护，项目用的公钥条目采用以下形式，尖括号部分需替换为该客户端公钥内容。

```text
restrict,command="/usr/bin/python3 -I /opt/traffic-api/gateway.py" ssh-ed25519 <客户端公钥正文> traffic-client
```

连接到来时，SSH 根据该条目运行固定 Python 命令。网关逐行读取 JSON，仅接受读取快照及规定路径的写操作。单条输入上限为 1 MiB，转发至 FastAPI 的 HTTP 超时为 7 秒。凭据保留在服务器，客户端通过自身 SSH 私钥获得授权。

Windows 端的 `data/remote/client_key` 是客户端私钥，`client_key.pub` 是公钥，`known_hosts` 保存已核对的服务器主机公钥。新电脑需独立生成密钥，将公钥交给管理员按相同限制登记，并核对主机指纹。下面是新电脑在项目根目录生成密钥的示例，已有密钥时应沿用已授权的文件，避免覆盖。

```powershell
New-Item -ItemType Directory -Force -Path .\data\remote
ssh-keygen -t ed25519 -f .\data\remote\client_key -C traffic-client
```

当前客户端使用批处理连接，需要能够非交互使用密钥。私钥仅供获授权用户读取。提交课程源码、截图或答辩材料时排除私钥、口令、令牌和凭据文件。客户端 SSH 目标地址写在 `RemoteService.send`，换服务器需同步修改目标地址和已验证的主机公钥。

<a id="sync"></a>

## 7. PySide6 客户端改造与多端同步

### 7.1 复用原有界面和业务逻辑

`main.py` 默认创建 `RemoteService`，传入原有的 `Window`。显式传入 `--local` 时创建文件数据库和本地 `Service`。两个服务向界面提供相同的查询、保存和删除方法，使表单、图表、排序按钮和统计回查可以复用。

| 用户操作 | 实际执行路径 | 任务书 |
| --- | --- | --- |
| 新增、查看、编辑设备 | Editor 收集字段，RemoteService 提交，FastAPI 校验并持久化 | R1 |
| 编号查重、删除确认 | 界面弹窗确认，服务器唯一索引及外键再次约束 | R2 |
| 按名称或编号查询 | Service.search 查询最新内存快照，名称包含匹配、编号精确匹配 | R3 |
| 设备及养护记录增删改 | RemoteService.write → SSH 网关 → FastAPI → PostgreSQL | R4 |
| 统计指定高速同类设备 | Service.totals 按缓存中的设备行计数；双击统计行回到筛选后的台账 | R5 |
| 按编号、名称排序 | 修改 order 和 desc，重新查询缓存并保留当前筛选条件 | R6 |
| 按养护时间排序 | 按所属设备过滤，再按时间和养护 ID 排序 | R7 |

总览按全部设备计算四项指标及图表。用户在台账中搜索“摄像机”只改变当前结果列表，总览仍表示全库规模。同步完成后，`Window.refresh` 统一更新总览、设备下拉框、高速与类型选项、表格和统计结果。

### 7.2 一次同步的完整时序

```mermaid
sequenceDiagram
    participant A as 客户端 A
    participant G as SSH 网关
    participant F as FastAPI
    participant P as PostgreSQL
    participant B as 客户端 B
    A->>G: 提交设备修改和原版本
    G->>F: PUT 设备，携带 If-Match
    F->>P: 锁定记录，读取当前版本
    alt 版本相符
        F->>P: UPDATE 并提交事务
        F-->>G: 200 和更新后的记录
        G-->>A: 返回保存结果
        A->>G: 立即请求最新快照
        G->>F: GET /snapshot
        F->>P: 同一只读事务读取两表
        F-->>G: 全量数据与行版本
        G-->>A: 更新缓存与界面
        B->>G: 到达下一次轮询时间
        G->>F: GET /snapshot
        F->>P: 读取已提交数据
        F-->>G: 返回新快照
        G-->>B: 显示 A 保存的修改
    else 版本已变化
        F-->>G: 409 更新冲突
        G-->>A: 提示刷新并核对记录
    end
```

**图 3　一次设备修改在两个客户端之间的传播过程。** 图中将两个独立 SSH 会话的网关归为同一个参与者。A 的提交成功时间和 B 的界面显示时间是两个不同的测量点。

### 7.3 快照、缓存和定时刷新

1. **首次连接。** `attach` 注册 QTimer 并立即调用 `poll`。QProcess 启动 OpenSSH，启用指定密钥、严格主机密钥检查和 6 秒连接超时。连接正常时，后续请求复用同一个 SSH 进程。
2. **读取一致快照。** `/snapshot` 在只读的 REPEATABLE READ 事务中按 ID 读取两张表，使两次查询看到同一个数据库快照。例如，读取设备后另一名用户立即新增设备和养护记录，这两条新记录会一同进入下一次快照。
3. **有变化才刷新。** 客户端比较返回值与上一份快照。相同时只更新同步状态。发生变化时，在内存 SQLite 事务中先删除养护记录、再删除设备，随后先插入设备、再插入养护记录，避免违反外键约束。
4. **控制刷新频率。** 定时器每 200 毫秒检查一次状态。上一轮同步完成约 5 秒后才发起下一次请求。已有待处理请求时先读取结果，打开模态对话框时暂缓自动刷新。用户可点击“立即同步”提前请求。
5. **提交后回读。** 写入成功后立即重新请求快照。若服务器已提交而回读中断，界面可能暂时仍显示旧数据。恢复连接后应先核对编号和历史，再决定是否补录。
6. **退出清理。** 关闭定时器和 SSH 子进程，清理临时密钥目录，释放内存数据库。下一次启动从服务器重新加载。

200 毫秒是客户端检查收发状态的间隔，5 秒是一次正常同步完成后到下次发起请求的等待时间。用户观察到的延迟还包括网络、数据库查询和界面更新。编辑窗口开启期间可能超过 5 秒。

### 7.4 同时修改同一记录时的处理

快照查询将 PostgreSQL 的 `xmin` 系统列转换成字符串 `version`。客户端以“所属设备 ID、当前行 ID”为键保存版本。设备自身的所属设备 ID 使用空值，养护记录则使用实际设备 ID，避免两张表相同数字的主键相互混淆。

假设 A 和 B 都读到了同一台设备，初始版本为 V1。B 先把安装位置从 T1 改为 T2，提交后记录拥有新版本 V2。A 仍携带 V1 保存。服务端用 `SELECT ... FOR UPDATE` 锁定目标行并读取当前版本。检测到 V1 与 V2 不同后返回 409，保留 B 的修改。A 应先保存好尚未提交的文字，关闭编辑窗口，刷新后在最新版上重新编辑。

这是一种基于版本比较的乐观并发控制。编辑表单停留期间不持有数据库行锁，提交时才短暂加锁。桌面网关对 PUT、DELETE 要求版本值。服务端直接调用时 `If-Match` 为可选参数，缺少该头会跳过版本判断。因此日后增加直接调用 API 的客户端时，需要统一版本提交规则。本文中的 V1、V2 仅用于说明先后关系。

### 7.5 Windows 打包与启动

在项目根目录的 Anaconda Prompt 中执行以下命令可生成同配置的预览版。构建结果先放在 `build\release`，验证后再发布到根目录。本次旧版保存在 `build\TrafficEquipment.before-remote.exe`。

```bat
cd /d D:\a_traffic_software
conda activate traffic
python -B algorithm\test_app.py
python -m PyInstaller --noconfirm --onefile --windowed --name TrafficEquipment --distpath build\release --workpath build\remote-work --specpath build algorithm\main.py
```

双击项目根目录的 `TrafficEquipment.exe` 进入远程版。启动所需的 Windows OpenSSH、已授权的密钥和已核对的 `known_hosts` 由使用环境提供。若直接在构建输出目录启动，需要确保该目录旁有相应的 `data\remote` 配置。运行 `TrafficEquipment.exe --local` 可进行独立的本地演示。详细界面操作见[功能手册](function.md)。

<a id="tests"></a>

## 8. 实验验证与结果分析

### 8.1 实测范围

以下数据取自本次开发过程中的迁移输出、HTTP 测试、两个 PySide6 实例的同步计时和打包后的进程检查。两个客户端运行在同一台 Windows 电脑上，分别使用独立的内存缓存和 SSH 进程，连接同一台 Ubuntu 服务器。双机跨网段测试、大量用户压力测试、长时间稳定性测试和断网恢复计时仍待补测。

| 编号 | 实验操作 | 结果及证据 |
| --- | --- | --- |
| T01 | 以应用账号登录数据库，执行两表增删改和约束测试 | 操作成功。重复编号触发唯一约束，带历史设备触发外键保护。建表阶段测试事务已回滚 |
| T02 | 批量导入并在提交后执行独立复核 | 54 行设备与 5 行养护记录逐字段一致，实际新增 ID 从 56 和 6 开始 |
| T03 | 分别用无令牌和有效令牌访问健康检查 | 无令牌返回 401，有效令牌返回 200 和 ok |
| T04 | 使用临时设备进行 HTTP 接口测试 | 设备新增、编号查询、详情、修改、重复拦截、统计、养护增改查删、保护性删除均按预期完成，临时记录已清除 |
| T05 | 运行本地测试集 | 8 项通过，涵盖本地业务逻辑及 Qt 离屏界面交互。该结果与下列远程联调分开统计 |
| T06 | 两个桌面实例分别连接服务器 | 首次同步约 1.50 秒，两个 SSH 子进程相互独立。设备及养护数据与迁移基线核对一致 |
| T07 | B 修改位置后，A 使用旧版本保存 | A 收到冲突提示，B 保存的 T2 得以保留 |
| T08 | 尝试删除仍有关联养护记录的临时设备 | 删除请求被拦截。先清理测试养护记录后，临时设备可删除 |
| T09 | 同时启动两个打包版 exe | 两个窗口均启动，服务端出现两个网关进程，两表读取计数继续增加，两个进程退出码均为 0 |
| T10 | 测试结束后检查数据库与服务 | 设备恢复至 54 台，养护记录恢复至 5 条，API 服务为 active |

### 8.2 双客户端同步计时

测试程序在写操作返回后启动计时，循环处理 Qt 事件，直到另一窗口满足预设条件。计时起点已经包含在写入方完成提交和回读之后，因此下表记录的是**写方法返回后，观察端还需等待的时间**。首次连接耗时单列在 T06。

| 测试动作 | 观察端通过条件 | 本次等待时间 |
| --- | --- | ---: |
| A 新增临时设备 | B 台账增至 55 条，可按临时编号查到 | 4.97 秒 |
| B 修改设备位置，A 随后尝试提交旧版本 | A 缓存显示 B 保存的 T2 | 0.23 秒 |
| A 新增养护记录 | B 的当前设备出现 1 条养护记录 | 4.95 秒 |
| B 修改养护结果 | A 显示更新后的处理结果 | 0.28 秒 |
| A 删除临时养护记录 | B 的当前设备养护列表清空 | 4.88 秒 |
| B 删除临时设备 | A 恢复到 54 行且查询不到临时编号 | 0.48 秒 |

六次观测范围为 0.23 至 4.97 秒。接近 5 秒的结果与定时轮询相符。较短的结果还受到刚好临近轮询时间、操作后立即回读以及冲突后提前刷新等因素影响。各动作只记录了一次，且客户端处于不同轮询阶段，不能据此推算单次 SQL 耗时、网络往返延迟或系统最大并发量。

### 8.3 实验中遇到的问题与处理

| 现象 | 定位依据 | 处理与复核 |
| --- | --- | --- |
| 桌面端首次远程连接失败 | Windows OpenSSH 报告临时私钥存在额外的 OWNER RIGHTS 权限 | `prepare_key` 按当前 Windows 用户 SID 设置临时目录与文件权限，清理额外权限项，复测读到 54 台设备 |
| SQLite 日期字段可存空字符串 | PostgreSQL 使用原生 date 和 timestamp 类型 | 迁移脚本将空日期转换成 NULL，接口模型沿用相同约定，客户端回显时转换时间分隔符 |
| 数据行数与最大主键不一致 | 54 行设备中最大 ID 为 55 | 使用历史序列与最大 ID 的较大值校正起点，新增试验返回 56 |
| 两个窗口可能基于旧内容同时保存 | 先提交者的记录版本发生变化 | 对更新和删除执行版本检查，旧版本返回 409，界面提示重新核查 |

### 8.4 局限与改进方向

- **数据量增长。** 当前每轮拉取两张表全部数据。即使缓存比较后跳过界面重绘，网络仍传输了完整快照。后续可按设备和养护记录的变更序号获取增量，配套记录删除事件，并保留全量恢复入口。
- **界面响应。** 定时读取由 Qt 定时器驱动，但写入和提交后回读会同步等待响应。网络较慢时窗口可能短时停顿。可将写入放入工作线程，并在请求完成前禁用重复提交。
- **权限与审计。** 当前授权主要通过客户端密钥和网关完成，多个客户端共享后端应用角色。若扩展到正式多人协作，可增加个人账号、分角色权限、操作日志及每人独立的身份标识。
- **备份恢复。** 初始 SQLite 快照只覆盖迁移时刻。远程开始写入后，应单独备份 PostgreSQL，并在独立测试库验证恢复结果。历史实验没有包含数据库灾难恢复演练。

<a id="report"></a>

## 9. 实验报告取材与答辩演示

### 9.1 与课程报告章节的对应关系

| 实验报告章节 | 建议引用内容 | 建议配图或证据 |
| --- | --- | --- |
| 概述与需求分析 | 第 1 节的共享台账场景、第 7.1 节的 R1–R7 映射 | 路网总览及四个功能入口 |
| 总体设计 | 第 2 节的三处数据、服务器组件和文件职责 | 图 1，说明 SSH、HTTP 和 SQL 各自运行的位置 |
| 数据库详细设计 | 第 3 节的数据字典、关系约束和索引，第 4 节的主键校正 | 图 2、两表结构、迁移复核输出 |
| 系统实现 | 第 5 至 7 节的请求模型、事务、网关、客户端刷新和冲突保护 | 图 3、设备编辑窗口、养护历史列表 |
| 系统测试与性能分析 | 第 8 节 T01–T10 和六次同步观测 | 两个客户端的同编号记录、冲突提示、同步时间表 |
| 实验总结 | 共享数据的收益、权限排障、全量快照代价与改进方向 | 结合小组实际分工补充个人贡献 |

Markdown 中的三幅图使用 Mermaid 编写。编入 Word 时可在支持 Mermaid 的预览器中分别导出图片，并按报告章节重新编号。截图时保留用于说明功能的编号、统计结果和同步时间，遮挡服务器地址、用户目录及认证信息。

### 9.2 可重复的答辩演示流程

1. **确认基线。** 打开两个远程客户端，等待左下角均显示“已同步”。记下当前设备总数 N。使用现场值作为基准，避免后续录入导致演示数字与历史测试表不同。
2. **演示共享与统计。** A 新增一台具有唯一编号的临时设备。B 等待自动刷新，按编号查询，并通过所属高速和类型核对数量。预期台账总数为 N + 1。
3. **演示并发冲突。** A 打开该设备编辑窗口并保持打开。B 修改安装位置并保存，随后 A 尝试基于旧表单提交。截图记录冲突提示。关闭 A 的编辑窗口并刷新，确认 B 的修改仍然存在。
4. **演示养护关联。** A 为临时设备新增养护记录，B 查看处理结果，尝试删除设备并确认拦截提示。核对设备统计数量仍为 N + 1。
5. **清理并复核。** 仅删除本轮新增的临时养护记录和临时设备，两个窗口刷新后总数应回到 N。记录实际操作结果和时间。

### 9.3 可用于实验总结的表述

本项目在原有桌面应用基础上增加了 PostgreSQL 集中存储与 FastAPI 服务。迁移程序保留设备主键及养护外键，对两张表执行日期类型转换和逐字段比对。桌面端读取同一时间点的设备及养护快照，复用原有查询、排序和统计逻辑。提交修改时，服务器比较记录版本并在事务内更新，从而识别并发编辑冲突。实验使用同一台电脑上的两个独立客户端验证了双向变更传播，六次操作后的观察等待时间为 0.23 至 4.97 秒。当前方案适合本次小规模台账演示，后续性能优化可重点考察全量同步的数据传输量和弱网下的界面响应。

## 10. 项目资料与实验依据

- 课程要求和报告模板见《交通软件设计综合实验任务书》（课程材料未随仓库发布）。
- 初版需求和验收条件见[项目总览](../../README.md)。本地版代码与测试说明见[程序说明](algorithm.md)。
- 界面结构与统计口径见[前端说明](frontend.md)。远程模式入口及操作步骤见[功能手册](function.md)。
- 数据库、后端和客户端实现可通过第 2.4 节链接定位。本文实测数据来自上述部署和联调过程。示例报文、复现命令与答辩演示步骤用于说明方法，提交实验报告时可补充现场截图及小组实际分工。

## 第五至第七阶段后端增量说明

本次升级沿用 PostgreSQL、FastAPI 和受限 SSH 网关。在原有用户表和业务表已就绪后，先在目标数据库执行 [management.sql](../../algorithm/backend/management.sql)，再一起部署 [api.py](../../algorithm/backend/api.py)、[auth.py](../../algorithm/backend/auth.py)、[management.py](../../algorithm/backend/management.py) 和 [gateway.py](../../algorithm/backend/gateway.py)。重启 traffic-api 后，桌面客户端需重新建立连接才能加载新的网关允许列表。

| 请求 | 使用权限与处理 |
| --- | --- |
| GET /snapshot | 登录后可用。可传 X-Revision，版本一致时省略设备与养护数组。 |
| GET /users | 管理员查询用户、角色、状态、最近登录时间和行版本。 |
| PUT /users/{uid} | 管理员提交 role、is_active 和 version。禁止操作自己，停用时删除目标会话。 |
| PUT /auth/me | 登录用户修改自己的 real_name、department 和 email。 |
| PUT /auth/password | 验证当前密码，更新密码哈希并删除该账号所有会话。 |
| GET /logs | 管理员按 keyword、action、page 查询，每页 20 条。 |

### 同步机制

[worker.py](../../algorithm/worker.py) 在专用 QThread 内创建并使用 RemoteService。网络请求串行执行，[window.py](../../algorithm/window.py) 只在没有待处理请求时启动下一次轮询。首次同步返回完整数据。设备或养护表发生写入时，PostgreSQL 语句级触发器在同一事务内递增 SyncRevision。查询使用可重复读事务，保证版本与业务数据一致。账号资料独立返回，因此只改角色时不用重新下载台账。

全局版本负责判断是否重新下载，行版本负责防止并发覆盖。编辑表单保留打开时的 xmin，网关将其作为 If-Match 转发。服务端锁定行后比较版本，冲突返回 409。当前实现仍然会在任一业务表有变化时传输完整台账，数据规模增大后可进一步设计按行增量接口。

### 权限与审计

用户权限由服务端检查。修改业务记录前在写入事务内再次锁定并核验操作者，角色调整还会检查目标行版本。OperationLog 与成功的业务写入在同一事务内提交。应用数据库角色只获得日志表查询和插入权限。日志包含操作者账号及 ID、操作、对象、说明与时间，不记录密码和会话凭证。

### 验证

在 traffic 环境进入 algorithm 目录，运行 `python -B -m unittest test_app test_worker`。离线测试覆盖基本业务、跳过重复快照、角色更新、记录冲突、保存后断线和失效会话清理。集成验收使用临时空库及独立回环端口，验证多账号读写权限、设备与养护写入、密码变更、停用与恢复、管理员自我保护、日志查询及翻页。验收后移除临时服务和数据库。
