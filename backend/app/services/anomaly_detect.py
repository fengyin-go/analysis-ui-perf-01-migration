"""异常检测业务规则：读取指标工厂已发布指标，执行检测并触发告警联动。"""
from __future__ import annotations

import json
import os
import random
from typing import Any

from app.store import store

MODULE = "anomaly_detect"
LIST_FIELDS = ["配置名称", "监控指标", "检测算法", "敏感度", "历史窗口", "告警规则", "反馈标签"]
REQUIRED_FIELDS = ["配置名称", "监控指标", "检测算法"]
STATUS_ORDER = ["草稿", "监控中", "告警中", "已关闭"]
ACTION_RULES = {"启动监控": "监控中", "处理告警": "已关闭", "关闭配置": "已关闭"}
NEGATIVE_ACTIONS = []

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data")


class AnomalyDetectService:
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
            rows = [row for row in rows if keyword.casefold() in str(row.get("配置名称", "")).casefold()]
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
        # 校验监控指标是否来自指标工厂已发布指标
        metric_code = values.get("监控指标", "")
        from app.services.metric_factory import MetricFactoryService

        mf = MetricFactoryService()
        metric = mf.get_metric_by_code(metric_code)
        if metric is None:
            return None, [f"监控指标「{metric_code}」不在指标工厂已发布列表中"]
        rows = store.rows(MODULE)
        entry = {"id": max((int(row.get("id", 0)) for row in rows), default=0) + 1}
        entry.update({field: values.get(field) for field in LIST_FIELDS})
        entry["status"] = STATUS_ORDER[0]
        entry["pending"] = True
        entry["abnormal"] = False
        entry["指标口径"] = metric.get("业务口径", "")
        entry["聚合方式"] = metric.get("聚合方式", "")
        rows.append(entry)
        return entry, []

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry = store.find(MODULE, entry_id)
        if entry is None:
            return None, f"检测配置 {entry_id} 不存在或已归档"
        if action not in ACTION_RULES:
            return None, f"动作「{action}」不属于异常检测可执行范围"
        target = ACTION_RULES[action]
        if target not in STATUS_ORDER:
            return None, f"目标状态「{target}」不在允许的状态序列里"
        entry["status"] = target
        entry["pending"] = target != STATUS_ORDER[-1]
        entry["abnormal"] = action in NEGATIVE_ACTIONS
        if action == "启动监控":
            self._run_detection(entry)
        return entry, f"检测配置已{action}"

    def _run_detection(self, entry: dict[str, Any]) -> None:
        """基于指标口径模拟检测，生成告警记录并持久化。"""
        sensitivity = int(entry.get("敏感度", "50") or "50")
        threshold = 100 - sensitivity
        anomaly_score = random.randint(0, 100)
        is_anomaly = anomaly_score > threshold
        record = {
            "config_id": entry.get("id"),
            "config_name": entry.get("配置名称"),
            "metric_code": entry.get("监控指标"),
            "metric_definition": entry.get("指标口径", ""),
            "anomaly_score": anomaly_score,
            "threshold": threshold,
            "is_anomaly": is_anomaly,
            "detected_at": "2026-11-16T00:00:00",
        }
        os.makedirs(DATA_DIR, exist_ok=True)
        path = os.path.join(DATA_DIR, f"anomaly_detect_{entry.get('id')}.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(record, f, ensure_ascii=False, indent=2)
        entry["最近检测结果"] = record
        if is_anomaly:
            entry["status"] = "告警中"
            self._append_alert(entry, record)

    def _append_alert(self, entry: dict[str, Any], record: dict[str, Any]) -> None:
        """将告警记录追加到告警日志文件。"""
        alert_path = os.path.join(DATA_DIR, "alert_log.jsonl")
        alert = {
            "config_id": entry.get("id"),
            "config_name": entry.get("配置名称"),
            "metric_code": entry.get("监控指标"),
            "anomaly_score": record.get("anomaly_score"),
            "alert_time": record.get("detected_at"),
        }
        with open(alert_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(alert, ensure_ascii=False) + "\n")

    def get_alert_log(self) -> list[dict[str, Any]]:
        """读取告警日志，供外部审计和洞察面板消费。"""
        alert_path = os.path.join(DATA_DIR, "alert_log.jsonl")
        if not os.path.exists(alert_path):
            return []
        alerts = []
        with open(alert_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    alerts.append(json.loads(line))
        return alerts
