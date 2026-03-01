<template>
  <div class="p-8">
    <div class="flex justify-between items-center mb-6">
      <h1 class="text-2xl font-bold">数据中心</h1>
      <el-button type="primary" @click="$router.push('/import')">
        <el-icon class="mr-1"><Upload /></el-icon> 上传新数据
      </el-button>
    </div>

    <el-card class="bg-white p-4 rounded-lg shadow-sm">
        <div class="mb-4 font-bold text-lg border-l-4 border-blue-500 pl-3">数据批次列表</div>
        <el-table :data="batches" style="width: 100%" v-loading="loading" border>
            <el-table-column type="index" label="序号" width="80" align="center" />
            <el-table-column prop="batch_name" label="数据名称/文件名" min-width="200">
               <template #default="scope">
                 <div class="flex items-center">
                   <el-icon class="mr-2 text-gray-400"><Document /></el-icon>
                   <span>{{ scope.row.batch_name || scope.row.filename }}</span>
                 </div>
               </template>
            </el-table-column>
            <el-table-column prop="status" label="状态" width="120">
              <template #default="scope">
                <el-tag :type="getStatusType(scope.row.status)">{{ formatStatus(scope.row.status) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="total_rows" label="总行数" width="100" />
            <el-table-column prop="success_rows" label="成功入库" width="100">
                <template #default="scope">
                    <span class="text-green-600">{{ scope.row.success_rows }}</span>
                </template>
            </el-table-column>
            <el-table-column prop="created_at" label="上传时间" width="180">
                <template #default="scope">
                    {{ formatDate(scope.row.created_at) }}
                </template>
            </el-table-column>
            <el-table-column label="操作" width="150" fixed="right">
              <template #default="scope">
                <el-button 
                    size="small" 
                    type="primary" 
                    link
                    @click="analyzeBatch(scope.row.id)"
                    :disabled="scope.row.status !== 'completed' || scope.row.quality_status !== 'passed'"
                >
                    发起研判
                </el-button>
                <el-popconfirm title="确定要删除这个批次吗？" @confirm="deleteBatch(scope.row.id)">
                    <template #reference>
                        <el-button 
                            size="small" 
                            type="danger" 
                            link
                        >
                            删除
                        </el-button>
                    </template>
                </el-popconfirm>
              </template>
            </el-table-column>
        </el-table>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { Upload, Document } from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import { useRouter } from 'vue-router'
import { importApi } from '../api'

const router = useRouter()
const activeTab = ref('batches')

// Batches Logic
const batches = ref([])
const loading = ref(false)

onMounted(() => {
  loadBatches()
})

const loadBatches = async () => {
  loading.value = true
  try {
    const res = await importApi.getBatches()
    batches.value = res.data
  } catch (e) {
    ElMessage.error('加载数据失败')
  } finally {
    loading.value = false
  }
}

const deleteBatch = async (id: number) => {
    try {
        await importApi.deleteBatch(id)
        ElMessage.success('删除成功')
        loadBatches()
    } catch (e) {
        ElMessage.error('删除失败')
    }
}

const analyzeBatch = (batchId: number) => {
    router.push({ path: '/tasks', query: { batch_id: batchId } })
}

const getStatusType = (status: string) => {
  const s = status.toLowerCase()
  switch (s) {
    case 'completed': return 'success'
    case 'validated': return 'warning'
    case 'validating': return 'warning'
    case 'uploaded': return 'info'
    case 'failed': return 'danger'
    default: return 'info'
  }
}

const formatStatus = (status: string) => {
    const s = status.toLowerCase()
    switch (s) {
        case 'uploaded': return '已上传'
        case 'validating': return '校验中'
        case 'validated': return '已校验'
        case 'committing': return '入库中'
        case 'completed': return '已完成'
        case 'failed': return '失败'
        default: return status
    }
}

const formatDate = (dateStr: string) => {
    if (!dateStr) return '-'
    return new Date(dateStr).toLocaleString()
}
</script>
