import { createRouter, createWebHistory } from 'vue-router'

import AppLayout from '@/layouts/AppLayout.vue'
import AuthLayout from '@/layouts/AuthLayout.vue'
import { useAuthStore } from '@/stores/auth'
import { resolveAccess } from './guards'

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  scrollBehavior: (to) => (to.hash ? { el: to.hash, top: 84 } : { top: 0 }),
  routes: [
    { path: '/', name: 'landing', component: () => import('@/views/LandingView.vue') },
    {
      path: '/',
      component: AuthLayout,
      children: [
        {
          path: 'login',
          name: 'login',
          component: () => import('@/views/auth/LoginView.vue'),
          meta: { guestOnly: true },
        },
        {
          path: 'register',
          name: 'register',
          component: () => import('@/views/auth/RegisterView.vue'),
          meta: { guestOnly: true },
        },
        {
          path: 'forgot-password',
          name: 'forgot-password',
          component: () => import('@/views/auth/ForgotPasswordView.vue'),
        },
        {
          path: 'auth/google/callback',
          name: 'google-callback',
          component: () => import('@/views/auth/GoogleCallbackView.vue'),
        },
      ],
    },
    {
      path: '/',
      component: AppLayout,
      meta: { requiresAuth: true },
      children: [
        { path: 'dashboard', name: 'home', component: () => import('@/views/DashboardView.vue') },
        { path: 'calendar', name: 'calendar', component: () => import('@/views/CalendarView.vue') },
        { path: 'courses', name: 'courses', component: () => import('@/views/CoursesView.vue') },
        { path: 'courses/:id', name: 'course-detail', component: () => import('@/views/CourseDetailView.vue') },
        { path: 'documents', name: 'documents', component: () => import('@/views/DocumentsView.vue') },
        { path: 'summaries', name: 'summaries', component: () => import('@/views/SummariesView.vue') },
        { path: 'chat', name: 'chat', component: () => import('@/views/ChatView.vue') },
        { path: 'plans', name: 'plans', component: () => import('@/views/PlansView.vue') },
        {
          path: 'assignments/:id([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})?',
          name: 'assignments',
          component: () => import('@/views/AssignmentsView.vue'),
        },
        {
          path: 'exams/:id([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})?',
          name: 'exams',
          component: () => import('@/views/ExamsView.vue'),
        },
        { path: 'questions', name: 'questions', component: () => import('@/views/QuestionsView.vue') },
        { path: 'practice/:attemptId', name: 'practice', component: () => import('@/views/PracticeView.vue') },
        { path: 'notifications', name: 'notifications', component: () => import('@/views/NotificationsView.vue') },
        { path: 'settings', redirect: '/settings/profile' },
        { path: 'settings/profile', name: 'profile', component: () => import('@/views/settings/ProfileView.vue') },
        { path: 'settings/quota', name: 'quota', component: () => import('@/views/settings/QuotaView.vue') },
        { path: 'settings/security', name: 'security', component: () => import('@/views/settings/SecurityView.vue') },
        {
          path: 'settings/notifications',
          name: 'notification-settings',
          component: () => import('@/views/settings/NotificationSettingsView.vue'),
        },
        {
          path: 'settings/appearance',
          name: 'appearance',
          component: () => import('@/views/settings/AppearanceView.vue'),
        },
        { path: 'admin', redirect: '/admin/users' },
        {
          path: 'admin/users',
          name: 'admin-users',
          component: () => import('@/views/admin/AdminUsersView.vue'),
          meta: { requiresAdmin: true },
        },
        {
          path: 'admin/stats',
          name: 'admin-stats',
          component: () => import('@/views/admin/AdminStatsView.vue'),
          meta: { requiresAdmin: true },
        },
      ],
    },
    { path: '/:pathMatch(.*)*', name: 'not-found', component: () => import('@/views/NotFoundView.vue') },
  ],
})

let sessionRestored = false

router.beforeEach(async (to) => {
  const auth = useAuthStore()
  if (!sessionRestored) {
    sessionRestored = true
    await auth.restoreSession()
  }
  return resolveAccess({ path: to.fullPath, meta: to.meta }, auth)
})

export default router
