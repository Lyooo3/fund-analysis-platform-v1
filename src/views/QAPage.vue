<script setup lang="ts">
import { ref, onMounted, watch, nextTick, computed } from 'vue'
import { useRoute } from 'vue-router'
import { qaApi } from '../api'
import api from '../api'
import { ElMessage } from 'element-plus'
import { 
  Search, VideoPlay, User, Monitor, Download, View, RefreshRight,
  Plus, ChatDotRound, Timer, CircleCheck, InfoFilled, Histogram, DataAnalysis
} from '@element-plus/icons-vue'
import * as XLSX from 'xlsx'

const route = useRoute()

// --- 1. Knowledge Base Scope ---
const tasks = ref<any[]>([])
const selectedTaskId = ref<number | null>(null)
const scopeInfo = ref<any>(null)
const contextLoading = ref(false)

const loadTasks = async () => {
  try {
    const res = await api.get('/tasks/')
    tasks.value = res.data
    if (route.query.task_id) {
      selectedTaskId.value = Number(route.query.task_id)
    }
  } catch (e) {
    ElMessage.error('加载任务失败')
  }
}

const switchScope = async () => {
  if (!selectedTaskId.value) return
  contextLoading.value = true
  try {
    const res = await qaApi.getContext({ task_id: selectedTaskId.value })
    scopeInfo.value = res.data
    loadSessions()
  } catch (e) {
    ElMessage.error('加载问答范围失败')
  } finally {
    contextLoading.value = false
  }
}

watch(selectedTaskId, () => {
  switchScope()
})

// --- 2. Sessions ---
const sessions = ref<any[]>([])
const activeSessionId = ref<number | null>(null)
const messages = ref<any[]>([])
const chatLoading = ref(false)
const chatContainer = ref<HTMLElement | null>(null)

const loadSessions = async () => {
  if (!scopeInfo.value?.scope_id) return
  try {
    const res = await qaApi.getSessions(scopeInfo.value.scope_id)
    sessions.value = res.data
    if (sessions.value.length > 0) {
      activeSessionId.value = sessions.value[0].id
    } else {
      createNewSession()
    }
  } catch (e) {
    console.error(e)
  }
}

const createNewSession = async () => {
  if (!scopeInfo.value?.scope_id) return
  try {
    const res = await qaApi.createSession({ scope_id: scopeInfo.value.scope_id })
    sessions.value.unshift(res.data)
    activeSessionId.value = res.data.id
  } catch (e) {
    ElMessage.error('创建会话失败')
  }
}

const loadMessages = async () => {
  if (!activeSessionId.value) return
  chatLoading.value = true
  try {
    const res = await qaApi.getMessages(activeSessionId.value)
    messages.value = res.data
    scrollToBottom()
  } catch (e) {
    ElMessage.error('加载聊天记录失败')
  } finally {
    chatLoading.value = false
  }
}

watch(activeSessionId, () => {
  loadMessages()
})

const scrollToBottom = () => {
  nextTick(() => {
    if (chatContainer.value) {
      chatContainer.value.scrollTop = chatContainer.value.scrollHeight
    }
  })
}

// --- 3. Chat Logic ---
const qaInput = ref('')
const qaLoading = ref(false)

const askQuestion = async (predefinedQ?: string) => {
  const question = predefinedQ || qaInput.value
  if (!question.trim() || !scopeInfo.value?.scope_id || !activeSessionId.value) return
  
  if (!predefinedQ) qaInput.value = ''
  
  // Optimistic User Message
  messages.value.push({
    id: Date.now(),
    role: 'user',
    content: question,
    created_at: new Date().toISOString()
  })
  scrollToBottom()
  
  qaLoading.value = true
  try {
    const res = await qaApi.ask({
      scope_id: scopeInfo.value.scope_id,
      session_id: activeSessionId.value,
      question
    })
    
    // Refresh to get saved message
    loadMessages()
  } catch (e) {
    ElMessage.error('智能核查异常，请稍后重试')
  } finally {
    qaLoading.value = false
  }
}

const quickQuestions = [
  '统计前三大出账对手',
  '查询本月收款笔数和总额',
  '是否存在高频快进快出行为？',
  '分析余额波动异常的时间段'
]

// --- 4. Evidence ---
const detailsVisible = ref(false)
const detailsLoading = ref(false)
const detailsData = ref<any[]>([])

const showDetails = async (txIds: number[]) => {
  if (!txIds || txIds.length === 0) return
  detailsVisible.value = true
  detailsLoading.value = true
  try {
    const res = await qaApi.getEvidenceTransactions(txIds.join(','))
    detailsData.value = res.data
  } catch (e) {
    ElMessage.error('获取证据明细失败')
  } finally {
    detailsLoading.value = false
  }
}

const exportExcel = (table: any) => {
  const data = table.rows.map((row: any) => {
    const obj: any = {}
    table.columns.forEach((col: string, i: number) => {
      obj[col] = row[i]
    })
    return obj
  })
  const worksheet = XLSX.utils.json_to_sheet(data)
  const workbook = XLSX.utils.book_new()
  XLSX.utils.book_append_sheet(workbook, worksheet, "Sheet1")
  XLSX.writeFile(workbook, `${table.title}.xlsx`)
}

onMounted(() => {
  loadTasks()
})
</script>

<template>
  <div class="h-[calc(100vh-80px)] flex flex-col space-y-4">
    <!-- 1. Scope Control Bar -->
    <div class="bg-white p-4 rounded-lg shadow-sm border border-gray-100 flex items-center justify-between">
      <div class="flex items-center gap-4">
        <div class="flex items-center gap-2">
          <span class="text-sm font-bold text-gray-600">研判范围:</span>
          <el-select 
            v-model="selectedTaskId" 
            placeholder="请选择研判任务" 
            filterable 
            style="width: 280px"
          >
            <el-option v-for="t in tasks" :key="t.id" :label="t.name" :value="t.id" />
          </el-select>
        </div>
        
        <el-button :icon="RefreshRight" circle @click="switchScope" :loading="contextLoading" />
      </div>

      <div v-if="scopeInfo" class="flex items-center gap-4 text-xs">
        <div class="flex items-center gap-2 text-blue-600 bg-blue-50 px-3 py-1.5 rounded-full border border-blue-100">
          <el-icon><CircleCheck /></el-icon>
          已锁定: {{ scopeInfo.lock_info.account_count }} 个账号 | {{ scopeInfo.lock_info.batch_name }}
          <span v-if="scopeInfo.lock_info.has_report" class="ml-2 border-l pl-2 border-blue-200">
            <el-icon class="mr-1"><InfoFilled /></el-icon>含研判报告
          </span>
        </div>
      </div>
    </div>

    <!-- 2. Main Workspace -->
    <div class="flex-1 flex gap-4 overflow-hidden">
      <!-- Left: Session Sidebar -->
      <div class="w-64 bg-white rounded-lg shadow-sm border border-gray-100 flex flex-col overflow-hidden">
        <div class="p-4">
          <el-button type="primary" class="w-full" :icon="Plus" @click="createNewSession" :disabled="!scopeInfo">
            开启新核查
          </el-button>
        </div>
        <div class="flex-1 overflow-y-auto p-2 space-y-1">
          <div v-for="s in sessions" :key="s.id"
            class="p-3 rounded-lg cursor-pointer hover:bg-gray-50 transition-all group"
            :class="{'bg-blue-50 text-blue-700 font-bold border-l-4 border-blue-500': activeSessionId === s.id}"
            @click="activeSessionId = s.id"
          >
            <div class="flex items-center gap-2 mb-1">
              <el-icon><ChatDotRound /></el-icon>
              <span class="truncate text-sm">{{ s.title }}</span>
            </div>
            <div class="text-[10px] text-gray-400 flex items-center gap-1">
              <el-icon><Timer /></el-icon> {{ new Date(s.updated_at || s.created_at).toLocaleString([], {month: '2-digit', day: '2-digit', hour: '2-digit', minute:'2-digit'}) }}
            </div>
          </div>
        </div>
      </div>

      <!-- Right: Chat Window -->
      <div class="flex-1 bg-white rounded-lg shadow-sm border border-gray-100 flex flex-col overflow-hidden relative">
        <!-- Message Area -->
        <div ref="chatContainer" class="flex-1 overflow-y-auto p-6 space-y-8 bg-gray-50/30">
          <div v-if="!selectedTaskId" class="h-full flex flex-col items-center justify-center text-gray-400 space-y-4">
            <el-icon class="text-6xl"><Search /></el-icon>
            <p>请选择一个研判任务批次，系统将为您构建专属知识库</p>
          </div>
          
          <template v-else>
            <div v-for="msg in messages" :key="msg.id" class="flex flex-col" :class="msg.role === 'user' ? 'items-end' : 'items-start'">
              <div class="max-w-[90%] flex gap-3" :class="msg.role === 'user' ? 'flex-row-reverse' : 'flex-row'">
                <el-avatar :size="32" :icon="msg.role === 'user' ? User : Monitor" :class="msg.role === 'user' ? 'bg-blue-500' : 'bg-green-600'" />
                
                <div class="space-y-3">
                  <!-- User Message -->
                  <div v-if="msg.role === 'user'" class="p-4 bg-blue-600 text-white rounded-2xl rounded-tr-none shadow-sm leading-relaxed">
                    {{ msg.content }}
                  </div>

                  <!-- AI Card Message -->
                  <div v-else class="bg-white border rounded-2xl rounded-tl-none shadow-sm overflow-hidden flex flex-col max-w-2xl">
                    <!-- 1. Summary -->
                    <div class="p-4 text-gray-800 leading-relaxed border-b bg-white">
                      {{ msg.content }}
                    </div>

                    <!-- 2. Structured Data -->
                    <div v-if="msg.result_payload" class="p-4 bg-gray-50/50 space-y-4">
                      <!-- Tables -->
                      <div v-for="(table, idx) in msg.result_payload.tables" :key="idx" class="bg-white border rounded-lg p-2">
                        <div class="flex justify-between items-center mb-2 px-1">
                          <span class="text-xs font-bold text-gray-500">{{ table.title }}</span>
                          <el-button size="small" link :icon="Download" @click="exportExcel(table)">导出</el-button>
                        </div>
                        <el-table :data="table.rows.map((r: any) => {
                          const o: any = {}
                          table.columns.forEach((c: string, i: number) => o[c] = r[i])
                          return o
                        })" size="small" border stripe>
                          <el-table-column v-for="col in table.columns" :key="col" :prop="col" :label="col" />
                        </el-table>
                      </div>

                      <!-- Evidence Actions -->
                      <div class="flex gap-3">
                        <el-button v-if="msg.result_payload.evidence_tx_ids?.length" 
                          size="small" type="primary" plain :icon="View" 
                          @click="showDetails(msg.result_payload.evidence_tx_ids)"
                        >
                          穿透查看明细 ({{ msg.result_payload.evidence_tx_ids.length }}条)
                        </el-button>
                      </div>

                      <!-- Metric Scope Footer -->
                      <div class="text-[10px] text-gray-400 flex items-center gap-3 pt-2 border-t border-gray-100">
                        <span class="flex items-center gap-1"><Histogram class="w-3" /> 检索范围: {{ msg.result_payload.metric_scope.accounts?.length }}个账号</span>
                        <span class="flex items-center gap-1"><DataAnalysis class="w-3" /> 数据批次: {{ msg.result_payload.metric_scope.batch_id }}</span>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </template>

          <!-- AI Thinking -->
          <div v-if="qaLoading" class="flex gap-3">
            <el-avatar :size="32" :icon="Monitor" class="bg-green-600" />
            <div class="bg-white border p-4 rounded-2xl rounded-tl-none shadow-sm flex items-center gap-3 text-gray-500">
              <el-icon class="is-loading text-xl"><Loading /></el-icon>
              <span>正在从锁定范围内检索证据并生成核查结论...</span>
            </div>
          </div>
        </div>

        <!-- Input Box -->
        <div class="p-6 bg-white border-t space-y-4">
          <!-- Chips -->
          <div class="flex gap-2 overflow-x-auto no-scrollbar">
            <el-tag 
              v-for="q in quickQuestions" :key="q" 
              class="cursor-pointer hover:bg-blue-50 transition-colors" 
              round effect="plain"
              @click="askQuestion(q)"
            >
              {{ q }}
            </el-tag>
          </div>

          <div class="flex gap-3">
            <el-input 
              v-model="qaInput" 
              placeholder="请输入您的问题，例如：‘统计前三大出账对手’..." 
              size="large"
              @keyup.enter="askQuestion()"
              :disabled="qaLoading || !scopeInfo"
            >
              <template #prefix>
                <el-icon class="text-gray-400"><ChatDotRound /></el-icon>
              </template>
            </el-input>
            <el-button 
              type="primary" 
              size="large" 
              :icon="VideoPlay" 
              @click="askQuestion()"
              :loading="qaLoading"
              :disabled="!scopeInfo"
            >
              发送
            </el-button>
          </div>
        </div>
      </div>
    </div>

    <!-- Details Modal -->
    <el-dialog v-model="detailsVisible" title="核查证据流证明细" width="85%" destroy-on-close>
      <div v-loading="detailsLoading">
        <div class="flex justify-end mb-3">
           <el-button :icon="Download" @click="exportExcel({title: '证据明细', columns: ['时间', '方向', '金额', '对手', '摘要'], rows: detailsData.map(d => [d.trans_time, d.loan_flag, d.amount, d.opponent_name, d.summary])})">
             导出明细
           </el-button>
        </div>
        <el-table :data="detailsData" border stripe height="500">
          <el-table-column prop="trans_time" label="交易时间" width="180" />
          <el-table-column prop="loan_flag" label="方向" width="80">
            <template #default="scope">
              <el-tag :type="scope.row.loan_flag === 'IN' ? 'success' : 'danger'">
                {{ scope.row.loan_flag === 'IN' ? '入账' : '出账' }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="amount" label="金额" align="right">
            <template #default="scope">¥{{ scope.row.amount.toLocaleString() }}</template>
          </el-table-column>
          <el-table-column prop="opponent_account_no" label="对方账号" width="180" />
          <el-table-column prop="opponent_name" label="对方户名" />
          <el-table-column prop="summary" label="摘要" show-overflow-tooltip />
          <el-table-column prop="balance" label="余额" align="right">
            <template #default="scope">¥{{ scope.row.balance?.toLocaleString() }}</template>
          </el-table-column>
        </el-table>
      </div>
    </el-dialog>
  </div>
</template>

<style scoped>
.no-scrollbar::-webkit-scrollbar {
  display: none;
}
.no-scrollbar {
  -ms-overflow-style: none;
  scrollbar-width: none;
}
</style>
