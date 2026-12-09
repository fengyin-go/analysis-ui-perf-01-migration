"""数据服务接口：维护服务接口，覆盖发布接口、下线接口等动作。

metrics-review 迁移后新增「消费报表发布回执 / 按原申请号领取」契约：
回执上的数据集与已确认报表可复查，同一回执重复投递只交付一份。
"""
from __future__ import annotations

import csv
import io
from typing import Any

from fastapi import APIRouter, Body, HTTPException, Query, Request
from fastapi.responses import StreamingResponse

from app.schemas import ActionPayload, ActionResult, EntryPayload, PageResult
from app.services.data_service import DataServiceService
from app.services.publication import workflow

router = APIRouter(prefix="/api/data_service", tags=["数据服务"])

service = DataServiceService()

LIST_FIELDS = ["接口名称", "数据来源", "QL模板", "参数定义", "缓存策略", "调用限频", "版本号"]
STATUSES = ["草稿", "测试中", "已发布", "已下线"]


def query_filters(request: Request) -> dict[str, str]:
    """只接受当前模块声明过的字段，忽略分页等保留参数。"""
    return {
        key: value.strip()
        for key, value in request.query_params.items()
        if key in LIST_FIELDS and value.strip()
    }


@router.get("", response_model=PageResult[dict])
def list_entries(
    request: Request,
    keyword: str | None = Query(default=None, description="按接口名称检索"),
    status: str | None = Query(default=None, description="草稿、测试中、已发布、已下线"),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=200),
) -> PageResult[dict]:
    """按页面字段、接口名称关键字与状态过滤数据服务列表。"""
    items, total = service.list_entries(
        filters=query_filters(request), keyword=keyword, status=status, page=page, size=size)
    return PageResult(items=items, total=total, page=page, size=size)


@router.get("/export")
def export_entries(
    request: Request,
    keyword: str | None = Query(default=None),
    status: str | None = Query(default=None),
) -> StreamingResponse:
    """下载当前筛选条件下的 UTF-8 CSV；必须声明在 /{entry_id} 之前。"""
    items, _ = service.list_entries(
        filters=query_filters(request), keyword=keyword, status=status, page=1, size=1000000)
    output = io.StringIO()
    output.write("﻿")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["id", *LIST_FIELDS, "status"])
    for item in items:
        row = []
        for value in [item.get("id"), *(item.get(field, "") for field in LIST_FIELDS), item.get("status", "")]:
            text = "" if value is None else str(value)
            row.append("'" + text if text.startswith(("=", "+", "-", "@")) else text)
        writer.writerow(row)
    return StreamingResponse(
        iter([output.getvalue()]), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="data_service.csv"'})


# ── 回执/领取的单段字面量路由必须声明在 /{entry_id} 之前 ──────────────────

@router.get("/receipts")
def query_receipts(
    request: Request,
    application_no: str | None = Query(default=None, description="按原申请号（如 DS-42）查看"),
) -> dict[str, Any]:
    """数据服务按原申请号查看回执与领取状态；不带编号时列出全部回执。"""
    key = application_no or request.query_params.get("no") or request.query_params.get("q")
    if key:
        return workflow.query_for_data_service(key)
    items = workflow.list_receipts()
    return {"items": items, "total": len(items)}


@router.get("/claims")
def list_claims(application_no: str | None = Query(default=None)) -> dict[str, Any]:
    """数据服务已收到的确认结果交付清单（可按原申请号过滤）。"""
    items = workflow.list_deliveries(application_no)
    return {"items": items, "total": len(items)}


@router.get("/waiting")
def waiting_services() -> dict[str, Any]:
    """正在等待领取回执的数据服务列表。"""
    items = workflow.list_waiting_services()
    return {"items": items, "total": len(items)}


@router.get("/{entry_id}", response_model=dict)
def get_entry(entry_id: int) -> dict:
    """读取单条服务接口明细；不存在时给出可读的错误说明。"""
    entry = service.get_entry(entry_id)
    if entry is None:
        raise HTTPException(status_code=404, detail=f"服务接口 {entry_id} 不存在或已归档")
    return entry


@router.post("", response_model=ActionResult)
def create_entry(payload: dict[str, object]) -> ActionResult:
    """登记一条服务接口，缺字段时说明原因而不是静默丢弃。"""
    entry, missing = service.create_entry(payload)
    if missing:
        return ActionResult(ok=False, message=f"缺少必填字段：{'、'.join(missing)}")
    return ActionResult(ok=True, message="服务接口已登记", entry=entry)


@router.post("/{entry_id}/actions", response_model=ActionResult)
def run_action(entry_id: int, payload: ActionPayload) -> ActionResult:
    """对单条服务接口执行发布接口、下线接口；不允许的动作会被拦下并说明原因。"""
    entry, message = service.run_action(entry_id, payload.action.strip())
    if entry is None:
        return ActionResult(ok=False, message=message)
    return ActionResult(ok=True, message=message, entry=entry)


# ── 报表发布回执消费 / 按原申请号领取（metrics-review 迁移场景） ──────────

@router.get("/receipts/{key}")
def get_receipt_by_key(key: str) -> dict[str, Any]:
    """按原申请号或回执号复查：返回数据集、已确认报表、原聚合版本与领取结论。"""
    query = workflow.query_for_data_service(key)
    if query.get("found"):
        return query
    receipt = workflow.get_receipt(key)
    if receipt is not None:
        return {"ok": True, "found": True, "receipt": receipt,
                "application_no": receipt.get("application_no"),
                "claim_state": "已出具"}
    raise HTTPException(status_code=404, detail=f"申请号或回执 {key} 不存在")


@router.post("/receipts/consume")
def consume_receipt(payload: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    """发布接口消费报表发布回执（幂等：重复回执只交付一份）。"""
    return workflow.consume_receipt(payload)


@router.post("/receipts")
def post_receipt(payload: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    """回执回调投递的别名入口：请求体即回执/领取报文。"""
    return workflow.consume_receipt(payload)


@router.post("/claims")
def claim_by_application(payload: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    """按原申请号领取已确认结果；待确认时返回 claim_state=待确认且不产生交付。"""
    application_no = str(
        payload.get("application_no") or payload.get("申请号")
        or payload.get("applicationId") or payload.get("no") or ""
    ).strip()
    if not application_no:
        return {"ok": False, "delivered": False, "code": "MISSING_APPLICATION_NO",
                "message": "领取需要原申请号（如 DS-42）"}
    return workflow.consume_receipt({**payload, "application_no": application_no})


@router.get("/claims/{application_no}")
def get_claim(application_no: str) -> dict[str, Any]:
    """按原申请号核对本次实际交付给数据服务的报表与数据集。"""
    query = workflow.query_for_data_service(application_no)
    if not query.get("found"):
        raise HTTPException(status_code=404, detail=f"申请 {application_no} 不存在")
    return query


@router.get("/published/cache", response_model=dict)
def published_with_cache() -> dict[str, Any]:
    """返回已发布接口及其缓存命中率，供缓存管理联动。"""
    return {"items": service.list_published_with_cache()}


@router.get("/{entry_id}/cache-hit", response_model=dict)
def cache_hit_rate(entry_id: int) -> dict[str, Any]:
    """查询指定接口的缓存命中率。"""
    rate = service.get_cache_hit_rate(entry_id)
    return {"entry_id": entry_id, "cache_hit_rate": rate}
