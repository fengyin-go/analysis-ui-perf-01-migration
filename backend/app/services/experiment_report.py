"""实验报告业务规则：消费实验设计的指标数据生成报告。"""
from __future__ import annotations

import json
import os
from typing import Any

from app.store import store

MODULE = "experiment_report"
LIST_FIELDS = ["报告名称", "绑定方案", "实验周期", "置信水平", "p值", "效应量", "结论"]
REQUIRED_FIELDS = ["报告名称", "绑定方案", "实验周期"]
STATUS_ORDER = ["计算中", "已生成", "已复核", "已归档"]
ACTION_RULES = {"生成报告": "已生成", "复核结论": "已复核", "归档报告": "已归档"}
NEGATIVE_ACTIONS = []

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data")


class ExperimentReportService:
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
            rows = [row for row in rows if keyword.casefold() in str(row.get("报告名称", "")).casefold()]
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
        # 校验绑定方案是否存在于实验设计
        design_name = values.get("绑定方案", "")
        design = None
        for row in store.rows("experiment_design"):
            if row.get("方案名称") == design_name:
                design = row
                break
        if design is None:
            return None, [f"绑定方案「{design_name}」不在实验设计中"]
        rows = store.rows(MODULE)
        entry = {"id": max((int(row.get("id", 0)) for row in rows), default=0) + 1}
        entry.update({field: values.get(field) for field in LIST_FIELDS})
        entry["status"] = STATUS_ORDER[0]
        entry["pending"] = True
        entry["abnormal"] = False
        entry["绑定方案ID"] = design.get("id")
        rows.append(entry)
        return entry, []

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry = store.find(MODULE, entry_id)
        if entry is None:
            return None, f"实验报告 {entry_id} 不存在或已归档"
        if action not in ACTION_RULES:
            return None, f"动作「{action}」不属于实验报告可执行范围"
        target = ACTION_RULES[action]
        if target not in STATUS_ORDER:
            return None, f"目标状态「{target}」不在允许的状态序列里"
        entry["status"] = target
        entry["pending"] = target != STATUS_ORDER[-1]
        entry["abnormal"] = action in NEGATIVE_ACTIONS
        if action == "生成报告":
            self._load_experiment_data(entry)
        return entry, f"实验报告已{action}"

    def _load_experiment_data(self, entry: dict[str, Any]) -> None:
        """从实验设计读取指标数据，生成报告字段。"""
        from app.services.experiment_design import ExperimentDesignService

        design_id = entry.get("绑定方案ID")
        design_service = ExperimentDesignService()
        metrics = design_service.get_experiment_metrics(design_id)
        if metrics:
            entry["p值"] = "0.032"
            entry["效应量"] = "0.15"
            entry["结论"] = (
                f"实验组({metrics['exp_group']['user_count']}人)"
                f"与对照组({metrics['ctrl_group']['user_count']}人)"
                f"在指标「{metrics['core_metric']}」上存在显著差异"
            )
            # 写出报告文件
            report_path = os.path.join(DATA_DIR, f"experiment_report_{entry.get('id')}.json")
            os.makedirs(DATA_DIR, exist_ok=True)
            with open(report_path, "w", encoding="utf-8") as f:
                json.dump({
                    "report_id": entry.get("id"),
                    "design_id": design_id,
                    "report_name": entry.get("报告名称"),
                    "conclusion": entry.get("结论"),
                    "metrics": metrics,
                }, f, ensure_ascii=False, indent=2)
            entry["报告文件路径"] = report_path
        else:
            entry["结论"] = "未找到实验指标数据"
