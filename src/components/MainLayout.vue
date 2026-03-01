<template>
  <div class="common-layout h-screen flex">
    <el-container>
      <el-aside width="240px" class="bg-[#1e80ff] text-white flex flex-col">
        <div class="p-6 text-xl font-bold flex items-center gap-2">
          <el-icon><Monitor /></el-icon>
          流水研判平台
        </div>
        
        <div class="px-4 py-2 text-xs text-blue-200 opacity-80">工作台</div>
        
        <el-menu
          active-text-color="#fff"
          background-color="#1e80ff"
          class="el-menu-vertical border-none"
          :default-active="activeMenu"
          text-color="#fff"
          :router="true"
        >
          <el-menu-item index="/import">
            <el-icon><Upload /></el-icon>
            <span>批量导入</span>
          </el-menu-item>
          <el-menu-item index="/data">
            <el-icon><DataLine /></el-icon>
            <span>数据中心</span>
          </el-menu-item>
          <el-menu-item index="/tasks">
            <el-icon><List /></el-icon>
            <span>研判任务</span>
          </el-menu-item>
          <el-menu-item index="/check">
            <el-icon><ChatLineSquare /></el-icon>
            <span>问答核查</span>
          </el-menu-item>
          <el-menu-item index="/reports">
            <el-icon><Document /></el-icon>
            <span>研判报告</span>
          </el-menu-item>
          <el-menu-item index="/audit">
            <el-icon><InfoFilled /></el-icon>
            <span>审计日志</span>
          </el-menu-item>
        </el-menu>
        
        <div class="mt-auto p-4 flex items-center gap-2 text-sm opacity-80">
          <el-avatar :size="32" class="bg-blue-400">A</el-avatar>
          <span>admin</span>
        </div>
      </el-aside>
      
      <el-main class="bg-gray-50 p-0">
        <router-view />
      </el-main>
    </el-container>
  </div>
</template>

<script setup lang="ts">
import { Monitor, Upload, List, ChatLineSquare, Document, InfoFilled, DataLine } from '@element-plus/icons-vue'
import { useRoute } from 'vue-router'
import { computed } from 'vue'

const route = useRoute()

const activeMenu = computed(() => {
  const path = route.path
  if (path.startsWith('/tasks')) {
    return '/tasks'
  }
  if (path.startsWith('/import')) return '/import'
  if (path.startsWith('/data')) return '/data'
  if (path.startsWith('/check')) return '/check'
  if (path.startsWith('/reports')) return '/reports'
  if (path.startsWith('/audit')) return '/audit'
  return path
})
</script>

<style scoped>
.el-menu-vertical {
  border-right: none;
}
:deep(.el-menu-item.is-active) {
  background-color: rgba(255, 255, 255, 0.2);
  border-radius: 8px;
  margin: 0 10px;
  width: calc(100% - 20px);
}
:deep(.el-menu-item:hover) {
  background-color: rgba(255, 255, 255, 0.1);
  border-radius: 8px;
  margin: 0 10px;
  width: calc(100% - 20px);
}
</style>
