/**
 * 报表发布申请 / 回执 / 数据服务领取的前端契约封装。
 *
 * 接口同时挂在报表引擎（申请、复核、切换）与数据服务（回执查询、消费、领取）
 * 两个模块下；所有路径都是根相对的 /api，dev 走 Vite 代理，生产由
 * FastAPI 同站托管（/metrics-review 部署时 /api 仍由后端提供）。
 */
import { request } from './client'

export interface AggregationSnapshot {
  version?: string
  aggregation_version?: string
  config_id?: string
  config_name?: string
  source_dataset_code?: string
  dimensions?: string[] | string
  metrics?: string[] | string
  fingerprint?: string
  published_at?: string
  base_path?: string
  note?: string
}

export interface PublicationReport {
  report_id?: string
  report_name?: string
  chart_type?: string
  data_source?: string
  dimensions?: string
  metrics?: string
  aggregation_version?: string
  aggregation?: AggregationSnapshot | null
  pinned?: boolean
  [key: string]: unknown
}

export interface PublicationApplication {
  application_no: string
  application_id?: string
  dataset?: { code?: string; name?: string; dataset_code?: string; dataset_name?: string }
  dataset_code?: string
  dataset_name?: string
  report?: PublicationReport
  report_name?: string
  original_aggregation?: AggregationSnapshot | null
  aggregation?: AggregationSnapshot | null
  new_aggregation?: AggregationSnapshot | null
  status: string
  claim_state?: string
  submitted_via?: string
  source_base_path?: string
  submitted_at?: string
  updated_at?: string
  analyst?: string
  reviewer?: string
  review_remark?: string
  reviewed_at?: string | null
  receipt_no?: string | null
  delivered?: boolean
  history?: Array<{ at: string; action: string; from_status?: string | null; to_status?: string; actor?: string; remark?: string }>
}

export interface PublicationReceipt {
  receipt_no: string
  application_no: string
  dataset?: { code?: string; name?: string }
  dataset_code?: string
  dataset_name?: string
  confirmed_report?: PublicationReport
  report?: PublicationReport
  report_name?: string
  aggregation?: AggregationSnapshot
  aggregation_version?: string
  original_aggregation_version?: string
  issued_at?: string
  issued_by?: string
  status?: string
  delivery_id?: string
  callback_count?: number
}

export interface DeliveryRecord {
  delivery_id: string
  application_no: string
  receipt_no: string
  dataset?: { code?: string; name?: string }
  dataset_code?: string
  dataset_name?: string
  delivered_report?: PublicationReport
  report_name?: string
  aggregation_version?: string
  aggregation?: AggregationSnapshot
  data_service_id?: string | number
  data_service_name?: string
  delivered_at?: string
  callback_count?: number
  status?: string
  base_path?: string
}

export interface DataServiceQuery {
  ok: boolean
  found: boolean
  application_no?: string
  application?: PublicationApplication
  receipt?: PublicationReceipt | null
  deliveries?: DeliveryRecord[]
  delivery?: DeliveryRecord | null
  claim_state?: string
  claimable?: boolean
  message?: string
}

export interface ConsumeResult {
  ok: boolean
  delivered?: boolean
  duplicate?: boolean
  idempotent?: boolean
  code?: string
  message?: string
  application_no?: string
  status?: string
  claim_state?: string
  claimable?: boolean
  delivery?: DeliveryRecord
  receipt?: PublicationReceipt
  application?: PublicationApplication
}

async function parseJson<T>(response: Response): Promise<T> {
  const text = await response.text()
  if (!text) return {} as T
  return JSON.parse(text) as T
}

async function postJson<T>(path: string, body: Record<string, unknown>): Promise<T> {
  const response = await request(path, { method: 'POST', body: JSON.stringify(body) })
  return parseJson<T>(response)
}

export const reportPublicationApi = {
  async listApplications(): Promise<{ items: PublicationApplication[]; total: number }> {
    const response = await request('/api/report_engine/publications')
    return parseJson<{ items: PublicationApplication[]; total: number }>(response)
  },
  async createApplication(body: Record<string, string>): Promise<{
    ok: boolean
    created: boolean
    message: string
    application: PublicationApplication
  }> {
    return postJson('/api/report_engine/publications', body)
  },
  async review(applicationNo: string, body: Record<string, string>): Promise<{
    ok: boolean
    message: string
    application?: PublicationApplication
  }> {
    return postJson(`/api/report_engine/publications/${encodeURIComponent(applicationNo)}/review`, body)
  },
  async switchDeployment(body: Record<string, string>): Promise<{
    ok: boolean
    message: string
    base_path?: string
    new_aggregation?: AggregationSnapshot
    application?: PublicationApplication | null
  }> {
    return postJson('/api/report_engine/migration/switch', body)
  },
}

export const dataServiceReceiptApi = {
  async query(applicationNo: string): Promise<DataServiceQuery> {
    const response = await request(`/api/data_service/receipts/${encodeURIComponent(applicationNo)}`)
    if (response.status === 404) {
      return { ok: false, found: false, application_no: applicationNo, message: '未找到该申请号' }
    }
    return parseJson<DataServiceQuery>(response)
  },
  async consume(body: Record<string, unknown>): Promise<ConsumeResult> {
    return postJson('/api/data_service/receipts/consume', body)
  },
  async listDeliveries(): Promise<{ items: DeliveryRecord[]; total: number }> {
    const response = await request('/api/data_service/claims')
    return parseJson<{ items: DeliveryRecord[]; total: number }>(response)
  },
}

/** 状态文案 → 页面上的稳定中文徽标（验收按可见文本断言）。 */
export function claimLabel(query: DataServiceQuery | null): string {
  if (!query) return ''
  if (query.claim_state === '已领取' || query.delivery) return '已领取'
  if (query.claim_state === '可领取') return '可领取'
  if (query.application?.status === '待重新确认') return '待确认（需重新确认）'
  if (query.application?.status === '资格待复核') return '待确认（资格复核中）'
  return query.claim_state ?? query.application?.status ?? ''
}
