"""接口出入参模型：列表分页、动作结果与各模块的明细结构。"""
from __future__ import annotations

from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class PageResult(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int = 1
    size: int = 20


class ActionResult(BaseModel):
    ok: bool
    message: str
    entry: dict[str, Any] | None = None


class EntryPayload(BaseModel):
    """登记或修改一条业务记录时提交的字段集合。"""

    values: dict[str, Any] = Field(default_factory=dict)
    remark: str | None = None


class ActionPayload(BaseModel):
    """状态动作使用独立契约，避免与登记的 values 载荷混用。"""

    action: str
    remark: str | None = None



class MetricFactoryEntry(BaseModel):
    """指标定义明细结构。"""

    field_0: str | None = None  # 指标编码
    field_1: str | None = None  # 指标名称
    field_2: str | None = None  # 业务口径
    field_3: str | None = None  # 聚合方式
    field_4: str | None = None  # 计算周期
    field_5: str | None = None  # 数据粒度
    field_6: str | None = None  # 来源数据集

class DatasetCatalogEntry(BaseModel):
    """数据集明细结构。"""

    field_0: str | None = None  # 数据集标识
    field_1: str | None = None  # 数据集名称
    field_2: str | None = None  # 所属主题
    field_3: str | None = None  # 分区键
    field_4: str | None = None  # 字段清单
    field_5: str | None = None  # 刷新频率
    field_6: str | None = None  # 数据owner

class AggregateEngineEntry(BaseModel):
    """聚合配置明细结构。"""

    field_0: str | None = None  # 配置名称
    field_1: str | None = None  # 源数据集
    field_2: str | None = None  # 聚合维度
    field_3: str | None = None  # 聚合指标
    field_4: str | None = None  # 过滤条件
    field_5: str | None = None  # 预计算窗口
    field_6: str | None = None  # 缓存策略

class SegmentBuilderEntry(BaseModel):
    """人群分群明细结构。"""

    field_0: str | None = None  # 分群编码
    field_1: str | None = None  # 分群名称
    field_2: str | None = None  # 筛选条件
    field_3: str | None = None  # 包含人数
    field_4: str | None = None  # 更新方式
    field_5: str | None = None  # 最近刷新
    field_6: str | None = None  # 基准日期

class CohortCompareEntry(BaseModel):
    """对比任务明细结构。"""

    field_0: str | None = None  # 对比名称
    field_1: str | None = None  # 分群A
    field_2: str | None = None  # 分群B
    field_3: str | None = None  # 对比指标集
    field_4: str | None = None  # 显著性阈值
    field_5: str | None = None  # 对比时段
    field_6: str | None = None  # 结果摘要

class ExperimentDesignEntry(BaseModel):
    """实验方案明细结构。"""

    field_0: str | None = None  # 方案名称
    field_1: str | None = None  # 实验假设
    field_2: str | None = None  # 对照组
    field_3: str | None = None  # 实验组
    field_4: str | None = None  # 核心指标
    field_5: str | None = None  # 护栏指标
    field_6: str | None = None  # 预期样本量

class ExperimentReportEntry(BaseModel):
    """实验报告明细结构。"""

    field_0: str | None = None  # 报告名称
    field_1: str | None = None  # 绑定方案
    field_2: str | None = None  # 实验周期
    field_3: str | None = None  # 置信水平
    field_4: str | None = None  # p值
    field_5: str | None = None  # 效应量
    field_6: str | None = None  # 结论

class AnomalyDetectEntry(BaseModel):
    """检测配置明细结构。"""

    field_0: str | None = None  # 配置名称
    field_1: str | None = None  # 监控指标
    field_2: str | None = None  # 检测算法
    field_3: str | None = None  # 敏感度
    field_4: str | None = None  # 历史窗口
    field_5: str | None = None  # 告警规则
    field_6: str | None = None  # 反馈标签

class DrillDownEntry(BaseModel):
    """下钻路径明细结构。"""

    field_0: str | None = None  # 路径名称
    field_1: str | None = None  # 根节点
    field_2: str | None = None  # 下钻维度
    field_3: str | None = None  # 层级深度
    field_4: str | None = None  # 展开规则
    field_5: str | None = None  # 过滤条件
    field_6: str | None = None  # 缓存快照

class RollingWindowEntry(BaseModel):
    """窗口配置明细结构。"""

    field_0: str | None = None  # 窗口名称
    field_1: str | None = None  # 窗口类型
    field_2: str | None = None  # 窗口大小
    field_3: str | None = None  # 滑动步长
    field_4: str | None = None  # 指标集合
    field_5: str | None = None  # 基准时间
    field_6: str | None = None  # 对齐方式

class DataServiceEntry(BaseModel):
    """服务接口明细结构。"""

    field_0: str | None = None  # 接口名称
    field_1: str | None = None  # 数据来源
    field_2: str | None = None  # QL模板
    field_3: str | None = None  # 参数定义
    field_4: str | None = None  # 缓存策略
    field_5: str | None = None  # 调用限频
    field_6: str | None = None  # 版本号

class TagSystemEntry(BaseModel):
    """标签定义明细结构。"""

    field_0: str | None = None  # 标签编码
    field_1: str | None = None  # 标签名称
    field_2: str | None = None  # 标签层级
    field_3: str | None = None  # 计算规则
    field_4: str | None = None  # 更新周期
    field_5: str | None = None  # 覆盖率
    field_6: str | None = None  # 数据来源

class QueryBuilderEntry(BaseModel):
    """查询模板明细结构。"""

    field_0: str | None = None  # 模板名称
    field_1: str | None = None  # 目标数据集
    field_2: str | None = None  # 查询条件
    field_3: str | None = None  # 返回字段
    field_4: str | None = None  # 排序规则
    field_5: str | None = None  # 结果上限
    field_6: str | None = None  # 缓存时长

class ReportEngineEntry(BaseModel):
    """报表配置明细结构。"""

    field_0: str | None = None  # 报表名称
    field_1: str | None = None  # 数据来源
    field_2: str | None = None  # 图表类型
    field_3: str | None = None  # 维度轴
    field_4: str | None = None  # 指标序列
    field_5: str | None = None  # 刷新策略
    field_6: str | None = None  # 订阅频道

class CacheMgrEntry(BaseModel):
    """缓存配置明细结构。"""

    field_0: str | None = None  # 缓存键
    field_1: str | None = None  # 数据范围
    field_2: str | None = None  # 过期策略
    field_3: str | None = None  # 失效触发
    field_4: str | None = None  # 预热规则
    field_5: str | None = None  # 占用空间
    field_6: str | None = None  # 命中率

class DataQualityEntry(BaseModel):
    """质量检查明细结构。"""

    field_0: str | None = None  # 检查名称
    field_1: str | None = None  # 目标数据集
    field_2: str | None = None  # 检查规则
    field_3: str | None = None  # 期望值
    field_4: str | None = None  # 实际值
    field_5: str | None = None  # 偏差率
    field_6: str | None = None  # 处理建议

class SchedulerEntry(BaseModel):
    """编排任务明细结构。"""

    field_0: str | None = None  # 任务名称
    field_1: str | None = None  # DAG流程
    field_2: str | None = None  # 触发条件
    field_3: str | None = None  # 上游依赖
    field_4: str | None = None  # 超时控制
    field_5: str | None = None  # 失败通知
    field_6: str | None = None  # 历史记录

class DataBackfillEntry(BaseModel):
    """回填任务明细结构。"""

    field_0: str | None = None  # 回填范围
    field_1: str | None = None  # 目标数据集
    field_2: str | None = None  # 回填时段
    field_3: str | None = None  # 回填策略
    field_4: str | None = None  # 覆盖模式
    field_5: str | None = None  # 进度百分比
    field_6: str | None = None  # 校验状态

class AuditLogEntry(BaseModel):
    """操作日志明细结构。"""

    field_0: str | None = None  # 操作时间
    field_1: str | None = None  # 操作人
    field_2: str | None = None  # 操作类型
    field_3: str | None = None  # 目标对象
    field_4: str | None = None  # 变更内容
    field_5: str | None = None  # 结果状态
    field_6: str | None = None  # 回滚标识

class InsightBoardEntry(BaseModel):
    """洞察卡片明细结构。"""

    field_0: str | None = None  # 卡片名称
    field_1: str | None = None  # 数据来源
    field_2: str | None = None  # 分析类型
    field_3: str | None = None  # 关键发现
    field_4: str | None = None  # 建议动作
    field_5: str | None = None  # 影响范围
    field_6: str | None = None  # 置信度
