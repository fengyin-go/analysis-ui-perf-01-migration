"""数据链路集成测试：数据集→聚合→报表→数据服务完整链路。"""
from __future__ import annotations

import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.services.dataset_catalog import DatasetCatalogService
from app.services.aggregate_engine import AggregateEngineService
from app.services.report_engine import ReportEngineService
from app.services.data_service import DataServiceService
from app.store import store


class DataPipelineTest(unittest.TestCase):
    def setUp(self) -> None:
        # 重置 store 中相关模块数据
        store._tables["dataset_catalog"] = []
        store._tables["aggregate_engine"] = []
        store._tables["report_engine"] = []
        store._tables["data_service"] = []
        self.data_dir = os.path.join(os.path.dirname(__file__), "..", "data")
        for f in os.listdir(self.data_dir) if os.path.exists(self.data_dir) else []:
            if f.startswith("aggregate_result_") or f.startswith("dataset_catalog_snapshot"):
                os.remove(os.path.join(self.data_dir, f))

    def test_full_pipeline(self) -> None:
        ds = DatasetCatalogService()
        agg = AggregateEngineService()
        report = ReportEngineService()
        dsrv = DataServiceService()

        # 1. 注册数据集
        entry, missing = ds.create_entry({
            "数据集标识": "DS-001",
            "数据集名称": "用户行为数据集",
            "所属主题": "用户分析",
            "分区键": "dt",
            "字段清单": "user_id,event_type,dt",
            "刷新频率": "每小时",
            "数据owner": "data-team",
        })
        self.assertIsNotNone(entry)
        self.assertEqual(len(missing), 0)
        ds.run_action(entry["id"], "注册数据集")

        # 2. 创建聚合配置并预热
        agg_entry, missing = agg.create_entry({
            "配置名称": "用户事件聚合",
            "源数据集": "DS-001",
            "聚合维度": "event_type",
            "聚合指标": "count",
            "过滤条件": "",
            "预计算窗口": "1h",
            "缓存策略": "LRU",
        })
        self.assertIsNotNone(agg_entry)
        agg.run_action(agg_entry["id"], "启动预热")
        self.assertEqual(agg_entry["status"], "预热中")

        # 3. 验证预计算结果文件存在
        result_path = os.path.join(self.data_dir, f"aggregate_result_{agg_entry['id']}.json")
        self.assertTrue(os.path.exists(result_path))
        with open(result_path, "r", encoding="utf-8") as f:
            result = json.load(f)
        self.assertEqual(result["config_id"], agg_entry["id"])
        self.assertTrue(len(result["aggregations"]) > 0)

        # 4. 创建报表并发布
        report_entry, missing = report.create_entry({
            "报表名称": "用户事件报表",
            "数据来源": "用户事件聚合",
            "图表类型": "柱状图",
            "维度轴": "",
            "指标序列": "",
            "刷新策略": "每小时",
            "订阅频道": "#user-analysis",
        })
        self.assertIsNotNone(report_entry)
        report.run_action(report_entry["id"], "发布报表")
        self.assertEqual(report_entry["status"], "已发布")
        self.assertTrue(len(report_entry.get("聚合明细", [])) > 0)

        # 5. 创建数据服务接口
        iface, missing = dsrv.create_entry({
            "接口名称": "用户事件接口",
            "数据来源": "用户事件报表",
            "QL模板": "SELECT * FROM user_events",
            "参数定义": "dt",
            "缓存策略": "LRU",
            "调用限频": "1000/min",
            "版本号": "v1",
        })
        self.assertIsNotNone(iface)
        self.assertIsNotNone(iface.get("绑定报表"))
        dsrv.run_action(iface["id"], "发布接口")

        # 6. 验证缓存命中率
        hit_rate = dsrv.get_cache_hit_rate(iface["id"])
        self.assertGreaterEqual(hit_rate, 0.0)
        self.assertLessEqual(hit_rate, 1.0)

    def test_dataset_catalog_snapshot_persisted(self) -> None:
        ds = DatasetCatalogService()
        entry, _ = ds.create_entry({
            "数据集标识": "DS-SNAP",
            "数据集名称": "快照测试",
            "所属主题": "测试",
        })
        ds.run_action(entry["id"], "注册数据集")
        snap_path = os.path.join(self.data_dir, "dataset_catalog_snapshot.json")
        self.assertTrue(os.path.exists(snap_path))
        with open(snap_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        ids = [r["id"] for r in data]
        self.assertIn(entry["id"], ids)


if __name__ == "__main__":
    unittest.main()
