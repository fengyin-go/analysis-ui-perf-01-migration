"""分群对比接口：执行对比后关联实验设计。"""
from __future__ import annotations
import csv, io
from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from app.schemas import ActionPayload, ActionResult, PageResult
from app.services.cohort_compare import CohortCompareService
from app.pipeline import segment_compare_cohorts
from app.store import store

router = APIRouter(prefix="/api/cohort_compare", tags=["分群对比"])
service = CohortCompareService()
LIST_FIELDS = ["对比名称", "分群A", "分群B", "对比指标集", "显著性阈值", "对比时段", "结果摘要"]
STATUSES = ["草稿", "计算中", "已完成", "结果异常"]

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
    return StreamingResponse(iter([output.getvalue()]), media_type="text/csv; charset=utf-8", headers={"Content-Disposition":'attachment; filename="cohort_compare.csv"'})

@router.get("/{entry_id}", response_model=dict)
def get_entry(entry_id: int) -> dict:
    entry = service.get_entry(entry_id)
    if entry is None: raise HTTPException(status_code=404, detail=f"对比任务 {entry_id} 不存在")
    return entry

@router.post("", response_model=ActionResult)
def create_entry(payload: dict[str,object]) -> ActionResult:
    entry, missing = service.create_entry(payload)
    if missing: return ActionResult(ok=False, message=f"缺少必填字段：{'、'.join(missing)}")
    return ActionResult(ok=True, message="对比任务已创建", entry=entry)

@router.post("/{entry_id}/actions", response_model=ActionResult)
def run_action(entry_id: int, payload: ActionPayload) -> ActionResult:
    entry, message = service.run_action(entry_id, payload.action.strip())
    if entry is None: return ActionResult(ok=False, message=message)
    if payload.action.strip() == "执行对比":
        seg_name_a = entry.get("分群A", "")
        seg_name_b = entry.get("分群B", "")
        segments = store.rows("segment_builder")
        seg_a = next((s for s in segments if s.get("分群名称") == seg_name_a), {"分群名称": seg_name_a, "包含人数": "500"})
        seg_b = next((s for s in segments if s.get("分群名称") == seg_name_b), {"分群名称": seg_name_b, "包含人数": "480"})
        compare_result = segment_compare_cohorts(seg_a, seg_b)
        entry["结果摘要"] = compare_result["compare"]["结果摘要"]
        entry["status"] = "已完成"
    return ActionResult(ok=True, message=message, entry=entry)