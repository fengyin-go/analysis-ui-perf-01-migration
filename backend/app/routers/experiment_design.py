"""实验设计接口：批准后生成实验报告模板。"""
from __future__ import annotations
import csv, io
from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from app.schemas import ActionPayload, ActionResult, PageResult
from app.services.experiment_design import ExperimentDesignService
from app.pipeline import experiment_bind_design

router = APIRouter(prefix="/api/experiment_design", tags=["实验设计"])
service = ExperimentDesignService()
LIST_FIELDS = ["方案名称", "实验假设", "对照组", "实验组", "核心指标", "护栏指标", "预期样本量"]
STATUSES = ["草稿", "评审中", "已批准", "已结束"]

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
    return StreamingResponse(iter([output.getvalue()]), media_type="text/csv; charset=utf-8", headers={"Content-Disposition":'attachment; filename="experiment_design.csv"'})

@router.get("/{entry_id}", response_model=dict)
def get_entry(entry_id: int) -> dict:
    entry = service.get_entry(entry_id)
    if entry is None: raise HTTPException(status_code=404, detail=f"实验方案 {entry_id} 不存在")
    return entry

@router.post("", response_model=ActionResult)
def create_entry(payload: dict[str,object]) -> ActionResult:
    entry, missing = service.create_entry(payload)
    if missing: return ActionResult(ok=False, message=f"缺少必填字段：{'、'.join(missing)}")
    return ActionResult(ok=True, message="实验方案已创建", entry=entry)

@router.post("/{entry_id}/actions", response_model=ActionResult)
def run_action(entry_id: int, payload: ActionPayload) -> ActionResult:
    entry, message = service.run_action(entry_id, payload.action.strip())
    if entry is None: return ActionResult(ok=False, message=message)
    if payload.action.strip() == "批准方案" and entry.get("status") == "已批准":
        experiment_bind_design(entry)
    return ActionResult(ok=True, message=message, entry=entry)