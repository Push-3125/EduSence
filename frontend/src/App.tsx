import React, { useEffect } from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { QueryClientProvider } from '@tanstack/react-query';
import { queryClient } from './lib/queryClient';
import { useAuthStore } from './stores/auth';

// Guards
import { ProtectedRoute } from './components/guards/ProtectedRoute';
import { AdminRoute } from './components/guards/AdminRoute';
import { PublicOnlyRoute } from './components/guards/PublicOnlyRoute';

// Layouts
import { GuestLayout } from './components/layout/GuestLayout';
import { LearnerLayout } from './components/layout/LearnerLayout';
import { AdminLayout } from './components/layout/AdminLayout';

// Guest / Public Pages
import { LandingPage } from './features/landing/LandingPage';
import { LoginPage } from './features/auth/LoginPage';
import { RegisterPage } from './features/auth/RegisterPage';
import { ForgotPasswordPage } from './features/auth/ForgotPasswordPage';
import { ResetPasswordPage } from './features/auth/ResetPasswordPage';
import { GoogleCallbackPage } from './features/auth/GoogleCallbackPage';

// Learner Pages
import { DashboardPage } from './features/dashboard/DashboardPage';
import { CoursesPage } from './features/courses/CoursesPage';
import { CourseDetailPage } from './features/courses/CourseDetailPage';
import { ChapterDetailPage } from './features/courses/ChapterDetailPage';
import { AssignmentsPage } from './features/assignments/AssignmentsPage';
import { ExamsPage } from './features/exams/ExamsPage';
import { CalendarPage } from './features/calendar/CalendarPage';
import { DocumentsPage } from './features/documents/DocumentsPage';
import { ChatPage } from './features/chat/ChatPage';
import { PracticePage } from './features/practice/PracticePage';
import { PracticeAttemptPage } from './features/practice/PracticeAttemptPage';
import { QuestionBankPage } from './features/practice/QuestionBankPage';
import { StudyPlansPage } from './features/studyPlans/StudyPlansPage';
import { PricingPage } from './features/pricing/PricingPage';
import { ProfilePage } from './features/profile/ProfilePage';
import { SettingsPage } from './features/settings/SettingsPage';
import { NotificationsPage } from './features/notifications/NotificationsPage';

// Admin Pages
import { AdminUsersPage } from './features/admin/AdminUsersPage';
import { AdminStatsPage } from './features/admin/AdminStatsPage';
import { AdminQuotasPage } from './features/admin/AdminQuotasPage';

// Common
import { NotFoundPage } from './features/common/NotFoundPage';

export default function App() {
  const restoreSession = useAuthStore((state) => state.restoreSession);

  useEffect(() => {
    restoreSession();
  }, [restoreSession]);

  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          {/* Trang giới thiệu sản phẩm (Landing Page cho khách, đã đăng nhập chuyển /dashboard) */}
          <Route
            path="/"
            element={
              <PublicOnlyRoute>
                <LandingPage />
              </PublicOnlyRoute>
            }
          />
          <Route
            path="/welcome"
            element={
              <PublicOnlyRoute>
                <LandingPage />
              </PublicOnlyRoute>
            }
          />

          {/* Phân vùng Khách (Guest / Public) */}
          <Route element={<GuestLayout />}>
            <Route
              path="/login"
              element={
                <PublicOnlyRoute>
                  <LoginPage />
                </PublicOnlyRoute>
              }
            />
            <Route
              path="/register"
              element={
                <PublicOnlyRoute>
                  <RegisterPage />
                </PublicOnlyRoute>
              }
            />
            <Route
              path="/forgot-password"
              element={
                <PublicOnlyRoute>
                  <ForgotPasswordPage />
                </PublicOnlyRoute>
              }
            />
            <Route
              path="/reset-password"
              element={
                <PublicOnlyRoute>
                  <ResetPasswordPage />
                </PublicOnlyRoute>
              }
            />
            <Route path="/auth/google/callback" element={<GoogleCallbackPage />} />
          </Route>

          {/* Phân vùng Người học (Learner / Authenticated) */}
          <Route
            element={
              <ProtectedRoute>
                <LearnerLayout />
              </ProtectedRoute>
            }
          >
            <Route path="/dashboard" element={<DashboardPage />} />
            <Route path="/courses" element={<CoursesPage />} />
            <Route path="/courses/:id" element={<CourseDetailPage />} />
            <Route path="/courses/:courseId/chapters/:chapterId" element={<ChapterDetailPage />} />
            <Route path="/assignments" element={<AssignmentsPage />} />
            <Route path="/exams" element={<ExamsPage />} />
            <Route path="/calendar" element={<CalendarPage />} />
            <Route path="/documents" element={<DocumentsPage />} />
            <Route path="/chat" element={<ChatPage />} />
            <Route path="/chat/:conversationId" element={<ChatPage />} />
            <Route path="/practice" element={<PracticePage />} />
            <Route path="/practice/:bankId/attempt" element={<PracticeAttemptPage />} />
            <Route path="/question-bank" element={<QuestionBankPage />} />
            <Route path="/study-plans" element={<StudyPlansPage />} />
            <Route path="/pricing" element={<PricingPage />} />
            <Route path="/profile" element={<ProfilePage />} />
            <Route path="/settings" element={<SettingsPage />} />
            <Route path="/notifications" element={<NotificationsPage />} />
          </Route>

          {/* Phân vùng Quản trị (Admin) */}
          <Route
            path="/admin"
            element={
              <AdminRoute>
                <AdminLayout />
              </AdminRoute>
            }
          >
            <Route index element={<Navigate to="/admin/users" replace />} />
            <Route path="users" element={<AdminUsersPage />} />
            <Route path="stats" element={<AdminStatsPage />} />
            <Route path="quotas" element={<AdminQuotasPage />} />
          </Route>

          {/* 404 Không tìm thấy trang */}
          <Route path="*" element={<NotFoundPage />} />
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  );
}
