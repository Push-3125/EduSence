import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router';
import { useAuthStore } from '../stores/auth';

const GuestLayout = () => import('../components/layout/GuestLayout.vue');
const LearnerLayout = () => import('../components/layout/LearnerLayout.vue');
const AdminLayout = () => import('../components/layout/AdminLayout.vue');

const LandingPage = () => import('../features/landing/LandingPage.vue');
const LoginPage = () => import('../features/auth/LoginPage.vue');
const RegisterPage = () => import('../features/auth/RegisterPage.vue');
const ForgotPasswordPage = () => import('../features/auth/ForgotPasswordPage.vue');
const ResetPasswordPage = () => import('../features/auth/ResetPasswordPage.vue');
const GoogleCallbackPage = () => import('../features/auth/GoogleCallbackPage.vue');

const DashboardPage = () => import('../features/dashboard/DashboardPage.vue');
const CoursesPage = () => import('../features/courses/CoursesPage.vue');
const CourseDetailPage = () => import('../features/courses/CourseDetailPage.vue');
const ChapterDetailPage = () => import('../features/courses/ChapterDetailPage.vue');
const DocumentsPage = () => import('../features/documents/DocumentsPage.vue');
const ChatPage = () => import('../features/chat/ChatPage.vue');
const PracticePage = () => import('../features/practice/PracticePage.vue');
const PracticeAttemptPage = () => import('../features/practice/PracticeAttemptPage.vue');
const QuestionBankPage = () => import('../features/practice/QuestionBankPage.vue');
const AssignmentsPage = () => import('../features/assignments/AssignmentsPage.vue');
const ExamsPage = () => import('../features/exams/ExamsPage.vue');
const CalendarPage = () => import('../features/calendar/CalendarPage.vue');
const StudyPlansPage = () => import('../features/studyPlans/StudyPlansPage.vue');
const PricingPage = () => import('../features/pricing/PricingPage.vue');
const ProfilePage = () => import('../features/profile/ProfilePage.vue');
const SettingsPage = () => import('../features/settings/SettingsPage.vue');
const NotificationsPage = () => import('../features/notifications/NotificationsPage.vue');
const AdminUsersPage = () => import('../features/admin/AdminUsersPage.vue');
const AdminStatsPage = () => import('../features/admin/AdminStatsPage.vue');
const AdminQuotasPage = () => import('../features/admin/AdminQuotasPage.vue');

const ForbiddenPage = () => import('../features/common/ForbiddenPage.vue');
const NotFoundPage = () => import('../features/common/NotFoundPage.vue');

const routes: RouteRecordRaw[] = [
  // Trang giới thiệu sản phẩm
  {
    path: '/',
    name: 'landing',
    component: LandingPage,
    meta: { publicOnly: true, title: 'LandingPage' },
  },
  {
    path: '/welcome',
    name: 'welcome',
    component: LandingPage,
    meta: { publicOnly: true, title: 'LandingPage' },
  },

  // Phân vùng Khách (Guest / Public)
  {
    path: '/',
    component: GuestLayout,
    children: [
      {
        path: 'login',
        name: 'login',
        component: LoginPage,
        meta: { publicOnly: true, title: 'LoginPage' },
      },
      {
        path: 'register',
        name: 'register',
        component: RegisterPage,
        meta: { publicOnly: true, title: 'RegisterPage' },
      },
      {
        path: 'forgot-password',
        name: 'forgot-password',
        component: ForgotPasswordPage,
        meta: { publicOnly: true, title: 'ForgotPasswordPage' },
      },
      {
        path: 'reset-password',
        name: 'reset-password',
        component: ResetPasswordPage,
        meta: { publicOnly: true, title: 'ResetPasswordPage' },
      },
      {
        path: 'auth/google/callback',
        name: 'google-callback',
        component: GoogleCallbackPage,
        meta: { title: 'GoogleCallbackPage' },
      },
    ],
  },

  // Phân vùng Người học (Learner / Authenticated)
  {
    path: '/',
    component: LearnerLayout,
    meta: { requiresAuth: true },
    children: [
      { path: 'dashboard', name: 'dashboard', component: DashboardPage, meta: { title: 'DashboardPage' } },
      { path: 'courses', name: 'courses', component: CoursesPage, meta: { title: 'CoursesPage' } },
      { path: 'courses/:id', name: 'course-detail', component: CourseDetailPage, meta: { title: 'CourseDetailPage' } },
      {
        path: 'courses/:courseId/chapters/:chapterId',
        name: 'chapter-detail',
        component: ChapterDetailPage,
        meta: { title: 'ChapterDetailPage' },
      },
      { path: 'assignments', name: 'assignments', component: AssignmentsPage, meta: { title: 'AssignmentsPage' } },
      { path: 'exams', name: 'exams', component: ExamsPage, meta: { title: 'ExamsPage' } },
      { path: 'exams/:examId', redirect: '/exams' },
      { path: 'calendar', name: 'calendar', component: CalendarPage, meta: { title: 'CalendarPage' } },
      { path: 'documents', name: 'documents', component: DocumentsPage, meta: { title: 'DocumentsPage' } },
      { path: 'chat', name: 'chat', component: ChatPage, meta: { title: 'ChatPage' } },
      {
        path: 'chat/:conversationId',
        name: 'chat-conversation',
        component: ChatPage,
        meta: { title: 'ChatPage' },
      },
      { path: 'practice', name: 'practice', component: PracticePage, meta: { title: 'PracticePage' } },
      {
        path: 'practice/:bankId/attempt',
        name: 'practice-attempt',
        component: PracticeAttemptPage,
        meta: { title: 'PracticeAttemptPage' },
      },
      {
        // Backward-compatible resolver for legacy `/practice/{attempt_id}` notifications (BS-08)
        path: 'practice/:attemptId',
        name: 'practice-attempt-legacy',
        component: PracticePage,
        beforeEnter: async (to) => {
          const attemptId = typeof to.params.attemptId === 'string' ? to.params.attemptId : '';
          if (!attemptId) return '/practice';
          try {
            const { getAttempt } = await import('../api/practice');
            const detail = await getAttempt(attemptId);
            if (detail?.bank_id) {
              return `/practice/${detail.bank_id}/attempt?attempt_id=${encodeURIComponent(attemptId)}`;
            }
          } catch {
            // Fall through to practice list if attempt was deleted or inaccessible
          }
          return '/practice';
        },
      },
      { path: 'question-bank', name: 'question-bank', component: QuestionBankPage, meta: { title: 'QuestionBankPage' } },
      { path: 'study-plans', name: 'study-plans', component: StudyPlansPage, meta: { title: 'StudyPlansPage' } },
      { path: 'pricing', name: 'pricing', component: PricingPage, meta: { title: 'PricingPage' } },
      { path: 'profile', name: 'profile', component: ProfilePage, meta: { title: 'ProfilePage' } },
      { path: 'settings', name: 'settings', component: SettingsPage, meta: { title: 'SettingsPage' } },
      { path: 'notifications', name: 'notifications', component: NotificationsPage, meta: { title: 'NotificationsPage' } },
    ],
  },

  // Phân vùng Quản trị (Admin)
  {
    path: '/admin',
    component: AdminLayout,
    meta: { requiresAdmin: true },
    children: [
      { path: '', redirect: '/admin/users' },
      { path: 'users', name: 'admin-users', component: AdminUsersPage, meta: { title: 'AdminUsersPage' } },
      { path: 'stats', name: 'admin-stats', component: AdminStatsPage, meta: { title: 'AdminStatsPage' } },
      { path: 'quotas', name: 'admin-quotas', component: AdminQuotasPage, meta: { title: 'AdminQuotasPage' } },
      { path: 'payments', redirect: '/admin/stats' },
    ],
  },

  {
    path: '/admin/forbidden',
    name: 'admin-forbidden',
    component: ForbiddenPage,
    meta: { title: 'ForbiddenPage' },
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
