<template>
  <div class="h-full flex flex-col bg-gray-50">
    <!-- Header -->
    <div class="bg-white border-b px-6 py-4 flex items-center justify-between flex-shrink-0">
      <div class="flex items-center">
        <el-button link @click="$router.push('/tasks')">
          <el-icon class="mr-1"><ArrowLeft /></el-icon> 返回列表
        </el-button>
        <el-divider direction="vertical" />
        <span class="font-bold text-lg text-gray-800">{{ task?.name || '加载中...' }}</span>
        <el-tag v-if="task" :type="getStatusType(task.status)" class="ml-3">{{ formatStatus(task.status) }}</el-tag>
      </div>
      <div>
         <span class="text-sm text-gray-500 mr-4" v-if="task">创建时间: {{ task.created_at }}</span>
      </div>
    </div>

    <!-- Main Content -->
    <div class="flex-1 flex overflow-hidden">
      <!-- Sidebar Stepper -->
      <div class="w-64 bg-white border-r p-6 flex-shrink-0 overflow-y-auto">
        <el-steps direction="vertical" :active="activeStep" finish-status="success">
          <el-step title="AI 解析" description="自动分析流水特征" @click.native="activeStep = 0" class="cursor-pointer" />
          <el-step title="报告生成" description="生成研判报告" @click.native="activeStep = 1" class="cursor-pointer" />
        </el-steps>
      </div>

      <!-- Right Content Area -->
      <div class="flex-1 p-6 overflow-auto">
        
        <!-- Step 1: AI Analysis -->
        <div v-if="activeStep === 0" class="h-full flex flex-col bg-white rounded shadow-sm p-4">
           <div class="flex justify-between mb-4">
               <div class="flex items-center gap-3">
                   <h3 class="font-bold text-lg">AI 解析结果</h3>
                   <el-tag v-if="task?.status === 'COMPLETED'" type="success" effect="plain" size="small">解析完成</el-tag>
                   <el-button v-if="task?.status === 'COMPLETED'" type="primary" size="small" @click="activeStep = 1">
                       去生成报告 <el-icon class="ml-1"><ArrowRight /></el-icon>
                   </el-button>
               </div>
               <div v-if="task?.status === 'COMPLETED'">
                   <span class="mr-4 text-gray-600">共找到 {{ totalResults }} 个符合特征的账号</span>
                   <el-button type="success" @click="exportResults">导出 Excel</el-button>
               </div>
           </div>

           <!-- Loading / Running State -->
           <div v-if="loading || (task && task.status === 'RUNNING')" class="flex-1 flex flex-col items-center justify-center">
               <el-icon class="is-loading text-4xl text-blue-500 mb-4"><Loading /></el-icon>
               <p class="text-gray-500">{{ task?.status === 'RUNNING' ? 'AI 解析文件中，请稍后...' : '加载中...' }}</p>
           </div>
           
           <!-- Failed State -->
           <div v-else-if="task && task.status === 'FAILED'" class="flex-1 flex flex-col items-center justify-center">
               <el-icon class="text-4xl text-red-500 mb-4"><CircleCloseFilled /></el-icon>
               <p class="text-gray-500">分析任务失败</p>
           </div>

           <!-- Results Table -->
           <div v-else class="flex-1 overflow-auto flex flex-col p-4 bg-gray-50">
                <div v-if="anomalies.length === 0" class="flex flex-col items-center justify-center h-64 text-gray-500">
                    <p>暂无异常发现</p>
                </div>
                
                <div v-else class="space-y-6">
                    <el-card v-for="item in anomalies" :key="item.key" shadow="hover" class="border-l-4" :class="item.count > 0 ? getBorderClass(item.items[0]?.severity) : 'border-l-gray-200'">
                        <template #header>
                            <div class="flex justify-between items-center">
                                <div class="flex items-center gap-2">
                                    <span class="font-bold text-lg" :class="{'text-gray-400': item.count === 0}">{{ item.name }}</span>
                                    <el-tag v-if="item.count > 0" effect="dark" :type="getSeverityType(item.items[0]?.severity)" size="small">
                                        {{ item.count }} 个异常行为
                                    </el-tag>
                                    <el-tag v-else type="info" size="small" effect="plain">未发现异常</el-tag>
                                </div>
                                <el-button v-if="item.count > 0" text type="primary" @click="toggleExpand(item.key)">
                                    {{ expandedKeys.includes(item.key) ? '收起' : '展开详情' }}
                                </el-button>
                            </div>
                        </template>
                        
                        <div v-show="expandedKeys.includes(item.key) && item.count > 0" class="space-y-6">
                            <!-- 1. 规则说明 -->
                            <div class="bg-blue-50 p-4 rounded-lg border border-blue-100">
                                <div class="text-sm font-bold text-blue-800 mb-2 flex items-center gap-2">
                                    <el-icon><InfoFilled /></el-icon> 判定规则 (Rule)
                                </div>
                                <p class="text-sm text-blue-700 leading-relaxed">{{ anomalyMeta[item.key].rule }}</p>
                            </div>

                            <!-- 2. 证据摘要 (显示第一条作为样本或汇总，若有多个涉及账号则每个账号都有各自证据) -->
                            <!-- 为了简洁，这里展示证据结构说明，具体数据在表格中展开或作为摘要展示 -->
                            <div class="bg-gray-50 p-4 rounded-lg border border-gray-200">
                                <div class="text-sm font-bold text-gray-800 mb-3 flex items-center gap-2">
                                    <el-icon><Histogram /></el-icon> 证据摘要 (Evidence Summary)
                                </div>
                                
                                <div v-if="item.items.length > 0" class="grid grid-cols-2 md:grid-cols-4 gap-4">
                                    <template v-if="Object.keys(getEvidenceSummary(item.key, item.items[0].evidence_detail)).length > 0">
                                        <template v-for="(val, label) in getEvidenceSummary(item.key, item.items[0].evidence_detail)" :key="label">
                                            <div class="bg-white p-3 rounded border shadow-sm">
                                                <div class="text-xs text-gray-500 mb-1">{{ label }}</div>
                                                <div class="text-sm font-bold" :class="label === '风险评估' ? 'text-red-600' : 'text-gray-800'">
                                                    {{ val }}
                                                </div>
                                            </div>
                                        </template>
                                    </template>
                                    <div v-else class="col-span-4 py-2 text-sm text-gray-400 italic">
                                        旧版本任务无结构化证据，请重新发起研判以获取详细摘要。
                                    </div>
                                </div>
                            </div>

                            <!-- 3. 涉及账号列表 -->
                            <div>
                                <div class="text-sm font-bold text-gray-800 mb-3 flex items-center gap-2">
                                    <el-icon><User /></el-icon> 涉及账号列表 (Account List)
                                </div>
                                <el-table :data="item.items" stripe style="width: 100%" size="small" border>
                                     <el-table-column prop="account_no" label="账号" width="180" sortable />
                                     <el-table-column label="风险评估" width="100">
                                         <template #default="scope">
                                             <el-tag :type="getSeverityType(scope.row.severity)" size="small">
                                                 {{ scope.row.severity === 'HIGH' ? '高风险' : scope.row.severity === 'MEDIUM' ? '中风险' : '低风险' }}
                                             </el-tag>
                                         </template>
                                     </el-table-column>
                                     <el-table-column prop="hit_count" label="命中次数" width="100" sortable align="center">
                                         <template #default="scope">
                                             出现 {{ scope.row.hit_count || 1 }} 次
                                         </template>
                                     </el-table-column>
                                     <el-table-column prop="tx_count" label="涉及交易" width="100" sortable align="center">
                                         <template #default="scope">
                                             {{ scope.row.tx_count || 0 }} 笔
                                         </template>
                                     </el-table-column>
                                     <el-table-column prop="total_amount" label="涉及总金额" width="150" sortable align="right">
                                         <template #default="scope">
                                             <span class="font-mono">{{ (scope.row.total_amount || 0).toLocaleString(undefined, {minimumFractionDigits: 2}) }}</span>
                                         </template>
                                     </el-table-column>
                                     <el-table-column prop="created_at" label="首次发现时间" width="160" sortable>
                                         <template #default="scope">
                                             {{ new Date(scope.row.created_at).toLocaleString() }}
                                         </template>
                                     </el-table-column>
                                 </el-table>
                            </div>
                        </div>
                    </el-card>
                </div>
           </div>
        </div>

        <!-- Step 2: Report Generation -->
        <div v-if="activeStep === 1" class="h-full flex flex-col gap-6">
            <div class="grid grid-cols-1 lg:grid-cols-3 gap-6 h-full overflow-hidden">
                <!-- Left: List and Generate -->
                <div class="lg:col-span-1 flex flex-col gap-6 overflow-auto pr-2">
                    <div class="bg-white p-6 rounded shadow-sm border">
                        <h3 class="font-bold text-lg mb-4">生成研判报告</h3>
                        <p class="text-sm text-gray-500 mb-4">基于 AI 解析结果，自动生成符合审计标准的结构化报告。</p>
                        <el-form :model="reportForm" label-position="top">
                            <el-form-item label="报告标题">
                                <el-input v-model="reportForm.title" placeholder="请输入报告标题" />
                            </el-form-item>
                            <el-button type="primary" class="w-full" @click="generateReport" :loading="generating">
                                {{ generating ? 'AI 正在写作中...' : '开始生成报告' }}
                            </el-button>
                        </el-form>
                    </div>

                    <div class="bg-white p-6 rounded shadow-sm border flex-1 flex flex-col overflow-hidden">
                        <div class="flex justify-between items-center mb-4">
                            <h3 class="font-bold text-lg">历史报告记录</h3>
                            <div class="flex gap-2">
                                <el-button v-if="!deleteMode" size="small" type="danger" plain @click="deleteMode = true" :disabled="reports.length === 0">
                                    管理
                                </el-button>
                                <template v-else>
                                    <el-button size="small" @click="cancelDelete">取消</el-button>
                                    <el-button size="small" type="danger" @click="confirmBatchDelete" :disabled="selectedDeleteIds.length === 0">
                                        删除 ({{ selectedDeleteIds.length }})
                                    </el-button>
                                </template>
                            </div>
                        </div>
                        <div v-if="reportsLoading" class="py-10 text-center">
                            <el-icon class="is-loading text-2xl text-blue-500"><Loading /></el-icon>
                        </div>
                        <div v-else-if="reports.length === 0" class="py-10 text-center text-gray-400 italic">
                            暂无报告记录
                        </div>
                        <div v-else class="space-y-3 overflow-auto pr-1">
                            <div v-for="r in reports" :key="r.id" 
                                class="p-3 border rounded hover:bg-blue-50 cursor-pointer transition-colors relative"
                                :class="{'border-blue-500 bg-blue-50': selectedReportId === r.id}"
                                @click="handleReportClick(r)"
                            >
                                <div v-if="deleteMode" class="absolute left-2 top-3 z-10" @click.stop>
                                    <el-checkbox v-model="selectedDeleteIds" :label="r.id"><span></span></el-checkbox>
                                </div>
                                <div :class="{'ml-6': deleteMode}">
                                    <div class="flex justify-between items-start mb-1">
                                        <span class="font-bold text-sm truncate flex-1 mr-2">{{ r.title }}</span>
                                        <el-tag :type="getReportStatusType(r.status)" size="small">{{ formatReportStatus(r.status) }}</el-tag>
                                    </div>
                                    <div v-if="r.status === 'generating' || r.status === 'pending'" class="mt-2 p-2 bg-blue-50/50 rounded border border-blue-100">
                                        <div class="flex justify-between text-[10px] font-medium text-blue-600 mb-1">
                                            <span class="flex items-center">
                                                <el-icon class="is-loading mr-1"><Loading /></el-icon>
                                                {{ formatStage(r.stage) }}...
                                            </span>
                                            <span>{{ r.progress }}%</span>
                                        </div>
                                        <el-progress :percentage="r.progress" :stroke-width="3" :show-text="false" status="success" />
                                    </div>
                                    <div class="text-xs text-gray-500 flex justify-between items-center mt-2">
                                        <span>{{ new Date(r.created_at).toLocaleString() }}</span>
                                        <div class="flex gap-2" v-if="r.status === 'success'">
                                            <el-link type="primary" :underline="false" @click.stop="downloadWord(r.id)">Word</el-link>
                                        </div>
                                    </div>
                                    <div v-if="r.status === 'failed'" class="mt-2 text-xs text-red-500 line-clamp-2" :title="r.error_msg">
                                        错误: {{ r.error_msg }}
                                    </div>
                                </div>
                            </div>
                        </div>
                    </div>
                </div>

                <!-- Right: Preview Area -->
                <div class="lg:col-span-2 bg-white rounded shadow-sm border flex flex-col overflow-hidden">
                    <div class="p-4 border-b flex justify-between items-center bg-gray-50">
                        <span class="font-bold">报告在线预览</span>
                        <div v-if="selectedReportId" class="flex gap-3">
                            <el-button size="small" @click="saveReport" :disabled="selectedReportStatus !== 'success'">保存报告</el-button>
                            <el-button type="success" size="small" @click="downloadWord(selectedReportId)" :disabled="selectedReportStatus !== 'success'">
                                下载 Word 报告
                            </el-button>
                        </div>
                    </div>
                    <div class="flex-1 overflow-auto bg-white p-4">
                        <div v-if="!selectedReportId" class="h-full flex flex-col items-center justify-center text-gray-400">
                            <el-icon class="text-5xl mb-4"><Document /></el-icon>
                            <p>从左侧选择一个报告以预览内容</p>
                        </div>
                        <div v-else-if="selectedReportStatus === 'pending' || selectedReportStatus === 'generating'" class="h-full flex flex-col items-center justify-center p-10">
                            <el-icon class="is-loading text-4xl text-blue-500 mb-4"><Loading /></el-icon>
                            <p class="text-blue-600 font-bold text-lg mb-2">AI 正在{{ formatStage(reports.find(r => r.id === selectedReportId)?.stage) }}...</p>
                            <div class="w-64">
                                <el-progress :percentage="reports.find(r => r.id === selectedReportId)?.progress || 0" />
                            </div>
                            <p class="text-sm text-gray-400 mt-4 text-center">
                                正在分析资金流向并生成专业研判报告，这通常需要 3-5 分钟。<br>
                                我们使用了 DeepSeek Reasoner 进行深度逻辑推理，请耐心等待。
                            </p>
                        </div>
                        <div v-else-if="selectedReportStatus === 'failed'" class="h-full flex flex-col items-center justify-center text-red-500 p-10 text-center">
                            <el-icon class="text-5xl mb-4"><CircleCloseFilled /></el-icon>
                            <p class="font-bold mb-2">报告生成失败</p>
                            <p class="text-sm border p-3 rounded bg-red-50 w-full max-w-md">{{ reports.find(x => x.id === selectedReportId)?.error_msg }}</p>
                            <el-button type="primary" class="mt-4" @click="generateReport">重试生成</el-button>
                        </div>
                        <div v-else class="h-full">
                            <iframe 
                                :src="reportApi.previewUrl(selectedReportId)" 
                                class="w-full h-full border-none"
                                title="Report Preview"
                            ></iframe>
                        </div>
                    </div>
                </div>
            </div>
        </div>

      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { 
  ArrowLeft, Loading, CircleCloseFilled, InfoFilled, Histogram, User, ArrowRight, Document
} from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import api, { reportApi } from '../api'

const route = useRoute()
const router = useRouter()
const taskId = Number(route.params.id)

const deleteMode = ref(false)
const selectedDeleteIds = ref<number[]>([])

const cancelDelete = () => {
    deleteMode.value = false
    selectedDeleteIds.value = []
}

const confirmBatchDelete = async () => {
    try {
        await ElMessageBox.confirm(
            `确定要删除选中的 ${selectedDeleteIds.value.length} 份报告吗？此操作不可撤销。`,
            '确认删除',
            {
                confirmButtonText: '确定',
                cancelButtonText: '取消',
                type: 'warning'
            }
        )
        
        for (const id of selectedDeleteIds.value) {
            await reportApi.delete(id)
        }
        
        ElMessage.success('报告已成功删除')
        cancelDelete()
        loadReports()
        if (selectedReportId.value && selectedDeleteIds.value.includes(selectedReportId.value)) {
            selectedReportId.value = null
        }
    } catch (e: any) {
        if (e !== 'cancel') {
            ElMessage.error('删除失败: ' + (e.response?.data?.detail || e.message))
        }
    }
}

const handleReportClick = (r: any) => {
    if (deleteMode.value) {
        const idx = selectedDeleteIds.value.indexOf(r.id)
        if (idx > -1) {
            selectedDeleteIds.value.splice(idx, 1)
        } else {
            selectedDeleteIds.value.push(r.id)
        }
    } else {
        selectReport(r)
    }
}

const anomalyMeta: Record<string, any> = {
    "risk_fast_in_out": {
        rule: "账户在 2 小时内发生入账后快速出账，出账金额占入账金额比例 ≥ 阈值。",
        labels: {
            "time_window": "时间窗口",
            "in_amount": "入账金额",
            "out_amount": "出账金额",
            "ratio": "出入比例",
            "total_hits": "命中次数"
        }
    },
    "risk_whole_in_scatter_out": {
        rule: "短时间内发生大额入账，随后向多个不同对手账户分散小额转出。",
        labels: {
            "time_window": "时间窗口",
            "max_in_amount": "单笔最大入账",
            "out_count": "出账笔数"
        }
    },
    "risk_scatter_in_whole_out": {
        rule: "多个不同对手小额入账后，资金集中大额转出至少数账户。",
        labels: {
            "in_amount_sum": "入账总额",
            "out_amount": "集中出账金额"
        }
    },
    "risk_allday_trading": {
        rule: "非正常时段（如 23:00-05:00）交易占比超过阈值。",
        labels: {
            "night_count": "夜间交易笔数",
            "total_count": "总笔数",
            "ratio": "夜间占比"
        }
    },
    "risk_test_tx": {
        rule: "在大额交易（≥ 10万）前，出现多笔小额测试性交易（≤ 1000）。",
        labels: {
            "test_count": "测试笔数",
            "big_amount": "后续大额金额"
        }
    },
    "risk_sleep_active": {
        rule: "长期处于低交易量或无交易状态的账户，当前周期交易量突然增长至历史平均的数倍。",
        labels: {
            "history_avg": "历史平均(月)",
            "current_vol": "当前交易量",
            "growth_ratio": "增长倍数"
        }
    },
    "risk_special_amount": {
        rule: "账户中出现大量相同金额、相同尾数或整数金额的异常交易。",
        labels: {
            "amount": "重复金额值",
            "count": "出现次数"
        }
    }
}

const getEvidenceSummary = (key: string, detail: any) => {
    if (!detail) return {}
    const meta = anomalyMeta[key]
    if (!meta) return detail
    
    const summary: any = {}
    Object.entries(meta.labels).forEach(([field, label]: [string, any]) => {
        let val = detail[field]
        if (val === undefined || val === null) val = '-'
        else if (field === 'ratio' || field === 'growth_ratio') val = (val * 100).toFixed(1) + '%'
        else if (typeof val === 'boolean') val = val ? '是' : '否'
        summary[label] = val
    })
    return summary
}

const viewRawTransactions = (row: any) => {
    // Implement viewing raw transactions (maybe open a dialog with table)
    ElMessage.info('查看原始流水功能开发中，关联流水ID: ' + (row.evidence_tx_ids?.join(',') || '无'))
}

const activeStep = ref(0)
const task = ref<any>(null)
const loading = ref(false)

// Analysis Results
const results = ref([])
const anomalies = ref<any[]>([])
const totalResults = computed(() => {
    // Sum of unique accounts across all anomalies
    const accounts = new Set()
    anomalies.value.forEach(cat => {
        cat.items.forEach((hit: any) => accounts.add(hit.account_no))
    })
    return accounts.size
})
const expandedKeys = ref<string[]>([])

// Reports
const reportForm = ref({ title: '' })
const generating = ref(false)
const reports = ref<any[]>([])
const reportsLoading = ref(false)
const selectedReportId = ref<number | null>(null)
const selectedReportStatus = computed(() => {
    if (!selectedReportId.value) return null
    // Must find in reports list to get latest status
    const r = reports.value.find(r => r.id === selectedReportId.value)
    return r ? r.status : null
})

const saveReport = () => {
    selectedReportId.value = null
    ElMessage.success('报告已保存至历史记录')
}

const downloadWord = (id: number) => {
    window.open(reportApi.downloadWordUrl(id))
}

const selectReport = (report: any) => {
    selectedReportId.value = report.id
    if (report.status === 'pending' || report.status === 'generating') {
        // Poll for status update
        pollReportStatus(report.id)
    }
}

const pollReportStatus = async (id: number) => {
    // Clear existing timer if any for this ID
    // Note: Simple implementation, multiple intervals might be okay as they update same ref
    const timer = setInterval(async () => {
        try {
            const res = await reportApi.get(id)
            const idx = reports.value.findIndex(r => r.id === id)
            if (idx > -1) {
                // Reactive update
                reports.value[idx] = res.data
                if (res.data.status === 'success' || res.data.status === 'failed') {
                    clearInterval(timer)
                }
            } else {
                clearInterval(timer)
            }
        } catch (e) {
            clearInterval(timer)
        }
    }, 3000)
}

const loadReports = async () => {
    reportsLoading.value = true
    try {
        const res = await reportApi.list(taskId)
        reports.value = res.data
    } catch (e) {
        console.error(e)
    } finally {
        reportsLoading.value = false
    }
}

const generateReport = async () => {
    if (!reportForm.value.title) {
        reportForm.value.title = `${task.value.name} - 研判报告`
    }
    generating.value = true
    try {
        const res = await reportApi.generate({
            task_id: taskId,
            title: reportForm.value.title
        })
        ElMessage.success('已发起报告生成任务')
        // Optimistically add to list if not there
        if (!reports.value.find(r => r.id === res.data.id)) {
            reports.value.unshift(res.data)
        }
        selectReport(res.data)
        reportForm.value.title = ''
    } catch (e: any) {
        ElMessage.error('报告生成失败: ' + (e.response?.data?.detail || e.message))
    } finally {
        generating.value = false
    }
}

const getReportStatusType = (status: string) => {
    switch (status) {
        case 'success': return 'success'
        case 'pending':
        case 'generating': return 'warning'
        case 'failed': return 'danger'
        default: return 'info'
    }
}

const formatReportStatus = (status: string) => {
    switch (status) {
        case 'pending': return '等待中'
        case 'generating': return '生成中'
        case 'success': return '已完成'
        case 'failed': return '失败'
        default: return status
    }
}

const formatStage = (stage: string) => {
    switch (stage) {
        case 'analyze': return '智能研判'
        case 'write': return '撰写报告'
        case 'render': return '渲染排版'
        default: return '准备中'
    }
}

onMounted(async () => {
    if (!taskId) {
        ElMessage.error('无效的任务ID')
        router.push('/tasks')
        return
    }
    await loadTaskDetail()
    if (task.value?.status === 'COMPLETED') {
        loadAnomalies()
    }
    loadReports()
})

const loadTaskDetail = async () => {
    try {
        const res = await api.get(`/tasks/${taskId}`)
        task.value = res.data
        if (res.data.status === 'COMPLETED' && activeStep.value === 0) {
             if (anomalies.value.length === 0) loadAnomalies()
        }
    } catch (e) {
        ElMessage.error('加载任务详情失败')
    }
}

const loadAnomalies = async () => {
    loading.value = true
    try {
        const res = await api.get(`/tasks/${taskId}/anomalies`)
        anomalies.value = res.data
        // Auto expand all that have counts
        expandedKeys.value = anomalies.value.filter((x: any) => x.count > 0).map((x: any) => x.key)
    } catch (e) {
        ElMessage.error('加载异常结果失败')
    } finally {
        loading.value = false
    }
}

const toggleExpand = (key: string) => {
    const idx = expandedKeys.value.indexOf(key)
    if (idx > -1) {
        expandedKeys.value.splice(idx, 1)
    } else {
        expandedKeys.value.push(key)
    }
}

const getBorderClass = (severity: string) => {
    switch (severity) {
        case 'HIGH': return 'border-l-red-500'
        case 'MEDIUM': return 'border-l-orange-400'
        case 'LOW': return 'border-l-blue-400'
        default: return 'border-l-gray-300'
    }
}

const getSeverityType = (severity: string) => {
    switch (severity) {
        case 'HIGH': return 'danger'
        case 'MEDIUM': return 'warning'
        case 'LOW': return 'info'
        default: return 'info'
    }
}

const exportResults = () => {
    window.open(`http://localhost:8000/api/tasks/${taskId}/export`)
}

const getStatusType = (status: string) => {
  switch (status) {
    case 'COMPLETED': return 'success'
    case 'RUNNING': return 'primary'
    case 'FAILED': return 'danger'
    default: return 'info'
  }
}

const formatStatus = (status: string) => {
    switch (status) {
        case 'PENDING': return '等待中'
        case 'RUNNING': return '进行中'
        case 'COMPLETED': return '已完成'
        case 'FAILED': return '失败'
        default: return status
    }
}
</script>

<style scoped>
/* Ensure el-steps text is visible */
:deep(.el-step__title) {
    font-size: 16px;
}
:deep(.el-step__description) {
    font-size: 12px;
}
</style>