"""分析审计业务规则：记录所有模块操作，并持久化到审计日志文件。"""
from __future__ import annotations

import json
import os
from typing import Any

from app.store import store

MODULE = "audit_log"
LIST_FIELDS = ["操作时间", "操作人", "操作类型", "目标对象", "变更内容", "结果状态", "回滚标识"]
REQUIRED_FIELDS = ["操作时间", "操作人", "操作类型"]
STATUS_ORDER = ["执行成功", "执行失败", "已回滚"]
ACTION_RULES = {"发起回滚": "已回滚"}
NEGATIVE_ACTIONS = []

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data")


class AuditLogService:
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
            rows = [row for row in rows if keyword.casefold() in str(row.get("操作时间", "")).casefold()]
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
        rows = store.rows(MODULE)
        entry = {"id": max((int(row.get("id", 0)) for row in rows), default=0) + 1}
        entry.update({field: values.get(field) for field in LIST_FIELDS})
        entry["status"] = STATUS_ORDER[0]
        entry["pending"] = True
        entry["abnormal"] = False
        rows.append(entry)
        self._append_audit_log(entry)
        return entry, []

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry = store.find(MODULE, entry_id)
        if entry is None:
            return None, f"操作日志 {entry_id} 不存在或已归档"
        if action not in ACTION_RULES:
            return None, f"动作「{action}」不属于分析审计可执行范围"
        target = ACTION_RULES[action]
        if target not in STATUS_ORDER:
            return None, f"目标状态「{target}」不在允许的状态序列里"
        entry["status"] = target
        entry["pending"] = target != STATUS_ORDER[-1]
        entry["abnormal"] = action in NEGATIVE_ACTIONS
        self._append_audit_log(entry)
        return entry, f"操作日志已{action}"

    def record_operation(self, module: str, action: str, target: str, result: str) -> dict[str, Any]:
        """记录任意模块的操作到审计日志，供洞察面板消费。"""
        rows = store.rows(MODULE)
        entry = {
            "id": max((int(row.get("id", 0)) for row in rows), default=0) + 1,
            "操作时间": "2026-11-16T00:00:00",
            "操作人": "system",
            "操作类型": f"{module}:{action}",
            "目标对象": target,
            "变更内容": result,
            "结果状态": "执行成功",
            "回滚标识": "否",
            "status": "执行成功",
            "pending": False,
            "abnormal": False,
        }
        rows.append(entry)
        self._append_audit_log(entry)
        return entry

    def _append_audit_log(self, entry: dict[str, Any]) -> None:
        """将审计记录追加到日志文件。"""
        os.makedirs(DATA_DIR, exist_ok=True)
        path = os.path.join(DATA_DIR, "audit_log.jsonl")
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps({
                "id": entry.get("id"),
                "操作时间": entry.get("操作时间"),
                "操作人": entry.get("操作人"),
                "操作类型": entry.get("操作类型"),
                "目标对象": entry.get("目标对象"),
                "变更内容": entry.get("变更内容"),
                "结果状态": entry.get("结果状态"),
            }, ensure_ascii=False) + "\n")

    def read_audit_log(self) -> list[dict[str, Any]]:
        """读取完整审计日志，供洞察面板生成洞察。"""
        path = os.path.join(DATA_DIR, "audit_log.jsonl")
        if not os.path.exists(path):
            return []
        logs = []
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    logs.append(json.loads(line))
        return logs

    def get_module_stats(self) -> dict[str, Any]:
        """按模块统计操作次数，供洞察面板展示。"""
        logs = self.read_audit_log()
        stats: dict[str, int] = {}
        for log in logs:
            op_type = str(log.get("操作类型", ""))
            module = op_type.split(":", 1)[0] if ":" in op_type else op_type
            stats[module] = stats.get(module, 0) + 1
        return stats
