<template>
  <div class="flex flex-col h-full bg-gray-50">
    <!-- Horizontal Stepper -->
    <div class="bg-white border-b px-12 py-6 mb-4 flex justify-center">
      <div class="flex items-center space-x-8 max-w-4xl w-full">
        <template v-for="(step, index) in steps" :key="index">
          <div 
            class="flex items-center gap-3 px-6 py-2 rounded-full transition-all duration-300"
            :class="currentStep === index + 1 ? 'bg-blue-600 text-white shadow-md transform scale-105' : 'text-gray-500 hover:bg-gray-100'"
          >
             <div 
               class="w-8 h-8 rounded-full flex items-center justify-center text-sm font-bold border-2"
               :class="currentStep === index + 1 ? 'bg-white text-blue-600 border-white' : 'border-gray-300'"
             >
               {{ index + 1 }}
             </div>
             <div class="flex flex-col">
               <span class="font-bold text-base">{{ step.title }}</span>
               <span class="text-xs opacity-80" v-if="currentStep === index + 1">{{ step.desc }}</span>
             </div>
          </div>
          <div v-if="index < steps.length - 1" class="flex-1 flex justify-center text-gray-300">
             <el-icon :size="20"><ArrowRight /></el-icon>
          </div>
        </template>
      </div>
    </div>

    <!-- Main Content -->
    <div class="flex-1 px-8 pb-8 overflow-auto flex justify-center">
      <div class="bg-white rounded-xl shadow-sm border border-gray-100 min-h-[600px] p-8 w-full lg:max-w-[90%] xl:max-w-[85%]">
        <h2 class="text-2xl font-bold text-gray-800 mb-6 border-b pb-4">{{ steps[currentStep - 1].title }}</h2>
        
        <!-- Step 1: Upload -->
        <div v-if="currentStep === 1">
          <el-form label-position="top" class="w-full">
            <el-form-item label="上传流水文件 (Excel)">
              <el-upload
                class="upload-demo w-full"
                drag
                action=""
                :http-request="handleUpload"
                :show-file-list="false"
                accept=".xlsx,.xls"
                :disabled="uploadStatus === 'uploading'"
              >
                <el-icon class="el-icon--upload"><upload-filled /></el-icon>
                <div class="el-upload__text">
                  将文件拖到此处，或 <em>点击上传</em>
                </div>
                <template #tip>
                  <div class="el-upload__tip text-center mt-4">
                    支持 .xlsx, .xls 格式的银行流水或支付账单文件，单文件大小不超过 50MB
                  </div>
                </template>
              </el-upload>
            </el-form-item>

            <div v-if="uploadStatus === 'uploading'" class="mt-4">
              <el-progress :percentage="uploadPercent" />
              <p class="text-sm text-gray-500 mt-2">正在上传并自动识别字段...</p>
            </div>
          </el-form>
        </div>

        <!-- Step 2: Validation Preview -->
        <div v-if="currentStep === 2">
          <!-- Stats Card -->
          <div class="grid grid-cols-4 gap-4 mb-6">
            <div class="bg-blue-50 p-4 rounded-lg border border-blue-100">
              <div class="text-sm text-blue-600 mb-1">总行数</div>
              <div class="text-2xl font-bold text-blue-800">{{ previewData?.batch.total_rows }}</div>
            </div>
            <div class="bg-green-50 p-4 rounded-lg border border-green-100">
              <div class="text-sm text-green-600 mb-1">有效行</div>
              <div class="text-2xl font-bold text-green-800">{{ previewData?.quality_report.tx_time_parse_rate * 100 }}%</div>
            </div>
            <div class="bg-red-50 p-4 rounded-lg border border-red-100">
              <div class="text-sm text-red-600 mb-1">错误明细</div>
              <div class="text-2xl font-bold text-red-800">{{ previewData?.quality_report.errors.length }}</div>
            </div>
            <div class="bg-orange-50 p-4 rounded-lg border border-orange-100">
              <div class="text-sm text-orange-600 mb-1">质量状态</div>
              <div class="flex items-center gap-2 mt-1">
                <el-tag :type="previewData?.quality_report.quality_status === 'passed' ? 'success' : 'danger'">
                  {{ previewData?.quality_report.quality_status === 'passed' ? '校验通过' : '校验失败' }}
                </el-tag>
              </div>
            </div>
          </div>

          <!-- Mapping Module -->
          <el-collapse v-model="activeCollapse" class="mb-6">
            <el-collapse-item name="mapping">
              <template #title>
                <div class="flex items-center gap-2 font-bold text-gray-700">
                  <el-icon><Setting /></el-icon>
                  字段识别与映射（系统已自动识别，请确认）
                </div>
              </template>
              <el-table :data="mappingTableData" border style="width: 100%" size="small">
                <el-table-column label="统一字段" width="180">
                  <template #default="scope">
                    <div class="font-medium text-blue-600">{{ canonicalFields[scope.row.field] }}</div>
                    <div class="text-xs text-gray-400">{{ scope.row.field }}</div>
                  </template>
                </el-table-column>
                <el-table-column label="Excel列名">
                  <template #default="scope">
                    <el-select 
                      v-model="scope.row.excel_col" 
                      placeholder="请选择Excel列" 
                      class="w-full"
                      @change="handleMappingChange"
                      size="small"
                      filterable
                    >
                      <el-option label="-- 未映射 --" :value="null" />
                      <el-option 
                        v-for="h in previewData?.excel_headers" 
                        :key="h" 
                        :label="h" 
                        :value="h" 
                      />
                    </el-select>
                  </template>
                </el-table-column>
                <el-table-column label="状态" width="100" align="center">
                  <template #default="scope">
                    <el-icon v-if="scope.row.status === 'ok'" color="#67C23A"><CircleCheckFilled /></el-icon>
                    <el-icon v-else-if="scope.row.status === 'warning'" color="#E6A23C"><WarningFilled /></el-icon>
                    <el-icon v-else color="#F56C6C"><CircleCloseFilled /></el-icon>
                  </template>
                </el-table-column>
              </el-table>
              <div class="mt-2 flex justify-end">
                <el-button type="primary" size="small" :loading="revalidating" @click="confirmMapping">
                  重新校验
                </el-button>
              </div>
            </el-collapse-item>
          </el-collapse>

          <!-- Sample Preview Module -->
          <div class="mb-6 bg-gray-50 p-4 rounded-lg border">
            <div class="flex items-center gap-2 mb-3 font-bold text-gray-700">
              <el-icon><View /></el-icon> 抽样对照预览 (标准化后的数据)
            </div>
            <el-table :data="previewData?.preview_samples" border style="width: 100%" height="300" size="small">
              <el-table-column label="交易时间" width="180">
                 <template #default="scope">
                   <div class="text-blue-600 font-medium">{{ scope.row.standardized.tx_time }}</div>
                   <div class="text-xs text-gray-400">原: {{ scope.row.raw[previewData?.mapping.mapping_json.tx_time] }}</div>
                 </template>
              </el-table-column>
              <el-table-column label="金额" width="120">
                 <template #default="scope">
                   <div class="text-blue-600 font-medium">{{ scope.row.standardized.amount }}</div>
                   <div class="text-xs text-gray-400">原: {{ scope.row.raw[previewData?.mapping.mapping_json.amount] }}</div>
                 </template>
              </el-table-column>
              <el-table-column label="方向" width="80">
                 <template #default="scope">
                   <el-tag :type="scope.row.standardized.direction === 'IN' ? 'success' : 'warning'" size="small">
                     {{ scope.row.standardized.direction }}
                   </el-tag>
                   <div class="text-xs text-gray-400">原: {{ scope.row.raw[previewData?.mapping.mapping_json.direction] }}</div>
                 </template>
              </el-table-column>
              <el-table-column label="本方户名" width="120">
                 <template #default="scope">
                   <div class="truncate">{{ scope.row.standardized.account_name || '-' }}</div>
                   <div class="text-xs text-gray-400">原: {{ scope.row.raw[previewData?.mapping.mapping_json.account_name] }}</div>
                 </template>
              </el-table-column>
              <el-table-column label="对方名称">
                 <template #default="scope">
                   <div class="truncate">{{ scope.row.standardized.counterparty_name || '-' }}</div>
                   <div class="text-xs text-gray-400">原: {{ scope.row.raw[previewData?.mapping.mapping_json.counterparty_name] }}</div>
                 </template>
              </el-table-column>
              <el-table-column label="摘要">
                 <template #default="scope">
                   <div class="truncate text-xs">{{ scope.row.standardized.summary || '-' }}</div>
                 </template>
              </el-table-column>
            </el-table>
          </div>

          <el-tabs v-model="activeTab">
            <el-tab-pane label="错误明细" name="errors">
              <el-table :data="previewData?.quality_report.errors" style="width: 100%" height="300">
                <el-table-column prop="row" label="行号" width="80" />
                <el-table-column prop="reason" label="错误信息" />
                <el-table-column label="原始数据">
                   <template #default="scope">
                     <pre class="text-xs max-h-20 overflow-auto">{{ JSON.stringify(scope.row.raw_row, null, 2) }}</pre>
                   </template>
                </el-table-column>
              </el-table>
              <div v-if="previewData?.quality_report.errors.length === 0" class="py-8 text-center text-gray-400">
                暂无错误数据
              </div>
            </el-tab-pane>
            <el-tab-pane label="有效数据预览 (标准化)" name="valid">
               <el-table :data="previewData?.preview_samples" style="width: 100%" height="300">
                <el-table-column prop="standardized.tx_time" label="交易时间" width="180" />
                <el-table-column prop="standardized.amount" label="金额" />
                <el-table-column prop="standardized.direction" label="借贷" />
                <el-table-column prop="standardized.counterparty_name" label="对手户名" />
                <el-table-column prop="standardized.summary" label="摘要" />
              </el-table>
            </el-tab-pane>
          </el-tabs>

          <div class="mt-6 flex flex-col items-end gap-4">
            <div v-if="previewData?.quality_report.quality_status !== 'passed'" class="text-red-500 text-sm bg-red-50 px-4 py-2 rounded border border-red-100">
              <el-icon class="mr-1"><Warning /></el-icon> 无法入库：{{ previewData?.quality_report.errors_summary }}
            </div>
            <div class="flex gap-4">
              <el-button @click="resetFlow">重新上传</el-button>
              <el-button 
                type="primary" 
                @click="handleCommit" 
                :loading="committing"
                :disabled="previewData?.quality_report.quality_status !== 'passed'"
              >
                确认入库
              </el-button>
            </div>
          </div>
        </div>

        <!-- Step 3: Result -->
        <div v-if="currentStep === 3" class="text-center py-12">
           <el-result
            icon="success"
            title="入库成功"
          >
            <template #sub-title>
              <div class="flex flex-col gap-2">
                <p>成功导入 {{ resultData?.success_count }} 条有效数据</p>
                <p v-if="resultData?.fail_count > 0" class="text-red-500">跳过 {{ resultData?.fail_count }} 条重复或错误数据</p>
                <p class="text-xs text-gray-400 mt-2">映射来源：{{ mappingSourceMap[resultData?.mapping_source] }}</p>
              </div>
            </template>
            <template #extra>
              <el-button type="primary" @click="resetFlow">继续导入</el-button>
              <el-button @click="$router.push('/data')">查看数据</el-button>
            </template>
          </el-result>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed } from 'vue'
import { 
  UploadFilled, ArrowRight, Setting, View, 
  CircleCheckFilled, WarningFilled, CircleCloseFilled, Warning 
} from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import { importApi } from '../api'

const steps = [
  { title: '上传流水数据', desc: '自动识别字段格式' },
  { title: '校验预览', desc: '确认映射与数据质量' },
  { title: '确认入库', desc: '完成标准化入库' },
]

const canonicalFields: Record<string, string> = {
    "tx_time": "交易时间",
    "amount": "金额",
    "direction": "方向",
    "account_id": "本方账号",
    "account_name": "本方户名",
    "counterparty_id": "对方账号",
    "counterparty_name": "对方户名",
    "summary": "摘要",
    "balance": "余额",
    "channel": "渠道",
    "currency": "币种"
}

const mappingSourceMap: Record<string, string> = {
  "history_hit": "历史模板匹配",
  "auto_infer": "系统自动推断",
  "manual_adjusted": "人工调整映射"
}

const currentStep = ref(1)
const batchId = ref<number | null>(null)
const uploadStatus = ref('')
const uploadPercent = ref(0)
const previewData = ref<any>(null)
const resultData = ref<any>(null)
const activeCollapse = ref(['mapping'])
const activeTab = ref('errors')
const revalidating = ref(false)
const committing = ref(false)

const mappingTableData = computed(() => {
  if (!previewData.value) return []
  const mapping = previewData.value.mapping.mapping_json
  const confidence = previewData.value.mapping.confidence_json || {}
  
  return Object.keys(canonicalFields).map(field => ({
    field,
    excel_col: mapping[field] || null,
    status: getFieldStatus(field, mapping[field])
  }))
})

const getFieldStatus = (field: string, excelCol: string | null) => {
  const required = ["tx_time", "amount", "direction"]
  if (!excelCol) return required.includes(field) ? 'error' : 'warning'
  return 'ok'
}

const handleUpload = async (options: any) => {
  uploadStatus.value = 'uploading'
  uploadPercent.value = 0
  
  try {
    const res = await importApi.upload(options.file)
    batchId.value = res.data.batch_id
    uploadPercent.value = 100
    
    // Automatically go to preview
    await fetchPreview()
    currentStep.value = 2
  } catch (error: any) {
    console.error('Upload error:', error)
    ElMessage.error(error.response?.data?.detail || '上传失败')
    uploadStatus.value = 'error'
  }
}

const fetchPreview = async () => {
  if (!batchId.value) return
  try {
    const res = await importApi.getPreview(batchId.value)
    previewData.value = res.data
    if (previewData.value.quality_report.quality_status === 'passed') {
      activeTab.value = 'valid'
    } else {
      activeTab.value = 'errors'
    }
  } catch (error: any) {
    ElMessage.error('获取预览失败')
  }
}

const handleMappingChange = () => {
  // Can add debounce here if needed
}

const confirmMapping = async () => {
  if (!batchId.value) return
  revalidating.value = true
  
  const mapping_json: Record<string, string> = {}
  mappingTableData.value.forEach(item => {
    if (item.excel_col) mapping_json[item.field] = item.excel_col
  })
  
  try {
    const res = await importApi.confirmMapping({
      batch_id: batchId.value,
      mapping_json
    })
    previewData.value = res.data
    ElMessage.success('重新校验完成')
  } catch (error: any) {
    ElMessage.error('校验更新失败')
  } finally {
    revalidating.value = false
  }
}

const handleCommit = async () => {
  if (!batchId.value) return
  committing.value = true
  try {
    const res = await importApi.commit(batchId.value)
    resultData.value = res.data
    currentStep.value = 3
  } catch (error: any) {
    ElMessage.error(error.response?.data?.detail || '入库失败')
  } finally {
    committing.value = false
  }
}

const resetFlow = () => {
  currentStep.value = 1
  batchId.value = null
  previewData.value = null
  resultData.value = null
  uploadStatus.value = ''
  uploadPercent.value = 0
}
</script>

<style scoped>
pre {
  white-space: pre-wrap;
  word-wrap: break-word;
}
</style>
