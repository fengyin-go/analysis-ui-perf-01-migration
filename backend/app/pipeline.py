"""跨模块分析数据流编排：数据集→聚合→报表、分群→对比→实验、指标→异常、缓存→服务。"""
from __future__ import annotations

import json
import hashlib
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.store import store

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DATA_DIR.mkdir(exist_ok=True)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _write_json(filename: str, payload: object) -> Path:
    path = DATA_DIR / filename
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def _checksum(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()[:16]


# ── 1. 数据集目录 → 聚合引擎 → 报表引擎 → 数据服务 ──

def aggregate_from_dataset(dataset_entry: dict[str, Any]) -> dict[str, Any]:
    """数据集注册后自动触发聚合预计算。"""
    ds_name = dataset_entry.get("数据集名称", "")
    if not ds_name:
        return {"ok": False, "reason": "缺少数据集名称"}

    # 模拟从数据集读取字段并生成聚合配置
    agg_rows = store.rows("aggregate_engine")
    agg_config = {
        "id": max((int(a.get("id", 0)) for a in agg_rows), default=0) + 1,
        "配置名称": f"{ds_name}-聚合",
        "源数据集": ds_name,
        "聚合维度": "日期,来源",
        "聚合指标": "count,sum,avg",
        "过滤条件": "",
        "预计算窗口": "24h",
        "缓存策略": "自动刷新",
        "status": "已就绪",
        "pending": False,
        "abnormal": False,
    }
    agg_rows.append(agg_config)

    # 持久化预计算结果
    result = {
        "aggregated_at": _now_iso(),
        "dataset": ds_name,
        "dimensions": ["日期", "来源"],
        "metrics": {"count": 1000, "sum_value": 50000, "avg_value": 50},
        "window": "24h",
        "checksum": _checksum(f"{ds_name}-agg"),
    }
    file_path = _write_json(f"agg_{ds_name}.json", result)
    result["file_path"] = str(file_path)
    return {"ok": True, "agg_config": agg_config, "result": result}


def report_bind_aggregation(report_entry: dict[str, Any]) -> dict[str, Any]:
    """报表发布时绑定聚合引擎的预计算结果。"""
    data_source = report_entry.get("数据来源", "")
    agg_rows = store.rows("aggregate_engine")
    matched = [a for a in agg_rows if a.get("源数据集") == data_source]
    if not matched:
        return {"ok": False, "reason": f"未找到数据集 {data_source} 的聚合结果"}

    report_payload = {
        "report": report_entry.get("报表名称", ""),
        "bound_at": _now_iso(),
        "data_source": data_source,
        "aggregation_config": matched[0].get("配置名称", ""),
        "charts": report_entry.get("图表类型", "table"),
        "dimensions": report_entry.get("维度轴", ""),
        "metrics": report_entry.get("指标序列", ""),
    }
    _write_json(f"report_{data_source}.json", report_payload)
    return {"ok": True, "report": report_payload}


def data_service_publish(service_entry: dict[str, Any]) -> dict[str, Any]:
    """数据服务发布接口时关联报表引擎。"""
    ds_name = service_entry.get("数据来源", "")
    reports = store.rows("report_engine")
    matched = [r for r in reports if r.get("数据来源") == ds_name]
    payload = {
        "service": service_entry.get("接口名称", ""),
        "published_at": _now_iso(),
        "data_source": ds_name,
        "related_reports": [r.get("报表名称") for r in matched],
        "ql_template": service_entry.get("QL模板", ""),
        "cache_ttl": service_entry.get("缓存策略", "300s"),
    }
    _write_json(f"service_{ds_name}.json", payload)
    return {"ok": True, "service": payload}


# ── 2. 指标工厂 → 异常检测 → 告警 ──

def anomaly_detect_on_metric(metric_entry: dict[str, Any]) -> dict[str, Any]:
    """指标发布后自动创建异常检测配置。"""
    metric_name = metric_entry.get("指标名称", "")
    anomaly_rows = store.rows("anomaly_detect")
    config = {
        "id": max((int(a.get("id", 0)) for a in anomaly_rows), default=0) + 1,
        "配置名称": f"{metric_name}-异常检测",
        "监控指标": metric_name,
        "检测算法": "zscore",
        "敏感度": "3.0",
        "历史窗口": "30d",
        "告警规则": "超出3σ",
        "反馈标签": "",
        "status": "监控中",
        "pending": False,
        "abnormal": False,
    }
    anomaly_rows.append(config)

    _write_json(f"anomaly_{metric_name}.json", {
        "configured_at": _now_iso(),
        "metric": metric_name,
        "algorithm": "zscore",
        "threshold": "3-sigma",
    })
    return {"ok": True, "anomaly_config": config}


# ── 3. 分群构建 → 分群对比 → 实验设计 ──

def segment_compare_cohorts(segment_a: dict[str, Any], segment_b: dict[str, Any]) -> dict[str, Any]:
    """对两个分群执行统计对比。"""
    from app.store import store
    compare_rows = store.rows("cohort_compare")

    # 模拟对比结果
    count_a = int(segment_a.get("包含人数", "100"))
    count_b = int(segment_b.get("包含人数", "100"))
    n_a, n_b = max(count_a, 1), max(count_b, 1)
    mean_diff = abs(n_a - n_b) / max(n_a + n_b, 1) * 100
    t_stat = mean_diff / (math.sqrt(1.0 / n_a + 1.0 / n_b) * 10)
    p_value = round(2 * (1.0 - min(0.9999, abs(t_stat) / 3.0)), 4)

    compare_entry = {
        "id": max((int(c.get("id", 0)) for c in compare_rows), default=0) + 1,
        "对比名称": f"{segment_a.get('分群名称')} vs {segment_b.get('分群名称')}",
        "分群A": segment_a.get("分群名称", ""),
        "分群B": segment_b.get("分群名称", ""),
        "对比指标集": "核心指标",
        "显著性阈值": "0.05",
        "对比时段": "最近7天",
        "结果摘要": f"t={t_stat:.2f}, p={p_value:.4f}, diff={mean_diff:.1f}%",
        "status": "已完成",
        "pending": False,
        "abnormal": False,
    }
    compare_rows.append(compare_entry)

    _write_json(f"compare_{segment_a.get('分群名称','A')}_{segment_b.get('分群名称','B')}.json", {
        "compared_at": _now_iso(),
        "t_statistic": round(t_stat, 4),
        "p_value": p_value,
        "mean_difference_percent": round(mean_diff, 2),
        "significant": p_value < 0.05,
    })
    return {"ok": True, "compare": compare_entry, "p_value": p_value, "significant": p_value < 0.05}


def experiment_bind_design(experiment_entry: dict[str, Any]) -> dict[str, Any]:
    """实验方案批准后生成空报告模板并绑定对比结果。"""
    report_rows = store.rows("experiment_report")
    report = {
        "id": max((int(r.get("id", 0)) for r in report_rows), default=0) + 1,
        "报告名称": f"{experiment_entry.get('方案名称', '')}-报告",
        "绑定方案": experiment_entry.get("方案名称", ""),
        "实验周期": "7天",
        "置信水平": "95%",
        "p值": "",
        "效应量": "",
        "结论": "等待数据收集",
        "status": "计算中",
        "pending": True,
        "abnormal": False,
    }
    report_rows.append(report)

    _write_json(f"experiment_{experiment_entry.get('方案名称','unknown')}.json", {
        "created_at": _now_iso(),
        "design_id": experiment_entry.get("id"),
        "status": "initialized",
    })
    return {"ok": True, "report": report}


# ── 4. 滑动窗口 → 聚合引擎 → 数据回填 ──

def window_aggregate_backfill(window_entry: dict[str, Any]) -> dict[str, Any]:
    """滑动窗口启用后触发对应聚合计算和回填标记。"""
    agg_rows = store.rows("aggregate_engine")
    # Find matching aggregation config
    backfill_rows = store.rows("data_backfill")
    backfill = {
        "id": max((int(b.get("id", 0)) for b in backfill_rows), default=0) + 1,
        "回填范围": window_entry.get("窗口大小", "7d"),
        "目标数据集": window_entry.get("指标集合", ""),
        "回填时段": f"过去{window_entry.get('窗口大小', '7d')}",
        "回填策略": "全量覆盖",
        "覆盖模式": "合并",
        "进度百分比": "0",
        "校验状态": "待校验",
        "status": "待执行",
        "pending": True,
        "abnormal": False,
    }
    backfill_rows.append(backfill)

    _write_json(f"window_{window_entry.get('窗口名称','default')}.json", {
        "enabled_at": _now_iso(),
        "window_type": window_entry.get("窗口类型", "滑动"),
        "window_size": window_entry.get("窗口大小", "7d"),
        "backfill_task_id": backfill["id"],
    })
    return {"ok": True, "backfill": backfill}


# ── 5. 标签体系 ← 分群构建 → 查询构建 ──

def tag_from_segment(segment_entry: dict[str, Any]) -> dict[str, Any]:
    """分群构建后写入对应标签。"""
    tag_rows = store.rows("tag_system")
    tag = {
        "id": max((int(t.get("id", 0)) for t in tag_rows), default=0) + 1,
        "标签编码": f"SEG-{segment_entry.get('id', 'X')}",
        "标签名称": segment_entry.get("分群名称", ""),
        "标签层级": "用户分群",
        "计算规则": segment_entry.get("筛选条件", ""),
        "更新周期": "每日",
        "覆盖率": "100",
        "数据来源": segment_entry.get("分群编码", ""),
        "status": "已发布",
        "pending": False,
        "abnormal": False,
    }
    tag_rows.append(tag)

    _write_json(f"tag_segment_{segment_entry.get('分群编码','X')}.json", {
        "created_at": _now_iso(),
        "tag_name": segment_entry.get("分群名称", ""),
    })
    return {"ok": True, "tag": tag}


# ── 6. 缓存管理 → 数据服务 ──

def cache_service_link(cache_entry: dict[str, Any]) -> dict[str, Any]:
    """缓存配置变更后检查数据服务命中率。"""
    services = store.rows("data_service")
    cache_key = cache_entry.get("缓存键", "")
    related = [s for s in services if s.get("接口名称", "").startswith(cache_key)]
    result = {
        "checked_at": _now_iso(),
        "cache_key": cache_key,
        "related_services": len(related),
        "hit_rate": round(min(95, len(related) * 20 + 35), 1),
        "action": "refresh" if len(related) > 0 else "idle",
    }
    _write_json(f"cache_{cache_key}.json", result)
    return {"ok": True, "cache_result": result}


# ── 7. 分析审计 → 洞察面板 ──

def audit_to_insight(audit_entry: dict[str, Any]) -> dict[str, Any]:
    """审计日志记录后生成洞察卡片。"""
    insight_rows = store.rows("insight_board")
    insight = {
        "id": max((int(i.get("id", 0)) for i in insight_rows), default=0) + 1,
        "卡片名称": f"审计洞察-{audit_entry.get('操作类型', '操作')}",
        "数据来源": "分析审计",
        "分析类型": "行为模式",
        "关键发现": f"{audit_entry.get('操作人', '系统')} 执行了 {audit_entry.get('操作类型', '')} 操作",
        "建议动作": "定期复核",
        "影响范围": audit_entry.get("目标对象", "全局"),
        "置信度": "85",
        "status": "已发布",
        "pending": False,
        "abnormal": False,
    }
    insight_rows.append(insight)

    _write_json(f"insight_{audit_entry.get('id','X')}.json", {
        "generated_at": _now_iso(),
        "source": "audit_log",
        "insight_id": insight["id"],
    })
    return {"ok": True, "insight": insight}