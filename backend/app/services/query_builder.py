"""查询构建业务规则：使用标签体系的已发布标签作为查询筛选条件。"""
from __future__ import annotations

from typing import Any

from app.store import store

MODULE = "query_builder"
LIST_FIELDS = ["模板名称", "目标数据集", "查询条件", "返回字段", "排序规则", "结果上限", "缓存时长"]
REQUIRED_FIELDS = ["模板名称", "目标数据集", "查询条件"]
STATUS_ORDER = ["草稿", "已保存", "已发布", "已废弃"]
ACTION_RULES = {"保存模板": "已保存", "发布模板": "已发布", "废弃模板": "已废弃"}
NEGATIVE_ACTIONS = []


class QueryBuilderService:
    def list_entries(
        self,
        *,
        filters: dict[str, str] | None = None,
        keyword: str | None = None,
        status: str | None = None,
        page: int = 1,
        size: int = 20,
    ) -> tuple[list[dict[str, Any]], int]:
        rows = store.rows(MODULE)
        for field, expected in (filters or {}).items():
            rows = [row for row in rows if expected.casefold() in str(row.get(field, "")).casefold()]
        if keyword:
            rows = [row for row in rows if keyword.casefold() in str(row.get("模板名称", "")).casefold()]
        if status:
            rows = [row for row in rows if row.get("status") == status]
        total = len(rows)
        start = (page - 1) * size
        return rows[start:start + size], total

    def get_entry(self, entry_id: int) -> dict[str, Any] | None:
        return store.find(MODULE, entry_id)

    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        missing = [field for field in REQUIRED_FIELDS if not str(values.get(field) or "").strip()]
        if missing:
            return None, missing
        # 校验查询条件中是否引用了标签体系的标签
        query_condition = str(values.get("查询条件", ""))
        if "标签:" in query_condition or "tag:" in query_condition:
            tag_code = query_condition.split(":", 1)[-1].strip()
            from app.services.tag_system import TagSystemService

            tag_service = TagSystemService()
            tag = None
            for t in tag_service.get_published_tags():
                if t.get("标签编码") == tag_code:
                    tag = t
                    break
            if tag is None:
                return None, [f"查询条件引用的标签「{tag_code}」不在标签体系已发布列表中"]
            values["引用标签"] = tag_code
        rows = store.rows(MODULE)
        entry = {"id": max((int(row.get("id", 0)) for row in rows), default=0) + 1}
        entry.update({field: values.get(field) for field in LIST_FIELDS})
        entry["status"] = STATUS_ORDER[0]
        entry["pending"] = True
        entry["abnormal"] = False
        rows.append(entry)
        return entry, []

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry = store.find(MODULE, entry_id)
        if entry is None:
            return None, f"查询模板 {entry_id} 不存在或已归档"
        if action not in ACTION_RULES:
            return None, f"动作「{action}」不属于查询构建可执行范围"
        target = ACTION_RULES[action]
        if target not in STATUS_ORDER:
            return None, f"目标状态「{target}」不在允许的状态序列里"
        entry["status"] = target
        entry["pending"] = target != STATUS_ORDER[-1]
        entry["abnormal"] = action in NEGATIVE_ACTIONS
        return entry, f"查询模板已{action}"

    def list_templates_using_tags(self) -> list[dict[str, Any]]:
        """返回所有引用了标签体系标签的已发布查询模板。"""
        rows = store.rows(MODULE)
        return [
            dict(row)
            for row in rows
            if row.get("status") == "已发布" and "引用标签" in row
        ]
