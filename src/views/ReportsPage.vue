<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { reportApi } from '../api'
import type { Report } from '../api' // You might need to add getReports list api if not exists.
// Wait, I didn't implement get list of reports in API!
// I should use reportApi.get(id) for detail. 
// I need a list endpoint.
// For now, I'll mock the list or quickly add it. 
// Let's assume I missed it and I should add it to backend first.
// Or just show "Generate New" and result for now?
// User requirement: "Reports Page".
// I'll add GET /api/reports endpoint to backend in next step.
// For now, I'll write the frontend assuming the API exists, then fix backend.

import { ElMessage, ElMessageBox } from 'element-plus'
import { Document, Download, Refresh } from '@element-plus/icons-vue'

const reports = ref<Report[]>([])
const loading = ref(false)
const dialogVisible = ref(false)
const form = ref({
  title: '',
  task_id: '',
  account_no: ''
})

// Need to implement list endpoint
const fetchReports = async () => {
  loading.value = true
  try {
    // TODO: Add list endpoint
    // const res = await reportApi.list()
    // reports.value = res.data
  } catch (e) {
    // ElMessage.error('Failed to fetch reports')
  } finally {
    loading.value = false
  }
}

const handleGenerate = async () => {
  if (!form.value.title || !form.value.task_id) {
    ElMessage.warning('Title and Task ID are required')
    return
  }
  
  try {
    loading.value = true
    const res = await reportApi.generate({
      task_id: Number(form.value.task_id),
      title: form.value.title,
      account_no: form.value.account_no || undefined
    })
    ElMessage.success('Report generated successfully')
    dialogVisible.value = false
    reports.value.unshift(res.data)
  } catch (e) {
    ElMessage.error('Failed to generate report')
  } finally {
    loading.value = false
  }
}

const downloadReport = (id: number) => {
  window.open(reportApi.downloadUrl(id), '_blank')
}
</script>

<template>
  <div class="space-y-6">
    <div class="flex justify-between items-center">
      <h2 class="text-2xl font-bold tracking-tight">Reports & Archiving</h2>
      <el-button type="primary" :icon="Document" @click="dialogVisible = true">
        Generate Report
      </el-button>
    </div>

    <!-- Reports List -->
    <el-card v-loading="loading">
      <el-table :data="reports" style="width: 100%">
        <el-table-column prop="id" label="ID" width="80" />
        <el-table-column prop="title" label="Title" />
        <el-table-column prop="task_id" label="Task ID" width="100" />
        <el-table-column prop="account_no" label="Account" width="180" />
        <el-table-column prop="created_at" label="Created At" width="180">
          <template #default="{ row }">
            {{ new Date(row.created_at).toLocaleString() }}
          </template>
        </el-table-column>
        <el-table-column label="Actions" width="150">
          <template #default="{ row }">
            <el-button link type="primary" :icon="Download" @click="downloadReport(row.id)">
              Download
            </el-button>
          </template>
        </el-table-column>
      </el-table>
      
      <div v-if="reports.length === 0" class="text-center py-8 text-gray-500">
        No reports generated yet. Click "Generate Report" to start.
      </div>
    </el-card>

    <!-- Generate Dialog -->
    <el-dialog v-model="dialogVisible" title="Generate New Report" width="500px">
      <el-form :model="form" label-width="100px">
        <el-form-item label="Title" required>
          <el-input v-model="form.title" placeholder="e.g. Risk Analysis for Account X" />
        </el-form-item>
        <el-form-item label="Task ID" required>
          <el-input v-model="form.task_id" type="number" placeholder="Enter Task ID" />
        </el-form-item>
        <el-form-item label="Account No">
          <el-input v-model="form.account_no" placeholder="Optional: Specific Account" />
        </el-form-item>
      </el-form>
      <template #footer>
        <span class="dialog-footer">
          <el-button @click="dialogVisible = false">Cancel</el-button>
          <el-button type="primary" @click="handleGenerate" :loading="loading">
            Generate
          </el-button>
        </span>
      </template>
    </el-dialog>
  </div>
</template>
