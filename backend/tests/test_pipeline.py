"""cc10029 跨模块分析数据流行为测试。"""
import unittest, sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.pipeline import (
    aggregate_from_dataset,
    report_bind_aggregation,
    anomaly_detect_on_metric,
    segment_compare_cohorts,
    experiment_bind_design,
    window_aggregate_backfill,
    tag_from_segment,
    cache_service_link,
    audit_to_insight,
    data_service_publish,
)
from app.store import store


class TestDatasetAggregate(unittest.TestCase):
    def setUp(self):
        store._tables.clear()
        from app.seed import SEED_ROWS
        store._tables.update({k: [dict(r) for r in v] for k, v in SEED_ROWS.items()})

    def test_dataset_registered_triggers_aggregation(self):
        result = aggregate_from_dataset({"数据集名称": "DS-TEST-01"})
        self.assertTrue(result["ok"])
        agg_rows = store.rows("aggregate_engine")
        self.assertTrue(any("DS-TEST-01" in str(a.get("配置名称","")) for a in agg_rows))

    def test_report_binds_aggregation(self):
        agg_rows = store.rows("aggregate_engine")
        agg_rows.append({"id":1,"配置名称":"DS-REPORT-聚合","源数据集":"DS-REPORT","status":"已就绪"})
        result = report_bind_aggregation({"报表名称":"R1","数据来源":"DS-REPORT","图表类型":"bar"})
        self.assertTrue(result["ok"])


class TestMetricAnomaly(unittest.TestCase):
    def setUp(self):
        store._tables.clear()
        from app.seed import SEED_ROWS
        store._tables.update({k: [dict(r) for r in v] for k, v in SEED_ROWS.items()})

    def test_metric_published_creates_anomaly(self):
        result = anomaly_detect_on_metric({"指标名称": "M-转换率"})
        self.assertTrue(result["ok"])
        anomaly_rows = store.rows("anomaly_detect")
        self.assertTrue(any("M-转换率" in str(a.get("配置名称","")) for a in anomaly_rows))


class TestSegmentCompare(unittest.TestCase):
    def setUp(self):
        store._tables.clear()
        from app.seed import SEED_ROWS
        store._tables.update({k: [dict(r) for r in v] for k, v in SEED_ROWS.items()})

    def test_compare_produces_statistics(self):
        result = segment_compare_cohorts(
            {"分群名称": "高频用户", "包含人数": "500"},
            {"分群名称": "普通用户", "包含人数": "480"},
        )
        self.assertTrue(result["ok"])
        self.assertIn("p_value", result)

    def test_tag_from_segment(self):
        result = tag_from_segment({"id": 1, "分群名称": "VIP分群", "筛选条件": "score>90", "分群编码": "SEG-VIP"})
        self.assertTrue(result["ok"])
        tags = store.rows("tag_system")
        self.assertTrue(any("VIP分群" in str(t.get("标签名称","")) for t in tags))


class TestExperimentWindow(unittest.TestCase):
    def setUp(self):
        store._tables.clear()
        from app.seed import SEED_ROWS
        store._tables.update({k: [dict(r) for r in v] for k, v in SEED_ROWS.items()})

    def test_experiment_bind_creates_report(self):
        result = experiment_bind_design({"id":1,"方案名称":"E-AB测试"})
        self.assertTrue(result["ok"])
        reports = store.rows("experiment_report")
        self.assertTrue(any("E-AB测试" in str(r.get("报告名称","")) for r in reports))

    def test_window_creates_backfill(self):
        result = window_aggregate_backfill({"窗口名称":"W-DAILY","窗口大小":"7d","指标集合":"核心指标","窗口类型":"滑动"})
        self.assertTrue(result["ok"])
        backfills = store.rows("data_backfill")
        self.assertTrue(len(backfills) > 0)


class TestCacheAudit(unittest.TestCase):
    def setUp(self):
        store._tables.clear()
        from app.seed import SEED_ROWS
        store._tables.update({k: [dict(r) for r in v] for k, v in SEED_ROWS.items()})

    def test_cache_link_works(self):
        services = store.rows("data_service")
        services.append({"id":1,"接口名称":"query-daily","status":"已发布"})
        result = cache_service_link({"缓存键":"query"})
        self.assertTrue(result["ok"])

    def test_audit_creates_insight(self):
        result = audit_to_insight({"id":1,"操作类型":"指标修改","操作人":"admin","目标对象":"metric_factory"})
        self.assertTrue(result["ok"])
        insights = store.rows("insight_board")
        self.assertTrue(len(insights) > 0)


if __name__ == "__main__":
    unittest.main()