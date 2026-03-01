<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { auditApi } from '../api'
import type { AuditLog } from '../api'
import { ElMessage } from 'element-plus'

const logs = ref<AuditLog[]>([])
const loading = ref(false)

const fetchLogs = async () => {
  loading.value = true
  try {
    const res = await auditApi.getLogs()
    logs.value = res.data
  } catch (e) {
    ElMessage.error('Failed to fetch audit logs')
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  fetchLogs()
})
</script>

<template>
  <div class="space-y-6">
    <div class="flex justify-between items-center">
      <h2 class="text-2xl font-bold tracking-tight">审计日志</h2>
      <el-button @click="fetchLogs">刷新</el-button>
    </div>

    <el-card v-loading="loading">
      <el-table :data="logs" style="width: 100%">
        <el-table-column prop="id" label="ID" width="80" />
        <el-table-column prop="action" label="操作" width="150" />
        <el-table-column prop="target_type" label="目标类型" width="120" />
        <el-table-column prop="target_id" label="目标ID" width="100" />
        <el-table-column prop="user_id" label="用户" width="100" />
        <el-table-column label="详情">
          <template #default="{ row }">
            <span class="text-xs font-mono text-gray-500">{{ JSON.stringify(row.details).substring(0, 100) }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="created_at" label="时间" width="180">
          <template #default="{ row }">
            {{ new Date(row.created_at).toLocaleString() }}
          </template>
        </el-table-column>
      </el-table>
    </el-card>
  </div>
</template>
