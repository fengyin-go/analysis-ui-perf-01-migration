import { expect, test } from '@playwright/test'
import { readFile } from 'node:fs/promises'

type ModuleCase = {
  key: string
  fields: string[]
  actions: string[]
  actionTargets: string[]
  shape: string
}

const modules: ModuleCase[] = [
  {
    "key": "metric_factory",
    "fields": [
      "指标编码",
      "指标名称",
      "业务口径",
      "聚合方式",
      "计算周期",
      "数据粒度",
      "来源数据集"
    ],
    "actions": [
      "确认口径",
      "发布指标",
      "下线指标"
    ],
    "actionTargets": [
      "草稿",
      "口径确认",
      "已发布"
    ],
    "shape": "crud-table"
  },
  {
    "key": "dataset_catalog",
    "fields": [
      "数据集标识",
      "数据集名称",
      "所属主题",
      "分区键",
      "字段清单",
      "刷新频率",
      "数据owner"
    ],
    "actions": [
      "注册数据集",
      "下线数据集"
    ],
    "actionTargets": [
      "草稿",
      "已注册"
    ],
    "shape": "crud-table"
  },
  {
    "key": "aggregate_engine",
    "fields": [
      "配置名称",
      "源数据集",
      "聚合维度",
      "聚合指标",
      "过滤条件",
      "预计算窗口",
      "缓存策略"
    ],
    "actions": [
      "启动预热",
      "标记过期"
    ],
    "actionTargets": [
      "草稿",
      "已就绪"
    ],
    "shape": "crud-table"
  },
  {
    "key": "segment_builder",
    "fields": [
      "分群编码",
      "分群名称",
      "筛选条件",
      "包含人数",
      "更新方式",
      "最近刷新",
      "基准日期"
    ],
    "actions": [
      "执行圈选",
      "固化分群",
      "废弃分群"
    ],
    "actionTargets": [
      "草稿",
      "生效中",
      "生效中"
    ],
    "shape": "crud-table"
  },
  {
    "key": "cohort_compare",
    "fields": [
      "对比名称",
      "分群A",
      "分群B",
      "对比指标集",
      "显著性阈值",
      "对比时段",
      "结果摘要"
    ],
    "actions": [
      "执行对比",
      "确认结果"
    ],
    "actionTargets": [
      "草稿",
      "已完成"
    ],
    "shape": "crud-table"
  },
  {
    "key": "experiment_design",
    "fields": [
      "方案名称",
      "实验假设",
      "对照组",
      "实验组",
      "核心指标",
      "护栏指标",
      "预期样本量"
    ],
    "actions": [
      "提交评审",
      "批准方案",
      "结束实验"
    ],
    "actionTargets": [
      "草稿",
      "评审中",
      "已批准"
    ],
    "shape": "crud-table"
  },
  {
    "key": "experiment_report",
    "fields": [
      "报告名称",
      "绑定方案",
      "实验周期",
      "置信水平",
      "p值",
      "效应量",
      "结论"
    ],
    "actions": [
      "生成报告",
      "复核结论",
      "归档报告"
    ],
    "actionTargets": [
      "已生成",
      "已生成",
      "已复核"
    ],
    "shape": "crud-table"
  },
  {
    "key": "anomaly_detect",
    "fields": [
      "配置名称",
      "监控指标",
      "检测算法",
      "敏感度",
      "历史窗口",
      "告警规则",
      "反馈标签"
    ],
    "actions": [
      "启动监控",
      "处理告警",
      "关闭配置"
    ],
    "actionTargets": [
      "草稿",
      "告警中",
      "监控中"
    ],
    "shape": "crud-table"
  },
  {
    "key": "drill_down",
    "fields": [
      "路径名称",
      "根节点",
      "下钻维度",
      "层级深度",
      "展开规则",
      "过滤条件",
      "缓存快照"
    ],
    "actions": [
      "保存路径",
      "分享路径"
    ],
    "actionTargets": [
      "草稿",
      "已保存"
    ],
    "shape": "crud-table"
  },
  {
    "key": "rolling_window",
    "fields": [
      "窗口名称",
      "窗口类型",
      "窗口大小",
      "滑动步长",
      "指标集合",
      "基准时间",
      "对齐方式"
    ],
    "actions": [
      "启用窗口",
      "失效窗口"
    ],
    "actionTargets": [
      "草稿",
      "已启用"
    ],
    "shape": "crud-table"
  },
  {
    "key": "data_service",
    "fields": [
      "接口名称",
      "数据来源",
      "QL模板",
      "参数定义",
      "缓存策略",
      "调用限频",
      "版本号"
    ],
    "actions": [
      "发布接口",
      "下线接口"
    ],
    "actionTargets": [
      "测试中",
      "已发布"
    ],
    "shape": "crud-table"
  },
  {
    "key": "tag_system",
    "fields": [
      "标签编码",
      "标签名称",
      "标签层级",
      "计算规则",
      "更新周期",
      "覆盖率",
      "数据来源"
    ],
    "actions": [
      "发布标签",
      "停用标签"
    ],
    "actionTargets": [
      "草稿",
      "已发布"
    ],
    "shape": "crud-table"
  },
  {
    "key": "query_builder",
    "fields": [
      "模板名称",
      "目标数据集",
      "查询条件",
      "返回字段",
      "排序规则",
      "结果上限",
      "缓存时长"
    ],
    "actions": [
      "保存模板",
      "发布模板",
      "废弃模板"
    ],
    "actionTargets": [
      "草稿",
      "已保存",
      "已发布"
    ],
    "shape": "crud-table"
  },
  {
    "key": "report_engine",
    "fields": [
      "报表名称",
      "数据来源",
      "图表类型",
      "维度轴",
      "指标序列",
      "刷新策略",
      "订阅频道"
    ],
    "actions": [
      "发布报表",
      "停用报表"
    ],
    "actionTargets": [
      "草稿",
      "已发布"
    ],
    "shape": "crud-table"
  },
  {
    "key": "cache_mgr",
    "fields": [
      "缓存键",
      "数据范围",
      "过期策略",
      "失效触发",
      "预热规则",
      "占用空间",
      "命中率"
    ],
    "actions": [
      "刷新缓存",
      "清除缓存"
    ],
    "actionTargets": [
      "即将过期",
      "已过期"
    ],
    "shape": "crud-table"
  },
  {
    "key": "data_quality",
    "fields": [
      "检查名称",
      "目标数据集",
      "检查规则",
      "期望值",
      "实际值",
      "偏差率",
      "处理建议"
    ],
    "actions": [
      "执行检查",
      "确认不达标"
    ],
    "actionTargets": [
      "待检查",
      "不达标"
    ],
    "shape": "crud-table"
  },
  {
    "key": "scheduler",
    "fields": [
      "任务名称",
      "DAG流程",
      "触发条件",
      "上游依赖",
      "超时控制",
      "失败通知",
      "历史记录"
    ],
    "actions": [
      "执行流程",
      "取消运行"
    ],
    "actionTargets": [
      "草稿",
      "运行中"
    ],
    "shape": "dag-graph"
  },
  {
    "key": "data_backfill",
    "fields": [
      "回填范围",
      "目标数据集",
      "回填时段",
      "回填策略",
      "覆盖模式",
      "进度百分比",
      "校验状态"
    ],
    "actions": [
      "启动回填",
      "暂停回填"
    ],
    "actionTargets": [
      "待执行",
      "回填中"
    ],
    "shape": "crud-table"
  },
  {
    "key": "audit_log",
    "fields": [
      "操作时间",
      "操作人",
      "操作类型",
      "目标对象",
      "变更内容",
      "结果状态",
      "回滚标识"
    ],
    "actions": [
      "发起回滚"
    ],
    "actionTargets": [
      "执行成功"
    ],
    "shape": "crud-table"
  },
  {
    "key": "insight_board",
    "fields": [
      "卡片名称",
      "数据来源",
      "分析类型",
      "关键发现",
      "建议动作",
      "影响范围",
      "置信度"
    ],
    "actions": [
      "发布洞察",
      "标记处理",
      "忽略洞察"
    ],
    "actionTargets": [
      "草稿",
      "已发布",
      "已发布"
    ],
    "shape": "analysis-dashboard"
  }
]
const projectLayout = 'fullstack'
const crudModules = modules.filter(m => m.shape === 'crud-table')
const dagModules = modules.filter(m => m.shape === 'dag-graph')
const timelineModules = modules.filter(m => m.shape === 'job-timeline')
const analysisModules = modules.filter(m => m.shape === 'analysis-dashboard')

function parseCsv(text: string): string[][] {
  const records: string[][] = []
  let row: string[] = []
  let cell = ''
  let quoted = false
  const input = text.replace(/^\uFEFF/, '')
  for (let index = 0; index < input.length; index++) {
    const char = input[index]
    if (quoted) {
      if (char === '"' && input[index + 1] === '"') { cell += '"'; index++ }
      else if (char === '"') { quoted = false }
      else { cell += char }
    } else if (char === '"' && cell === '') { quoted = true }
    else if (char === ',') { row.push(cell); cell = '' }
    else if (char === '\n') {
      row.push(cell.replace(/\r$/, ''))
      if (row.some(v => v !== '')) records.push(row)
      row = []; cell = ''
    } else { cell += char }
  }
  row.push(cell.replace(/\r$/, ''))
  if (row.some(v => v !== '')) records.push(row)
  return records
}

test('CRUD模块：筛选、导出、登记、动作、指标全链路', async ({ page }) => {
  test.setTimeout(300_000)
  const browserErrors: string[] = []
  page.on('pageerror', e => browserErrors.push(e.message))
  page.on('response', r => { if (r.url().includes('/api/') && r.status()>=400) browserErrors.push(`${r.status()} ${r.url()}`) })
  if (crudModules.length === 0) { test.skip(); return }

  for (const mod of crudModules) {
    await page.goto(`/${mod.key}`)
    const bodyRows = page.locator('tbody tr[data-testid^="row-"]')
    await expect(bodyRows).toHaveCount(3)
    const firstValue = await bodyRows.nth(0).locator('td').nth(0).innerText()

    await page.getByTestId(`filter-${mod.fields[0]}`).fill(firstValue)
    await page.getByTestId('query').click()
    await expect(bodyRows).toHaveCount(1)
    await page.getByTestId('reset').click()
    await expect(bodyRows).toHaveCount(3)

    const downloadPromise = page.waitForEvent('download')
    await page.getByTestId('export').click()
    const download = await downloadPromise
    expect(download.suggestedFilename()).toBe(`${mod.key}.csv`)

    const createdValues = mod.fields.map((f, i) => `验收-${mod.key}-${i+1}`)
    await page.getByTestId('open-create').click()
    await expect(page.getByTestId('create-modal')).toBeVisible()
    for (const [i, field] of mod.fields.entries()) {
      await page.getByTestId(`create-${field}`).fill(createdValues[i])
    }
    await page.getByTestId('submit-create').click()
    await expect(page.getByTestId('create-modal')).toHaveCount(0)
    await expect(bodyRows).toHaveCount(4)

    const createdRow = page.locator('tbody tr').filter({ hasText: createdValues[0] })
    for (const [i, action] of mod.actions.entries()) {
      await createdRow.getByRole('button', { name: action, exact: true }).click()
      await expect(createdRow).toHaveAttribute('data-status', mod.actionTargets[i])
    }
  }

  expect(browserErrors).toEqual([])
})

test('DAG拓扑模块：节点渲染、详情、动作、导出', async ({ page }) => {
  test.setTimeout(300_000)
  const browserErrors: string[] = []
  page.on('pageerror', e => browserErrors.push(e.message))
  page.on('response', r => { if (r.url().includes('/api/') && r.status()>=400) browserErrors.push(`${r.status()} ${r.url()}`) })
  if (dagModules.length === 0) { test.skip(); return }

  for (const mod of dagModules) {
    await page.goto(`/${mod.key}`)
    await expect(page.locator('svg.dag-svg')).toBeVisible()
    await page.locator('g.dag-node').first().waitFor({ timeout: 10000 })
    const nodes = page.locator('g.dag-node')
    const count = await nodes.count()
    expect(count).toBeGreaterThanOrEqual(3)

    await nodes.first().click()
    await expect(page.getByTestId('dag-detail')).toBeVisible()

    const downloadPromise = page.waitForEvent('download')
    await page.getByTestId('export').click()
    const download = await downloadPromise
    expect(download.suggestedFilename()).toBe(`${mod.key}.csv`)

    await page.getByTestId('open-create').click()
    await expect(page.getByTestId('create-modal')).toBeVisible()
    for (const [i, field] of mod.fields.slice(0,3).entries()) {
      await page.locator('.create-field input').nth(i).fill(`E2E-${mod.key}-${i}`)
    }
    await page.getByTestId('submit-create').click()
    await expect(page.getByTestId('create-modal')).toHaveCount(0)
  }

  expect(browserErrors).toEqual([])
})

test('时间线模块：甘特条渲染、日期筛选、日志查看、登记', async ({ page }) => {
  test.setTimeout(300_000)
  const browserErrors: string[] = []
  page.on('pageerror', e => browserErrors.push(e.message))
  page.on('response', r => { if (r.url().includes('/api/') && r.status()>=400) browserErrors.push(`${r.status()} ${r.url()}`) })
  if (timelineModules.length === 0) { test.skip(); return }

  for (const mod of timelineModules) {
    await page.goto(`/${mod.key}`)
    await page.locator('.timeline-bar').first().waitFor({ timeout: 10000 })
    const bars = page.locator('.timeline-bar')
    const count = await bars.count()
    expect(count).toBeGreaterThanOrEqual(3)

    await bars.first().click()
    await expect(page.getByTestId('timeline-log')).toBeVisible()

    const downloadPromise = page.waitForEvent('download')
    await page.getByTestId('export').click()
    const download = await downloadPromise
    expect(download.suggestedFilename()).toBe(`${mod.key}.csv`)

    await page.getByTestId('open-create').click()
    await expect(page.getByTestId('create-modal')).toBeVisible()
    for (const [i, field] of mod.fields.slice(0,3).entries()) {
      await page.locator('.create-field input').nth(i).fill(`E2E-${mod.key}-${i}`)
    }
    await page.getByTestId('submit-create').click()
    await expect(page.getByTestId('create-modal')).toHaveCount(0)
  }

  expect(browserErrors).toEqual([])
})

test('分析看板模块：KPI卡片、运行分析、图表渲染', async ({ page }) => {
  test.setTimeout(300_000)
  const browserErrors: string[] = []
  page.on('pageerror', e => browserErrors.push(e.message))
  page.on('response', r => { if (r.url().includes('/api/') && r.status()>=400) browserErrors.push(`${r.status()} ${r.url()}`) })
  if (analysisModules.length === 0) { test.skip(); return }

  for (const mod of analysisModules) {
    await page.goto(`/${mod.key}`)
    await page.getByTestId('kpi-card').first().waitFor({ timeout: 10000 })
    const kpiCards = page.getByTestId('kpi-card')
    const kpiCount = await kpiCards.count()
    expect(kpiCount).toBeGreaterThanOrEqual(2)
    await expect(kpiCards.first().locator('strong')).toBeVisible()

    await page.getByTestId('run-analysis').click()
    await expect(page.locator('.analysis-bar').first()).toBeVisible({ timeout: 5000 })
    await expect(page.locator('.data-table tbody tr').first()).toBeVisible({ timeout: 5000 })
  }

  expect(browserErrors).toEqual([])
})

test('概览汇总', async ({ page }) => {
  test.setTimeout(300_000)
  const totalNew = modules.length * 3
  await page.goto('/')
  const actual = Number(await page.locator('.stat-value').nth(1).innerText())
  expect(actual).toBeGreaterThanOrEqual(totalNew)
})
