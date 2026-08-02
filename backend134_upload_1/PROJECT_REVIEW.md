# 智能用药后端严格审查

审查日期：2026-07-30  
审查口径：当前工作区、真实 MySQL/Redis 验证和 40 项自动化测试。未执行 Git
stage、commit 或 push。

## 1. 结论与完成度

核心链路已经能运行：

```text
注册/登录
  -> 老人建立家属授权
  -> 老人或获授权家属配置计划
  -> 独立调度器幂等生成当天任务
  -> 到点提醒状态
  -> 服药 / 漏服 / 窗口内补服
  -> 用药与安全审计记录
```

不能把“代码较完整”表述为“整个产品完成”。三个口径必须分开：

- 当前负责人核心范围：约 **94%**。
- 原六周完整系统：约 **82%**。
- 生产就绪度：约 **65%**。

生产差距主要不是继续堆 CRUD，而是前端契约实联调、短信/微信/App 通知投递、部署
监控、备份恢复、压测、真实 OCR 数据集、隐私合规和外部硬件链路。

| 阶段 | 完成度 | 已完成 | 尚未闭环 |
|---|---:|---|---|
| 1 初始化/数据库 | 96% | FastAPI、MySQL 8.0.46、Redis、21 张迁移表、Swagger、环境配置 | GitHub 由用户上传；需团队部署环境复验 |
| 2 用户系统 | 94% | 注册、登录、JWT、限流、临时锁、冻结、改密撤销 Token、重置令牌、安全审计 | 真实短信/邮件投递、客服解冻流程 |
| 3 计划/药品基础 | 93% | 计划 CRUD、多时间/星期/剂量/日期；自建药品 CRUD | 系统药品主数据和标准库尚未接入 |
| 4 定时任务 | 95% | 每日生成、启动补偿、每分钟扫描、状态机、独立调度、Redis leader lease | 生产进程守护、告警和集群故障演练 |
| 5 漏服/日志/Redis | 88% | missed、taken_late、提醒/用药/安全日志、缓存和锁 | 通知 outbox、审计归档和运营告警 |
| 6 联调/稳定性 | 62% | 40 项测试、真实 MySQL/Redis 冒烟、OpenAPI 快照 | 真实前端、MQTT、通知、弱网和压测 |
| OCR 扩展 | 78% | 加密草稿、纠错、确认、单药限制、一草稿一计划 | 真实处方准确率、异步推理、对象存储 |

## 2. 架构与模块边界

当前应继续保持模块化单体，不应提前拆微服务：

1. 身份安全：`user/profile/security_audit/login_protection/password_reset`。
2. 家庭授权：`family/relationship`。
3. 用药计划：`medicine/medicine_plan_times`。
4. 任务执行：`task/reminder/medicine_log/task_state_machine`。
5. OCR 录入：`ocr_provider/storage/extractor/service`。
6. 基础设施：`config/database/redis/scheduler_lease/migrations`。

分层硬边界：

- `routers/`：解析 HTTP、注入用户和 DB、调用 Service、返回状态码。
- `services/`：权限、事务、幂等、状态转换和外部能力适配。
- `models/`：持久化结构、索引和约束，不处理请求。
- `schemas/`：输入输出结构和基础校验，不查询数据库。
- `core/`：跨业务基础设施，不包含具体用药流程。

这套结构足以支撑现阶段 1 至 3 名后端协作。设备/药仓公开模块已经移除，底层模型和
历史迁移仅保留为共享契约。后期维护风险主要来自多个 Service 自行提交事务，以及
外部通知尚无 outbox；不是目录层级本身的问题。

## 3. 家庭权限方案

家庭成员身份与健康数据授权分离：

- Household 只负责“谁属于哪个家庭”和互动组织。
- Relationship 负责“哪位老人允许哪位家属做什么”。
- 同一家庭不自动获得老人健康数据。
- 老人本人拥有自己资源的全部权限。
- 家属必须有直接关系及对应 scope。
- 默认 scope：`view_medication`、`manage_plan`。
- 默认关闭：`confirm_take`、`view_ocr`。
- 家属只能查看自己的授权记录，不能枚举老人绑定的其他家属。
- 老人可随时修改或撤销 scope，后续请求立即重新鉴权。

当前绑定由老人输入家属账号 ID 并直接授权。产品化前可增加“老人邀请—家属接受”
流程，避免误绑账号；但不能用家庭组审批代替老人对健康数据的明确授权。

## 4. 状态机与幂等

```text
执行时间前                       waiting
到点且未超过提醒窗口             reminding
超过窗口未确认                   missed
waiting/reminding 确认           taken
missed + 允许补服 + 未过截止      taken_late
计划停用/删除且任务未完成         cancelled
```

只有尚未执行的任务允许修改。任务保存计划快照，修改计划不会篡改历史。每天 00:00
生成当天任务，调度器启动时补偿，当天新增/修改计划也协调未来任务。数据库唯一约束
`(plan_id, scheduled_time)` 是生成幂等最终防线。

Redis 防重复提醒锁只能做优化，不能取代数据库事实。当前扫描失败后锁 TTL 内可能延迟
重试；最终通知模块应采用数据库 outbox + 独立消费者。

## 5. 多进程调度结论

原问题成立：APScheduler 跟随 FastAPI 启动时，Uvicorn 每个 worker 都会启动一套
任务。当前已经修复：

- `main.py` 不再导入、构建或启动 APScheduler。
- `python -m scripts.run_scheduler` 是唯一调度入口。
- Redis 租约使用随机 owner、NX/EX 获取、Lua 比对 owner 后续约和释放。
- Redis 不可用时拒绝启动；租约丢失时关闭调度器。
- 真实 Redis 验证结果：首实例成功、次实例拒绝、续约成功、释放后接管成功。

部署时 Web 可以多 worker；调度器仍只部署一个逻辑实例。即使误启多个，租约只允许
一个工作。仍需用进程管理器配置自动重启、日志和告警。

## 6. 账户安全结论

已完成：

- username + 客户 IP 的 Redis 登录限流。
- 已知账户的数据库连续失败计数和临时锁定，Redis 故障时仍有保护。
- 可信代理白名单；非可信来源的 `X-Forwarded-For` 被忽略。
- 自助冻结使已有 Token 立即失效。
- 修改密码、重置密码递增 `token_version`，旧 Token 立即失效。
- 重置令牌只存 SHA-256 摘要、一次性、有效期和请求冷却。
- 忘记密码统一响应，不暴露用户名是否存在。
- 注册、登录、限流、改密、冻结、重置和家庭授权写安全审计。

未闭环：

- 当前用户模型没有已验证手机号/邮箱，真实重置令牌无法投递。
- 开发可显式返回令牌，生产配置禁止返回。
- 安全审计尚无保留期、脱敏导出和管理员调查界面。
- 自助冻结通过持有恢复渠道完成密码重置后解冻；后台风控冻结应另设不可自助解冻类型。

## 7. 真实基础设施结果

- MySQL 8.0.46：已连接。
- 当前库：`medicine_backend`。
- 当前账户：`medicine_app@localhost`。
- 应用授权：仅当前库 SELECT/INSERT/UPDATE/DELETE。
- 迁移账户：独立 `medicine_migrator`。
- 迁移：`20260730_0008 (head)`，`alembic check` 无差异。
- 表：21 张。
- Redis/Memurai：PING 成功。
- API：真实 MySQL 上注册 201、登录 200、账号注销 200。
- 测试账号已删除。

当前原型已经恢复连接真实 MySQL。项目账户密码只保存在当前 Windows 用户的凭据
管理器中；`.env` 使用无密码 URL 和凭据名称，不保存 MySQL 明文密码。JWT 仍为公开
原型字符串、OCR 加密关闭，所以该配置不属于生产配置。SQLite 原型库继续保留但
当前进程不连接它。

旧 `medicine` 库有早期非迁移结构和历史数据。它没有被删除、改表或迁移；项目账户
访问权已撤销。不能直接给它 `alembic stamp head`，否则会掩盖列结构冲突。

第 0003 迁移在真实 MySQL 揭示了非事务 DDL 的半完成问题，已改为可重试并修正
DATE 默认表达式。之后真实 MySQL 成功升级至 head；SQLite 也完成
`upgrade -> check -> downgrade base -> upgrade`。

## 8. 前端契约

- 42 个路径、52 个 HTTP 操作。
- 所有操作都有中文 Swagger 名称。
- `docs/openapi.json` 是当前快照。
- `test_openapi_contract.py` 会阻止未确认的契约漂移。
- 自由文本支持中文；星期和状态仍使用稳定英文代码。
- 时间滚轮属于前端交互，后端接收标准时间。

旧 URL、请求字段是否全部兼容，不能只靠当前测试断言。仓库最初原型的部分非 REST
路径已被替换；若旧前端已使用，应做一次实际 OpenAPI diff，并决定增加 deprecated
兼容路由还是统一升级前端。

## 9. Review 五项

### 1）是否超出指令

本轮改动集中于用户要求的真实 MySQL、账户安全、家庭权限、调度器拆分、契约和测试。
没有实现医生、AI 用药决策、MQTT、硬件协议、真实通知或管理后台。

### 2）是否改了不该改的文件

没有改 Git 历史、没有提交、没有 push。旧 MySQL 数据未删除。为接入真实基础设施，
合理修改了配置、迁移、模型、用户/家庭/任务 Service、Router、测试和文档。

工作区在本轮前已存在大量未提交改动，不能把整个 diff 误称为本轮单一变更。上传
GitHub 前必须人工确认 `.env`、数据库文件、上传图片和缓存均未纳入。

### 3）接口和数据是否兼容

- 原登录响应 `access_token/token_type` 保留。
- 关系响应新增 `scopes`，属于加字段。
- 关系更新仍支持只改称谓，同时可改 scopes。
- 原计划 `time` 与新 `times` 兼容。
- 旧 Token 无 `ver` 时按 0 处理；改密后统一失效。
- 新安全接口均为新增路径。

风险：旧前端若假设“同家庭即有全部权限”，现在会收到 403；这是主动修复越权，不应
为了兼容恢复不安全行为。

### 4）异常状态是否处理

已覆盖未登录、Token 失效、冻结/临时锁、限流、错误密码、过期/重复重置令牌、越权、
重复绑定、Redis 故障、调度租约竞争、任务非法转换、漏服/补服窗口、OCR 失败等。

仍缺外部通知失败补偿、数据库长时间断线重试策略、审计存储满告警、OCR 对象存储故障
和真实硬件离线全链路。

### 5）是否新增重复逻辑

权限集中在 `RelationshipService`，状态集中在 `TaskStateMachine`，调度租约集中在
`SchedulerLease`，安全审计集中在 `SecurityAuditService`。删除了
`schemas/user.py` 中重复的 `RelationCreate`。

运维脚本共享 MySQL 账户配置函数，未复制密码或把 root 密码写入磁盘。剩余债务是
Service 内多点 `commit()`；设备与药仓只剩共享底层模型，不再由本模块扩展。

## 10. 本轮逐文件改动摘要

| 文件 | 改动/原因 | 潜在风险与测试 |
|---|---|---|
| `core/config.py` | dotenv、安全阈值、MySQL 连接池、调度租约、可信代理配置及生产校验 | 环境值错误会拒绝启动；测试配置校验 |
| `core/credential_store.py` | 从当前 Windows 用户凭据管理器读取 MySQL 密码 | 换用户或删除凭据后会拒绝启动 |
| `database.py` | MySQL `pool_pre_ping/recycle` 和 `+08:00` 会话时区 | 云数据库若禁止设置时区需调整；真实连接已验证 |
| `.env.example` | 增加账户安全、代理、调度和数据库配置 | 不能提交真实 `.env` |
| `requirements.txt` | 增加 python-dotenv | 需团队锁定依赖版本 |
| `migrations/env.py` | 迁移使用独立迁移账户 URL | 两个 URL 配错会导致权限或连接失败 |
| `migrations/...0003...py` | MySQL DATE 默认兼容、非事务 DDL 可重试 | 已做真实 MySQL和 SQLite 往返 |
| `migrations/...0007...py` | 用户安全列、权限 scope、行为人日志、重置令牌、安全审计 | 上线前先备份再迁移 |
| `migrations/...0008...py` | 账号软注销与自建药品归属/软删除 | 真实 MySQL 恢复时必须先执行迁移 |
| `models/user.py` | 冻结、失败计数、临时锁、软注销和匿名化状态 | 冻结语义需区分自助/风控 |
| `models/security.py` | 密码重置令牌与安全审计表 | 需后续归档策略 |
| `models/relationship.py` | 五个老人维度授权 scope | 默认值需与产品确认 |
| `models/medicine.py` | 增加自建药品归属和软删除状态 | 系统药品 created_by 为空且只读 |
| `models/medicine_log.py` | actor、role、source | 历史行 source 默认为 system |
| `models/__init__.py` | 注册新安全模型 | 防止迁移漏 metadata |
| `schemas/user.py` | 忘记/重置/冻结/注销请求；删除重复 RelationCreate | 注销要求密码和固定中文确认语 |
| `schemas/drug.py` | 药品新增和修改结构 | 系统药品标准字段仍不足 |
| `schemas/relationship.py` | scope 白名单和更新校验 | 新 scope 需同步前端 |
| `routers/user.py` | 新安全接口、软注销、真实 IP、可信代理链 | 反代部署必须配置白名单 |
| `routers/relationship.py` | 返回/更新 scope，中文 Swagger 名称 | 老接口收到新增字段 |
| `routers/medicine.py` | 区分查看/管理计划权限 | 无 scope 的旧家属会 403 |
| `routers/task.py` | 查看与代确认权限分离 | 前端需提示老人授权 |
| `routers/drug.py` | 自建药品新增、查询、修改和软删除 | 不允许修改他人或系统药品 |
| `routers/ocr.py` | OCR 敏感查看 scope | 原图仍属高敏数据 |
| `services/login_protection_service.py` | Redis 限流，失败时 DB 保护降级 | 分布式攻击仍会触发账户锁 |
| `services/password_reset_service.py` | 哈希一次性令牌、冷却、失效和审计 | 缺真实投递渠道 |
| `services/security_audit_service.py` | 统一安全事件写入和本人查询 | detail 为 JSON 字符串，后续可结构化 |
| `services/user_service.py` | 登录锁、冻结、改密/重置撤销 Token、审计 | 并发语义依赖 MySQL 行锁 |
| `services/relationship_service.py` | 健康授权不再继承家庭组；最小可见 | 属主动权限收紧 |
| `services/medicine_service.py` | 权限 scope 和行为人日志 | 需继续避免跨 Service 多次提交 |
| `services/task_*` | 查询/操作 scope、actor/source | outbox 尚未完成 |
| `services/scheduler_lease.py` | Redis leader lease | Redis 故障时调度停止是刻意 fail-closed |
| `services/scheduler_runtime.py` | 独立 APScheduler 生命周期和续约 | 需进程守护与告警 |
| `main.py` | 移除内嵌调度，只保留 Web 装配 | 部署必须另启 scheduler |
| 设备/药仓 Router、Schema、Service | 从当前模块删除，不再出现在 Swagger | 底层表和迁移保留给其他开发者 |
| `scripts/run_scheduler.py` | 独立调度入口 | 不要由每个 Web worker 调用 |
| `scripts/configure_mysql.py` | GUI 密码、最小权限账户、迁移和修复模式 | root 仅进程内使用 |
| `scripts/restore_mysql_credentials.py` | 轮换项目账户并把密码保存到 Windows 凭据管理器 | 仅适用于 Windows 本地开发 |
| `scripts/adopt_clean_mysql_database.py` | 保留旧库、创建/切换新库、撤销旧授权 | 旧数据未自动迁移 |
| `scripts/verify_infrastructure.py` | 不泄密的 DB/Redis/迁移/授权验证 | 表计数会扫描各表 |
| `scripts/export_openapi.py` | 导出前端契约快照 | 接口变更后需主动重导 |
| `docs/openapi.json` | 当前 42 路径/52 操作契约 | 应与前端共同评审 |
| `tests/test_account_security.py` | 锁定、限流、冻结、重置和审计 | 通知投递未覆盖 |
| `tests/test_family_permissions.py` | scope 和家属不可枚举他人关系 | 邀请接受流程未覆盖 |
| `tests/test_scheduler_lease.py` | 多实例互斥 | 已额外做真实 Redis 验证 |
| `tests/test_client_ip.py` | 防伪造代理 IP | 生产代理链需实测 |
| `tests/test_openapi_contract.py` | 契约快照和中文名称 | 有意变更需更新快照 |
| 账号注销/药品测试 | 匿名化、Token 撤销、所有者阻断、药品越权 | 40 项整体回归通过 |
| `README.md` | 更新真实启动、权限、调度和基础设施事实 | 后续变更必须同步 |
| `.gitignore` | 忽略真实环境、测试 DB 和迁移临时 DB | 上传前仍要检查 Git 状态 |

## 11. 当前阶段下一步

1. 前端基于 `docs/openapi.json` 联调用户、家庭授权、计划和任务。
2. 选定短信/邮件/企业微信等恢复渠道，增加已验证联系方式和异步投递。
3. 通知模块实现 outbox、消费者、重试、去重和失败告警。
4. 用进程管理器部署 Web 与 scheduler 两类进程，并做 Redis/DB 故障演练。
5. 与设备开发者冻结 MQTT topic、QoS、消息 ID、幂等和离线语义。
6. 用脱敏真实图片评估 OCR 字段级准确率；OCR 始终保留人工确认。
7. 上传 GitHub 前检查 `.env`、数据库、OCR 图片、缓存和混合改动边界；本轮不代替用户提交。

本机 8000 端口目前存在 Windows 残留监听记录，旧 PID 已不存在且 HTTP 不可用。当前
真实 MySQL 原型服务临时运行在 8001；关闭残留终端或重启系统后再恢复 8000。此问题属于本机进程
状态，不是 FastAPI 路由或 MySQL 连接失败。
