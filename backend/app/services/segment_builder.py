"""分群构建业务规则：执行圈选后向标签体系写入标签，并生成分群结果数据。"""
from __future__ import annotations

import json
import os
import random
from typing import Any

from app.store import store

MODULE = "segment_builder"
LIST_FIELDS = ["分群编码", "分群名称", "筛选条件", "包含人数", "更新方式", "最近刷新", "基准日期"]
REQUIRED_FIELDS = ["分群编码", "分群名称", "筛选条件"]
STATUS_ORDER = ["草稿", "生效中", "已固化", "已废弃"]
ACTION_RULES = {"执行圈选": "生效中", "固化分群": "已固化", "废弃分群": "已废弃"}
NEGATIVE_ACTIONS = []

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data")


class SegmentBuilderService:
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
            rows = [row for row in rows if keyword.casefold() in str(row.get("分群编码", "")).casefold()]
        if status:
            rows = [row for row in rows if row.get("status") == status]
        total = len(rows)
        start = (page - 1) * size
        return rows[start:start + size], total

    def get_entry(self, entry_id: int) -> dict[str, Any] | None:
        return store.find(MODULE, entry_id)

    def get_segment_data(self, entry_id: int) -> dict[str, Any] | None:
        """读取分群的模拟明细数据，供分群对比进行统计检验。"""
        path = os.path.join(DATA_DIR, f"segment_data_{entry_id}.json")
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        return None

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
            return None, f"人群分群 {entry_id} 不存在或已归档"
        if action not in ACTION_RULES:
            return None, f"动作「{action}」不属于分群构建可执行范围"
        target = ACTION_RULES[action]
        if target not in STATUS_ORDER:
            return None, f"目标状态「{target}」不在允许的状态序列里"
        entry["status"] = target
        entry["pending"] = target != STATUS_ORDER[-1]
        entry["abnormal"] = action in NEGATIVE_ACTIONS
        if action == "执行圈选":
            self._generate_segment_data(entry)
            self._write_tag_to_tag_system(entry)
        if action == "固化分群":
            self._persist_segment_snapshot(entry)
        return entry, f"人群分群已{action}"

    def _generate_segment_data(self, entry: dict[str, Any]) -> None:
        """生成分群的模拟用户明细数据，用于下游对比分析。"""
        size = random.randint(500, 5000)
        users = []
        for i in range(size):
            users.append({
                "user_id": f"U{entry['id']:04d}_{i+1:06d}",
                "value": round(random.uniform(10, 200), 2),
                "active": random.choice([True, False]),
                "segment_id": entry.get("id"),
            })
        entry["包含人数"] = str(size)
        os.makedirs(DATA_DIR, exist_ok=True)
        path = os.path.join(DATA_DIR, f"segment_data_{entry.get('id')}.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"segment_id": entry.get("id"), "users": users, "count": size}, f, ensure_ascii=False, indent=2)

    def _write_tag_to_tag_system(self, entry: dict[str, Any]) -> None:
        """将分群作为标签写入标签体系，供查询构建使用。"""
        from app.services.tag_system import TagSystemService

        tag_service = TagSystemService()
        tag_values = {
            "标签编码": entry.get("分群编码", ""),
            "标签名称": entry.get("分群名称", ""),
            "标签层级": "分群标签",
            "计算规则": entry.get("筛选条件", ""),
            "更新周期": entry.get("更新方式", ""),
            "覆盖率": f"{random.randint(5, 95)}%",
            "数据来源": "segment_builder",
        }
        tag_service.create_entry(tag_values)

    def _persist_segment_snapshot(self, entry: dict[str, Any]) -> None:
        """固化时追加到分群快照日志。"""
        snapshot_path = os.path.join(DATA_DIR, "segment_snapshots.jsonl")
        snapshot = {
            "segment_id": entry.get("id"),
            "segment_code": entry.get("分群编码"),
            "segment_name": entry.get("分群名称"),
            "user_count": entry.get("包含人数"),
            "snapshot_time": "2026-11-16T00:00:00",
        }
        with open(snapshot_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(snapshot, ensure_ascii=False) + "\n")
