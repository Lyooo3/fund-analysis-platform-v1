import axios from 'axios'

const api = axios.create({
  baseURL: 'http://localhost:8000/api',
  timeout: 60000, // 60 seconds timeout
})

export interface BankTemplate {
  id: number
  name: string
  mapping_rules: Record<string, string>
  created_at: string
}

export interface QASession {
  id: number
  title: string
  created_at: string
  messages: QAMessage[]
}

export interface QAMessage {
  id: number
  role: 'user' | 'ai' | 'system'
  content: string
  meta_info?: any
  created_at: string
}

export interface Report {
  id: number
  title: string
  task_id: number
  batch_id?: number
  target_account?: string
  status: 'pending' | 'generating' | 'success' | 'failed'
  progress: number
  stage?: string
  anomaly_json?: any
  report_markdown?: string
  report_html?: string
  pdf_path?: string
  error_msg?: string
  created_at: string
  updated_at?: string
}

export interface AuditLog {
  id: number
  action: string
  target_type: string
  target_id: string
  user_id: string
  details: any
  created_at: string
}

export const importApi = {
  getTemplates: () => api.get<BankTemplate[]>('/import/templates'),
  getBatches: () => api.get<any[]>('/import/batches'),
  createTemplate: (data: { name: string; template_json: any }) => 
    api.post<BankTemplate>('/import/templates', data),
    
  deleteBatch: (id: number) =>
    api.delete(`/import/batches/${id}`),

  deleteTemplate: (id: number) => 
    api.delete(`/import/templates/${id}`),

  // New v2 endpoints
  upload: (file: File) => {
    const formData = new FormData()
    formData.append('file', file)
    return api.post('/import/upload', formData)
  },
  getPreview: (batchId: number) => 
    api.get('/import/preview', { params: { batch_id: batchId } }),
  confirmMapping: (data: { batch_id: number; mapping_json: any }) =>
    api.post('/import/mapping/confirm', data),
  commit: (batchId: number) =>
    api.post('/import/commit', { batch_id: batchId }),
}

export const taskApi = {
    delete: (id: number) => api.delete(`/tasks/${id}`)
}

export const dataCenterApi = {
    getTransactions: (params: any) => api.get('/datacenter/transactions', { params })
}

export const reportApi = {
  generate: (data: { task_id: number; title: string }) => 
    api.post<Report>('/reports/generate', data),
    
  get: (id: number) => 
    api.get<Report>(`/reports/${id}`),
    
  list: (taskId: number) =>
    api.get<Report[]>(`/reports/task/${taskId}`),
    
  delete: (id: number) =>
    api.delete(`/reports/${id}`),
    
  downloadWordUrl: (id: number) => 
    `http://localhost:8000/api/reports/${id}/download/word`,
    
  previewUrl: (id: number) => 
    `http://localhost:8000/api/reports/${id}/preview`,
}

export const qaApi = {
  getContext: (params: { task_id: number, batch_id?: number }) =>
    api.get('/qa/context', { params }),
    
  getSessions: (scopeId: number) =>
    api.get('/qa/sessions', { params: { scope_id: scopeId } }),
    
  createSession: (data: { scope_id: number, title?: string }) =>
    api.post('/qa/sessions', data),
    
  getMessages: (sessionId: number) =>
    api.get(`/qa/sessions/${sessionId}/messages`),
    
  ask: (data: { scope_id: number, session_id: number, question: string, override_time_range?: string[] }) =>
    api.post('/qa/ask', data),
    
  getEvidenceTransactions: (ids: string) =>
    api.get('/qa/evidence/transactions', { params: { ids } })
}

export const auditApi = {
  getLogs: (skip = 0, limit = 50) => 
    api.get<AuditLog[]>('/audit/logs', { params: { skip, limit } }),
}

export default api
