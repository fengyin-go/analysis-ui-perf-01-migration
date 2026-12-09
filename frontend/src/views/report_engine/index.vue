<template>
  <section class="page" data-module="report_engine">
    <header class="page-head">
      <div>
        <h2>报表引擎管理</h2>
        <p class="page-desc">管理分析报表的图表配置、数据绑定和定时刷新策略</p>
      </div>
      <div class="page-actions">
        <button class="btn primary" data-testid="open-create" type="button" @click="openCreate">登记报表配置</button>
        <button class="btn" data-testid="export" type="button" @click="exportRows">导出报表引擎清单</button>
      </div>
    </header>

    <div class="stat-row">
      <article v-for="item in stats" :key="item.label" class="stat-card">
        <span class="stat-label">{{ item.label }}</span>
        <strong class="stat-value">{{ item.value }}</strong>
      </article>
    </div>

    <form class="filter-bar" @submit.prevent="reload">
      <label v-for="field in filterFields" :key="field" class="filter-item">
        <span>{{ field }}</span>
        <input v-model="filters[field]" :data-testid="`filter-${field}`" :placeholder="`按${field}检索`" />
      </label>
      <button class="btn" data-testid="query" type="submit">查询</button>
      <button class="btn ghost" data-testid="reset" type="button" @click="resetFilters">重置条件</button>
    </form>

    <table class="data-table">
      <thead>
        <tr>
          <th v-for="column in columns" :key="column">{{ column }}</th>
          <th>可执行动作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="String(row.id)" :data-testid="`row-${row.id}`" :data-status="String(row.status)">
          <td v-for="column in columns" :key="column">{{ row[column] ?? '—' }}</td>
          <td class="row-actions">
            <button
              v-for="action in actions"
              :key="action"
              class="link"
              type="button"
              :data-testid="`action-${row.id}-${action}`"
              @click="runAction(action, row)"
            >
              {{ action }}
            </button>
          </td>
        </tr>
        <tr v-if="!rows.length">
          <td :colspan="columns.length + 1" class="empty-state">暂无报表引擎数据，可先登记报表配置</td>
        </tr>
      </tbody>
    </table>

    <div v-if="showCreate" class="modal-backdrop" data-testid="create-modal">
      <form class="modal" @submit.prevent="submitCreate">
        <h3>登记报表配置</h3>
        <label v-for="field in columns" :key="field" class="create-field">
          <span>{{ field }}</span>
          <input v-model="createValues[field]" :data-testid="`create-${field}`" required />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="showCreate = false">取消</button>
          <button class="btn primary" data-testid="submit-create" type="submit" :disabled="creating">
            {{ creating ? '提交中…' : '确认登记' }}
          </button>
        </div>
      </form>
    </div>

    <footer class="page-foot">
      <span>共 {{ total }} 条报表引擎记录</span>
      <span v-if="errorMessage" class="error-text">{{ errorMessage }}</span>
    </footer>

    <!-- ── metrics-review 迁移：报表发布申请 / 资格复核 / 回执 ── -->
    <section class="workflow-panel" data-testid="pub-panel">
      <header class="workflow-head">
        <div>
          <h3>报表发布申请与资格复核</h3>
          <p class="page-desc">
            旧书签提交的发布沿用原申请号（如 DS-42）；切换到 /metrics-review 子目录后，
            同一申请可继续复核、出具回执，不会重复创建报表。
          </p>
        </div>
        <div class="page-actions">
          <button class="btn primary" data-testid="pub-open-create" type="button" @click="openPubCreate">
            提交发布申请
          </button>
          <button class="btn" data-testid="migration-switch" type="button" @click="openSwitch">
            切换子目录并发布新版聚合
          </button>
        </div>
      </header>

      <form class="filter-bar" @submit.prevent="searchApplication">
        <label class="filter-item">
          <span>按原申请号查询</span>
          <input
            v-model="pubQueryNo"
            data-testid="pub-query-input"
            placeholder="例如 DS-42"
            @keyup.enter="searchApplication"
          />
        </label>
        <button class="btn" data-testid="pub-query" type="submit">查询申请</button>
        <button class="btn ghost" data-testid="pub-refresh" type="button" @click="loadPublications(); queryApplication(selected?.application_no)">
          刷新
        </button>
      </form>

      <p v-if="pubMessage" class="workflow-message" data-testid="pub-message">{{ pubMessage }}</p>

      <table class="data-table workflow-table">
        <thead>
          <tr>
            <th>申请号</th>
            <th>数据集</th>
            <th>报表</th>
            <th>钉住的聚合版本</th>
            <th>资格状态</th>
            <th>提交时间</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="app in pubRows"
            :key="app.application_no"
            :data-testid="`pub-row-${app.application_no}`"
            :data-status="app.status"
            class="pub-row-clickable"
            @click="queryApplication(app.application_no)"
          >
            <td>{{ app.application_no }}</td>
            <td>{{ app.dataset_code || app.dataset?.code || '—' }}<span class="muted"> {{ app.dataset_name || app.dataset?.name || '' }}</span></td>
            <td>{{ app.report_name || app.report?.report_name || '—' }}</td>
            <td>
              <code>{{ app.original_aggregation?.aggregation_version || app.report?.aggregation_version || '—' }}</code>
              <span v-if="app.new_aggregation" class="tag tag-new">新版 {{ app.new_aggregation.aggregation_version }}</span>
            </td>
            <td><span class="badge" :class="statusClass(app.status)" data-testid="pub-row-status">{{ app.status }}</span></td>
            <td>{{ app.submitted_at || '—' }}</td>
          </tr>
          <tr v-if="!pubRows.length">
            <td colspan="6" class="empty-state">暂无发布申请</td>
          </tr>
        </tbody>
      </table>

      <div v-if="selected" class="workflow-detail" data-testid="pub-detail">
        <div class="detail-grid">
          <div class="detail-item">
            <span class="detail-label">原申请号</span>
            <strong data-testid="pub-detail-no">{{ selected.application_no }}</strong>
          </div>
          <div class="detail-item">
            <span class="detail-label">数据集（回执可复查）</span>
            <strong data-testid="pub-detail-dataset">
              {{ selected.dataset_code || selected.dataset?.code || '—' }} ·
              {{ selected.dataset_name || selected.dataset?.name || '—' }}
            </strong>
          </div>
          <div class="detail-item">
            <span class="detail-label">已提交报表</span>
            <strong data-testid="pub-detail-report">{{ selected.report_name || selected.report?.report_name || '—' }}</strong>
          </div>
          <div class="detail-item">
            <span class="detail-label">明确采用的原聚合</span>
            <strong data-testid="pub-detail-agg">
              {{ selected.original_aggregation?.aggregation_version || selected.report?.aggregation_version || '—' }}
              （{{ selected.original_aggregation?.config_name || selected.report?.data_source || '' }}）
            </strong>
          </div>
          <div class="detail-item">
            <span class="detail-label">当前资格状态</span>
            <span class="badge" :class="statusClass(selected.status)" data-testid="pub-status">{{ selected.status }}</span>
          </div>
          <div class="detail-item">
            <span class="detail-label">回执</span>
            <strong data-testid="pub-receipt">
              <template v-if="detailReceipt">
                {{ detailReceipt.receipt_no }} · {{ detailReceipt.status }} · 聚合 {{ detailReceipt.aggregation_version }}
              </template>
              <span v-else>尚未出具（资格确认后生成）</span>
            </strong>
          </div>
        </div>

        <div class="detail-actions">
          <button
            v-if="selected.status === '资格待复核'"
            class="btn primary"
            data-testid="pub-approve"
            type="button"
            :disabled="pubBusy"
            @click="runReview('确认资格')"
          >
            确认资格并出具回执
          </button>
          <button
            v-if="selected.status === '资格待复核'"
            class="btn"
            data-testid="pub-reconfirm-required"
            type="button"
            :disabled="pubBusy"
            @click="runReview('要求重新确认')"
          >
            标记需在新入口重新确认
          </button>
          <button
            v-if="selected.status === '待重新确认'"
            class="btn primary"
            data-testid="pub-reconfirm"
            type="button"
            :disabled="pubBusy"
            @click="runReview('新入口重新确认')"
          >
            在 metrics-review 新入口重新确认通过
          </button>
          <span v-if="selected.status === '已获准交付'" class="ok-text">
            原报表已获准交付，回执可由数据服务按 {{ selected.application_no }} 领取
          </span>
          <span v-if="selected.status === '复核未通过'" class="error-text">该申请复核未通过</span>
        </div>
      </div>
    </section>

    <!-- 提交发布申请弹窗 -->
    <div v-if="pubModalShow" class="modal-backdrop" data-testid="pub-create-modal">
      <form class="modal" @submit.prevent="submitPubCreate">
        <h3>提交报表发布申请</h3>
        <label class="create-field">
          <span>原申请号（同一编号重复提交不会新建）</span>
          <input v-model="pubForm.application_no" data-testid="pub-create-application_no" placeholder="例如 DS-42" required />
        </label>
        <label class="create-field">
          <span>数据集标识</span>
          <input v-model="pubForm.dataset_code" data-testid="pub-create-dataset_code" placeholder="例如 DS-42" required />
        </label>
        <label class="create-field">
          <span>数据集名称</span>
          <input v-model="pubForm.dataset_name" data-testid="pub-create-dataset_name" placeholder="例如 华东区经营分析数据集" />
        </label>
        <label class="create-field">
          <span>报表名称</span>
          <input v-model="pubForm.report_name" data-testid="pub-create-report_name" placeholder="例如 DS-42 经营日报（原聚合版）" required />
        </label>
        <label class="create-field">
          <span>图表类型</span>
          <input v-model="pubForm.chart_type" data-testid="pub-create-chart_type" placeholder="折线图" />
        </label>
        <label class="create-field">
          <span>钉住的聚合版本（留空使用原聚合）</span>
          <input v-model="pubForm.aggregation_version" data-testid="pub-create-aggregation_version" placeholder="例如 AGG-DS42-V1" />
        </label>
        <div class="page-actions">
          <button class="btn" data-testid="pub-create-cancel" type="button" @click="pubModalShow = false">取消</button>
          <button class="btn primary" data-testid="pub-submit-create" type="submit" :disabled="pubCreating">
            {{ pubCreating ? '提交中…' : '提交申请' }}
          </button>
        </div>
      </form>
    </div>

    <!-- 切换子目录 / 发布新版聚合弹窗 -->
    <div v-if="switchModalShow" class="modal-backdrop" data-testid="switch-modal">
      <form class="modal" @submit.prevent="submitSwitch">
        <h3>启用 metrics-review 子目录并发布新版聚合</h3>
        <label class="create-field">
          <span>子目录路径</span>
          <input v-model="switchForm.base_path" data-testid="switch-base-path" required />
        </label>
        <label class="create-field">
          <span>数据集标识</span>
          <input v-model="switchForm.dataset_code" data-testid="switch-dataset-code" required />
        </label>
        <label class="create-field">
          <span>新版聚合版本号</span>
          <input v-model="switchForm.aggregation_version" data-testid="switch-agg-version" required />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="switchModalShow = false">取消</button>
          <button class="btn primary" data-testid="switch-submit" type="submit" :disabled="switching">
            {{ switching ? '切换中…' : '执行切换并发布' }}
          </button>
        </div>
      </form>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import { request } from '@/api/client'
import {
  reportPublicationApi,
  type PublicationApplication,
  type PublicationReceipt,
} from '@/api/publication'

type Row = Record<string, string | number | null>

const ENDPOINT = '/api/report_engine'
const columns = ["报表名称", "数据来源", "图表类型", "维度轴", "指标序列", "刷新策略", "订阅频道"]
const actions = ["发布报表", "停用报表"]
const statuses = ["草稿", "已发布", "已停用", "刷新异常"]
const metricNames = ["报表总数", "已发布数", "异常数"]

const rows = ref<Row[]>([])
const total = ref(0)
const errorMessage = ref('')
const filters = ref<Record<string, string>>({})
const filterFields = columns.slice(0, 3)
const showCreate = ref(false)
const creating = ref(false)
const createValues = ref<Record<string, string>>({})
const stats = computed(() => [
  { label: metricNames[0], value: total.value },
  { label: metricNames[1], value: rows.value.filter((row) => row.status === statuses[1]).length },
  { label: metricNames[2], value: rows.value.filter((row) => row.status === statuses[statuses.length - 1]).length },
])

function resetFilters() {
  filters.value = {}
  void reload()
}

async function exportRows() {
  errorMessage.value = ''
  const query = new URLSearchParams(filters.value).toString()
  try {
    const response = await request(`${ENDPOINT}/export?${query}`)
    if (!response.ok) throw new Error('导出失败，请稍后重试')
    const url = URL.createObjectURL(await response.blob())
    const link = document.createElement('a')
    link.href = url
    link.download = 'report_engine.csv'
    link.click()
    URL.revokeObjectURL(url)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '导出失败'
  }
}

function openCreate() {
  createValues.value = Object.fromEntries(columns.map((field) => [field, '']))
  errorMessage.value = ''
  showCreate.value = true
}

async function submitCreate() {
  creating.value = true
  errorMessage.value = ''
  try {
    const response = await request(ENDPOINT, {
      method: 'POST', body: JSON.stringify(createValues.value),
    })
    const payload = await response.json()
    if (!response.ok || !payload.ok) throw new Error(payload.message || '登记失败')
    showCreate.value = false
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '登记失败'
  } finally {
    creating.value = false
  }
}

async function runAction(action: string, row: Row) {
  errorMessage.value = ''
  try {
    const response = await request(`${ENDPOINT}/${row.id}/actions`, {
      method: 'POST',
      body: JSON.stringify({ action }),
    })
    if (!response.ok) {
      throw new Error('报表引擎动作未生效，请稍后重试')
    }
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '报表引擎操作失败'
  }
}

async function reload() {
  errorMessage.value = ''
  const query = new URLSearchParams(filters.value as Record<string, string>).toString()
  try {
    const response = await request(`${ENDPOINT}?${query}`)
    if (!response.ok) {
      throw new Error('报表配置列表读取失败')
    }
    const payload = await response.json()
    rows.value = payload.items ?? []
    total.value = payload.total ?? rows.value.length
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '报表引擎列表读取失败'
  }
}

// ── 发布申请工作流 ──────────────────────────────────────────────────────
const pubRows = ref<PublicationApplication[]>([])
const pubQueryNo = ref('DS-42')
const selected = ref<PublicationApplication | null>(null)
const detailReceipt = ref<PublicationReceipt | null>(null)
const pubMessage = ref('')
const pubBusy = ref(false)
const pubModalShow = ref(false)
const pubCreating = ref(false)
const pubForm = ref<Record<string, string>>({
  application_no: '',
  dataset_code: 'DS-42',
  dataset_name: '华东区经营分析数据集',
  report_name: '',
  chart_type: '折线图',
  aggregation_version: '',
})
const switchModalShow = ref(false)
const switching = ref(false)
const switchForm = ref<Record<string, string>>({
  base_path: '/metrics-review',
  dataset_code: 'DS-42',
  aggregation_version: 'AGG-DS42-V2',
})

function statusClass(status: string): string {
  if (status === '已获准交付') return 'badge-ok'
  if (status === '待重新确认') return 'badge-warn'
  if (status === '资格待复核') return 'badge-pending'
  if (status === '复核未通过') return 'badge-danger'
  return 'badge-muted'
}

async function loadPublications() {
  try {
    const payload = await reportPublicationApi.listApplications()
    pubRows.value = payload.items ?? []
  } catch {
    pubRows.value = []
  }
}

async function queryApplication(no?: string) {
  const key = (no ?? pubQueryNo.value).trim()
  if (!key) {
    pubMessage.value = '请输入原申请号（例如 DS-42）'
    return
  }
  pubQueryNo.value = key
  try {
    const response = await request(`${ENDPOINT}/publications/${encodeURIComponent(key)}`)
    if (response.status === 404) {
      selected.value = null
      detailReceipt.value = null
      pubMessage.value = `未找到原申请编号 ${key}`
      return
    }
    const payload = await response.json()
    selected.value = (payload.application ?? null) as PublicationApplication | null
    detailReceipt.value = (payload.receipt ?? null) as PublicationReceipt | null
  } catch (error) {
    pubMessage.value = error instanceof Error ? error.message : '申请查询失败'
  }
}

/** 查询按钮：先清掉上一条动作反馈，再按输入框编号查询。 */
function searchApplication() {
  pubMessage.value = ''
  void queryApplication()
}

function openPubCreate() {
  pubForm.value = {
    application_no: '',
    dataset_code: 'DS-42',
    dataset_name: '华东区经营分析数据集',
    report_name: '',
    chart_type: '折线图',
    aggregation_version: '',
  }
  pubMessage.value = ''
  pubModalShow.value = true
}

async function submitPubCreate() {
  pubCreating.value = true
  pubMessage.value = ''
  try {
    const payload = await reportPublicationApi.createApplication({ ...pubForm.value })
    pubModalShow.value = false
    pubMessage.value = payload.message || '发布申请已提交'
    await loadPublications()
    selected.value = payload.application
    pubQueryNo.value = payload.application.application_no
    await queryApplication(payload.application.application_no)
  } catch (error) {
    pubMessage.value = error instanceof Error ? error.message : '发布申请提交失败'
  } finally {
    pubCreating.value = false
  }
}

async function runReview(action: string) {
  if (!selected.value) return
  pubBusy.value = true
  pubMessage.value = ''
  try {
    const payload = await reportPublicationApi.review(selected.value.application_no, { action })
    pubMessage.value = payload.message || '复核动作已完成'
    await loadPublications()
    await queryApplication(selected.value.application_no)
  } catch (error) {
    pubMessage.value = error instanceof Error ? error.message : '资格复核失败'
  } finally {
    pubBusy.value = false
  }
}

function openSwitch() {
  switchForm.value = {
    base_path: '/metrics-review',
    dataset_code: selected.value?.dataset_code || 'DS-42',
    aggregation_version: 'AGG-DS42-V2',
  }
  switchModalShow.value = true
}

async function submitSwitch() {
  switching.value = true
  pubMessage.value = ''
  try {
    const payload = await reportPublicationApi.switchDeployment({ ...switchForm.value })
    switchModalShow.value = false
    pubMessage.value = payload.message || '子目录切换与新版聚合发布完成'
    await loadPublications()
    if (selected.value) await queryApplication(selected.value.application_no)
  } catch (error) {
    pubMessage.value = error instanceof Error ? error.message : '切换失败'
  } finally {
    switching.value = false
  }
}

onMounted(() => {
  void reload()
  void loadPublications()
  void queryApplication('DS-42')
})
</script>
