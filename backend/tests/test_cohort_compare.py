"""分群构建→分群对比统计检验测试。"""
from __future__ import annotations

import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.services.segment_builder import SegmentBuilderService
from app.services.cohort_compare import CohortCompareService
from app.store import store


class CohortCompareTest(unittest.TestCase):
    def setUp(self) -> None:
        store._tables["segment_builder"] = []
        store._tables["cohort_compare"] = []
        self.data_dir = os.path.join(os.path.dirname(__file__), "..", "data")
        for f in os.listdir(self.data_dir) if os.path.exists(self.data_dir) else []:
            if f.startswith("segment_data_") or f.startswith("cohort_compare_"):
                os.remove(os.path.join(self.data_dir, f))

    def test_segment_build_and_compare(self) -> None:
        seg = SegmentBuilderService()
        cc = CohortCompareService()

        # 1. 创建两个分群并执行圈选
        seg_a, _ = seg.create_entry({
            "分群编码": "SEG-A",
            "分群名称": "高活跃用户",
            "筛选条件": "active=1 AND login_days>7",
            "包含人数": "",
            "更新方式": "每日",
            "最近刷新": "",
            "基准日期": "2026-11-01",
        })
        seg.run_action(seg_a["id"], "执行圈选")
        self.assertEqual(seg_a["status"], "生效中")

        seg_b, _ = seg.create_entry({
            "分群编码": "SEG-B",
            "分群名称": "低活跃用户",
            "筛选条件": "active=0 OR login_days<=3",
            "包含人数": "",
            "更新方式": "每日",
            "最近刷新": "",
            "基准日期": "2026-11-01",
        })
        seg.run_action(seg_b["id"], "执行圈选")
        self.assertEqual(seg_b["status"], "生效中")

        # 2. 验证分群数据文件存在
        path_a = os.path.join(self.data_dir, f"segment_data_{seg_a['id']}.json")
        path_b = os.path.join(self.data_dir, f"segment_data_{seg_b['id']}.json")
        self.assertTrue(os.path.exists(path_a))
        self.assertTrue(os.path.exists(path_b))

        # 3. 创建对比任务并执行
        cc_entry, _ = cc.create_entry({
            "对比名称": "高低活跃对比",
            "分群A": "SEG-A",
            "分群B": "SEG-B",
            "对比指标集": "value",
            "显著性阈值": "0.05",
            "对比时段": "2026-11-01",
            "结果摘要": "",
        })
        cc.run_action(cc_entry["id"], "执行对比")
        self.assertEqual(cc_entry["status"], "已完成")

        # 4. 验证统计结果
        result = cc_entry.get("统计结果")
        self.assertIsNotNone(result)
        self.assertIn("mean_a", result)
        self.assertIn("mean_b", result)
        self.assertIn("p_value", result)
        self.assertIn("t_statistic", result)
        self.assertIn("significant", result)
        self.assertTrue(cc_entry.get("结果摘要", "").startswith("均值差异"))

        # 5. 验证结果持久化
        result_path = os.path.join(self.data_dir, f"cohort_compare_{cc_entry['id']}.json")
        self.assertTrue(os.path.exists(result_path))
        with open(result_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(data["entry_id"], cc_entry["id"])
        self.assertIn("result", data)

    def test_compare_without_segment_data(self) -> None:
        cc = CohortCompareService()
        cc_entry, _ = cc.create_entry({
            "对比名称": "无效对比",
            "分群A": "NONEXISTENT",
            "分群B": "SEG-B",
            "对比指标集": "value",
            "显著性阈值": "0.05",
            "对比时段": "2026-11-01",
            "结果摘要": "",
        })
        cc.run_action(cc_entry["id"], "执行对比")
        self.assertEqual(cc_entry["status"], "结果异常")
        self.assertIn("分群数据缺失", cc_entry.get("结果摘要", ""))


if __name__ == "__main__":
    unittest.main()
