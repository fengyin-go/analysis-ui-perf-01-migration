"""异常检测告警流程测试：指标工厂→异常检测→告警联动。"""
from __future__ import annotations

import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.services.metric_factory import MetricFactoryService
from app.services.anomaly_detect import AnomalyDetectService
from app.store import store


class AnomalyDetectTest(unittest.TestCase):
    def setUp(self) -> None:
        store._tables["metric_factory"] = []
        store._tables["anomaly_detect"] = []
        self.data_dir = os.path.join(os.path.dirname(__file__), "..", "data")
        for f in os.listdir(self.data_dir) if os.path.exists(self.data_dir) else []:
            if f.startswith("anomaly_detect_") or f == "alert_log.jsonl":
                os.remove(os.path.join(self.data_dir, f))

    def test_anomaly_alert_flow(self) -> None:
        mf = MetricFactoryService()
        ad = AnomalyDetectService()

        # 1. 创建并发布指标
        metric, _ = mf.create_entry({
            "指标编码": "MET-DAU",
            "指标名称": "日活跃用户",
            "业务口径": "当日登录用户数",
            "聚合方式": "COUNT DISTINCT",
            "计算周期": "日",
            "数据粒度": "用户",
            "来源数据集": "login_log",
        })
        mf.run_action(metric["id"], "确认口径")
        mf.run_action(metric["id"], "发布指标")
        self.assertEqual(metric["status"], "已发布")

        # 2. 创建异常检测配置
        detect, _ = ad.create_entry({
            "配置名称": "DAU异常监控",
            "监控指标": "MET-DAU",
            "检测算法": "孤立森林",
            "敏感度": "80",
            "历史窗口": "7d",
            "告警规则": "anomaly_score>threshold",
            "反馈标签": "dau_drop",
        })
        self.assertIsNotNone(detect)
        self.assertEqual(detect.get("指标口径"), "当日登录用户数")

        # 3. 启动监控
        ad.run_action(detect["id"], "启动监控")
        self.assertIn(detect["status"], ["监控中", "告警中"])

        # 4. 验证检测结果文件
        detect_path = os.path.join(self.data_dir, f"anomaly_detect_{detect['id']}.json")
        self.assertTrue(os.path.exists(detect_path))
        with open(detect_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(data["config_id"], detect["id"])
        self.assertIn("anomaly_score", data)
        self.assertIn("is_anomaly", data)

        # 5. 验证告警日志追加
        alert_path = os.path.join(self.data_dir, "alert_log.jsonl")
        if os.path.exists(alert_path):
            with open(alert_path, "r", encoding="utf-8") as f:
                lines = [l.strip() for l in f if l.strip()]
            self.assertTrue(len(lines) > 0)
            alert = json.loads(lines[-1])
            self.assertEqual(alert["config_id"], detect["id"])

    def test_detect_requires_published_metric(self) -> None:
        ad = AnomalyDetectService()
        detect, missing = ad.create_entry({
            "配置名称": "无效监控",
            "监控指标": "NOT-EXIST",
            "检测算法": "孤立森林",
            "敏感度": "80",
            "历史窗口": "7d",
            "告警规则": "",
            "反馈标签": "",
        })
        self.assertIsNone(detect)
        self.assertTrue(any("NOT-EXIST" in m for m in missing))


if __name__ == "__main__":
    unittest.main()
