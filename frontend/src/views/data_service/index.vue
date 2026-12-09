<template>
  <section class="page" data-module="data_service">
    <header class="page-head">
      <div>
        <h2>数据服务管理</h2>
        <p class="page-desc">管理面向应用层的数据查询服务接口，包括QL模板、参数定义和版本控制</p>
      </div>
      <div class="page-actions">
        <button class="btn primary" data-testid="open-create" type="button" @click="openCreate">登记服务接口</button>
        <button class="btn" data-testid="export" type="button" @click="exportRows">导出数据服务清单</button>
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
          <td :colspan="columns.length + 1" class="empty-state">暂无数据服务数据，可先登记服务接口</td>
        </tr>
      </tbody>
    </table>

    <div v-if="showCreate" class="modal-backdrop" data-testid="create-modal">
      <form class="modal" @submit.prevent="submitCreate">
        <h3>登记服务接口</h3>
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
      <span>共 {{ total }} 条数据服务记录</span>
      <span v-if="errorMessage" class="error-text">{{ errorMessage }}</span>
    </footer>

    <!-- ── metrics-review 迁移：回执查询 / 领取 / 幂等交付核对 ── -->
    <section class="workflow-panel" data-testid="rcp-panel">
      <header class="workflow-head">
        <div>
          <h3>报表发布回执消费与领取</h3>
          <p class="page-desc">
            数据服务的发布接口消费报表引擎回执：按原申请号（如 DS-42）复查数据集与已确认报表，
            同一回执重复投递只交付一份；待重新确认的申请在确认前始终显示待确认。
          </p>
        </div>
        <div class="page-actions">
          <button class="btn" data-testid="rcp-refresh" type="button" @click="refreshAll">刷新回执与交付</button>
        </div>
      </header>

      <form class="filter-bar" @submit.prevent="queryReceipt()">
        <label class="filter-item">
          <span>按原申请号查看</span>
          <input
            v-model="rcpQueryNo"
            data-testid="rcp-query-input"
            placeholder="例如 DS-42"
            @keyup.enter="queryReceipt()"
          />
        </label>
        <button class="btn primary" data-testid="rcp-query" type="submit">查询回执</button>
      </form>

      <p v-if="rcpMessage" class="workflow-message" :class="{ 'error-text': rcpMessageError }" data-testid="rcp-message">
        {{ rcpMessage }}
      </p>

      <div v-if="query" class="workflow-detail" data-testid="rcp-detail">
        <div class="detail-grid">
          <div class="detail-item">
            <span class="detail-label">原申请号</span>
            <strong data-testid="rcp-detail-no">{{ query.application_no || rcpQueryNo }}</strong>
          </div>
          <div class="detail-item">
            <span class="detail-label">回执上的数据集</span>
            <strong data-testid="rcp-detail-dataset">
              {{ query.application?.dataset_code || query.receipt?.dataset_code || query.delivery?.dataset_code || '—' }}
              ·
              {{ query.application?.dataset_name || query.receipt?.dataset_name || query.delivery?.dataset_name || '—' }}
            </strong>
          </div>
          <div class="detail-item">
            <span class="detail-label">已确认报表（不可被新临时报表替代）</span>
            <strong data-testid="rcp-detail-report">
              {{ query.receipt?.confirmed_report?.report_name
                || query.application?.report_name
                || query.delivery?.report_name || '—' }}
            </strong>
          </div>
          <div class="detail-item">
            <span class="detail-label">回执明确采用的聚合版本</span>
            <strong data-testid="rcp-detail-agg">
              {{ query.receipt?.aggregation_version
                || query.application?.original_aggregation?.aggregation_version
                || query.delivery?.aggregation_version || '—' }}
            </strong>
          </div>
          <div class="detail-item">
            <span class="detail-label">领取结论</span>
            <span class="badge" :class="claimBadgeClass" data-testid="rcp-status">{{ claimText }}</span>
          </div>
          <div class="detail-item">
            <span class="detail-label">回执编号</span>
            <strong data-testid="rcp-receipt">
              <template v-if="query.receipt">
                {{ query.receipt.receipt_no }} · {{ query.receipt.status }}
                <span v-if="query.receipt.callback_count && query.receipt.callback_count > 1" class="tag tag-dup">
                  已收到 {{ query.receipt.callback_count }} 次回执
                </span>
              </template>
              <span v-else>暂无回执（申请尚未获准）</span>
            </strong>
          </div>
        </div>

        <div class="detail-actions">
          <button
            class="btn primary"
            data-testid="rcp-claim"
            type="button"
            :disabled="rcpBusy"
            @click="claimReceipt(false)"
          >
            领取回执，交付到数据服务
          </button>
          <button
            class="btn"
            data-testid="rcp-redeliver"
            type="button"
            :disabled="rcpBusy"
            @click="claimReceipt(true)"
          >
            模拟同一回执再次投递
          </button>
        </div>

        <div v-if="query.delivery" class="delivery-card" data-testid="rcp-delivery">
          <h4>本次实际交付的已确认结果</h4>
          <dl class="detail-grid">
            <div class="detail-item">
              <dt class="detail-label">交付号</dt>
              <dd data-testid="rcp-delivery-id">{{ query.delivery.delivery_id }}</dd>
            </div>
            <div class="detail-item">
              <dt class="detail-label">接收数据服务</dt>
              <dd data-testid="rcp-delivery-service">{{ query.delivery.data_service_name }}</dd>
            </div>
            <div class="detail-item">
              <dt class="detail-label">交付报表</dt>
              <dd data-testid="rcp-delivery-report">{{ query.delivery.report_name }}</dd>
            </div>
            <div class="detail-item">
              <dt class="detail-label">采用聚合</dt>
              <dd data-testid="rcp-delivery-agg">{{ query.delivery.aggregation_version }}</dd>
            </div>
            <div class="detail-item">
              <dt class="detail-label">回执投递次数</dt>
              <dd data-testid="rcp-delivery-callbacks">{{ query.delivery.callback_count ?? 1 }}</dd>
            </div>
          </dl>
          <p v-if="lastConsume?.duplicate" class="ok-text" data-testid="rcp-duplicate-note">
            重复回执已幂等处理：仍只向同一数据服务交付一份结果（{{ lastConsume.delivery?.delivery_id }}）
          </p>
        </div>
      </div>

      <div class="waiting-list" data-testid="rcp-waiting">
        <h4>正在等待领取的数据服务</h4>
        <div
          v-for="svc in waitingServices"
          :key="String(svc.service_id ?? svc.id)"
          class="waiting-item"
          :data-testid="`waiting-service-${svc.service_id ?? svc.id}`"
        >
          <strong>{{ svc.name || svc.interface_name }}</strong>
          <span class="muted">来源：{{ svc.data_source }} · 等待申请：{{ svc.waiting_application_no || svc.claim_application_no }}</span>
        </div>
      </div>

      <table class="data-table workflow-table">
        <thead>
          <tr>
            <th>交付号</th>
            <th>原申请号</th>
            <th>回执号</th>
            <th>数据集</th>
            <th>实际交付报表</th>
            <th>原聚合版本</th>
            <th>接收数据服务</th>
            <th>回执次数</th>
            <th>交付时间</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="d in deliveries"
            :key="d.delivery_id"
            :data-testid="`dlv-row-${d.delivery_id}`"
            :data-application="d.application_no"
          >
            <td>{{ d.delivery_id }}</td>
            <td>{{ d.application_no }}</td>
            <td><code>{{ d.receipt_no }}</code></td>
            <td>{{ d.dataset_code || d.dataset?.code || '—' }}</td>
            <td>{{ d.report_name }}</td>
            <td><code>{{ d.aggregation_version }}</code></td>
            <td>{{ d.data_service_name }}</td>
            <td>{{ d.callback_count ?? 1 }}</td>
            <td>{{ d.delivered_at }}</td>
          </tr>
          <tr v-if="!deliveries.length">
            <td colspan="9" class="empty-state">尚无交付记录：已获准的回执领取后在此核对</td>
          </tr>
        </tbody>
      </table>
    </section>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import { request } from '@/api/client'
import {
  dataServiceReceiptApi,
  claimLabel,
  type ConsumeResult,
  type DataServiceQuery,
  type DeliveryRecord,
} from '@/api/publication'

type Row = Record<string, string | number | null>

const ENDPOINT = '/api/data_service'
const columns = ["接口名称", "数据来源", "QL模板", "参数定义", "缓存策略", "调用限频", "版本号"]
const actions = ["发布接口", "下线接口"]
const statuses = ["草稿", "测试中", "已发布", "已下线"]
const metricNames = ["接口总数", "已发布数", "下线数"]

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
    link.download = 'data_service.csv'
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
      throw new Error('数据服务动作未生效，请稍后重试')
    }
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '数据服务操作失败'
  }
}

async function reload() {
  errorMessage.value = ''
  const query = new URLSearchParams(filters.value as Record<string, string>).toString()
  try {
    const response = await request(`${ENDPOINT}?${query}`)
    if (!response.ok) {
      throw new Error('服务接口列表读取失败')
    }
    const payload = await response.json()
    rows.value = payload.items ?? []
    total.value = payload.total ?? rows.value.length
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '数据服务列表读取失败'
  }
}

// ── 回执领取工作流 ─────────────────────────────────────────────────────
const rcpQueryNo = ref('DS-42')
const query = ref<DataServiceQuery | null>(null)
const deliveries = ref<DeliveryRecord[]>([])
const waitingServices = ref<Array<Record<string, unknown>>>([])
const rcpMessage = ref('')
const rcpMessageError = ref(false)
const rcpBusy = ref(false)
const lastConsume = ref<ConsumeResult | null>(null)

const claimText = computed(() => claimLabel(query.value))
const claimBadgeClass = computed(() => {
  const text = claimText.value
  if (text === '已领取') return 'badge-ok'
  if (text === '可领取') return 'badge-ok'
  return 'badge-warn'
})

async function queryReceipt(no?: string) {
  const key = (no ?? rcpQueryNo.value).trim()
  if (!key) {
    rcpMessage.value = '请输入原申请号（例如 DS-42）'
    rcpMessageError.value = true
    return
  }
  rcpQueryNo.value = key
  try {
    query.value = await dataServiceReceiptApi.query(key)
    rcpMessageError.value = false
    rcpMessage.value = query.value.message || ''
  } catch (error) {
    rcpMessageError.value = true
    rcpMessage.value = error instanceof Error ? error.message : '回执查询失败'
  }
}

async function loadDeliveries() {
  try {
    const payload = await dataServiceReceiptApi.listDeliveries()
    deliveries.value = payload.items ?? []
  } catch {
    deliveries.value = []
  }
}

async function loadWaiting() {
  try {
    const response = await request('/api/data_service/waiting')
    const payload = await response.json()
    waitingServices.value = payload.items ?? []
  } catch {
    waitingServices.value = []
  }
}

async function refreshAll() {
  await Promise.all([queryReceipt(), loadDeliveries(), loadWaiting()])
}

async function claimReceipt(isRedelivery: boolean) {
  const key = (query.value?.application_no || rcpQueryNo.value).trim()
  if (!key) return
  rcpBusy.value = true
  rcpMessageError.value = false
  try {
    const result = await dataServiceReceiptApi.consume({ application_no: key })
    lastConsume.value = result
    rcpMessageError.value = result.ok === false
    if (isRedelivery && result.duplicate) {
      rcpMessage.value = `重复回执已幂等处理：${result.message ?? ''}`
    } else {
      rcpMessage.value = result.message || (result.ok ? '领取成功' : '暂不可领取')
    }
    await Promise.all([queryReceipt(key), loadDeliveries()])
  } catch (error) {
    rcpMessageError.value = true
    rcpMessage.value = error instanceof Error ? error.message : '回执消费失败'
  } finally {
    rcpBusy.value = false
  }
}

onMounted(() => {
  void reload()
  void refreshAll()
})
</script>
