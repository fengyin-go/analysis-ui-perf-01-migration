# 数据特征与分析中心

面向业务分析场景，提供数据特征工程、指标计算、分群圈选、实验分析和数据服务的数据分析平台

这是一个前后端分离的管理平台：前端 Vue 3 + Vite + TypeScript，后端 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/            每个业务模块一个页面
│   ├── src/api/              统一请求封装
│   ├── src/stores/           会话与筛选状态
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/          每个业务模块一组接口
│   ├── app/services/         业务规则与状态流转
│   └── app/store.py          内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## metrics-review 子目录部署

生产发布统一挂在 `/metrics-review` 子目录下，报表引擎与数据服务两个入口的
新地址分别是：

- 报表引擎：`/metrics-review/report_engine`
- 数据服务：`/metrics-review/data_service`

配套改造：

- `frontend/vite.config.ts` 的 `base` 默认 `/metrics-review/`（可用 `VITE_BASE` 覆盖），
  构建产物 `dist/index.html` 与懒加载页面资源都带 `/metrics-review/assets/` 前缀，
  子目录部署不再出现入口脚本 404 导致的空白页。
- vue-router 使用 `import.meta.env.BASE_URL` 作为 history base，侧边导航与
  懒加载 chunk 自动带前缀；`src/router/paths.ts` 维护旧书签路径清单。
- 旧根路径书签（`/report_engine`、`/data_service` 及全部业务路径、`/`）在
  dev/preview 由 Vite 中间件 302 到 `/metrics-review/<原路径>`；生产由
  FastAPI（`backend/app/main.py`）做同样的 302，并把 `frontend/dist` 托管在
  `/metrics-review` 下、对深链刷新回退 `index.html`；`main.ts` 还有一层
  客户端兜底跳转。旧书签因此仍进入原来的业务页面。
- `/metrics-review/api/*` 由后端中间件别名到 `/api/*`，前端请求仍走根相对
  `/api`，dev 代理与同站托管都可用。

生产构建并由后端同站托管：

```bash
cd frontend && npm ci && npm run build   # 产物在 frontend/dist，base=/metrics-review/
cd ../backend && ./run.sh                # uvicorn 同时提供 /api 与 /metrics-review 静态站
# 打开 http://127.0.0.1:8000/metrics-review/report_engine
# 旧书签 http://127.0.0.1:8000/report_engine 会 302 到新地址
```

## 报表发布申请与回执（DS-42 迁移场景）

同一数据集在切换子目录前后对应两个聚合版本：旧申请（如 `DS-42`）钉住原聚合
`AGG-DS42-V1`，切换时上线的新聚合为 `AGG-DS42-V2`，但新部署里的临时报表
不能替代原申请回执上的已确认报表。状态与回执持久化在
`backend/data/publication_workflow.json`，刷新页面或重启后端都不丢在途申请。

报表引擎侧：

| 方法与路径 | 说明 |
| --- | --- |
| `GET /api/report_engine/publications` | 发布申请列表（可按 `application_no/status/dataset_code` 过滤） |
| `POST /api/report_engine/publications` | 按原申请号提交申请；同号重复提交幂等，不重复建报表 |
| `GET /api/report_engine/publications/{申请号}` | 按原编号复查申请、钉住的原聚合与回执 |
| `POST /api/report_engine/publications/{申请号}/review` | 资格复核：`{decision|action}` 取 `确认资格` / `要求重新确认` / `驳回`（兼容英文 approve/needs_reconfirm/reject） |
| `POST /api/report_engine/publications/{申请号}/confirm`、`/reconfirm`、`/actions` | 确认 / 新入口重新确认 / 模块动作契约别名 |
| `POST /api/report_engine/migration/switch` | 管理员切换 `/metrics-review` 并发布数据集新版聚合 |
| `GET /api/report_engine/receipts/{回执号或申请号}` | 复查回执上的数据集与已确认报表 |

数据服务侧：

| 方法与路径 | 说明 |
| --- | --- |
| `GET /api/data_service/receipts/{申请号或回执号}` | 按原申请号查看：状态、回执、交付与 `claim_state`（`可领取`/`待确认`/`已领取`） |
| `GET /api/data_service/receipts?application_no=DS-42` | 同上的查询参数形式 |
| `POST /api/data_service/receipts/consume` | 消费回执（`{application_no}` / `{receipt_no}` / `{receipt}` 报文）；同一回执向同一数据服务重复投递只交付一份，重复请求返回同一 `delivery_id` 且 `duplicate=true` |
| `POST /api/data_service/claims` | 按原申请号领取；待确认时返回 `ok=false, code=PENDING_CONFIRMATION, claim_state=待确认`，不产生交付 |
| `GET /api/data_service/claims[/{申请号}]` | 已交付确认结果清单 / 按申请号核对实际报表与数据集 |
| `GET /api/data_service/waiting` | 正在等待领取的数据服务 |

前端两个页面分别新增「报表发布申请与资格复核」面板（`data-testid="pub-*"`、
`migration-switch`、`switch-*`）和「报表发布回执消费与领取」面板
（`data-testid="rcp-*"`、`dlv-row-*`、`waiting-service-*`），可直接按
DS-42 走完整时间线。业务规则集中在 `backend/app/services/publication.py`，
回归测试见 `backend/tests/test_metrics_review_workflow.py`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 指标工厂 | `metric_factory` | 指标定义 | 指标编码、指标名称、业务口径 |
| 数据集目录 | `dataset_catalog` | 数据集 | 数据集标识、数据集名称、所属主题 |
| 聚合引擎 | `aggregate_engine` | 聚合配置 | 配置名称、源数据集、聚合维度 |
| 分群构建 | `segment_builder` | 人群分群 | 分群编码、分群名称、筛选条件 |
| 分群对比 | `cohort_compare` | 对比任务 | 对比名称、分群A、分群B |
| 实验设计 | `experiment_design` | 实验方案 | 方案名称、实验假设、对照组 |
| 实验报告 | `experiment_report` | 实验报告 | 报告名称、绑定方案、实验周期 |
| 异常检测 | `anomaly_detect` | 检测配置 | 配置名称、监控指标、检测算法 |
| 下钻分析 | `drill_down` | 下钻路径 | 路径名称、根节点、下钻维度 |
| 滑动窗口 | `rolling_window` | 窗口配置 | 窗口名称、窗口类型、窗口大小 |
| 数据服务 | `data_service` | 服务接口 | 接口名称、数据来源、QL模板 |
| 标签体系 | `tag_system` | 标签定义 | 标签编码、标签名称、标签层级 |
| 查询构建 | `query_builder` | 查询模板 | 模板名称、目标数据集、查询条件 |
| 报表引擎 | `report_engine` | 报表配置 | 报表名称、数据来源、图表类型 |
| 缓存管理 | `cache_mgr` | 缓存配置 | 缓存键、数据范围、过期策略 |
| 数据质量 | `data_quality` | 质量检查 | 检查名称、目标数据集、检查规则 |
| 任务编排 | `scheduler` | 编排任务 | 任务名称、DAG流程、触发条件 |
| 数据回填 | `data_backfill` | 回填任务 | 回填范围、目标数据集、回填时段 |
| 分析审计 | `audit_log` | 操作日志 | 操作时间、操作人、操作类型 |
| 洞察面板 | `insight_board` | 洞察卡片 | 卡片名称、数据来源、分析类型 |

## 约定

- 每个模块的前端页面在 `frontend/src/views/<模块>/index.vue`，后端接口在
  `backend/app/routers/<模块>.py`，业务规则在 `backend/app/services/<模块>.py`。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

