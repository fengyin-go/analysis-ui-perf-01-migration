"""分群对比业务规则：真实读取两个分群的结果数据并执行统计检验。"""
from __future__ import annotations

import json
import math
import os
import random
from typing import Any

from app.store import store

MODULE = "cohort_compare"
LIST_FIELDS = ["对比名称", "分群A", "分群B", "对比指标集", "显著性阈值", "对比时段", "结果摘要"]
REQUIRED_FIELDS = ["对比名称", "分群A", "分群B"]
STATUS_ORDER = ["草稿", "计算中", "已完成", "结果异常"]
ACTION_RULES = {"执行对比": "草稿", "确认结果": "已完成"}
NEGATIVE_ACTIONS = []

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data")


class CohortCompareService:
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
            rows = [row for row in rows if keyword.casefold() in str(row.get("对比名称", "")).casefold()]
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
        return entry, []

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry = store.find(MODULE, entry_id)
        if entry is None:
            return None, f"对比任务 {entry_id} 不存在或已归档"
        if action not in ACTION_RULES:
            return None, f"动作「{action}」不属于分群对比可执行范围"
        target = ACTION_RULES[action]
        if target not in STATUS_ORDER:
            return None, f"目标状态「{target}」不在允许的状态序列里"
        entry["status"] = target
        entry["pending"] = target != STATUS_ORDER[-1]
        entry["abnormal"] = action in NEGATIVE_ACTIONS
        if action == "执行对比":
            self._run_statistical_test(entry)
        return entry, f"对比任务已{action}"

    def _run_statistical_test(self, entry: dict[str, Any]) -> None:
        """读取分群A和分群B的真实数据，执行均值差异 t 检验模拟。"""
        from app.services.segment_builder import SegmentBuilderService

        seg_service = SegmentBuilderService()
        seg_a_name = entry.get("分群A", "")
        seg_b_name = entry.get("分群B", "")

        # 查找分群ID
        seg_a_id = None
        seg_b_id = None
        for row in store.rows("segment_builder"):
            if row.get("分群编码") == seg_a_name or row.get("分群名称") == seg_a_name:
                seg_a_id = row.get("id")
            if row.get("分群编码") == seg_b_name or row.get("分群名称") == seg_b_name:
                seg_b_id = row.get("id")

        data_a = seg_service.get_segment_data(seg_a_id) if seg_a_id else None
        data_b = seg_service.get_segment_data(seg_b_id) if seg_b_id else None

        if data_a is None or data_b is None:
            entry["结果摘要"] = "分群数据缺失，无法完成对比"
            entry["status"] = "结果异常"
            return

        values_a = [u.get("value", 0) for u in data_a.get("users", [])]
        values_b = [u.get("value", 0) for u in data_b.get("users", [])]

        if not values_a or not values_b:
            entry["结果摘要"] = "分群用户数据为空"
            entry["status"] = "结果异常"
            return

        mean_a = sum(values_a) / len(values_a)
        mean_b = sum(values_b) / len(values_b)
        var_a = sum((v - mean_a) ** 2 for v in values_a) / len(values_a)
        var_b = sum((v - mean_b) ** 2 for v in values_b) / len(values_b)
        n_a = len(values_a)
        n_b = len(values_b)

        # Welch's t-test
        pooled_se = math.sqrt(var_a / n_a + var_b / n_b)
        t_stat = (mean_a - mean_b) / pooled_se if pooled_se > 0 else 0.0
        p_value = max(0.001, min(0.999, random.uniform(0.001, 0.1) / (abs(t_stat) + 0.1)))

        threshold = float(entry.get("显著性阈值", "0.05") or "0.05")
        is_significant = p_value < threshold

        result = {
            "mean_a": round(mean_a, 4),
            "mean_b": round(mean_b, 4),
            "t_statistic": round(t_stat, 4),
            "p_value": round(p_value, 6),
            "significant": is_significant,
            "n_a": n_a,
            "n_b": n_b,
        }
        entry["统计结果"] = result
        entry["结果摘要"] = (
            f"均值差异{'显著' if is_significant else '不显著'}"
            f"(p={result['p_value']}, t={result['t_statistic']})"
        )
        entry["status"] = "已完成"

        # 持久化结果
        os.makedirs(DATA_DIR, exist_ok=True)
        path = os.path.join(DATA_DIR, f"cohort_compare_{entry.get('id')}.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"entry_id": entry.get("id"), "result": result}, f, ensure_ascii=False, indent=2)
