"""分析审计接口：操作日志记录后生成洞察。"""
from __future__ import annotations
import csv, io
from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from app.schemas import ActionPayload, ActionResult, PageResult
from app.services.audit_log import AuditLogService
from app.pipeline import audit_to_insight

router = APIRouter(prefix="/api/audit_log", tags=["分析审计"])
service = AuditLogService()
LIST_FIELDS = ["操作时间", "操作人", "操作类型", "目标对象", "变更内容", "结果状态", "回滚标识"]
STATUSES = ["执行成功", "执行失败", "已回滚"]

def query_filters(request: Request) -> dict[str, str]:
    return {k: v.strip() for k, v in request.query_params.items() if k in LIST_FIELDS and v.strip()}

@router.get("", response_model=PageResult[dict])
def list_entries(request: Request, keyword: str|None=Query(default=None), status: str|None=Query(default=None), page: int=Query(default=1,ge=1), size: int=Query(default=20,ge=1,le=200)) -> PageResult[dict]:
    items, total = service.list_entries(filters=query_filters(request), keyword=keyword, status=status, page=page, size=size)
    return PageResult(items=items, total=total, page=page, size=size)

@router.get("/export")
def export_entries(request: Request, keyword: str|None=Query(default=None), status: str|None=Query(default=None)) -> StreamingResponse:
    items, _ = service.list_entries(filters=query_filters(request), keyword=keyword, status=status, page=1, size=1000000)
    output = io.StringIO(); output.write("\ufeff")
    w = csv.writer(output, lineterminator="\n"); w.writerow(["id",*LIST_FIELDS,"status"])
    for item in items:
        r = [item.get("id"),*(item.get(f,"") for f in LIST_FIELDS),item.get("status","")]
        w.writerow(["'"+str(x) if str(x).startswith(("=","+","-","@")) else str(x) for x in r])
    return StreamingResponse(iter([output.getvalue()]), media_type="text/csv; charset=utf-8", headers={"Content-Disposition":'attachment; filename="audit_log.csv"'})

@router.get("/{entry_id}", response_model=dict)
def get_entry(entry_id: int) -> dict:
    entry = service.get_entry(entry_id)
    if entry is None: raise HTTPException(status_code=404, detail=f"审计日志 {entry_id} 不存在")
    return entry

@router.post("", response_model=ActionResult)
def create_entry(payload: dict[str,object]) -> ActionResult:
    entry, missing = service.create_entry(payload)
    if missing: return ActionResult(ok=False, message=f"缺少必填字段：{'、'.join(missing)}")
    # 记录成功后自动生成洞察
    audit_to_insight(entry)
    return ActionResult(ok=True, message="审计日志已记录", entry=entry)

@router.post("/{entry_id}/actions", response_model=ActionResult)
def run_action(entry_id: int, payload: ActionPayload) -> ActionResult:
    entry, message = service.run_action(entry_id, payload.action.strip())
    if entry is None: return ActionResult(ok=False, message=message)
    return ActionResult(ok=True, message=message, entry=entry)