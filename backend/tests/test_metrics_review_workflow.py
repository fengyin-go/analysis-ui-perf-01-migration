"""metrics-review 迁移场景：DS-42 发布申请、回执幂等交付与待确认分支测试。"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.services.publication import (
    CLAIM_PENDING,
    STATUS_APPROVED,
    STATUS_PENDING,
    STATUS_RECONFIRM,
    PublicationWorkflow,
)


class WorkflowTestBase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.state_path = Path(self._tmp.name) / "workflow.json"
        self.wf = PublicationWorkflow(state_path=self.state_path)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def seed_ds42(self):
        return self.wf.get_application("DS-42")


class SeedAndQueryTest(WorkflowTestBase):
    def test_canonical_ds42_pending_pins_original_aggregation(self) -> None:
        app = self.seed_ds42()
        self.assertIsNotNone(app)
        self.assertEqual(app["status"], STATUS_PENDING)
        self.assertEqual(app["claim_state"], CLAIM_PENDING)
        self.assertEqual(app["original_aggregation"]["aggregation_version"], "AGG-DS42-V1")
        self.assertEqual(app["dataset_code"], "DS-42")
        self.assertIn("原聚合版", app["report_name"])

        query = self.wf.query_for_data_service("DS-42")
        self.assertTrue(query["found"])
        self.assertEqual(query["claim_state"], CLAIM_PENDING)
        self.assertFalse(query["claimable"])
        self.assertIsNone(query["receipt"])

    def test_unknown_application_query(self) -> None:
        query = self.wf.query_for_data_service("NO-SUCH-999")
        self.assertFalse(query["found"])


class PendingAndReconfirmBranchTest(WorkflowTestBase):
    def test_claim_blocked_while_pending_creates_nothing(self) -> None:
        result = self.wf.consume_receipt({"application_no": "DS-42"})
        self.assertFalse(result["ok"])
        self.assertEqual(result["code"], "PENDING_CONFIRMATION")
        self.assertEqual(result["claim_state"], CLAIM_PENDING)
        self.assertEqual(self.wf.list_deliveries("DS-42"), [])

    def test_switch_publishes_v2_but_keeps_original_pin(self) -> None:
        result = self.wf.switch_deployment({
            "base_path": "/metrics-review",
            "dataset_code": "DS-42",
            "aggregation_version": "AGG-DS42-V2",
        })
        self.assertTrue(result["ok"])
        self.assertEqual(result["new_aggregation"]["aggregation_version"], "AGG-DS42-V2")
        app = self.seed_ds42()
        self.assertEqual(app["original_aggregation"]["aggregation_version"], "AGG-DS42-V1")
        self.assertEqual(app["new_aggregation"]["aggregation_version"], "AGG-DS42-V2")
        # 切换本身不改变资格状态。
        self.assertEqual(app["status"], STATUS_PENDING)

    def test_mark_reconfirm_then_query_and_claim_still_pending(self) -> None:
        app, message = self.wf.review_application("DS-42", {"action": "要求重新确认"})
        self.assertIsNotNone(app)
        self.assertEqual(app["status"], STATUS_RECONFIRM)
        self.assertIn("重新确认", message)

        query = self.wf.query_for_data_service("DS-42")
        self.assertEqual(query["claim_state"], CLAIM_PENDING)
        self.assertFalse(query["claimable"])

        result = self.wf.consume_receipt({"application_no": "DS-42"})
        self.assertFalse(result["ok"])
        self.assertEqual(result["code"], "PENDING_CONFIRMATION")
        self.assertEqual(self.wf.list_deliveries("DS-42"), [])

        # 在新入口按同一申请号重新确认通过 -> 回执仍钉原聚合 V1。
        app2, message2 = self.wf.review_application("DS-42", {"decision": "新入口重新确认"})
        self.assertEqual(app2["status"], STATUS_APPROVED)
        receipt = self.wf.get_receipt("RCP-DS-42")
        self.assertEqual(receipt["aggregation_version"], "AGG-DS42-V1")
        self.assertEqual(receipt["confirmed_report"]["aggregation_version"], "AGG-DS42-V1")

        delivered = self.wf.consume_receipt({"application_no": "DS-42"})
        self.assertTrue(delivered["ok"])
        self.assertFalse(delivered["duplicate"])
        self.assertEqual(delivered["delivery"]["aggregation_version"], "AGG-DS42-V1")


class ApprovedReceiptIdempotencyTest(WorkflowTestBase):
    def _approve(self) -> None:
        app, _ = self.wf.review_application("DS-42", {"decision": "approve"})
        self.assertEqual(app["status"], STATUS_APPROVED)

    def test_approval_issues_receipt_with_dataset_and_report(self) -> None:
        self._approve()
        receipt = self.wf.get_receipt("DS-42")  # 按申请号也能取回执
        self.assertEqual(receipt["receipt_no"], "RCP-DS-42")
        self.assertEqual(receipt["dataset"]["code"], "DS-42")
        self.assertEqual(receipt["confirmed_report"]["report_name"], "DS-42 经营日报（原聚合版）")
        self.assertTrue(receipt["confirmed_report"]["pinned"])
        self.assertEqual(receipt["aggregation"]["fingerprint"],
                         self.seed_ds42()["original_aggregation"]["fingerprint"])

    def test_duplicate_receipt_delivers_once_to_same_service(self) -> None:
        self._approve()
        first = self.wf.consume_receipt({"application_no": "DS-42"})
        self.assertTrue(first["ok"])
        self.assertFalse(first["duplicate"])
        delivery_id = first["delivery"]["delivery_id"]
        service_name = first["delivery"]["data_service_name"]

        # 第二次按回执号投递。
        second = self.wf.consume_receipt({"receipt_no": "RCP-DS-42"})
        self.assertTrue(second["duplicate"])
        self.assertEqual(second["delivery"]["delivery_id"], delivery_id)
        self.assertEqual(second["delivery"]["data_service_name"], service_name)
        self.assertEqual(second["delivery"]["callback_count"], 2)

        # 第三次以完整回执报文回调投递。
        receipt = self.wf.get_receipt("RCP-DS-42")
        third = self.wf.consume_receipt({"receipt": receipt})
        self.assertTrue(third["duplicate"])
        self.assertEqual(third["delivery"]["delivery_id"], delivery_id)
        self.assertEqual(third["delivery"]["callback_count"], 3)

        deliveries = self.wf.list_deliveries("DS-42")
        self.assertEqual(len(deliveries), 1)
        self.assertEqual(deliveries[0]["delivery_id"], delivery_id)
        # 交付快照明确采用原聚合，而不是切换后上线的 V2。
        self.assertEqual(deliveries[0]["aggregation_version"], "AGG-DS42-V1")
        self.assertEqual(deliveries[0]["dataset_code"], "DS-42")

        query = self.wf.query_for_data_service("DS-42")
        self.assertEqual(query["claim_state"], "已领取")
        self.assertIsNotNone(query["delivery"])

    def test_different_target_service_gets_separate_delivery(self) -> None:
        self._approve()
        a = self.wf.consume_receipt({"application_no": "DS-42", "data_service_name": "服务甲"})
        b = self.wf.consume_receipt({"application_no": "DS-42", "data_service_name": "服务乙"})
        self.assertNotEqual(a["delivery"]["delivery_id"], b["delivery"]["delivery_id"])
        self.assertEqual(len(self.wf.list_deliveries("DS-42")), 2)


class ApplicationIdempotencyAndPersistenceTest(WorkflowTestBase):
    def test_same_application_no_does_not_duplicate(self) -> None:
        app, created = self.wf.create_application({
            "application_no": "DS-42",
            "dataset_code": "DS-42",
            "report_name": "另一个临时报表（新部署加载）",
            "aggregation_version": "AGG-DS42-V2",
        }, source_base_path="/metrics-review")
        self.assertFalse(created)
        self.assertEqual(app["report_name"], "DS-42 经营日报（原聚合版）")
        self.assertEqual(app["original_aggregation"]["aggregation_version"], "AGG-DS42-V1")
        self.assertEqual(len(self.wf.list_applications()), 1)

    def test_state_survives_reopen(self) -> None:
        self.wf.review_application("DS-42", {"action": "要求重新确认"})
        # 模拟迁移后重新打开服务/页面：用同一状态文件新建仓库实例。
        reopened = PublicationWorkflow(state_path=self.state_path)
        app = reopened.get_application("DS-42")
        self.assertEqual(app["status"], STATUS_RECONFIRM)
        self.assertEqual(app["original_aggregation"]["aggregation_version"], "AGG-DS42-V1")
        # 切换事件与历史也在。
        self.assertEqual(len(reopened._state["switch_events"]), 0)
        reopened.switch_deployment({"aggregation_version": "AGG-DS42-V2"})
        again = PublicationWorkflow(state_path=self.state_path)
        self.assertEqual(len(again._state["switch_events"]), 1)
        self.assertEqual(again.get_application("DS-42")["new_aggregation"]["aggregation_version"],
                         "AGG-DS42-V2")


if __name__ == "__main__":
    unittest.main()
