# 智能用药计划管理后端

面向中国家庭的用药计划工具：老人或经老人明确授权的家属可以维护计划，系统按日生成
服药任务、到点进入提醒状态、记录服药结果并判断漏服。OCR 只生成待人工核对的录入
草稿，不提供诊断、处方建议或自动用药决策。

## 当前能力

- 用户注册、登录、JWT 鉴权、修改密码后撤销旧 Token。
- 登录 Redis 限流、连续失败临时锁定、自助冻结、软注销、忘记/重置密码、安全审计。
- 多老人、多家属家庭组；健康数据另用老人—家属直接授权控制。
- 家属权限范围：查看用药、管理计划、确认服药、查看 OCR。
- 用户自建药品的新增、查询、修改和软删除。
- 用药计划 CRUD、多时间、星期、起止日期、剂量、说明和迟服窗口。
- 每日幂等生成任务、启动补偿、每分钟扫描、提醒、漏服和补服状态机。
- Redis 今日任务缓存、防重复提醒锁和独立调度器租约。
- OCR 加密草稿、纠错、人工确认和一草稿一计划约束。
- 42 个 OpenAPI 路径、52 个操作，Swagger 接口名称均为中文。

设备/仓位、外部通知渠道、MQTT/硬件协议、管理后台和医生流程不属于当前模块。
设备相关公开 API、Service 和调度任务已经移除；底层表和历史迁移只作为共享数据库
契约保留，等待设备模块开发者接管。

## 技术栈

- FastAPI、Pydantic
- SQLAlchemy、MySQL 8；测试使用 SQLite
- Alembic
- JWT、Passlib PBKDF2
- Redis
- APScheduler（独立进程，不随 Web worker 启动）
- CnOCR、Pillow、Fernet（OCR 为可选重依赖）
- Pytest

## 目录边界

```text
main.py                 组装 FastAPI、路由、中间件和健康检查
core/                   配置、时间、依赖、Redis、全局异常
models/                 SQLAlchemy 表、索引、约束；不处理 HTTP
schemas/                请求/响应结构和字段校验；不访问数据库
routers/                HTTP 参数、鉴权依赖、状态码和响应组装
services/               权限、事务、状态机、幂等、缓存和业务规则
migrations/             只追加的数据库版本历史
scripts/                初始化、迁移、调度、验证和契约导出命令
docs/openapi.json       前后端联调契约快照
tests/                  成功、越权、并发边界和依赖降级回归测试
```

Router 不直接实现业务规则；Service 不依赖 HTTP Request；Model 不调用 Service；
Schema 不查询数据库。跨模块调用必须走公开 Service，不能复制权限判断或状态转换。

## 家庭权限

“同属一个家庭”只表示成员组织关系，不自动开放健康数据。老人必须单独建立
`Relationship`，并选择授权范围：

- `view_medication`：查看计划、任务和提醒。
- `manage_plan`：新增、修改、停用计划。
- `confirm_take`：代老人确认服药或补服。
- `view_ocr`：查看敏感 OCR 草稿和原图。

默认只授予查看用药和管理计划；确认服药和 OCR 默认关闭。老人可以查看自己的
全部授权，家属只能看到自己的关系记录，不能枚举其他家属。

## 调度部署

Web 进程只运行 HTTP：

```text
uvicorn main:app --host 127.0.0.1 --port 8000
```

调度器必须作为独立进程运行：

```text
python -m scripts.run_scheduler
```

调度器先用 Redis `SET NX EX` 获取租约，并用 Lua 原子续约/释放。多个实例同时启动时
只有一个持有租约；Redis 不可用或租约丢失时调度器失败关闭，避免多个 Web worker
各自扫描和重复提醒。数据库唯一约束仍是任务幂等的最终防线。

## MySQL 与 Redis

当前原型使用真实基础设施：

- MySQL 8.0.46，数据库 `medicine_backend`
- 应用账户 `medicine_app`：仅 SELECT/INSERT/UPDATE/DELETE
- 迁移账户 `medicine_migrator`：仅该库所需 DML/DDL
- Redis/Memurai：`127.0.0.1:6379`
- Alembic：`20260730_0008 (head)`，21 张表

MySQL 项目账户密码保存在当前 Windows 用户的凭据管理器中，`.env` 只保存无密码
连接地址和凭据名称，不包含 MySQL 明文密码。JWT 当前仍使用公开原型字符串，OCR
加密关闭，因此这套配置只适合本地原型。SQLite `prototype_medicine.db` 仍保留，
但当前进程不再连接它。

全新环境运行：

```text
python -m scripts.configure_mysql --gui-password
python -m alembic upgrade head
python -m scripts.verify_infrastructure
```

已存在数据库但需要恢复本机连接时运行：

```text
python -m scripts.restore_mysql_credentials --gui-password
```

脚本只在本机密码框中读取 root 密码，轮换项目账户后把密码写入 Windows 凭据管理器。
启动 Web、调度器和 Alembic 的 Windows 用户必须与保存凭据的用户一致。

旧 `medicine` 库是早期 `create_all()` 生成的非迁移结构，数据被完整保留；当前应用
已切换到干净的 `medicine_backend`，项目账户对旧库的权限已撤销。不要把旧库直接
`stamp head`，其列结构与当前模型不兼容。

`.env` 包含真实密钥且已忽略，禁止上传 GitHub。上传前只提交 `.env.example`。

## 密码重置边界

后端已经实现一次性哈希令牌、15 分钟有效期、请求冷却、旧令牌失效、重置后撤销旧
JWT，以及统一的“不泄露账户是否存在”响应。开发测试可以显式开启
`PASSWORD_RESET_EXPOSE_TOKEN`；生产环境会拒绝此配置。

当前没有短信/邮件服务和已验证恢复手机号/邮箱，因此生产重置令牌的投递渠道仍需与
通知模块联调。没有投递渠道时，接口存在不等于完整找回闭环。

## 前后端契约

时间滚轮由前端实现，后端接收标准时间值；显示可中文化，但传输继续使用稳定枚举：

- 时间：`HH:mm` / OpenAPI `time`
- 星期：`MON` 至 `SUN`，兼容旧 `0..6`
- 状态：`waiting/reminding/taken/taken_late/missed/cancelled`
- 请求和响应中的自由文本可使用中文 UTF-8

接口变更后必须执行：

```text
python -m scripts.export_openapi
python -m pytest tests/test_openapi_contract.py -q
```

前端以 `docs/openapi.json` 为联调基线。新增字段优先保持兼容；删除、改名或收紧字段
必须先做契约评审。

## 验证

```text
python -m pytest -q
python -m alembic current
python -m alembic check
python -m scripts.verify_infrastructure
```

当前结果：40 项测试通过；真实 MySQL 注册、登录、JWT 身份查询和账号注销通过；真实 Redis
租约互斥、续约和接管通过；SQLite 迁移完成升级、检查、降级、再升级往返。

完整审查、完成度、风险与逐文件摘要见 `PROJECT_REVIEW.md`。
