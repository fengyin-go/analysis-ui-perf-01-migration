"""报表引擎接口：维护报表配置，覆盖发布报表、停用报表等动作。

metrics-review 迁移后新增「报表发布申请 / 资格复核 / 发布回执」契约，
支撑 DS-42 这类跨子目录、跨聚合版本的在途发布不丢失、不重复。
"""
from __future__ import annotations

import csv
import io
from typing import Any

from fastapi import APIRouter, Body, HTTPException, Query, Request
from fastapi.responses import StreamingResponse

from app.schemas import ActionPayload, ActionResult, EntryPayload, PageResult
from app.services.publication import STATUS_APPROVED, workflow
from app.services.report_engine import ReportEngineService

router = APIRouter(prefix="/api/report_engine", tags=["报表引擎"])

service = ReportEngineService()

LIST_FIELDS = ["报表名称", "数据来源", "图表类型", "维度轴", "指标序列", "刷新策略", "订阅频道"]
STATUSES = ["草稿", "已发布", "已停用", "刷新异常"]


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
    keyword: str | None = Query(default=None, description="按报表名称检索"),
    status: str | None = Query(default=None, description="草稿、已发布、已停用、刷新异常"),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=200),
) -> PageResult[dict]:
    """按页面字段、报表名称关键字与状态过滤报表引擎列表。"""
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
    output.write("\ufeff")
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
        headers={"Content-Disposition": 'attachment; filename="report_engine.csv"'})


@router.get("/publications")
def list_publications(
    request: Request,
    keyword: str | None = Query(default=None, description="按申请号/报表名/数据集检索"),
    status: str | None = Query(default=None, description="资格待复核、已获准交付、待重新确认、复核未通过"),
    dataset_code: str | None = Query(default=None, description="按数据集标识过滤"),
) -> dict[str, Any]:
    """报表发布申请列表；兼容 ?application_no=DS-42 的按原编号检索。"""
    application_no = request.query_params.get("application_no") or request.query_params.get("no") or request.query_params.get("q")
    items = workflow.list_applications(
        keyword=keyword or application_no,
        status=status,
        dataset_code=dataset_code or request.query_params.get("dataset"),
    )
    return {"items": items, "total": len(items)}


@router.post("/publications")
def create_publication(payload: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    """提交报表发布申请（旧地址/新入口同一申请号幂等，不重复创建报表）。"""
    source_base_path = str(payload.pop("_source_base_path", "/") or "/")
    application, created = workflow.create_application(payload, source_base_path=source_base_path)
    return {
        "ok": True,
        "created": created,
        "message": "报表发布申请已提交，等待资格复核" if created else "该申请号已存在，已按原申请继续办理，未重复创建报表",
        "application": application,
    }


@router.post("/migration/switch")
def migration_switch(payload: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    """管理员启用 metrics-review 子目录并发布同一数据集的新版聚合。"""
    return workflow.switch_deployment(payload)


@router.get("/receipts")
def list_receipts(application_no: str | None = Query(default=None)) -> dict[str, Any]:
    """列出报表发布回执；可按原申请号过滤。"""
    items = workflow.list_receipts(application_no)
    return {"items": items, "total": len(items)}


@router.get("/receipts/{receipt_no}")
def get_receipt(receipt_no: str) -> dict[str, Any]:
    """按回执号或原申请号复查回执上的数据集与已确认报表。"""
    receipt = workflow.get_receipt(receipt_no)
    if receipt is None:
        raise HTTPException(status_code=404, detail=f"发布回执 {receipt_no} 不存在")
    return {"ok": True, "receipt": receipt}


@router.get("/publications/{application_no}")
def get_publication(application_no: str) -> dict[str, Any]:
    """按原申请号查询发布申请（含资格状态、钉住的原聚合与回执）。"""
    application = workflow.get_application(application_no)
    if application is None:
        raise HTTPException(status_code=404, detail=f"发布申请 {application_no} 不存在")
    receipt = workflow.get_receipt(application["application_no"]) if application.get("receipt_no") else None
    return {"ok": True, "application": application, "receipt": receipt}


@router.post("/publications/{application_no}/review")
def review_publication(application_no: str, payload: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    """资格复核：确认资格（出具回执）/ 要求在新入口重新确认 / 驳回。"""
    application, message = workflow.review_application(application_no, payload)
    if application is None:
        return {"ok": False, "message": message}
    return {"ok": True, "message": message, "application": application}


@router.post("/publications/{application_no}/confirm")
def confirm_publication(application_no: str, payload: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    """确认资格的别名入口（新入口重新确认通过也走这里）。"""
    payload = {**payload, "decision": payload.get("decision") or payload.get("action") or "确认资格"}
    application, message = workflow.review_application(application_no, payload)
    if application is None:
        return {"ok": False, "message": message}
    return {"ok": True, "message": message, "application": application}


@router.post("/publications/{application_no}/reconfirm")
def reconfirm_publication(application_no: str, payload: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
    """在 metrics-review 新入口对历史待确认申请完成重新确认。"""
    payload = {**payload, "decision": payload.get("decision") or payload.get("action") or "新入口重新确认"}
    application, message = workflow.review_application(application_no, payload)
    if application is None:
        return {"ok": False, "message": message}
    return {"ok": True, "message": message, "application": application}


@router.post("/publications/{application_no}/actions", response_model=ActionResult)
def publication_action(application_no: str, payload: ActionPayload) -> ActionResult:
    """沿用模块动作契约：{action: 确认资格 / 要求重新确认 / 驳回}。"""
    application, message = workflow.review_application(
        application_no, {"action": payload.action, "remark": payload.remark or ""})
    if application is None:
        return ActionResult(ok=False, message=message)
    return ActionResult(ok=True, message=message, entry=application)


@router.get("/{entry_id}", response_model=dict)
def get_entry(entry_id: int) -> dict:
    """读取单条报表配置明细；不存在时给出可读的错误说明。"""
    entry = service.get_entry(entry_id)
    if entry is None:
        raise HTTPException(status_code=404, detail=f"报表配置 {entry_id} 不存在或已归档")
    return entry


@router.post("", response_model=ActionResult)
def create_entry(payload: dict[str, object]) -> ActionResult:
    """登记一条报表配置，缺字段时说明原因而不是静默丢弃。"""
    entry, missing = service.create_entry(payload)
    if missing:
        return ActionResult(ok=False, message=f"缺少必填字段：{'、'.join(missing)}")
    return ActionResult(ok=True, message="报表配置已登记", entry=entry)


@router.post("/{entry_id}/actions", response_model=ActionResult)
def run_action(entry_id: int, payload: ActionPayload) -> ActionResult:
    """对单条报表配置执行发布报表、停用报表；不允许的动作会被拦下并说明原因。"""
    entry, message = service.run_action(entry_id, payload.action.strip())
    if entry is None:
        return ActionResult(ok=False, message=message)
    return ActionResult(ok=True, message=message, entry=entry)
