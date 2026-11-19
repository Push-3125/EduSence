import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router';
import { useAuthStore } from '../stores/auth';

const RouteStubPage = () => import('../features/common/RouteStubPage.vue');
const ForbiddenPage = () => import('../features/common/ForbiddenPage.vue');
const NotFoundPage = () => import('../features/common/NotFoundPage.vue');

const routes: RouteRecordRaw[] = [
  // Trang giới thiệu sản phẩm
  {
    path: '/',
    name: 'landing',
    component: RouteStubPage,
    meta: { publicOnly: true, title: 'LandingPage' },
  },
  {
    path: '/welcome',
    name: 'welcome',
    component: RouteStubPage,
    meta: { publicOnly: true, title: 'LandingPage' },
  },

  // Phân vùng Khách (Guest / Public)
  {
    path: '/login',
    name: 'login',
    component: RouteStubPage,
    meta: { publicOnly: true, layout: 'guest', title: 'LoginPage' },
  },
  {
    path: '/register',
    name: 'register',
    component: RouteStubPage,
    meta: { publicOnly: true, layout: 'guest', title: 'RegisterPage' },
  },
  {
    path: '/forgot-password',
    name: 'forgot-password',
    component: RouteStubPage,
    meta: { publicOnly: true, layout: 'guest', title: 'ForgotPasswordPage' },
  },
  {
    path: '/reset-password',
    name: 'reset-password',
    component: RouteStubPage,
    meta: { publicOnly: true, layout: 'guest', title: 'ResetPasswordPage' },
  },
  {
    path: '/auth/google/callback',
    name: 'google-callback',
    component: RouteStubPage,
    meta: { layout: 'guest', title: 'GoogleCallbackPage' },
  },

  // Phân vùng Người học (Learner / Authenticated)
  {
    path: '/dashboard',
    name: 'dashboard',
    component: RouteStubPage,
    meta: { requiresAuth: true, layout: 'learner', title: 'DashboardPage' },
  },
  {
    path: '/courses',
    name: 'courses',
    component: RouteStubPage,
    meta: { requiresAuth: true, layout: 'learner', title: 'CoursesPage' },
  },
  {
    path: '/courses/:id',
    name: 'course-detail',
    component: RouteStubPage,
    meta: { requiresAuth: true, layout: 'learner', title: 'CourseDetailPage' },
  },
  {
    path: '/courses/:courseId/chapters/:chapterId',
    name: 'chapter-detail',
    component: RouteStubPage,
    meta: { requiresAuth: true, layout: 'learner', title: 'ChapterDetailPage' },
  },
  {
    path: '/assignments',
    name: 'assignments',
    component: RouteStubPage,
    meta: { requiresAuth: true, layout: 'learner', title: 'AssignmentsPage' },
  },
  {
    path: '/exams',
    name: 'exams',
    component: RouteStubPage,
    meta: { requiresAuth: true, layout: 'learner', title: 'ExamsPage' },
  },
  {
    path: '/calendar',
    name: 'calendar',
    component: RouteStubPage,
    meta: { requiresAuth: true, layout: 'learner', title: 'CalendarPage' },
  },
  {
    path: '/documents',
    name: 'documents',
    component: RouteStubPage,
    meta: { requiresAuth: true, layout: 'learner', title: 'DocumentsPage' },
  },
  {
    path: '/chat',
    name: 'chat',
    component: RouteStubPage,
    meta: { requiresAuth: true, layout: 'learner', title: 'ChatPage' },
  },
  {
    path: '/chat/:conversationId',
    name: 'chat-conversation',
    component: RouteStubPage,
    meta: { requiresAuth: true, layout: 'learner', title: 'ChatPage' },
  },
  {
    path: '/practice',
    name: 'practice',
    component: RouteStubPage,
    meta: { requiresAuth: true, layout: 'learner', title: 'PracticePage' },
  },
  {
    path: '/practice/:bankId/attempt',
    name: 'practice-attempt',
    component: RouteStubPage,
    meta: { requiresAuth: true, layout: 'learner', title: 'PracticeAttemptPage' },
  },
  {
    path: '/question-bank',
    name: 'question-bank',
    component: RouteStubPage,
    meta: { requiresAuth: true, layout: 'learner', title: 'QuestionBankPage' },
  },
  {
    path: '/study-plans',
    name: 'study-plans',
    component: RouteStubPage,
    meta: { requiresAuth: true, layout: 'learner', title: 'StudyPlansPage' },
  },
  {
    path: '/pricing',
    name: 'pricing',
    component: RouteStubPage,
    meta: { requiresAuth: true, layout: 'learner', title: 'PricingPage' },
  },
  {
    path: '/profile',
    name: 'profile',
    component: RouteStubPage,
    meta: { requiresAuth: true, layout: 'learner', title: 'ProfilePage' },
  },
  {
    path: '/settings',
    name: 'settings',
    component: RouteStubPage,
    meta: { requiresAuth: true, layout: 'learner', title: 'SettingsPage' },
  },
  {
    path: '/notifications',
    name: 'notifications',
    component: RouteStubPage,
    meta: { requiresAuth: true, layout: 'learner', title: 'NotificationsPage' },
  },

  // Phân vùng Quản trị (Admin)
  {
    path: '/admin',
    redirect: '/admin/users',
    meta: { requiresAdmin: true },
  },
  {
    path: '/admin/users',
    name: 'admin-users',
    component: RouteStubPage,
    meta: { requiresAdmin: true, layout: 'admin', title: 'AdminUsersPage' },
  },
  {
    path: '/admin/stats',
    name: 'admin-stats',
    component: RouteStubPage,
    meta: { requiresAdmin: true, layout: 'admin', title: 'AdminStatsPage' },
  },
  {
    path: '/admin/quotas',
    name: 'admin-quotas',
    component: RouteStubPage,
    meta: { requiresAdmin: true, layout: 'admin', title: 'AdminQuotasPage' },
  },
  {
    path: '/admin/forbidden',
    name: 'admin-forbidden',
    component: ForbiddenPage,
    meta: { requiresAuthOnly: true, title: 'ForbiddenPage' },
  },

  // 404 Không tìm thấy trang
  {
    path: '/:pathMatch(.*)*',
    name: 'not-found',
    component: NotFoundPage,
  },
];

export const router = createRouter({
  history: createWebHistory(),
  routes,
});

router.beforeEach(async (to) => {
  const authStore = useAuthStore();

  // Chờ restoreSession() hoàn tất trước khi kiểm tra auth/role (tránh redirect sai khi F5 reload)
  if (!authStore.isInitialized) {
    await authStore.restoreSession();
  }

  if (to.meta.publicOnly && authStore.isAuthenticated) {
    if (authStore.user?.role === 'admin') {
      return '/admin/users';
    }
    const redirectParam = typeof to.query.redirect === 'string' ? to.query.redirect : '';
    return redirectParam || '/dashboard';
  }

  if (to.meta.requiresAuth) {
    if (!authStore.isAuthenticated) {
      return {
        path: '/login',
        query: { redirect: to.path },
      };
    }
    if (authStore.user?.role === 'admin') {
      return '/admin/users';
    }
  }

  if (to.meta.requiresAdmin) {
    if (!authStore.isAuthenticated) {
      return {
        path: '/login',
        query: { redirect: to.path },
      };
    }
  }

  return true;
});

export default router;
