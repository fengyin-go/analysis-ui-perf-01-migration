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

