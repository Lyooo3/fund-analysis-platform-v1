import { createRouter, createWebHistory } from 'vue-router'
import MainLayout from '../components/MainLayout.vue'
import ImportFlow from '../views/ImportFlow.vue'
import AnalysisTasks from '../views/AnalysisTasks.vue'
import AnalysisTaskDetail from '../views/AnalysisTaskDetail.vue'
import QAPage from '../views/QAPage.vue'
import ReportsPage from '../views/ReportsPage.vue'
import AuditPage from '../views/AuditPage.vue'
import DataCenter from '../views/DataCenter.vue'

const routes = [
  {
    path: '/',
    component: MainLayout,
    redirect: '/import',
    children: [
      {
        path: 'data',
        component: DataCenter
      },
      {
        path: 'import',
        component: ImportFlow
      },
      {
        path: 'tasks',
        component: AnalysisTasks
      },
      {
        path: 'tasks/:id',
        component: AnalysisTaskDetail
      },
      {
        path: 'check',
        component: QAPage
      },
      {
        path: 'reports',
        component: ReportsPage
      },
      {
        path: 'audit',
        component: AuditPage
      }
    ]
  }
]

const router = createRouter({
  history: createWebHistory(),
  routes
})

export default router
