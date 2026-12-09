"""数据特征与分析中心 后端服务入口。

启动：uvicorn app.main:app --host 127.0.0.1 --port 8000
健康检查：GET /api/health

metrics-review 子目录迁移后，本服务同时承担生产入口的静态托管：

* 前端构建产物（frontend/dist）挂载在 ``/metrics-review`` 下，深链刷新回退到
  index.html，入口脚本与懒加载页面资源都从 ``/metrics-review/assets`` 取；
* 旧书签（``/report_engine``、``/data_service`` 等根路径）302 到
  ``/metrics-review/<原路径>``，分析员的旧链接仍进入原业务页面；
* ``/metrics-review/api/*`` 与 ``/api/*`` 指向同一套后端接口。
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse

from app.config import settings
from app.routers import ROUTERS
from app.store import store

app = FastAPI(title="数据特征与分析中心", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for module in ROUTERS:
    app.include_router(module.router)


# ── metrics-review 子目录部署 ────────────────────────────────────────────

METRICS_REVIEW_BASE = "/metrics-review"
FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"

# 与 frontend/src/router/index.ts 的业务路径保持一致（旧书签清单）。
LEGACY_PAGE_PATHS = [
    "/",
    "/metric_factory",
    "/dataset_catalog",
    "/aggregate_engine",
    "/segment_builder",
    "/cohort_compare",
    "/experiment_design",
    "/experiment_report",
    "/anomaly_detect",
    "/drill_down",
    "/rolling_window",
    "/data_service",
    "/tag_system",
    "/query_builder",
    "/report_engine",
    "/cache_mgr",
    "/data_quality",
    "/scheduler",
    "/data_backfill",
    "/audit_log",
    "/insight_board",
]


@app.middleware("http")
async def metrics_review_api_alias(request: Request, call_next: Any) -> Any:
    """让 /metrics-review/api/* 复用 /api/* 的同一套路由。"""
    path = request.scope.get("path", "")
    if path.startswith(f"{METRICS_REVIEW_BASE}/api/"):
        request.scope["path"] = path[len(METRICS_REVIEW_BASE):]
    return await call_next(request)


@app.get("/api/health")
def health() -> dict[str, object]:
    """健康检查：确认服务已经监听、示例数据已经就绪。"""
    return {"ok": True, "app": settings.app_name, "modules": len(store.module_names())}


@app.get("/api/overview")
def overview() -> dict[str, object]:
    """运营概览：把各业务模块的待处理量汇总成看板卡片。"""
    return store.overview()


def _legacy_redirect(target_path: str) -> RedirectResponse:
    if target_path == "/":
        destination = f"{METRICS_REVIEW_BASE}/"
    else:
        destination = f"{METRICS_REVIEW_BASE}{target_path}"
    return RedirectResponse(url=destination, status_code=302)


# 旧书签：根路径业务页 → 子目录同名页面（必须在 SPA 兜底之前注册）。
@app.get("/", include_in_schema=False)
def legacy_root() -> RedirectResponse:
    return _legacy_redirect("/")


for _legacy_path in LEGACY_PAGE_PATHS[1:]:
    def _legacy_page(_request: Request, _path: str = _legacy_path) -> RedirectResponse:
        return _legacy_redirect(_path)

    app.add_api_route(
        _legacy_path,
        _legacy_page,
        methods=["GET"],
        include_in_schema=False,
    )


if FRONTEND_DIST.is_dir():
    @app.get(f"{METRICS_REVIEW_BASE}/", include_in_schema=False)
    def metrics_review_index() -> FileResponse:
        """子目录入口 HTML（资源引用带 /metrics-review/ 前缀）。"""
        return FileResponse(FRONTEND_DIST / "index.html")

    @app.get(f"{METRICS_REVIEW_BASE}/{{full_path:path}}", include_in_schema=False)
    def metrics_review_spa(full_path: str) -> FileResponse:
        """子目录静态资源 + SPA 深链回退：刷新 /metrics-review/report_engine 等不 404。"""
        dist_root = FRONTEND_DIST.resolve()
        candidate = (FRONTEND_DIST / full_path)
        try:
            resolved = candidate.resolve()
            resolved.is_relative_to(dist_root)
        except OSError:
            return FileResponse(FRONTEND_DIST / "index.html")
        if resolved.is_file():
            return FileResponse(resolved)
        # 非文件路径（前端路由深链）统一回退入口，由 vue-router 接管。
        return FileResponse(FRONTEND_DIST / "index.html")
else:
    @app.get(f"{METRICS_REVIEW_BASE}/{{full_path:path}}", include_in_schema=False)
    def metrics_review_missing_build(full_path: str) -> dict[str, str]:
        """未构建前端时给出可读提示，而不是空白页。"""
        return {
            "ok": False,
            "message": (
                f"未找到前端构建产物 {FRONTEND_DIST}；请先在 frontend 执行 "
                "npm run build（base=/metrics-review/），或使用 npm run dev 访问 "
                f"http://127.0.0.1:5173{METRICS_REVIEW_BASE}/"
            ),
        }
