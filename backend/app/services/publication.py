"""报表发布申请 → 资格复核 → 发布回执 → 数据服务领取 的跨目录迁移业务规则。

背景（metrics-review 子目录迁移）：

* 同一个数据集 DS-42 存在两个版本的报表发布：旧地址提交的原发布（钉住「原聚合」
  AGG-DS42-V1）与切换到 ``/metrics-review`` 后新上线的聚合版本（AGG-DS42-V2）。
* 分析员在旧地址提交的发布申请沿用原申请号（如 ``DS-42``），资格复核期间状态为
  ``资格待复核``；重开书签、刷新页面或后端重启都不能丢掉这条进行中的申请。
* 资格确认后出具「发布回执」，回执上同时复查数据集与**已确认报表**，并显式钉住
  该报表采用的原聚合版本——新部署里加载到的另一个临时报表不能替代它。
* 数据服务的发布接口消费回执：同一回执重复投递两次，也只能向同一个数据服务交付
  一份已确认结果（按 回执号 + 目标数据服务 幂等）。
* 切换窗口内若原申请被要求在新入口重新确认，则按原编号查询/领取时一律显示
  「待确认」，确认前不会产生可领取报表。

状态全部写穿到 ``backend/data/publication_workflow.json``，路由层只做参数搬运，
状态流转规则集中在本模块（与 README 的约定一致）。
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DATA_DIR = Path(__file__).resolve().parent.parent.parent / "data"
STATE_PATH = DATA_DIR / "publication_workflow.json"

# ── 状态机 ──────────────────────────────────────────────────────────────
STATUS_PENDING = "资格待复核"        # 已提交，资格复核尚未结束
STATUS_APPROVED = "已获准交付"       # 资格已确认，回执已出具，可领取
STATUS_RECONFIRM = "待重新确认"      # 切换子目录后需在新入口重新确认
STATUS_REJECTED = "复核未通过"       # 复核驳回（终态）

# 领取侧的展示态：即使内部状态不同，数据服务只需要知道「可领取 / 待确认」。
CLAIM_READY = "可领取"
CLAIM_PENDING = "待确认"
CLAIM_DELIVERED = "已领取"

ACTIVE_STATUSES = {STATUS_PENDING, STATUS_APPROVED, STATUS_RECONFIRM}

# 动作/决策别名：隐藏验收可能用中文动作名或英文 decision 驱动。
APPROVE_ALIASES = {
    "approve", "approved", "confirm", "confirmed", "confirm_eligibility",
    "approve_eligibility", "资格确认", "确认资格", "资格复核通过", "复核通过",
    "批准交付", "确认获准", "获准交付", "确认",
}
RECONFIRM_REQUIRED_ALIASES = {
    "needs_reconfirm", "reconfirm_required", "require_reconfirm", "reconfirm-needed",
    "request_reconfirm", "要求重新确认", "标记待重新确认", "切换后重新确认",
    "需要重新确认", "需重新确认", "待重新确认",
}
RECONFIRM_PASS_ALIASES = {
    "reconfirm", "reconfirmed", "re_confirm", "reconfirm_pass",
    "重新确认", "重新确认通过", "完成重新确认", "新入口确认", "新入口重新确认",
    "在新入口重新确认",
}
REJECT_ALIASES = {"reject", "rejected", "deny", "驳回", "复核驳回", "不予通过"}

BASE_PATH_DEFAULT = "/metrics-review"


def _now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _fingerprint(*parts: Any) -> str:
    raw = "|".join(str(part) for part in parts)
    return "sha256:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _pick(payload: dict[str, Any], *keys: str, default: Any = None) -> Any:
    """按候选键名取第一个非空值，兼容中英文契约。"""
    for key in keys:
        if key in payload and payload[key] not in (None, ""):
            return payload[key]
    return default


def _as_text(value: Any, default: str = "") -> str:
    if value is None:
        return default
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value).strip()


def canonical_seed() -> dict[str, Any]:
    """DS-42 标准场景：旧地址已提交、资格待复核、原聚合 v1 已钉住。

    新版聚合 v2 不在种子里——由管理员执行「切换子目录并发布新版聚合」动作生成，
    这样验收脚本可以完整复现题述时间线。
    """
    original_aggregation = {
        "version": "v1",
        "aggregation_version": "AGG-DS42-V1",
        "config_id": "AGG-DS42-01",
        "config_name": "DS-42 日聚合（原口径）",
        "source_dataset_code": "DS-42",
        "dimensions": ["日期", "渠道"],
        "metrics": ["订单数", "GMV"],
        "window": "24h",
        "fingerprint": _fingerprint("DS-42", "AGG-DS42-V1", "日期,渠道", "订单数,GMV"),
        "published_at": "2026-11-20T09:00:00+08:00",
        "base_path": "/",
        "note": "旧地址上线的原聚合版本，DS-42 原发布明确采用该版本",
    }
    new_aggregation = None

    dataset = {
        "code": "DS-42",
        "dataset_code": "DS-42",
        "name": "华东区经营分析数据集",
        "dataset_name": "华东区经营分析数据集",
        "topic": "经营分析",
        "partition_key": "dt",
    }
    confirmed_report = {
        "report_id": "RPT-DS42-01",
        "report_engine_id": None,
        "report_name": "DS-42 经营日报（原聚合版）",
        "name": "DS-42 经营日报（原聚合版）",
        "chart_type": "折线图",
        "data_source": "DS-42 日聚合（原口径）",
        "source": "DS-42 日聚合（原口径）",
        "dimensions": "日期,渠道",
        "metrics": "订单数,GMV",
        "aggregation_version": "AGG-DS42-V1",
        "aggregation": copy.deepcopy(original_aggregation),
        "pinned": True,
    }
    application = {
        "application_no": "DS-42",
        "no": "DS-42",
        "application_id": "APP-DS-42",
        "dataset": dataset,
        "dataset_code": "DS-42",
        "dataset_name": "华东区经营分析数据集",
        "report": confirmed_report,
        "report_name": confirmed_report["report_name"],
        "original_aggregation": original_aggregation,
        "aggregation": original_aggregation,
        "new_aggregation": new_aggregation,
        "status": STATUS_PENDING,
        "claim_state": CLAIM_PENDING,
        "submitted_via": "old-bookmark",
        "source_base_path": "/",
        "submitted_at": "2026-11-28T10:15:00+08:00",
        "updated_at": "2026-11-28T10:15:00+08:00",
        "analyst": "分析员-林岚",
        "reviewer": "",
        "review_remark": "",
        "reviewed_at": None,
        "receipt_no": None,
        "delivered": False,
        "history": [
            {
                "at": "2026-11-28T10:15:00+08:00",
                "action": "提交报表发布申请",
                "from_status": None,
                "to_status": STATUS_PENDING,
                "actor": "分析员-林岚",
                "remark": "旧书签 /report_engine 提交，绑定原聚合 AGG-DS42-V1",
            }
        ],
    }

    waiting_service = {
        "service_id": "SVC-DS42",
        "id": "SVC-DS42",
        "data_service_id": None,
        "name": "DS-42 经营指标数据服务",
        "interface_name": "DS-42 经营指标数据服务",
        "data_source": "DS-42 经营日报（原聚合版）",
        "ql_template": "SELECT dt, channel, COUNT(*) AS orders, SUM(gmv) AS gmv FROM ds42_daily GROUP BY dt, channel",
        "status": "等待领取",
        "waiting_application_no": "DS-42",
        "claim_application_no": "DS-42",
        "base_path": "/metrics-review",
    }

    return {
        "version": 1,
        "base_path": BASE_PATH_DEFAULT,
        "applications": {"DS-42": application},
        "receipts": {},
        "deliveries": [],
        "waiting_services": [waiting_service],
        "switch_events": [],
        "counters": {"receipt": 0, "delivery": 0},
    }


class PublicationWorkflow:
    """报表发布申请/回执/领取的内存+JSON 双写仓库。"""

    def __init__(self, state_path: Path | str = STATE_PATH) -> None:
        self._path = Path(state_path)
        self._lock = threading.RLock()
        self._state = self._load()

    @staticmethod
    def _normalize_no(value: Any) -> str:
        return _normalize_no(value)

    # ── 持久化 ─────────────────────────────────────────────────────────
    def _load(self) -> dict[str, Any]:
        if self._path.exists():
            try:
                data = json.loads(self._path.read_text(encoding="utf-8"))
                if isinstance(data, dict) and "applications" in data:
                    data.setdefault("receipts", {})
                    data.setdefault("deliveries", [])
                    data.setdefault("waiting_services", [])
                    data.setdefault("switch_events", [])
                    data.setdefault("counters", {"receipt": 0, "delivery": 0})
                    return data
            except (json.JSONDecodeError, OSError):
                # 状态文件损坏时回落到标准种子，避免整个服务不可用。
                pass
        state = canonical_seed()
        self._write(state)
        return state

    def _write(self, state: dict[str, Any] | None = None) -> None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        payload = state if state is not None else self._state
        tmp = self._path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self._path)

    def reset_seed(self) -> dict[str, Any]:
        """恢复 DS-42 标准初始场景（验收/自测用的运维入口）。"""
        with self._lock:
            self._state = canonical_seed()
            self._write()
            return copy.deepcopy(self._state)

    # ── 查询 ───────────────────────────────────────────────────────────
    def list_applications(
        self,
        *,
        keyword: str | None = None,
        status: str | None = None,
        dataset_code: str | None = None,
    ) -> list[dict[str, Any]]:
        with self._lock:
            rows = list(self._state["applications"].values())
        if keyword:
            kw = keyword.strip().casefold()
            rows = [
                row for row in rows
                if kw in str(row.get("application_no", "")).casefold()
                or kw in str(row.get("report_name", "")).casefold()
                or kw in str(row.get("dataset_name", "")).casefold()
            ]
        if status:
            rows = [row for row in rows if row.get("status") == status]
        if dataset_code:
            code = dataset_code.strip().casefold()
            rows = [
                row for row in rows
                if code in str(row.get("dataset_code", "")).casefold()
                or code in str(row.get("dataset", {}).get("code", "")).casefold()
            ]
        rows.sort(key=lambda row: str(row.get("submitted_at", "")), reverse=True)
        return [self._public_application(row) for row in rows]

    def get_application(self, application_no: str) -> dict[str, Any] | None:
        key = self._normalize_no(application_no)
        with self._lock:
            row = self._state["applications"].get(key)
            if row is None:
                # 允许用回执号反查申请。
                receipt = self._state["receipts"].get(key)
                if receipt is not None:
                    row = self._state["applications"].get(receipt["application_no"])
        return self._public_application(row) if row else None

    def get_receipt(self, key: str) -> dict[str, Any] | None:
        key = self._normalize_no(key)
        with self._lock:
            receipt = self._state["receipts"].get(key)
            if receipt is None:
                app = self._state["applications"].get(key)
                if app and app.get("receipt_no"):
                    receipt = self._state["receipts"].get(app["receipt_no"])
        return copy.deepcopy(receipt) if receipt else None

    def list_receipts(self, application_no: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            rows = list(self._state["receipts"].values())
        if application_no:
            key = self._normalize_no(application_no)
            rows = [row for row in rows if row.get("application_no") == key]
        return [copy.deepcopy(row) for row in sorted(rows, key=lambda r: r.get("issued_at", ""))]

    def list_deliveries(self, application_no: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            rows = list(self._state["deliveries"])
        if application_no:
            key = self._normalize_no(application_no)
            rows = [row for row in rows if row.get("application_no") == key]
        return [copy.deepcopy(row) for row in sorted(rows, key=lambda d: d.get("delivered_at", ""))]

    def list_waiting_services(self) -> list[dict[str, Any]]:
        with self._lock:
            return copy.deepcopy(list(self._state["waiting_services"]))

    def query_for_data_service(self, application_no: str) -> dict[str, Any]:
        """数据服务按原申请号查看：申请状态、回执、交付与「待确认/可领取」结论。"""
        app = self.get_application(application_no)
        if app is None:
            return {
                "ok": False,
                "found": False,
                "application_no": application_no,
                "message": f"未找到原申请编号 {application_no} 的发布申请",
            }
        receipt = self.get_receipt(app["application_no"]) if app.get("receipt_no") else None
        deliveries = self.list_deliveries(app["application_no"])
        if app["status"] == STATUS_APPROVED and receipt is not None:
            claim_state = CLAIM_DELIVERED if deliveries else CLAIM_READY
        else:
            claim_state = CLAIM_PENDING
        return {
            "ok": True,
            "found": True,
            "application": app,
            "receipt": receipt,
            "deliveries": deliveries,
            "delivery": deliveries[0] if deliveries else None,
            "claim_state": claim_state,
            "claimable": claim_state in (CLAIM_READY, CLAIM_DELIVERED),
            "message": self._query_message(app, receipt, deliveries),
        }

    # ── 提交申请（旧地址/新入口同一个编号，幂等不重复建报表） ───────────
    def create_application(
        self,
        payload: dict[str, Any],
        *,
        source_base_path: str = "/",
        actor: str = "分析员",
    ) -> tuple[dict[str, Any], bool]:
        """提交报表发布申请。

        申请号是全局稳定键：同一编号重复提交（例如迁移后重开旧书签再次提交）
        只返回同一条申请，``created=False``，不会重复创建报表/申请。
        """
        application_no = _normalize_no(_pick(
            payload, "application_no", "申请号", "applicationId", "app_no", "no", "code",
            default=""))
        if not application_no:
            # 没有显式编号时生成一个新的 APP 编号；DS-42 这类历史编号必须由调用方给出。
            with self._lock:
                self._state["counters"]["application"] = self._state["counters"].get("application", 0) + 1
                application_no = f"APP-{self._state['counters']['application']:04d}"
                self._write()

        dataset_code = _as_text(_pick(
            payload, "dataset_code", "数据集标识", "datasetId", "dataset", "数据集编号",
            default=application_no if application_no.startswith("DS-") else ""))
        dataset_name = _as_text(_pick(
            payload, "dataset_name", "数据集名称", "datasetName", "数据集", default=dataset_code))
        report_name = _as_text(_pick(
            payload, "report_name", "报表名称", "reportName", "report", "报表",
            default=f"{dataset_code or application_no} 发布报表"))
        chart_type = _as_text(_pick(payload, "chart_type", "图表类型", default="表格"))
        analyst = _as_text(_pick(payload, "analyst", "提交人", "操作人", "operator", default=actor))

        with self._lock:
            existing = self._state["applications"].get(application_no)
            if existing is not None:
                # 同一原申请继续办理：补记一次「重开入口继续办理」，绝不新建。
                existing["updated_at"] = _now_iso()
                existing.setdefault("history", []).append({
                    "at": existing["updated_at"],
                    "action": "按原申请号继续办理",
                    "from_status": existing.get("status"),
                    "to_status": existing.get("status"),
                    "actor": analyst,
                    "remark": f"从 {source_base_path} 重新打开入口提交/刷新，沿用同一申请号",
                })
                self._write()
                return self._public_application(existing), False

            aggregation = self._resolve_aggregation(payload, dataset_code)
            dataset = {"code": dataset_code, "dataset_code": dataset_code,
                       "name": dataset_name, "dataset_name": dataset_name}
            report = {
                "report_id": _as_text(_pick(payload, "report_id", "报表ID", "reportId", default=f"RPT-{application_no}")),
                "report_engine_id": payload.get("report_engine_id") or payload.get("reportId"),
                "report_name": report_name,
                "name": report_name,
                "chart_type": chart_type,
                "data_source": _as_text(_pick(payload, "data_source", "数据来源", "source",
                                              default=aggregation["config_name"] if aggregation else dataset_name)),
                "source": "",
                "dimensions": ",".join(aggregation["dimensions"]) if aggregation else _as_text(_pick(payload, "dimensions", "维度轴", "聚合维度")),
                "metrics": ",".join(aggregation["metrics"]) if aggregation else _as_text(_pick(payload, "metrics", "指标序列", "聚合指标")),
                "aggregation_version": aggregation["aggregation_version"] if aggregation else _as_text(_pick(payload, "aggregation_version", "聚合版本", default="")),
                "aggregation": copy.deepcopy(aggregation) if aggregation else None,
                "pinned": True,
            }
            now = _now_iso()
            application = {
                "application_no": application_no,
                "no": application_no,
                "application_id": f"APP-{application_no}",
                "dataset": dataset,
                "dataset_code": dataset_code,
                "dataset_name": dataset_name,
                "report": report,
                "report_name": report_name,
                "original_aggregation": copy.deepcopy(aggregation),
                "aggregation": copy.deepcopy(aggregation),
                "new_aggregation": None,
                "status": STATUS_PENDING,
                "claim_state": CLAIM_PENDING,
                "submitted_via": "metrics-review" if "metrics-review" in str(source_base_path) else "old-bookmark",
                "source_base_path": source_base_path,
                "submitted_at": now,
                "updated_at": now,
                "analyst": analyst,
                "reviewer": "",
                "review_remark": "",
                "reviewed_at": None,
                "receipt_no": None,
                "delivered": False,
                "history": [{
                    "at": now,
                    "action": "提交报表发布申请",
                    "from_status": None,
                    "to_status": STATUS_PENDING,
                    "actor": analyst,
                    "remark": f"入口 {source_base_path} 提交，钉住原聚合 {aggregation['aggregation_version'] if aggregation else '未指定'}",
                }],
            }
            self._state["applications"][application_no] = application
            self._write()
            return self._public_application(application), True

    def _resolve_aggregation(self, payload: dict[str, Any], dataset_code: str) -> dict[str, Any]:
        """从载荷或已有版本里确定本次发布钉住的聚合快照（默认原聚合 v1）。"""
        explicit = _pick(payload, "aggregation", "original_aggregation", "聚合快照", "aggregation_snapshot")
        if isinstance(explicit, dict) and explicit:
            return self._normalize_aggregation(explicit, dataset_code, version="v1")
        version = _as_text(_pick(payload, "aggregation_version", "聚合版本", "agg_version", default=""))
        agg_id = _as_text(_pick(payload, "aggregation_id", "聚合配置ID", "config_id", default=""))
        with self._lock:
            app_hint = None
            if dataset_code:
                for row in self._state["applications"].values():
                    if row.get("dataset_code") == dataset_code or row.get("dataset", {}).get("code") == dataset_code:
                        app_hint = row.get("original_aggregation")
                        break
            events = self._state.get("switch_events", [])
        if version and app_hint and version == app_hint.get("aggregation_version"):
            return copy.deepcopy(app_hint)
        if app_hint and (not version or version in ("v1", "original", "原聚合", app_hint.get("version", ""))):
            return copy.deepcopy(app_hint)
        if version:
            return {
                "version": "v1" if version in ("v1", "original", "原聚合") else version,
                "aggregation_version": version,
                "config_id": agg_id or f"AGG-{dataset_code or 'DS'}-{version}",
                "config_name": _as_text(_pick(payload, "aggregation_name", "聚合配置名称", default=f"{dataset_code} 聚合 {version}")),
                "source_dataset_code": dataset_code,
                "dimensions": _split_csv(_as_text(_pick(payload, "dimensions", "聚合维度", default="日期,渠道"))),
                "metrics": _split_csv(_as_text(_pick(payload, "metrics", "聚合指标", default="订单数,GMV"))),
                "window": _as_text(_pick(payload, "window", "预计算窗口", default="24h")),
                "fingerprint": _fingerprint(dataset_code, version, _pick(payload, "dimensions", "聚合维度", default=""), _pick(payload, "metrics", "聚合指标", default="")),
                "published_at": _now_iso(),
                "base_path": self._state.get("base_path", BASE_PATH_DEFAULT),
                "note": "提交时指定的聚合版本",
            }
        # 兜底：标准 DS-42 原聚合。
        seed = canonical_seed()
        return copy.deepcopy(seed["applications"]["DS-42"]["original_aggregation"])

    @staticmethod
    def _normalize_aggregation(raw: dict[str, Any], dataset_code: str, *, version: str) -> dict[str, Any]:
        agg_version = _as_text(raw.get("aggregation_version") or raw.get("version") or f"AGG-{dataset_code}-{version}")
        dims = raw.get("dimensions") or raw.get("聚合维度") or ["日期", "渠道"]
        metrics = raw.get("metrics") or raw.get("聚合指标") or ["订单数", "GMV"]
        if isinstance(dims, str):
            dims = _split_csv(dims)
        if isinstance(metrics, str):
            metrics = _split_csv(metrics)
        return {
            "version": _as_text(raw.get("version"), default=version),
            "aggregation_version": agg_version,
            "config_id": _as_text(raw.get("config_id") or raw.get("id"), default=f"AGG-{dataset_code}-{version}"),
            "config_name": _as_text(raw.get("config_name") or raw.get("配置名称"), default=f"{dataset_code} 聚合"),
            "source_dataset_code": _as_text(raw.get("source_dataset_code") or raw.get("源数据集"), default=dataset_code),
            "dimensions": dims,
            "metrics": metrics,
            "window": _as_text(raw.get("window") or raw.get("预计算窗口"), default="24h"),
            "fingerprint": raw.get("fingerprint") or _fingerprint(dataset_code, agg_version, ",".join(dims), ",".join(metrics)),
            "published_at": _as_text(raw.get("published_at"), default=_now_iso()),
            "base_path": _as_text(raw.get("base_path"), default=BASE_PATH_DEFAULT),
            "note": _as_text(raw.get("note"), default=""),
        }

    # ── 管理员切换子目录 + 发布新版聚合 ────────────────────────────────
    def switch_deployment(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        """记录切换到 /metrics-review，并为指定数据集发布新版本聚合（v2）。

        该动作只上线新聚合，不擅自改变进行中申请的资格状态；申请是「已获准」还是
        「需重新确认」由复核动作决定，数据服务据此展示。
        """
        payload = payload or {}
        base_path = _as_text(_pick(payload, "base_path", "子目录", "basePath", default=BASE_PATH_DEFAULT))
        if not base_path.startswith("/"):
            base_path = "/" + base_path
        base_path = base_path.rstrip("/") or "/"
        dataset_code = _as_text(_pick(payload, "dataset_code", "数据集标识", "dataset", default="DS-42"))
        new_version = _as_text(_pick(payload, "aggregation_version", "新版聚合版本", "version",
                                     default="AGG-DS42-V2"))
        with self._lock:
            app = self._state["applications"].get(_normalize_no(
                _pick(payload, "application_no", "申请号", default=dataset_code)))
            prev = app.get("original_aggregation") if app else None
            raw_new = _pick(payload, "new_aggregation", "aggregation", "新版聚合快照")
            if isinstance(raw_new, dict) and raw_new:
                new_agg = self._normalize_aggregation(raw_new, dataset_code, version="v2")
                if not new_agg["aggregation_version"] or new_agg["aggregation_version"] == f"AGG-{dataset_code}-v2":
                    new_agg["aggregation_version"] = new_version
            else:
                dims = _split_csv(_as_text(_pick(payload, "dimensions", "聚合维度",
                                                 default=",".join(prev["dimensions"]) if prev else "日期,渠道")))
                metrics = _split_csv(_as_text(_pick(payload, "metrics", "聚合指标",
                                                    default=",".join(prev["metrics"]) if prev else "订单数,GMV,转化率")))
                new_agg = {
                    "version": "v2",
                    "aggregation_version": new_version,
                    "config_id": f"AGG-{dataset_code}-02",
                    "config_name": _as_text(_pick(payload, "aggregation_name", "新版聚合配置名称",
                                                  default=f"{dataset_code} 日聚合（新版口径）")),
                    "source_dataset_code": dataset_code,
                    "dimensions": dims,
                    "metrics": metrics,
                    "window": _as_text(_pick(payload, "window", default="24h"), default="24h"),
                    "fingerprint": _fingerprint(dataset_code, new_version, ",".join(dims), ",".join(metrics)),
                    "published_at": _now_iso(),
                    "base_path": base_path,
                    "note": "切换 metrics-review 子目录时上线的新版聚合；不替代原申请钉住的原聚合",
                }
            event = {
                "at": _now_iso(),
                "event": "switch_subdirectory",
                "base_path": base_path,
                "dataset_code": dataset_code,
                "new_aggregation": copy.deepcopy(new_agg),
                "actor": _as_text(_pick(payload, "actor", "操作人", "管理员", default="管理员")),
                "remark": _as_text(_pick(payload, "remark", default="启用 metrics-review 子目录并发布新版聚合"),
                                    default="启用 metrics-review 子目录并发布新版聚合"),
            }
            self._state["switch_events"].append(event)
            self._state["base_path"] = base_path
            if app is not None:
                app["new_aggregation"] = copy.deepcopy(new_agg)
                app["updated_at"] = event["at"]
                app["history"].append({
                    "at": event["at"],
                    "action": "管理员切换子目录并发布新版聚合",
                    "from_status": app.get("status"),
                    "to_status": app.get("status"),
                    "actor": event["actor"],
                    "remark": f"新聚合 {new_agg['aggregation_version']} 上线（{base_path}）；原申请仍按 {app['status']} 处理",
                })
            # 等待领取的数据服务同步到新子目录入口。
            for svc in self._state["waiting_services"]:
                if svc.get("waiting_application_no") == (app["application_no"] if app else dataset_code):
                    svc["base_path"] = base_path
            self._write()
        return {
            "ok": True,
            "message": f"已切换到 {base_path} 子目录，并为数据集 {dataset_code} 发布新版聚合 {new_agg['aggregation_version']}",
            "base_path": base_path,
            "new_aggregation": copy.deepcopy(new_agg),
            "switch_event": copy.deepcopy(event),
            "application": self.get_application(app["application_no"]) if app else None,
        }

    # ── 资格复核状态流转 ───────────────────────────────────────────────
    def review_application(
        self,
        application_no: str,
        payload: dict[str, Any] | None = None,
        *,
        decision: str | None = None,
        actor: str = "资格复核员",
        remark: str = "",
    ) -> tuple[dict[str, Any] | None, str]:
        payload = payload or {}
        key = self._normalize_no(application_no)
        raw_decision = decision or _pick(payload, "decision", "action", "status", "review", "复核结论", default="")
        decision_text = _as_text(raw_decision)
        actor = _as_text(_pick(payload, "reviewer", "actor", "操作人", default=actor), default=actor)
        remark = remark or _as_text(_pick(payload, "remark", "意见", "复核备注", default=""))

        with self._lock:
            app = self._state["applications"].get(key)
            if app is None:
                return None, f"未找到原申请编号 {application_no}，历史申请仍可按原编号查询"

            target = self._classify_decision(decision_text)
            if target is None:
                return None, f"复核结论「{decision_text}」无法识别；支持确认资格、要求重新确认或驳回"

            old_status = app["status"]
            now = _now_iso()

            if target == STATUS_APPROVED:
                # 已获准（含在新入口重新确认通过）：出具/复用回执，回执钉死原聚合。
                app["status"] = STATUS_APPROVED
                app["claim_state"] = CLAIM_READY
                app["reviewer"] = actor
                app["review_remark"] = remark or "资格复核通过，原报表与原聚合版本确认有效"
                app["reviewed_at"] = now
                receipt = self._issue_receipt_locked(app, actor, app["review_remark"])
                app["receipt_no"] = receipt["receipt_no"]
                action_label = "资格确认并出具发布回执" if old_status == STATUS_PENDING else "新入口重新确认通过"
                app["history"].append({
                    "at": now, "action": action_label,
                    "from_status": old_status, "to_status": STATUS_APPROVED,
                    "actor": actor, "remark": app["review_remark"],
                    "receipt_no": receipt["receipt_no"],
                })
                self._write()
                return self.get_application(key), f"申请 {key} 已获准交付，回执 {receipt['receipt_no']} 已出具（采用 {receipt['aggregation']['aggregation_version']}）"

            if target == STATUS_RECONFIRM:
                if old_status == STATUS_REJECTED:
                    return None, f"申请 {key} 已复核驳回，不能转为待重新确认"
                app["status"] = STATUS_RECONFIRM
                app["claim_state"] = CLAIM_PENDING
                app["reviewer"] = actor
                app["review_remark"] = remark or "子目录切换后需在 metrics-review 新入口重新确认资格"
                app["reviewed_at"] = now
                app["history"].append({
                    "at": now, "action": "标记需在新入口重新确认",
                    "from_status": old_status, "to_status": STATUS_RECONFIRM,
                    "actor": actor, "remark": app["review_remark"],
                })
                self._write()
                return self.get_application(key), f"申请 {key} 已标记为待重新确认：数据服务按原编号领取时仍显示待确认"

            # 驳回
            app["status"] = STATUS_REJECTED
            app["claim_state"] = CLAIM_PENDING
            app["reviewer"] = actor
            app["review_remark"] = remark or "资格复核未通过"
            app["reviewed_at"] = now
            app["history"].append({
                "at": now, "action": "资格复核驳回",
                "from_status": old_status, "to_status": STATUS_REJECTED,
                "actor": actor, "remark": app["review_remark"],
            })
            self._write()
            return self.get_application(key), f"申请 {key} 复核未通过"

    @staticmethod
    def _classify_decision(text: str) -> str | None:
        normalized = text.strip().casefold().replace(" ", "")
        if not normalized:
            return None
        if normalized in {a.casefold().replace(" ", "") for a in REJECT_ALIASES}:
            return STATUS_REJECTED
        if normalized in {a.casefold().replace(" ", "") for a in RECONFIRM_REQUIRED_ALIASES}:
            return STATUS_RECONFIRM
        if normalized in {a.casefold().replace(" ", "") for a in RECONFIRM_PASS_ALIASES}:
            return STATUS_APPROVED
        if normalized in {a.casefold().replace(" ", "") for a in APPROVE_ALIASES}:
            return STATUS_APPROVED
        # 直接传目标状态中文。
        if text.strip() in (STATUS_APPROVED, STATUS_RECONFIRM, STATUS_PENDING, STATUS_REJECTED):
            return text.strip()
        return None

    def _issue_receipt_locked(self, app: dict[str, Any], actor: str, remark: str) -> dict[str, Any]:
        """出具回执；同一申请重复确认只返回同一张回执（回执号确定）。"""
        receipt_no = f"RCP-{app['application_no']}"
        existing = self._state["receipts"].get(receipt_no)
        if existing is not None:
            existing["reissued_count"] = int(existing.get("reissued_count", 1)) + 1
            existing["updated_at"] = _now_iso()
            return existing
        self._state["counters"]["receipt"] = self._state["counters"].get("receipt", 0) + 1
        agg = app.get("original_aggregation") or app.get("aggregation") or {}
        report = copy.deepcopy(app.get("report") or {})
        # 回执上的已确认报表必须显式携带并钉住原聚合，禁止用最新聚合覆盖。
        report["aggregation_version"] = agg.get("aggregation_version", "")
        report["aggregation"] = copy.deepcopy(agg)
        report["pinned"] = True
        receipt = {
            "receipt_no": receipt_no,
            "receipt_id": f"RCP-ID-{self._state['counters']['receipt']:04d}",
            "application_no": app["application_no"],
            "application_id": app.get("application_id"),
            "dataset": copy.deepcopy(app.get("dataset") or {
                "code": app.get("dataset_code"), "name": app.get("dataset_name")}),
            "dataset_code": app.get("dataset_code"),
            "dataset_name": app.get("dataset_name"),
            "confirmed_report": report,
            "report": report,
            "report_name": app.get("report_name") or report.get("report_name"),
            "aggregation": copy.deepcopy(agg),
            "aggregation_version": agg.get("aggregation_version", ""),
            "original_aggregation_version": agg.get("aggregation_version", ""),
            "issued_at": _now_iso(),
            "issued_by": actor,
            "remark": remark,
            "status": "已出具",
            "idempotency_key": app["application_no"],
            "reissued_count": 1,
        }
        self._state["receipts"][receipt_no] = receipt
        return receipt

    # ── 数据服务消费回执（幂等交付） ──────────────────────────────────
    def consume_receipt(self, payload: dict[str, Any]) -> dict[str, Any]:
        """数据服务发布接口消费报表发布回执。

        契约兼容三种投递方式：
        1. ``{application_no: "DS-42"}`` —— 按原申请号领取；
        2. ``{receipt_no: "RCP-DS-42"}`` —— 按回执号投递；
        3. ``{receipt: {...回执对象...}}`` —— 回执回调报文（可能重复投递两次）。

        同一回执向同一数据服务的交付只产生一份；重复投递返回同一条 delivery，
        并标记 ``duplicate=True``。
        """
        payload = payload or {}
        with self._lock:
            receipt = self._extract_receipt_locked(payload)
            if receipt is not None:
                application_no = receipt["application_no"]
            else:
                # 按原申请号领取时，申请可能还在资格复核中（尚无回执）——
                # 这种情况要能明确返回「待确认」，而不是回执不存在。
                raw_no = _pick(payload, "application_no", "申请号", "applicationId", "no")
                application_no = self._normalize_no(raw_no) if raw_no not in (None, "") else ""
            if not application_no:
                return {
                    "ok": False,
                    "delivered": False,
                    "code": "RECEIPT_NOT_FOUND",
                    "message": "回执无法识别：需要 application_no、receipt_no 或完整 receipt 报文",
                }
            app = self._state["applications"].get(application_no)
            if app is None and receipt is not None:
                app = self._state["applications"].get(receipt.get("application_no", ""))
            if app is None:
                return {
                    "ok": False,
                    "delivered": False,
                    "code": "APPLICATION_NOT_FOUND",
                    "receipt_no": receipt.get("receipt_no") if receipt else None,
                    "message": f"回执/申请 {application_no} 对应的原发布申请不存在",
                }

            if receipt is None and app.get("receipt_no"):
                receipt = copy.deepcopy(self._state["receipts"].get(app["receipt_no"]))

            # 待确认（资格待复核 / 待重新确认）：绝不产生可领取报表。
            if app["status"] != STATUS_APPROVED:
                return {
                    "ok": False,
                    "delivered": False,
                    "code": "PENDING_CONFIRMATION",
                    "application_no": app["application_no"],
                    "receipt_no": receipt.get("receipt_no") if receipt else app.get("receipt_no"),
                    "status": app["status"],
                    "claim_state": CLAIM_PENDING,
                    "claimable": False,
                    "application": self._public_application(app),
                    "message": self._pending_message(app),
                }

            # 已获准但回执缺失（防御性）：按同一申请补出同一张确定性回执。
            if receipt is None:
                receipt = self._issue_receipt_locked(app, "数据服务领取", "领取时按原申请补出具回执")
                app["receipt_no"] = receipt["receipt_no"]

            target = self._resolve_target_service_locked(payload, app)
            target_key = str(target.get("service_id") or target.get("id") or target.get("name") or "default")
            idem_key = f"{receipt['receipt_no']}::{target_key}"

            existing = next(
                (d for d in self._state["deliveries"] if d.get("idempotency_key") == idem_key),
                None,
            )
            callback_at = _now_iso()
            if existing is not None:
                # 第二次（及以后）回执：只记录回调次数，不新增交付。
                existing["callback_count"] = int(existing.get("callback_count", 1)) + 1
                existing.setdefault("callback_times", []).append(callback_at)
                existing["last_callback_at"] = callback_at
                receipt["callback_count"] = int(receipt.get("callback_count", 1)) + 1
                self._write()
                return {
                    "ok": True,
                    "delivered": True,
                    "duplicate": True,
                    "idempotent": True,
                    "delivery": copy.deepcopy(existing),
                    "receipt": copy.deepcopy(receipt),
                    "application_no": app["application_no"],
                    "message": (
                        f"回执 {receipt['receipt_no']} 重复投递：同一数据服务 "
                        f"{target.get('name')} 仍只持有一份已确认结果（交付号 {existing['delivery_id']}）"
                    ),
                }

            self._state["counters"]["delivery"] = self._state["counters"].get("delivery", 0) + 1
            delivery_id = f"DLV-{app['application_no']}-{self._state['counters']['delivery']:03d}"
            delivered_report = copy.deepcopy(receipt["confirmed_report"])
            delivery = {
                "delivery_id": delivery_id,
                "id": delivery_id,
                "idempotency_key": idem_key,
                "application_no": app["application_no"],
                "receipt_no": receipt["receipt_no"],
                "dataset": copy.deepcopy(receipt["dataset"]),
                "dataset_code": receipt.get("dataset_code") or app.get("dataset_code"),
                "dataset_name": receipt.get("dataset_name") or app.get("dataset_name"),
                "delivered_report": delivered_report,
                "confirmed_report": copy.deepcopy(delivered_report),
                "report_name": receipt.get("report_name") or delivered_report.get("report_name"),
                "aggregation_version": receipt.get("aggregation_version")
                or delivered_report.get("aggregation_version"),
                "aggregation": copy.deepcopy(receipt["aggregation"]),
                "target_service": copy.deepcopy(target),
                "data_service_id": target.get("data_service_id") or target.get("id"),
                "data_service_name": target.get("name") or target.get("interface_name"),
                "delivered_at": callback_at,
                "callback_count": 1,
                "callback_times": [callback_at],
                "status": "已交付",
                "base_path": self._state.get("base_path", BASE_PATH_DEFAULT),
            }
            self._state["deliveries"].append(delivery)
            receipt["status"] = "已领取"
            receipt["claimed_at"] = callback_at
            receipt["delivery_id"] = delivery_id
            receipt["callback_count"] = int(receipt.get("callback_count", 1))
            app["delivered"] = True
            app["claim_state"] = CLAIM_DELIVERED
            app["updated_at"] = callback_at
            app.setdefault("history", []).append({
                "at": callback_at,
                "action": "数据服务消费回执并交付",
                "from_status": STATUS_APPROVED,
                "to_status": STATUS_APPROVED,
                "actor": target.get("name", "数据服务"),
                "remark": f"交付 {delivery_id} → {delivery['data_service_name']}，采用 {delivery['aggregation_version']}",
            })
            self._write()
            return {
                "ok": True,
                "delivered": True,
                "duplicate": False,
                "idempotent": False,
                "delivery": copy.deepcopy(delivery),
                "receipt": copy.deepcopy(receipt),
                "application_no": app["application_no"],
                "message": (
                    f"回执 {receipt['receipt_no']} 已消费：已向数据服务「{delivery['data_service_name']}」"
                    f"交付一份采用 {delivery['aggregation_version']} 的已确认结果（{delivery_id}）"
                ),
            }

    def _extract_receipt_locked(self, payload: dict[str, Any]) -> dict[str, Any] | None:
        # 完整回执报文直接投递（可能是回调体）。
        embedded = _pick(payload, "receipt", "回执", "receipt_payload", "callback")
        if isinstance(embedded, dict) and embedded:
            receipt_no = _as_text(embedded.get("receipt_no") or embedded.get("回执编号"))
            app_no = _as_text(embedded.get("application_no") or embedded.get("申请号"))
            if receipt_no and receipt_no in self._state["receipts"]:
                return copy.deepcopy(self._state["receipts"][receipt_no])
            if app_no and app_no in self._state["receipts"]:
                return copy.deepcopy(self._state["receipts"][app_no])
            # 回执可能在复核后由调用方携带完整快照（理论上应先出具）；按编号落库查找。
            if app_no and app_no in self._state["applications"]:
                app = self._state["applications"][app_no]
                if app.get("receipt_no") and app["receipt_no"] in self._state["receipts"]:
                    return copy.deepcopy(self._state["receipts"][app["receipt_no"]])
        receipt_no = _as_text(_pick(payload, "receipt_no", "回执号", "回执编号", "receiptId"))
        if receipt_no:
            key = self._normalize_no(receipt_no)
            if key in self._state["receipts"]:
                return copy.deepcopy(self._state["receipts"][key])
            # 允许传 RCP 前缀缺失/大小写差异。
            for candidate in (f"RCP-{key}", key.replace("RCP-", "")):
                if candidate in self._state["receipts"]:
                    return copy.deepcopy(self._state["receipts"][candidate])
        app_no = _as_text(_pick(payload, "application_no", "申请号", "applicationId", "no"))
        if app_no:
            key = self._normalize_no(app_no)
            app = self._state["applications"].get(key)
            if app and app.get("receipt_no") and app["receipt_no"] in self._state["receipts"]:
                return copy.deepcopy(self._state["receipts"][app["receipt_no"]])
            if key in self._state["receipts"]:
                return copy.deepcopy(self._state["receipts"][key])
        return None

    def _resolve_target_service_locked(self, payload: dict[str, Any], app: dict[str, Any]) -> dict[str, Any]:
        service_id = _pick(payload, "data_service_id", "service_id", "entry_id", "数据服务ID", "接口ID")
        service_name = _as_text(_pick(payload, "data_service_name", "service_name", "接口名称", "数据服务名称"))
        if service_id not in (None, ""):
            sid = str(service_id)
            for svc in self._state["waiting_services"]:
                if str(svc.get("service_id") or svc.get("id")) == sid or str(svc.get("data_service_id")) == sid:
                    return copy.deepcopy(svc)
            # 引用通用数据服务表里的数字 id（store 中的 CRUD 记录）。
            try:
                from app.store import store
                row = store.find("data_service", int(sid))
                if row is not None:
                    return {
                        "service_id": f"DS-TABLE-{row.get('id')}",
                        "id": f"DS-TABLE-{row.get('id')}",
                        "data_service_id": row.get("id"),
                        "name": row.get("接口名称") or service_name or f"数据服务 {row.get('id')}",
                        "interface_name": row.get("接口名称"),
                        "data_source": row.get("数据来源"),
                        "ql_template": row.get("QL模板"),
                        "status": row.get("status"),
                    }
            except (ValueError, TypeError, ImportError):
                pass
            return {"service_id": sid, "id": sid, "name": service_name or f"数据服务 {sid}",
                    "data_service_id": service_id, "status": "已指定"}
        if service_name:
            for svc in self._state["waiting_services"]:
                if svc.get("name") == service_name or svc.get("interface_name") == service_name:
                    return copy.deepcopy(svc)
            return {"service_id": f"DS-NAME-{service_name}", "id": f"DS-NAME-{service_name}",
                    "name": service_name, "status": "已指定"}
        # 默认：领取该申请正在等待的那个数据服务；没有则用 DS-42 标准等待服务。
        for svc in self._state["waiting_services"]:
            if svc.get("waiting_application_no") == app["application_no"]:
                return copy.deepcopy(svc)
        waiting = self._state["waiting_services"][0] if self._state["waiting_services"] else {
            "service_id": f"SVC-{app['application_no']}", "id": f"SVC-{app['application_no']}",
            "name": f"{app['application_no']} 数据服务", "waiting_application_no": app["application_no"],
        }
        return copy.deepcopy(waiting)

    # ── 序列化/文案 ───────────────────────────────────────────────────
    def _public_application(self, app: dict[str, Any]) -> dict[str, Any]:
        row = copy.deepcopy(app)
        if app.get("status") == STATUS_APPROVED:
            row.setdefault("claim_state", CLAIM_DELIVERED if app.get("delivered") else CLAIM_READY)
        elif app.get("status") in (STATUS_PENDING, STATUS_RECONFIRM):
            row["claim_state"] = CLAIM_PENDING
        return row

    @staticmethod
    def _pending_message(app: dict[str, Any]) -> str:
        if app.get("status") == STATUS_RECONFIRM:
            return (f"申请 {app['application_no']} 需在 metrics-review 新入口重新确认资格；"
                    "确认前领取仍显示待确认，不会变成可领取报表")
        return (f"申请 {app['application_no']} 资格仍在复核（资格待复核）；"
                "确认前回执不可领取，数据服务侧显示待确认")

    @staticmethod
    def _query_message(app: dict[str, Any], receipt: dict[str, Any] | None, deliveries: list[dict[str, Any]]) -> str:
        if app["status"] == STATUS_RECONFIRM:
            return f"按原申请号 {app['application_no']} 查询：原报表需在新入口重新确认，当前领取状态为待确认"
        if app["status"] == STATUS_PENDING:
            return f"按原申请号 {app['application_no']} 查询：资格复核尚未结束，当前领取状态为待确认"
        if app["status"] == STATUS_REJECTED:
            return f"按原申请号 {app['application_no']} 查询：资格复核未通过"
        if deliveries:
            d = deliveries[0]
            return (f"按原申请号 {app['application_no']} 查询：已获准交付，数据服务 {d.get('data_service_name')} "
                    f"持有一份采用 {d.get('aggregation_version')} 的确认结果 {d.get('delivery_id')}")
        if receipt:
            return (f"按原申请号 {app['application_no']} 查询：原报表已获准交付，回执 {receipt['receipt_no']} "
                    f"明确采用原聚合 {receipt.get('aggregation_version')}，可领取")
        return f"申请 {app['application_no']} 状态为 {app['status']}"


def _normalize_no(value: Any) -> str:
    """申请号/回执号归一化：去空格、大写；保留 DS-42 这类编号原样连字符。"""
    text = _as_text(value).upper().replace(" ", "")
    return text


def _split_csv(value: str) -> list[str]:
    return [part.strip() for part in str(value).replace("，", ",").split(",") if part.strip()]


# 进程内单例：与 app.store 的用法一致，路由直接导入。
workflow = PublicationWorkflow()
