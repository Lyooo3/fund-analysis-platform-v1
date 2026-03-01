<template>
  <div class="p-8">
    <div class="flex justify-between items-center mb-6">
      <h1 class="text-2xl font-bold">研判任务管理</h1>
      <el-button type="primary" @click="dialogVisible = true">
        <el-icon class="mr-1"><Plus /></el-icon> 新建研判任务
      </el-button>
    </div>

    <!-- Task List -->
    <el-card shadow="never">
      <el-table :data="tasks" style="width: 100%" v-loading="loading">
        <el-table-column type="index" label="ID" width="80" align="center" />
        <el-table-column prop="name" label="任务名称" />
        <el-table-column prop="batch_filename" label="来源批次" />
        <el-table-column prop="status" label="状态">
          <template #default="scope">
            <el-tag :type="getStatusType(scope.row.status)">{{ formatStatus(scope.row.status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="created_at" label="创建时间" />
        <el-table-column label="操作" width="280">
          <template #default="scope">
            <el-button size="small" @click="viewResults(scope.row.id)">查看详情</el-button>
            <el-button size="small" type="danger" @click="deleteTask(scope.row.id)">
               <el-icon class="mr-1"><Delete /></el-icon> 删除
            </el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <!-- Create Task Dialog -->
    <el-dialog v-model="dialogVisible" title="新建研判任务" width="500px">
      <el-form :model="form" label-width="100px">
        <el-form-item label="任务名称">
          <el-input v-model="form.name" placeholder="请输入任务名称" />
        </el-form-item>
        <el-form-item label="选择批次">
          <el-select v-model="form.batch_id" placeholder="请选择导入批次">
            <el-option 
              v-for="b in batches.filter(x => x.quality_status === 'passed')" 
              :key="b.id" 
              :label="`${b.id} - ${b.batch_name || b.filename}`" 
              :value="b.id" 
            />
          </el-select>
          <div class="text-xs text-gray-400 mt-1">仅显示已校验通过的批次</div>
        </el-form-item>
      </el-form>
      <template #footer>
        <span class="dialog-footer">
          <el-button @click="dialogVisible = false">取消</el-button>
          <el-button type="primary" @click="createTask" :loading="creating">开始研判</el-button>
        </span>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { Plus, Delete } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useRoute, useRouter } from 'vue-router'
import api, { importApi, taskApi } from '../api'

const route = useRoute()
const router = useRouter()
const tasks = ref([])
const loading = ref(false)
const dialogVisible = ref(false)
const creating = ref(false)
const showAdvanced = ref(false)
const form = ref({ 
    name: '', 
    batch_id: null,
    params: {
        fast_in_out_mins: 120,
        fast_in_out_min_amount: 100,
        whole_in_min_amount: 500,
        scatter_out_max_amount: 200,
        whole_out_min_amount: 500,
        scatter_in_max_amount: 200,
        night_trading_count: 1,
        night_trading_ratio: 0.0,
        test_big_amount: 500,
        test_small_amount: 100,
        sleep_active_ratio: 2.0,
        sleep_active_baseline_months: 1,
        special_amount_min_count: 5
    }
})
const batches = ref<any[]>([]) 

onMounted(async () => {
  await loadTasks()
  await loadBatches()
  
  // Check for query param
  if (route.query.batch_id) {
      const bid = Number(route.query.batch_id)
      if (!isNaN(bid)) {
          form.value.batch_id = bid
          // Auto fill name
          const b = batches.value.find(x => x.id === bid)
          if (b) {
              form.value.name = `分析任务 - ${b.batch_name || b.filename}`
          }
          dialogVisible.value = true
      }
  }
})

const loadTasks = async () => {
  loading.value = true
  try {
    const res = await api.get('/tasks/')
    tasks.value = res.data
  } catch (e) {
    ElMessage.error('加载任务失败')
  } finally {
    loading.value = false
  }
}

const loadBatches = async () => {
    try {
        const res = await importApi.getBatches()
        batches.value = res.data
    } catch {
        // Fallback or empty
    }
}

const createTask = async () => {
  if (!form.value.name || !form.value.batch_id) {
    ElMessage.warning('请填写完整')
    return
  }
  creating.value = true
  try {
    // Send as JSON body now
    const res = await api.post('/tasks/', form.value)
    ElMessage.success('任务已创建并开始运行')
    dialogVisible.value = false
    // Navigate to new task immediately? Or just reload list?
    // User said "appear a record... click in...". 
    // I'll reload list so user can see it.
    loadTasks()
  } catch (e) {
    ElMessage.error('创建失败')
  } finally {
    creating.value = false
  }
}

const viewResults = (taskId: number) => {
    router.push(`/tasks/${taskId}`)
}

const exportResults = (taskId: number) => {
    window.open(`http://localhost:8000/api/tasks/${taskId}/export`)
}

const deleteTask = async (taskId: number) => {
    try {
        await ElMessageBox.confirm('确定要删除该研判任务吗？删除后不可恢复', '警告', {
            confirmButtonText: '确定',
            cancelButtonText: '取消',
            type: 'warning'
        })
        
        await taskApi.delete(taskId)
        ElMessage.success('删除成功')
        loadTasks()
    } catch (e) {
        if (e !== 'cancel') {
             ElMessage.error('删除失败')
        }
    }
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
