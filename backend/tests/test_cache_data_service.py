"""缓存管理→数据服务联动测试。"""
from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.services.data_service import DataServiceService
from app.services.cache_mgr import CacheMgrService
from app.store import store


class CacheDataServiceTest(unittest.TestCase):
    def setUp(self) -> None:
        store._tables["data_service"] = []
        store._tables["cache_mgr"] = []
        store._tables["report_engine"] = []

    def test_cache_scan_refresh(self) -> None:
        dsrv = DataServiceService()
        cache = CacheMgrService()

        # 1. 创建报表并发布
        from app.services.report_engine import ReportEngineService
        report = ReportEngineService()
        report_entry, _ = report.create_entry({
            "报表名称": "测试报表",
            "数据来源": "测试数据源",
            "图表类型": "折线图",
        })
        report.run_action(report_entry["id"], "发布报表")

        # 2. 创建数据服务接口并发布（使用短名称使哈希命中率低于30%）
        iface, _ = dsrv.create_entry({
            "接口名称": "qq",
            "数据来源": "测试报表",
            "QL模板": "SELECT 1",
            "参数定义": "",
            "缓存策略": "TTL=300",
            "调用限频": "100/min",
            "版本号": "v1",
        })
        dsrv.run_action(iface["id"], "发布接口")
        self.assertEqual(iface["status"], "已发布")
        self.assertLess(dsrv.get_cache_hit_rate(iface["id"]), 0.3)

        # 3. 创建缓存条目，键与接口名称一致
        cache_entry, _ = cache.create_entry({
            "缓存键": "qq",
            "数据范围": "全量",
            "过期策略": "TTL=300",
            "失效触发": "",
            "预热规则": "",
            "占用空间": "",
            "命中率": "0",
        })
        self.assertIsNotNone(cache_entry)

        # 4. 扫描刷新：命中率低于30%应标记为即将过期
        refreshed = cache.scan_and_refresh()
        self.assertTrue(len(refreshed) > 0)
        self.assertEqual(refreshed[0]["cache_key"], "qq")
        self.assertEqual(refreshed[0]["action"], "标记为即将过期")

        # 5. 验证缓存状态汇总
        summary = cache.get_cache_status_summary()
        self.assertIn("total", summary)
        self.assertIn("near_expiry", summary)
        self.assertIn("healthy", summary)

        # 6. 验证已发布接口命中率查询
        hit_rate = dsrv.get_cache_hit_rate(iface["id"])
        self.assertGreaterEqual(hit_rate, 0.0)
        self.assertLessEqual(hit_rate, 1.0)

        published = dsrv.list_published_with_cache()
        self.assertTrue(len(published) > 0)
        self.assertIn("命中率", published[0])

    def test_cache_no_match_when_key_differs(self) -> None:
        dsrv = DataServiceService()
        cache = CacheMgrService()

        iface, _ = dsrv.create_entry({
            "接口名称": "接口A",
            "数据来源": "报表A",
            "QL模板": "SELECT 1",
        })
        dsrv.run_action(iface["id"], "发布接口")
        # 接口A的命中率由哈希决定，这里不关心是否命中刷新，只验证键不匹配时不会误刷新

        cache_entry, _ = cache.create_entry({
            "缓存键": "接口B",
            "数据范围": "全量",
            "过期策略": "TTL",
        })

        refreshed = cache.scan_and_refresh()
        # 接口A的缓存键是"接口A"，缓存条目是"接口B"，不应匹配
        keys = [r["cache_key"] for r in refreshed]
        self.assertNotIn("接口B", keys)


if __name__ == "__main__":
    unittest.main()
