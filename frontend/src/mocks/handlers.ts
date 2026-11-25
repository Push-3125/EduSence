import { tokenStorage } from '../api/tokenStorage';
import {
  buildAttemptExportFile,
  buildQuestionBankExportFile,
} from '../utils/clientDocumentExporter';
import type {
  AnswerResultDTO,
  ApiSuccessEnvelope,
  AssignmentData,
  AttemptDetailDTO,
  ChapterDetailData,
  ConversationData,
  CourseData,
  CourseSummaryData,
  DocumentData,
  ExamData,
  MessageData,
  NotificationData,
  PaginationMeta,
  PaymentQRData,
  PaymentStatusData,
  PracticeQuestionBankDTO,
  PracticeQuestionDTO,
  ProfileData,
  QuotaPolicyData,
  StudentDetailData,
  StudentListItemData,
  StudyPlanDTO,
  StudyPlanItemDTO,
  SubscriptionData,
  SummaryDTO,
} from '../types';
import {
  MOCK_ADMIN_STUDENT_DETAIL,
  MOCK_ADMIN_STUDENTS,
  MOCK_ADMIN_USER,
  MOCK_AI_ANALYTICS,
  MOCK_AI_LOGS,
  MOCK_ASSIGNMENTS,
  MOCK_ATTEMPTS,
  MOCK_BANK_STATISTICS,
  MOCK_CALENDAR_DATA,
  MOCK_CONVERSATIONS,
  MOCK_COURSE_PROGRESS,
  MOCK_COURSE_SUMMARY,
  MOCK_COURSES,
  MOCK_DASHBOARD_PROGRESS,
  MOCK_DOCUMENTS,
  MOCK_EXAMS,
  MOCK_JOB,
  MOCK_MESSAGES,
  MOCK_NOTIFICATIONS,
  MOCK_PAYMENT_QR,
  MOCK_PAYMENT_STATUS,
  MOCK_QUESTION_BANKS,
  MOCK_QUESTIONS,
  MOCK_QUOTA_POLICIES,
  MOCK_SCHEDULES,
  MOCK_SESSIONS,
  MOCK_STUDENT_PROFILE,
  MOCK_STUDENT_USER,
  MOCK_STUDY_PLANS,
  MOCK_SUBSCRIPTION_CURRENT,
  MOCK_SUMMARIES,
  MOCK_SYSTEM_JOBS,
  MOCK_SYSTEM_OVERVIEW,
  MOCK_SYSTEM_STORAGE,
  MOCK_TAGS,
  MOCK_TOP_AI_USERS,
  MOCK_TOP_STORAGE_USERS,
} from './data';

interface DynamicDoc extends DocumentData {
  uploaded_at_ts?: number;
}

const dynamicCourses: CourseData[] = [...MOCK_COURSES];
const dynamicAssignments: AssignmentData[] = MOCK_ASSIGNMENTS.map((a) => ({ ...a }));
const dynamicExams: ExamData[] = MOCK_EXAMS.map((e) => ({ ...e }));
const dynamicStudyPlans: StudyPlanDTO[] = MOCK_STUDY_PLANS.map((p) => ({
  ...p,
  items: (p.items || []).map((i) => ({ ...i })),
}));
let dynamicProfile: ProfileData = { ...MOCK_STUDENT_PROFILE };
let dynamicSubscription: SubscriptionData = { ...MOCK_SUBSCRIPTION_CURRENT };
const dynamicSubscriptionHistory: SubscriptionData[] = [{ ...MOCK_SUBSCRIPTION_CURRENT }];
const dynamicPayments: Record<string, PaymentStatusData> = {};
const paymentCompletedAt: Record<string, number> = {};
const dynamicAdminStudents: StudentListItemData[] = MOCK_ADMIN_STUDENTS.map((s) => ({ ...s }));
const dynamicQuotaPolicies: QuotaPolicyData[] = MOCK_QUOTA_POLICIES.map((q) => ({ ...q }));
const dynamicDocuments: DynamicDoc[] = MOCK_DOCUMENTS.map((d) => ({ ...d }));
const dynamicQuestionBanks: PracticeQuestionBankDTO[] = MOCK_QUESTION_BANKS.map((b) => ({ ...b }));
const dynamicAttempts: AttemptDetailDTO[] = MOCK_ATTEMPTS.map((a) => ({ ...a }));
const dynamicSummaries: Record<string, CourseSummaryData | null> = {
  [MOCK_COURSES[0].id]: { ...MOCK_COURSE_SUMMARY },
};
const dynamicDocSummaries: Record<string, SummaryDTO[]> = {};
const dynamicCourseChapters: Record<string, ChapterDetailData[]> = {};
const courseSummaryCompletedAt: Record<string, number> = {};
const dynamicConversations: ConversationData[] = MOCK_CONVERSATIONS.map((c) => ({ ...c }));
const dynamicMessages: Record<string, MessageData[]> = {
  [MOCK_CONVERSATIONS[0].id]: MOCK_MESSAGES.map((m) => ({ ...m })),
};
const dynamicNotifications: NotificationData[] = MOCK_NOTIFICATIONS.map((n) => ({ ...n }));
let submissionCount = 0;
const attemptGradingCompletedAt: Record<string, number> = {};

export interface MockRequestContext {
  method: string;
  path: string;
  queryString?: string;
  body?: unknown;
}

function getActiveMockUser() {
  const access = tokenStorage.getAccessToken();
  const refresh = tokenStorage.getRefreshToken();
  if (access?.includes('admin') || refresh?.includes('admin')) {
    return MOCK_ADMIN_USER;
  }
  return MOCK_STUDENT_USER;
}

function envelope<T, M = Record<string, unknown> | null>(
  data: T,
  message = 'Thao tác thành công.',
  meta?: M
): ApiSuccessEnvelope<T, M> {
  return {
    success: true,
    data,
    ...(meta !== undefined ? { meta } : {}),
    message,
  };
}

export async function resolveMockRequest(ctx: MockRequestContext): Promise<unknown> {
  const method = ctx.method.toUpperCase();
  const cleanPath = ctx.path.split('?')[0];
  const bodyObj =
    ctx.body && typeof ctx.body === 'object' && !(ctx.body instanceof FormData)
      ? (ctx.body as Record<string, unknown>)
      : {};

  // Health
  if (method === 'GET' && cleanPath === '/health') {
    return { status: 'ok' };
  }
  if (method === 'GET' && cleanPath === '/health/ready') {
    return { status: 'ready', postgres: 'ok', redis: 'ok', minio: 'ok' };
  }

  // Auth
  if (method === 'POST' && cleanPath === '/api/v1/auth/register') {
    const email = typeof bodyObj.email === 'string' ? bodyObj.email : MOCK_STUDENT_USER.email;
    const fullName =
      typeof bodyObj.full_name === 'string' ? bodyObj.full_name : MOCK_STUDENT_USER.full_name;
    return envelope(
      {
        ...MOCK_STUDENT_USER,
        email,
        full_name: fullName,
      },
      'Đăng ký tài khoản thành công.'
    );
  }

  if (method === 'POST' && cleanPath === '/api/v1/auth/login') {
    const email = typeof bodyObj.email === 'string' ? bodyObj.email.toLowerCase() : '';
    const isAdmin = email.includes('admin');
    const user = isAdmin ? MOCK_ADMIN_USER : MOCK_STUDENT_USER;
    const suffix = isAdmin ? 'admin' : 'student';
    return envelope(
      {
        access_token: `mock_access_token_${suffix}_${Date.now()}`,
        refresh_token: `mock_refresh_token_${suffix}_${Date.now()}`,
        token_type: 'bearer',
        user,
      },
      'Đăng nhập thành công.'
    );
  }

  if (method === 'POST' && cleanPath === '/api/v1/auth/refresh') {
    const refreshToken = typeof bodyObj.refresh_token === 'string' ? bodyObj.refresh_token : '';
    const isAdmin = refreshToken.includes('admin');
    const suffix = isAdmin ? 'admin' : 'student';
    return envelope(
      {
        access_token: `mock_access_token_${suffix}_${Date.now()}`,
        refresh_token: `mock_refresh_token_${suffix}_${Date.now()}`,
        token_type: 'bearer',
      },
      'Làm mới phiên thành công.'
    );
  }

  if (method === 'POST' && cleanPath === '/api/v1/auth/logout') {
    return envelope({}, 'Đăng xuất thành công.');
  }

  if (method === 'GET' && cleanPath === '/api/v1/auth/me') {
    return envelope(getActiveMockUser(), 'Lấy thông tin người dùng thành công.');
  }

  if (method === 'GET' && cleanPath === '/api/v1/auth/google/url') {
    return envelope(
      { url: 'https://accounts.google.com/o/oauth2/v2/auth?client_id=mock&redirect_uri=callback' },
      'Tạo URL Google OAuth thành công.'
    );
  }

  if (method === 'GET' && cleanPath === '/api/v1/auth/google/callback') {
    return envelope({}, 'Google OAuth redirect.');
  }

  if (method === 'POST' && cleanPath === '/api/v1/auth/google/callback') {
    return envelope(
      {
        access_token: `mock_access_token_student_${Date.now()}`,
        refresh_token: `mock_refresh_token_student_${Date.now()}`,
        token_type: 'bearer',
        user: MOCK_STUDENT_USER,
      },
      'Đăng nhập Google thành công.'
    );
  }

  if (method === 'POST' && cleanPath === '/api/v1/auth/password-reset/request') {
    return {
      success: true,
      data: {},
      message: 'Nếu email tồn tại, liên kết đặt lại mật khẩu đã được gửi.',
      dev_token: 'mock-reset-token-123456',
    };
  }

  if (method === 'POST' && cleanPath === '/api/v1/auth/password-reset/confirm') {
    return envelope({}, 'Đặt lại mật khẩu thành công.');
  }

  // Users Profile
  if (cleanPath === '/api/v1/users/profile/me') {
    if (method === 'GET') {
      return envelope(dynamicProfile);
    }
    if (method === 'PUT' || method === 'PATCH') {
      dynamicProfile = {
        ...dynamicProfile,
        ...(bodyObj as Partial<ProfileData>),
        updated_at: new Date().toISOString(),
      };
      return envelope(dynamicProfile, 'Cập nhật hồ sơ cá nhân thành công.');
    }
  }

  // Courses
  if (cleanPath === '/api/v1/courses') {
    if (method === 'GET') {
      const queryParams = new URLSearchParams((ctx.queryString || '').replace(/^\?/, ''));
      const statusParam = queryParams.get('status');
      const semesterParam = queryParams.get('semester');
      const academicYearParam = queryParams.get('academic_year');

      let filtered = [...dynamicCourses];
      if (statusParam && statusParam !== 'all') {
        filtered = filtered.filter((c) => c.status === statusParam);
      }
      if (semesterParam && semesterParam !== 'all') {
        filtered = filtered.filter((c) => c.semester === semesterParam);
      }
      if (academicYearParam && academicYearParam !== 'all') {
        filtered = filtered.filter((c) => c.academic_year === academicYearParam);
      }

      return envelope({
        items: filtered,
        total: filtered.length,
        skip: 0,
        limit: 50,
      });
    }
    if (method === 'POST') {
      const created: CourseData = {
        ...dynamicCourses[0],
        id: crypto.randomUUID(),
        user_id: MOCK_STUDENT_USER.id,
        name: typeof bodyObj.name === 'string' ? bodyObj.name : 'Môn học mới',
        course_code: typeof bodyObj.course_code === 'string' ? bodyObj.course_code : 'NEW101',
        description: typeof bodyObj.description === 'string' ? bodyObj.description : null,
        instructor: typeof bodyObj.instructor === 'string' ? bodyObj.instructor : 'Giảng viên phụ trách',
        semester: typeof bodyObj.semester === 'string' ? bodyObj.semester : 'HK1',
        academic_year: typeof bodyObj.academic_year === 'string' ? bodyObj.academic_year : '2026-2027',
        status: typeof bodyObj.status === 'string' ? bodyObj.status : 'active',
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
      };
      dynamicCourses.unshift(created);
      return envelope(created, 'Tạo môn học thành công.');
    }
  }

  const courseSummaryMatch = cleanPath.match(/^\/api\/v1\/courses\/([^/]+)\/summary$/);
  if (courseSummaryMatch) {
    const courseId = courseSummaryMatch[1];
    if (method === 'GET') {
      // Kiểm tra xem môn học có tài liệu nào không
      const docsForCourse = dynamicDocuments.filter((d) => d.course_id === courseId);
      const embeddedDocs = docsForCourse.filter(
        (d) => d.status === 'embedded'
      );

      // Nếu đã có bản tóm tắt lưu trong bộ nhớ
      if (dynamicSummaries[courseId]) {
        return envelope(dynamicSummaries[courseId]);
      }

      // Giả lập backend sinh tự động sau vài giây
      const completeTime = courseSummaryCompletedAt[courseId];
      if (completeTime) {
        if (Date.now() >= completeTime) {
          const autoSummary: CourseSummaryData = {
            id: crypto.randomUUID(),
            course_id: courseId,
            overview: `Tổng quan tự động cho học phần dựa trên ${embeddedDocs.length} tài liệu giáo trình đã tải lên. Nội dung bao quát các chương trọng tâm và khái niệm cốt lõi.`,
            chapters: [
              { chapter_index: 1, title: 'Tổng quan & Cơ sở lý thuyết', description: 'Giới thiệu các nguyên lý cơ bản và hệ thống hóa kiến thức nền tảng.' },
              { chapter_index: 2, title: 'Kỹ thuật & Ứng dụng thực tiễn', description: 'Phân tích các giải thuật trọng tâm và ví dụ mẫu trong đề thi.' },
            ],
            key_concepts: [
              { concept: 'Nguyên lý cơ bản', term: 'Nguyên lý cơ bản', definition: 'Khái niệm trọng tâm của học phần thường gặp trong bài kiểm tra.', chapter_index: 1 },
              { concept: 'Phương pháp phân tích', term: 'Phương pháp phân tích', definition: 'Quy trình giải quyết bài toán và tối ưu hóa kết quả.', chapter_index: 2 },
            ],
            status: 'completed',
            source_document_ids: embeddedDocs.map((d) => d.id),
            created_at: new Date().toISOString(),
            updated_at: new Date().toISOString(),
          };
          dynamicSummaries[courseId] = autoSummary;
          delete courseSummaryCompletedAt[courseId];
          return envelope(autoSummary);
        }

        // Đang chuẩn bị tóm tắt: status="generating"
        return envelope({
          id: crypto.randomUUID(),
          course_id: courseId,
          overview: '',
          chapters: [],
          key_concepts: [],
          status: 'generating',
          source_document_ids: embeddedDocs.map((d) => d.id),
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
        }, 'Đang chuẩn bị tóm tắt...');
      }

      // Chưa có tóm tắt: HTTP 200 data=null
      return envelope(null, 'Chưa có bản tóm tắt cho môn học này.');
    }

    if (method === 'PATCH') {
      const nextContent = typeof bodyObj.content === 'string' ? bodyObj.content.trim() : '';
      const existing = dynamicSummaries[courseId] || {
        ...MOCK_COURSE_SUMMARY,
        id: crypto.randomUUID(),
        course_id: courseId,
      };
      const updated: CourseSummaryData = {
        ...existing,
        overview: nextContent,
        is_edited: true,
        updated_at: new Date().toISOString(),
      };
      dynamicSummaries[courseId] = updated;
      return envelope(updated, 'Cập nhật tóm tắt môn học thành công.');
    }

    if (method === 'POST') {
      const generated: CourseSummaryData = {
        id: crypto.randomUUID(),
        course_id: courseId,
        overview: `Bản tóm tắt học phần được cập nhật tự động. Hệ thống đã phân tích toàn bộ giáo trình và thiết lập cấu trúc bài học cùng các khái niệm cốt lõi.`,
        chapters: [
          { chapter_index: 1, title: 'Tổng quan & Cơ sở lý thuyết', description: 'Giới thiệu các nguyên lý cơ bản và hệ thống hóa kiến thức nền tảng.' },
          { chapter_index: 2, title: 'Kỹ thuật & Ứng dụng thực tiễn', description: 'Phân tích các giải thuật trọng tâm và ví dụ mẫu trong đề thi.' },
          { chapter_index: 3, title: 'Chuyên đề nâng cao & Đề thi', description: 'Tổng hợp các dạng bài tập phân loại điểm cao và lưu ý làm bài.' },
        ],
        key_concepts: [
          { concept: 'Nguyên lý cốt lõi', term: 'Nguyên lý cốt lõi', definition: 'Khái niệm nền tảng xuyên suốt toàn bộ học phần.', chapter_index: 1 },
          { concept: 'Kỹ thuật áp dụng', term: 'Kỹ thuật áp dụng', definition: 'Phương pháp giải quyết tình huống và câu hỏi thi điển hình.', chapter_index: 2 },
        ],
        status: 'completed',
        source_document_ids: dynamicDocuments.filter((d) => d.course_id === courseId).map((d) => d.id),
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
      };
      dynamicSummaries[courseId] = generated;
      return envelope(generated, 'Tạo tóm tắt thành công.');
    }
  }

  const courseChaptersListMatch = cleanPath.match(/^\/api\/v1\/courses\/([^/]+)\/chapters$/);
  if (courseChaptersListMatch && method === 'GET') {
    const courseId = courseChaptersListMatch[1];
    if (!dynamicCourseChapters[courseId]) {
      const course = dynamicCourses.find((c) => c.id === courseId) || MOCK_COURSES[0];
      const baseSummary = dynamicSummaries[courseId] || MOCK_COURSE_SUMMARY;
      dynamicCourseChapters[courseId] = (baseSummary.chapters || []).map((ch, idx) => ({
        id: `${courseId}-ch-${ch.chapter_index ?? idx + 1}`,
        course_id: courseId,
        course_title: course.name,
        chapter_index: ch.chapter_index ?? idx + 1,
        title: ch.title,
        short_description: ch.description || ch.summary || '',
        detailed_summary: `## ${ch.title}\n\n${ch.description || ch.summary || 'Nội dung tóm tắt chi tiết chương học.'}`,
        content: `## ${ch.title}\n\n${ch.description || ch.summary || 'Nội dung tóm tắt chi tiết chương học.'}`,
        is_edited: false,
        key_topics: ch.key_topics || [],
        key_concepts: (baseSummary.key_concepts || []).filter(
          (kc) => (kc.chapter_index ?? 1) === (ch.chapter_index ?? idx + 1),
        ),
        source_mode: 'lecture_1to1',
        status: 'ready',
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
      }));
    }
    const items = dynamicCourseChapters[courseId];
    return envelope({
      items,
      total: items.length,
      has_syllabus: false,
      reference_mode: 'content_driven',
      syllabus_status_message: null,
    });
  }

  const courseChapterSummaryPatchMatch = cleanPath.match(
    /^\/api\/v1\/courses\/([^/]+)\/chapters\/([^/]+)\/summary$/,
  );
  if (courseChapterSummaryPatchMatch && method === 'PATCH') {
    const courseId = courseChapterSummaryPatchMatch[1];
    const chapterId = courseChapterSummaryPatchMatch[2];
    const nextContent = typeof bodyObj.content === 'string' ? bodyObj.content.trim() : '';
    const list = dynamicCourseChapters[courseId] || [];
    const foundIdx = list.findIndex(
      (ch) => ch.id === chapterId || String(ch.chapter_index) === chapterId,
    );
    const nowIso = new Date().toISOString();
    if (foundIdx >= 0) {
      const updated: ChapterDetailData = {
        ...list[foundIdx],
        detailed_summary: nextContent,
        content: nextContent,
        is_edited: true,
        updated_at: nowIso,
      };
      list[foundIdx] = updated;
      return envelope(updated, 'Cập nhật tóm tắt chương thành công.');
    }
    const fallbackCh: ChapterDetailData = {
      id: chapterId,
      course_id: courseId,
      course_title: MOCK_COURSES[0].name,
      chapter_index: Number.isNaN(Number(chapterId)) ? 1 : Number(chapterId),
      title: 'Chương 1',
      short_description: nextContent.slice(0, 160),
      detailed_summary: nextContent,
      content: nextContent,
      is_edited: true,
      key_topics: [],
      key_concepts: [],
      source_mode: 'lecture_1to1',
      status: 'ready',
      created_at: nowIso,
      updated_at: nowIso,
    };
    dynamicCourseChapters[courseId] = [fallbackCh];
    return envelope(fallbackCh, 'Cập nhật tóm tắt chương thành công.');
  }

  const courseChapterDetailMatch = cleanPath.match(
    /^\/api\/v1\/courses\/([^/]+)\/chapters\/([^/]+)$/,
  );
  if (courseChapterDetailMatch && method === 'GET') {
    const courseId = courseChapterDetailMatch[1];
    const chapterId = courseChapterDetailMatch[2];
    const list = dynamicCourseChapters[courseId] || [];
    const found = list.find(
      (ch) => ch.id === chapterId || String(ch.chapter_index) === chapterId,
    );
    if (found) {
      return envelope(found);
    }
    const nowIso = new Date().toISOString();
    return envelope({
      id: chapterId,
      course_id: courseId,
      course_title: MOCK_COURSES[0].name,
      chapter_index: Number.isNaN(Number(chapterId)) ? 1 : Number(chapterId),
      title: 'Chương 1: Nội dung trọng tâm',
      short_description: 'Tóm lược kiến thức chương học.',
      detailed_summary: '## Chương 1\n\nNội dung chi tiết chương học.',
      content: '## Chương 1\n\nNội dung chi tiết chương học.',
      is_edited: false,
      key_topics: [],
      key_concepts: [],
      source_mode: 'lecture_1to1',
      status: 'ready',
      created_at: nowIso,
      updated_at: nowIso,
    });
  }

  const courseArchiveMatch = cleanPath.match(/^\/api\/v1\/courses\/([^/]+)\/archive$/);
  if (courseArchiveMatch && method === 'POST') {
    const courseId = courseArchiveMatch[1];
    const target = dynamicCourses.find((c) => c.id === courseId);
    if (target) {
      target.status = target.status === 'archived' ? 'active' : 'archived';
      return envelope(target, 'Cập nhật trạng thái lưu trữ thành công.');
    }
    return envelope({
      ...MOCK_COURSES[0],
      id: courseId,
      status: 'archived',
    });
  }

  const courseQuestionsGenerateMatch = cleanPath.match(
    /^\/api\/v1\/courses\/([^/]+)\/question-banks\/generate$/
  );
  if (courseQuestionsGenerateMatch && method === 'POST') {
    const courseId = courseQuestionsGenerateMatch[1];
    const chapterIdx = typeof bodyObj.chapter_index === 'number' ? bodyObj.chapter_index : 1;
    const chapterName =
      typeof bodyObj.chapter_name === 'string'
        ? bodyObj.chapter_name
        : `Chương ${chapterIdx}`;

    const newBank: PracticeQuestionBankDTO = {
      id: crypto.randomUUID(),
      user_id: MOCK_STUDENT_USER.id,
      course_id: courseId,
      document_id: null,
      name:
        typeof bodyObj.name === 'string'
          ? bodyObj.name
          : `Bài tập AI: ${chapterName}`,
      description: `Bộ câu hỏi luyện tập AI được tạo tự động cho ${chapterName}.`,
      bank_type: 'chapter',
      preset_type: 'practice',
      chapter_index: chapterIdx,
      chapter_name: chapterName,
      questions: MOCK_QUESTIONS,
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
    };
    dynamicQuestionBanks.unshift(newBank);
    return envelope(newBank, 'Tạo bộ câu hỏi theo chương thành công.');
  }

  const singleCourseMatch = cleanPath.match(/^\/api\/v1\/courses\/([^/]+)$/);
  if (singleCourseMatch) {
    const courseId = singleCourseMatch[1];
    const foundIndex = dynamicCourses.findIndex((c) => c.id === courseId);
    const found = foundIndex >= 0 ? dynamicCourses[foundIndex] : {
      ...MOCK_COURSES[0],
      id: courseId,
    };
    if (method === 'GET') {
      return envelope(found);
    }
    if (method === 'PUT' || method === 'PATCH') {
      const updated = { ...found, ...bodyObj, updated_at: new Date().toISOString() };
      if (foundIndex >= 0) {
        dynamicCourses[foundIndex] = updated;
      }
      return envelope(updated, 'Cập nhật môn học thành công.');
    }
    if (method === 'DELETE') {
      if (foundIndex >= 0) {
        dynamicCourses.splice(foundIndex, 1);
      }
      return { success: true, message: 'Đã xóa môn học thành công.' };
    }
  }

  // Assignments
  if (cleanPath === '/api/v1/assignments') {
    if (method === 'GET') {
      const queryParams = new URLSearchParams((ctx.queryString || '').replace(/^\?/, ''));
      const courseIdParam = queryParams.get('course_id');
      const statusParam = queryParams.get('status');
      const priorityParam = queryParams.get('priority');
      const skip = Number(queryParams.get('skip') || 0);
      const limit = Number(queryParams.get('limit') || 50);

      let filtered = [...dynamicAssignments];
      if (courseIdParam) {
        filtered = filtered.filter((a) => a.course_id === courseIdParam);
      }
      if (statusParam) {
        filtered = filtered.filter((a) => a.status === statusParam);
      }
      if (priorityParam) {
        filtered = filtered.filter((a) => a.priority === priorityParam);
      }

      return envelope({
        items: filtered.slice(skip, skip + limit),
        total: filtered.length,
        skip,
        limit,
      });
    }
    if (method === 'POST') {
      const statusVal = typeof bodyObj.status === 'string' ? bodyObj.status : 'pending';
      const created: AssignmentData = {
        id: crypto.randomUUID(),
        course_id: typeof bodyObj.course_id === 'string' ? bodyObj.course_id : dynamicCourses[0]?.id || MOCK_COURSES[0].id,
        title: typeof bodyObj.title === 'string' ? bodyObj.title : 'Bài tập mới',
        description: typeof bodyObj.description === 'string' ? bodyObj.description : null,
        due_at: typeof bodyObj.due_at === 'string' ? bodyObj.due_at : null,
        priority: typeof bodyObj.priority === 'string' ? bodyObj.priority : 'medium',
        status: statusVal,
        completed_at: statusVal === 'completed' ? new Date().toISOString() : null,
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
      };
      dynamicAssignments.unshift(created);
      return envelope(created, 'Tạo bài tập thành công.');
    }
  }

  const singleAssignmentMatch = cleanPath.match(/^\/api\/v1\/assignments\/([^/]+)$/);
  if (singleAssignmentMatch) {
    const assignmentId = singleAssignmentMatch[1];
    const idx = dynamicAssignments.findIndex((a) => a.id === assignmentId);
    const found = idx >= 0 ? dynamicAssignments[idx] : {
      ...MOCK_ASSIGNMENTS[0],
      id: assignmentId,
    };
    if (method === 'GET') {
      return envelope(found);
    }
    if (method === 'PUT' || method === 'PATCH') {
      const nextStatus = typeof bodyObj.status === 'string' ? bodyObj.status : found.status;
      const updated: AssignmentData = {
        ...found,
        ...(bodyObj as Partial<AssignmentData>),
        status: nextStatus,
        completed_at:
          nextStatus === 'completed'
            ? found.completed_at || new Date().toISOString()
            : null,
        updated_at: new Date().toISOString(),
      };
      if (idx >= 0) {
        dynamicAssignments[idx] = updated;
      }
      return envelope(updated, 'Cập nhật bài tập thành công.');
    }
    if (method === 'DELETE') {
      if (idx >= 0) {
        dynamicAssignments.splice(idx, 1);
      }
      return { success: true, message: 'Đã xóa bài tập thành công.' };
    }
  }

  // Exams
  if (cleanPath === '/api/v1/exams') {
    if (method === 'GET') {
      const queryParams = new URLSearchParams((ctx.queryString || '').replace(/^\?/, ''));
      const courseIdParam = queryParams.get('course_id');
      const upcomingOnlyParam = queryParams.get('upcoming_only');
      const skip = Number(queryParams.get('skip') || 0);
      const limit = Number(queryParams.get('limit') || 50);

      let filtered = [...dynamicExams];
      if (courseIdParam) {
        filtered = filtered.filter((e) => e.course_id === courseIdParam);
      }
      if (upcomingOnlyParam === 'true') {
        filtered = filtered.filter((e) => new Date(e.exam_at).getTime() >= Date.now() - 86400000);
      }

      return envelope({
        items: filtered.slice(skip, skip + limit),
        total: filtered.length,
        skip,
        limit,
      });
    }
    if (method === 'POST') {
      const created: ExamData = {
        id: crypto.randomUUID(),
        course_id: typeof bodyObj.course_id === 'string' ? bodyObj.course_id : dynamicCourses[0]?.id || MOCK_COURSES[0].id,
        title: typeof bodyObj.title === 'string' ? bodyObj.title : 'Kỳ thi mới',
        exam_at: typeof bodyObj.exam_at === 'string' ? bodyObj.exam_at : new Date().toISOString(),
        duration_minutes: typeof bodyObj.duration_minutes === 'number' ? bodyObj.duration_minutes : 60,
        location: typeof bodyObj.location === 'string' ? bodyObj.location : null,
        notes: typeof bodyObj.notes === 'string' ? bodyObj.notes : null,
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
      };
      dynamicExams.unshift(created);
      return envelope(created, 'Thêm lịch thi thành công.');
    }
  }

  const singleExamMatch = cleanPath.match(/^\/api\/v1\/exams\/([^/]+)$/);
  if (singleExamMatch) {
    const examId = singleExamMatch[1];
    const idx = dynamicExams.findIndex((e) => e.id === examId);
    const found = idx >= 0 ? dynamicExams[idx] : {
      ...MOCK_EXAMS[0],
      id: examId,
    };
    if (method === 'GET') {
      return envelope(found);
    }
    if (method === 'PUT' || method === 'PATCH') {
      const updated: ExamData = {
        ...found,
        ...(bodyObj as Partial<ExamData>),
        updated_at: new Date().toISOString(),
      };
      if (idx >= 0) {
        dynamicExams[idx] = updated;
      }
      return envelope(updated, 'Cập nhật lịch thi thành công.');
    }
    if (method === 'DELETE') {
      if (idx >= 0) {
        dynamicExams.splice(idx, 1);
      }
      return { success: true, message: 'Đã xóa lịch thi thành công.' };
    }
  }

  // Schedules & Sessions
  if (cleanPath === '/api/v1/schedules') {
    if (method === 'GET') {
      return envelope({
        items: MOCK_SCHEDULES,
        total: MOCK_SCHEDULES.length,
        skip: 0,
        limit: 50,
      });
    }
    if (method === 'POST') {
      return envelope({
        ...MOCK_SCHEDULES[0],
        id: crypto.randomUUID(),
        ...bodyObj,
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
      });
    }
  }

  if (cleanPath === '/api/v1/schedules/sessions' && method === 'GET') {
    return envelope({
      items: MOCK_SESSIONS,
      total: MOCK_SESSIONS.length,
    });
  }

  const singleSessionMatch = cleanPath.match(/^\/api\/v1\/schedules\/sessions\/([^/]+)$/);
  if (singleSessionMatch && method === 'PATCH') {
    return envelope({
      ...MOCK_SESSIONS[0],
      id: singleSessionMatch[1],
      status: typeof bodyObj.status === 'string' ? bodyObj.status : 'completed',
      updated_at: new Date().toISOString(),
    });
  }

  const singleScheduleMatch = cleanPath.match(/^\/api\/v1\/schedules\/([^/]+)$/);
  if (singleScheduleMatch) {
    if (method === 'GET') {
      return envelope({ ...MOCK_SCHEDULES[0], id: singleScheduleMatch[1] });
    }
    if (method === 'DELETE') {
      return { success: true, message: 'Đã xóa thời khóa biểu thành công.' };
    }
  }

  // Calendar
  if (cleanPath === '/api/v1/calendar' && method === 'GET') {
    return envelope(MOCK_CALENDAR_DATA);
  }

  // Documents & Document Tags & Document Summaries
  if (cleanPath === '/api/v1/documents/upload' && method === 'POST') {
    let fileName = 'Tai_lieu_moi.pdf';
    let courseId: string | null = null;
    let title: string | null = null;

    if (typeof FormData !== 'undefined' && ctx.body instanceof FormData) {
      const file = ctx.body.get('file');
      if (file && typeof file === 'object' && 'name' in file) {
        fileName = (file as { name: string }).name;
      }
      title = (ctx.body.get('title') as string) || null;
      courseId = (ctx.body.get('course_id') as string) || null;
    } else if (bodyObj) {
      fileName = (bodyObj.title as string) || 'Tai_lieu_moi.pdf';
      title = (bodyObj.title as string) || null;
      courseId = (bodyObj.course_id as string) || null;
    }

    const docId = crypto.randomUUID();
    const newDoc: DynamicDoc = {
      id: docId,
      user_id: MOCK_STUDENT_USER.id,
      course_id: courseId,
      title: title || fileName,
      original_file_name: fileName,
      storage_object_key: `users/docs/${fileName}`,
      file_type: 'application/pdf',
      file_size_bytes: 2048576,
      page_count: 15,
      status: 'processing',
      total_chunks: 10,
      chunks_processed: 2,
      processing_error_code: null,
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
      download_url: '#',
      tags: ['Tài liệu môn học'],
      uploaded_at_ts: Date.now(),
    };

    dynamicDocuments.unshift(newDoc);
    if (courseId) {
      // 4 seconds to doc embedded + 4 seconds to summary completed
      courseSummaryCompletedAt[courseId] = Date.now() + 8000;
    }

    return envelope(newDoc, 'Tải tài liệu lên thành công.');
  }

  if (cleanPath === '/api/v1/documents' && method === 'GET') {
    const queryParams = new URLSearchParams((ctx.queryString || '').replace(/^\?/, ''));
    const courseIdParam = queryParams.get('course_id');
    const qParam = queryParams.get('q');
    const tagParam = queryParams.get('tag');
    const fileTypeParam = queryParams.get('file_type');
    const statusParam = queryParams.get('status');
    const sortBy = queryParams.get('sort_by') || 'created_at';
    const sortOrder = queryParams.get('sort_order') || 'desc';

    // Cập nhật trạng thái xử lý sau vài giây
    const now = Date.now();
    for (const doc of dynamicDocuments) {
      if (doc.status === 'processing' && doc.uploaded_at_ts) {
        const elapsed = now - doc.uploaded_at_ts;
        if (elapsed > 4000) {
          doc.status = 'embedded';
          doc.chunks_processed = doc.total_chunks;
        } else {
          doc.chunks_processed = Math.min(9, Math.max(2, Math.floor(elapsed / 500) + 2));
        }
      }
    }

    let filtered = [...dynamicDocuments];
    if (courseIdParam && courseIdParam !== 'all') {
      if (courseIdParam === 'unassigned') {
        filtered = filtered.filter((d) => !d.course_id);
      } else {
        filtered = filtered.filter((d) => d.course_id === courseIdParam);
      }
    }
    if (statusParam && statusParam !== 'all') {
      if (statusParam === 'processing') {
        filtered = filtered.filter((d) => d.status === 'processing' || d.status === 'pending');
      } else {
        filtered = filtered.filter((d) => d.status === statusParam);
      }
    }
    if (fileTypeParam && fileTypeParam !== 'all') {
      filtered = filtered.filter((d) =>
        d.file_type?.toLowerCase().includes(fileTypeParam.toLowerCase())
      );
    }
    if (tagParam && tagParam !== 'all') {
      filtered = filtered.filter((d) =>
        d.tags?.some((t) => t.toLowerCase() === tagParam.toLowerCase())
      );
    }
    if (qParam && qParam.trim()) {
      const q = qParam.toLowerCase();
      filtered = filtered.filter(
        (d) =>
          d.title.toLowerCase().includes(q) ||
          d.original_file_name.toLowerCase().includes(q) ||
          d.tags?.some((t) => t.toLowerCase().includes(q))
      );
    }

    filtered.sort((a, b) => {
      const aVal = String((a as unknown as Record<string, unknown>)[sortBy] ?? '');
      const bVal = String((b as unknown as Record<string, unknown>)[sortBy] ?? '');
      return sortOrder === 'asc' ? aVal.localeCompare(bVal) : bVal.localeCompare(aVal);
    });

    return envelope({
      items: filtered,
      total: filtered.length,
      skip: 0,
      limit: 50,
    });
  }

  const docSummariesMatch = cleanPath.match(/^\/api\/v1\/documents\/([^/]+)\/summaries$/);
  if (docSummariesMatch) {
    const docId = docSummariesMatch[1];
    if (!dynamicDocSummaries[docId]) {
      dynamicDocSummaries[docId] = MOCK_SUMMARIES.map((s) => ({
        ...s,
        document_id: docId,
        is_edited: false,
      }));
    }
    if (method === 'GET') {
      return envelope(dynamicDocSummaries[docId]);
    }
    if (method === 'POST') {
      const qp = new URLSearchParams((ctx.queryString || '').replace(/^\?/, ''));
      const summaryType =
        (typeof bodyObj.summary_type === 'string' && bodyObj.summary_type) ||
        qp.get('summary_type') ||
        'general';
      const created: SummaryDTO = {
        ...MOCK_SUMMARIES[0],
        id: crypto.randomUUID(),
        document_id: docId,
        summary_type: summaryType,
        is_edited: false,
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
      };
      dynamicDocSummaries[docId].unshift(created);
      return envelope(created);
    }
  }

  const docTagDeleteMatch = cleanPath.match(/^\/api\/v1\/documents\/([^/]+)\/tags\/([^/]+)$/);
  if (docTagDeleteMatch && method === 'DELETE') {
    const docId = docTagDeleteMatch[1];
    const doc = dynamicDocuments.find((d) => d.id === docId);
    if (doc && doc.tags) {
      doc.tags = doc.tags.filter((t) => t !== docTagDeleteMatch[2]);
    }
    return { success: true, message: 'Đã gỡ nhãn khỏi tài liệu.' };
  }

  const docTagsMatch = cleanPath.match(/^\/api\/v1\/documents\/([^/]+)\/tags$/);
  if (docTagsMatch) {
    if (method === 'GET') {
      const doc = dynamicDocuments.find((d) => d.id === docTagsMatch[1]);
      const tagsList = (doc?.tags || []).map((t, idx) => ({
        id: `tag-${idx}`,
        name: t,
        document_count: 1,
        created_at: new Date().toISOString(),
      }));
      return envelope({ items: tagsList, total: tagsList.length });
    }
    if (method === 'POST') {
      const docId = docTagsMatch[1];
      const tagName = typeof bodyObj.name === 'string' ? bodyObj.name : 'Nhãn mới';
      const doc = dynamicDocuments.find((d) => d.id === docId);
      if (doc) {
        if (!doc.tags) doc.tags = [];
        if (!doc.tags.includes(tagName)) doc.tags.push(tagName);
      }
      return envelope({
        id: crypto.randomUUID(),
        name: tagName,
        document_count: 1,
        created_at: new Date().toISOString(),
      });
    }
  }

  const singleDocMatch = cleanPath.match(/^\/api\/v1\/documents\/([^/]+)$/);
  if (singleDocMatch) {
    if (method === 'GET') {
      const found = dynamicDocuments.find((d) => d.id === singleDocMatch[1]);
      return envelope(found || { ...MOCK_DOCUMENTS[0], id: singleDocMatch[1] });
    }
    if (method === 'DELETE') {
      const idx = dynamicDocuments.findIndex((d) => d.id === singleDocMatch[1]);
      if (idx >= 0) dynamicDocuments.splice(idx, 1);
      return { success: true, message: 'Đã xóa tài liệu thành công.' };
    }
  }

  // Tags
  if (cleanPath === '/api/v1/tags') {
    if (method === 'GET') {
      return envelope({ items: MOCK_TAGS, total: MOCK_TAGS.length });
    }
    if (method === 'POST') {
      return envelope({
        id: crypto.randomUUID(),
        name: typeof bodyObj.name === 'string' ? bodyObj.name : 'Nhãn mới',
        document_count: 0,
        created_at: new Date().toISOString(),
      });
    }
  }

  const singleTagMatch = cleanPath.match(/^\/api\/v1\/tags\/([^/]+)$/);
  if (singleTagMatch && method === 'DELETE') {
    return { success: true, message: 'Đã xóa nhãn thành công.' };
  }

  // Chat
  if (cleanPath === '/api/v1/chat/conversations') {
    if (method === 'GET') {
      return envelope({
        items: dynamicConversations,
        total: dynamicConversations.length,
        skip: 0,
        limit: 50,
      });
    }
    if (method === 'POST') {
      const newConv: ConversationData = {
        id: crypto.randomUUID(),
        user_id: MOCK_STUDENT_USER.id,
        title: typeof bodyObj.title === 'string' ? bodyObj.title : 'Hội thoại mới',
        course_id: typeof bodyObj.course_id === 'string' ? bodyObj.course_id : null,
        conversation_type: typeof bodyObj.conversation_type === 'string' ? bodyObj.conversation_type : 'general',
        message_count: 0,
        last_message_preview: null,
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
      };
      dynamicConversations.unshift(newConv);
      dynamicMessages[newConv.id] = [];
      return envelope(newConv, 'Tạo hội thoại mới thành công.');
    }
  }

  const chatMessagesMatch = cleanPath.match(/^\/api\/v1\/chat\/conversations\/([^/]+)\/messages$/);
  if (chatMessagesMatch && method === 'POST') {
    const convId = chatMessagesMatch[1];
    const content = typeof bodyObj.content === 'string' ? bodyObj.content : '';
    const userMsg: MessageData = {
      id: crypto.randomUUID(),
      conversation_id: convId,
      role: 'user',
      content: content,
      created_at: new Date().toISOString(),
    };

    const docIds = Array.isArray(bodyObj.document_ids) ? bodyObj.document_ids : [];
    const docTitles = dynamicDocuments
      .filter((d) => docIds.includes(d.id))
      .map((d) => d.title);
    const docContextStr = docTitles.length > 0
      ? ` (đối chiếu qua ${docTitles.length} tài liệu đã chọn: ${docTitles.join(', ')})`
      : '';

    const aiMsg: MessageData = {
      id: crypto.randomUUID(),
      conversation_id: convId,
      role: 'assistant',
      content: `Dựa trên tài liệu và kiến thức học phần của bạn${docContextStr}, câu trả lời cho câu hỏi:\n\n1. Về nguyên lý hoạt động: Khái niệm được trình bày chi tiết theo các mục kiến thức cốt lõi.\n2. Về vận dụng: Hãy chú ý định nghĩa điều kiện biên, các cấu trúc dữ liệu liên quan và phương pháp chứng minh giải thuật.\n\nNếu cần đào sâu phần nào, bạn hãy tiếp tục đặt câu hỏi nhé!`,
      model_name: 'gemini-2.0-flash',
      prompt_tokens: 140,
      completion_tokens: 180,
      latency_ms: 720,
      created_at: new Date().toISOString(),
    };

    if (!dynamicMessages[convId]) {
      dynamicMessages[convId] = [];
    }
    dynamicMessages[convId].push(userMsg, aiMsg);

    const conv = dynamicConversations.find((c) => c.id === convId);
    if (conv) {
      conv.message_count = dynamicMessages[convId].length;
      conv.last_message_preview = aiMsg.content.slice(0, 80);
      conv.updated_at = new Date().toISOString();
    }

    return envelope({
      message: aiMsg,
      is_ai_generated: true,
      disclaimer: 'Câu trả lời được hỗ trợ bởi AI, vui lòng đối chiếu lại với giáo trình học phần.',
    });
  }

  const singleConversationMatch = cleanPath.match(/^\/api\/v1\/chat\/conversations\/([^/]+)$/);
  if (singleConversationMatch) {
    const convId = singleConversationMatch[1];
    if (method === 'GET') {
      const conv = dynamicConversations.find((c) => c.id === convId) || {
        ...MOCK_CONVERSATIONS[0],
        id: convId,
      };
      const msgs = dynamicMessages[convId] || [];
      return envelope({
        conversation: conv,
        messages: msgs,
      });
    }
    if (method === 'PATCH') {
      const conv = dynamicConversations.find((c) => c.id === convId);
      const title = typeof bodyObj.title === 'string' ? bodyObj.title : 'Hội thoại';
      if (conv) conv.title = title;
      return envelope(conv || { ...MOCK_CONVERSATIONS[0], id: convId, title });
    }
    if (method === 'DELETE') {
      const idx = dynamicConversations.findIndex((c) => c.id === convId);
      if (idx >= 0) dynamicConversations.splice(idx, 1);
      delete dynamicMessages[convId];
      return { success: true, message: 'Đã xóa cuộc trò chuyện.' };
    }
  }

  // Summaries
  const singleSummaryMatch = cleanPath.match(/^\/api\/v1\/summaries\/([^/]+)$/);
  if (singleSummaryMatch) {
    const sumId = singleSummaryMatch[1];
    if (method === 'GET') {
      for (const list of Object.values(dynamicDocSummaries)) {
        const hit = list.find((s) => s.id === sumId);
        if (hit) return envelope(hit);
      }
      return envelope({ ...MOCK_SUMMARIES[0], id: sumId, is_edited: false });
    }
    if (method === 'PATCH') {
      const nextContent = typeof bodyObj.content === 'string' ? bodyObj.content.trim() : '';
      const nowIso = new Date().toISOString();
      for (const list of Object.values(dynamicDocSummaries)) {
        const idx = list.findIndex((s) => s.id === sumId);
        if (idx >= 0) {
          const updated: SummaryDTO = {
            ...list[idx],
            content: nextContent,
            is_edited: true,
            updated_at: nowIso,
          };
          list[idx] = updated;
          return envelope(updated, 'Đã lưu bản tóm tắt chỉnh sửa.');
        }
      }
      return envelope(
        {
          ...MOCK_SUMMARIES[0],
          id: sumId,
          content: nextContent,
          is_edited: true,
          updated_at: nowIso,
        },
        'Đã lưu bản tóm tắt chỉnh sửa.',
      );
    }
    if (method === 'DELETE') {
      for (const docId of Object.keys(dynamicDocSummaries)) {
        dynamicDocSummaries[docId] = dynamicDocSummaries[docId].filter((s) => s.id !== sumId);
      }
      return { success: true, data: null, message: 'Đã xóa bản tóm tắt.' };
    }
  }

  // Question Banks
  if (cleanPath === '/api/v1/question-banks/generate' && method === 'POST') {
    const documentId = typeof bodyObj.document_id === 'string' ? bodyObj.document_id : null;
    const numQuestions = typeof bodyObj.num_questions === 'number' ? bodyObj.num_questions : 5;
    const qType =
      typeof bodyObj.question_type === 'string' ? bodyObj.question_type : 'multiple_choice';
    const difficulty = typeof bodyObj.difficulty === 'string' ? bodyObj.difficulty : 'medium';

    const doc = dynamicDocuments.find((d) => d.id === documentId);
    const bankId = crypto.randomUUID();

    const generatedQuestions: PracticeQuestionDTO[] = Array.from({ length: numQuestions }).map(
      (_, i) => ({
        id: crypto.randomUUID(),
        question_bank_id: bankId,
        question_type:
          qType === 'mixed' ? (i % 2 === 0 ? 'multiple_choice' : 'essay') : qType,
        content: `Câu ${i + 1} (${difficulty.toUpperCase()}): Phân tích khái niệm và ứng dụng trọng tâm trích xuất từ "${doc?.title || 'Tài liệu môn học'}"`,
        options:
          qType === 'multiple_choice' || (qType === 'mixed' && i % 2 === 0)
            ? [
                'A. Lựa chọn tối ưu theo cấu trúc dữ liệu',
                'B. Lựa chọn xấp xỉ có điều kiện biên',
                'C. Phương án không khả thi trong ngữ cảnh',
                'D. Phương án cần tối ưu thêm bộ nhớ',
              ]
            : null,
        difficulty: difficulty,
        taxonomy_level: 'understand',
        chapter_index: 1,
        chapter_name: 'Trọng tâm tài liệu',
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
      })
    );

    const newBank: PracticeQuestionBankDTO = {
      id: bankId,
      user_id: MOCK_STUDENT_USER.id,
      course_id: doc?.course_id || null,
      document_id: documentId,
      name: `Đề trích xuất: ${doc?.title ? doc.title.slice(0, 30) : 'Tài liệu học tập'} (${numQuestions} câu)`,
      description: `Bộ câu hỏi tự động trích xuất từ tài liệu học tập (${difficulty.toUpperCase()}).`,
      bank_type: 'document_based',
      preset_type: 'document',
      chapter_index: null,
      chapter_name: null,
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
      questions: generatedQuestions,
    };

    dynamicQuestionBanks.unshift(newBank);
    return envelope(newBank, 'Sinh bộ đề từ tài liệu thành công.');
  }

  if (cleanPath === '/api/v1/question-banks') {
    if (method === 'GET') {
      const queryParams = new URLSearchParams((ctx.queryString || '').replace(/^\?/, ''));
      const courseIdParam = queryParams.get('course_id');
      let banks = [...dynamicQuestionBanks];
      if (courseIdParam) {
        banks = banks.filter((b) => b.course_id === courseIdParam);
      }
      return envelope(banks, 'Question banks retrieved successfully.', null);
    }
    if (method === 'POST') {
      const created: PracticeQuestionBankDTO = {
        ...MOCK_QUESTION_BANKS[0],
        id: crypto.randomUUID(),
        name: typeof bodyObj.name === 'string' ? bodyObj.name : 'Bộ đề mới',
      };
      dynamicQuestionBanks.unshift(created);
      return envelope(created);
    }
  }

  const bankQuestionDeleteMatch = cleanPath.match(
    /^\/api\/v1\/question-banks\/([^/]+)\/questions\/([^/]+)$/
  );
  if (bankQuestionDeleteMatch && method === 'DELETE') {
    return { success: true, data: null, message: 'Đã xóa câu hỏi.' };
  }

  const bankQuestionsMatch = cleanPath.match(/^\/api\/v1\/question-banks\/([^/]+)\/questions$/);
  if (bankQuestionsMatch && method === 'POST') {
    return envelope({
      ...MOCK_QUESTIONS[0],
      id: crypto.randomUUID(),
      question_bank_id: bankQuestionsMatch[1],
      content: typeof bodyObj.content === 'string' ? bodyObj.content : MOCK_QUESTIONS[0].content,
    });
  }

  const bankExportMatch = cleanPath.match(/^\/api\/v1\/question-banks\/([^/]+)\/export$/);
  if (bankExportMatch && method === 'GET') {
    const bankId = bankExportMatch[1];
    const qp = new URLSearchParams((ctx.queryString || '').replace(/^\?/, ''));
    const fmt = qp.get('format') === 'docx' ? 'docx' : 'pdf';
    const mode = qp.get('mode') === 'with_answers' ? 'with_answers' : 'questions_only';
    const bank =
      dynamicQuestionBanks.find((b) => b.id === bankId) ?? {
        ...MOCK_QUESTION_BANKS[0],
        id: bankId,
      };
    const course = bank.course_id
      ? dynamicCourses.find((c) => c.id === bank.course_id)
      : undefined;
    return buildQuestionBankExportFile({
      bank,
      course,
      format: fmt,
      mode,
    });
  }

  const singleBankMatch = cleanPath.match(/^\/api\/v1\/question-banks\/([^/]+)$/);
  if (singleBankMatch) {
    const bankId = singleBankMatch[1];
    const found =
      dynamicQuestionBanks.find((b) => b.id === bankId) ?? {
        ...MOCK_QUESTION_BANKS[0],
        id: bankId,
      };
    if (method === 'GET') {
      return envelope(found);
    }
    if (method === 'DELETE') {
      const idx = dynamicQuestionBanks.findIndex((b) => b.id === bankId);
      if (idx >= 0) dynamicQuestionBanks.splice(idx, 1);
      return { success: true, data: null, message: 'Đã xóa ngân hàng câu hỏi.' };
    }
  }

  // Practice
  const startAttemptMatch = cleanPath.match(/^\/api\/v1\/practice\/banks\/([^/]+)\/attempts$/);
  if (startAttemptMatch && method === 'POST') {
    const bankId = startAttemptMatch[1];
    const bank =
      dynamicQuestionBanks.find((b) => b.id === bankId) || MOCK_QUESTION_BANKS[0];
    const newAttemptId = crypto.randomUUID();
    const newAttempt: AttemptDetailDTO = {
      id: newAttemptId,
      user_id: MOCK_STUDENT_USER.id,
      bank_id: bankId,
      bank_name: bank.name,
      status: 'in_progress',
      total_score: null,
      max_score: 10,
      started_at: new Date().toISOString(),
      submitted_at: null,
      graded_at: null,
      questions: bank.questions || MOCK_QUESTIONS,
      results: [],
    };
    dynamicAttempts.unshift(newAttempt);

    return envelope({
      attempt_id: newAttemptId,
      bank_id: bankId,
      bank_name: bank.name,
      status: 'in_progress',
      started_at: newAttempt.started_at,
      max_score: 10,
      question_count: (bank.questions || MOCK_QUESTIONS).length,
    });
  }

  const bankStatsMatch = cleanPath.match(/^\/api\/v1\/practice\/banks\/([^/]+)\/statistics$/);
  if (bankStatsMatch && method === 'GET') {
    return envelope({ ...MOCK_BANK_STATISTICS, bank_id: bankStatsMatch[1] });
  }

  if (cleanPath === '/api/v1/practice/attempts' && method === 'GET') {
    const queryParams = new URLSearchParams((ctx.queryString || '').replace(/^\?/, ''));
    const bankIdParam = queryParams.get('bank_id');
    let attempts = [...dynamicAttempts];
    if (bankIdParam) {
      attempts = attempts.filter((a) => a.bank_id === bankIdParam);
    }
    return envelope(attempts, 'Practice attempts retrieved successfully.', null);
  }

  const attemptExportMatch = cleanPath.match(/^\/api\/v1\/practice\/attempts\/([^/]+)\/export$/);
  if (attemptExportMatch && method === 'GET') {
    const attemptId = attemptExportMatch[1];
    const qp = new URLSearchParams((ctx.queryString || '').replace(/^\?/, ''));
    const fmt = qp.get('format') === 'docx' ? 'docx' : 'pdf';
    const attempt =
      dynamicAttempts.find((a) => a.id === attemptId) ?? {
        ...MOCK_ATTEMPTS[0],
        id: attemptId,
      };
    const bank = dynamicQuestionBanks.find((b) => b.id === attempt.bank_id);
    const course = bank?.course_id
      ? dynamicCourses.find((c) => c.id === bank.course_id)
      : undefined;
    const activeUser = getActiveMockUser();
    return buildAttemptExportFile({
      attempt,
      bank,
      course,
      studentName: activeUser.full_name,
      format: fmt,
    });
  }

  const submitAttemptMatch = cleanPath.match(/^\/api\/v1\/practice\/attempts\/([^/]+)\/submit$/);
  if (submitAttemptMatch && method === 'POST') {
    submissionCount++;
    const attemptId = submitAttemptMatch[1];
    const attempt = dynamicAttempts.find((a) => a.id === attemptId);
    const answers = Array.isArray(bodyObj.answers) ? bodyObj.answers : [];

    const questions = attempt?.questions && attempt.questions.length > 0 ? attempt.questions : MOCK_QUESTIONS;
    const results: AnswerResultDTO[] = questions.map((q) => {
      const userAnsObj = (answers as Array<{ question_id: string; answer_text?: string }>).find(
        (ans) => ans.question_id === q.id
      );
      const isEssay = q.question_type === 'essay';
      const maxScore = isEssay ? 3 : 1;
      const hasAnswer = Boolean(userAnsObj && userAnsObj.answer_text && userAnsObj.answer_text.trim());
      const score = hasAnswer ? (isEssay ? 2.5 : 1) : 0;

      return {
        id: crypto.randomUUID(),
        attempt_id: attemptId,
        question_id: q.id,
        question_type: q.question_type,
        question_content: q.content,
        answer_text: userAnsObj?.answer_text || null,
        score: score,
        max_score: maxScore,
        feedback: hasAnswer
          ? 'Bài làm phân tích đúng trọng tâm kiến thức và bám sát rubric giáo trình.'
          : 'Chưa có câu trả lời.',
        rationale: 'Khái niệm được đối chiếu chính xác theo nội dung giáo trình học phần.',
        reference_answer: isEssay
          ? 'Cần nêu rõ định nghĩa, cấu trúc dữ liệu tương ứng và phân tích độ phức tạp thời gian/bộ nhớ.'
          : 'Phương án tối ưu là lựa chọn A theo chuẩn giáo trình.',
        rubric_breakdown: isEssay
          ? [
              {
                criterion_name: 'Tính đúng đắn của thuật toán',
                max_points: 1.5,
                awarded_points: 1.25,
                comment: 'Trình bày logic rõ ràng, đầy đủ các bước giải thuật.',
              },
              {
                criterion_name: 'Đánh giá độ phức tạp',
                max_points: 1.5,
                awarded_points: 1.25,
                comment: 'Phân tích đúng trường hợp xấu nhất.',
              },
            ]
          : null,
        grader_model: 'gemini-2.0-flash',
        graded_at: new Date().toISOString(),
      };
    });

    const totalScore = results.reduce((acc, r) => acc + (r.score || 0), 0);
    const totalMax = results.reduce((acc, r) => acc + (r.max_score || 1), 0);
    const percentage = Math.round((totalScore / (totalMax || 1)) * 100);

    // Chế độ mô phỏng: Lần chẵn chấm ngay, Lần lẻ chấm sau vài giây (delayed ~5s)
    const isInstant = submissionCount % 2 === 0;

    if (isInstant) {
      if (attempt) {
        attempt.status = 'graded';
        attempt.submitted_at = new Date().toISOString();
        attempt.graded_at = new Date().toISOString();
        attempt.total_score = totalScore;
        attempt.max_score = totalMax;
        attempt.results = results;
      }
      return envelope({
        id: attemptId,
        user_id: MOCK_STUDENT_USER.id,
        question_bank_id: attempt?.bank_id || MOCK_QUESTION_BANKS[0].id,
        status: 'graded',
        total_score: totalScore,
        max_score: totalMax,
        percentage: percentage,
        started_at: attempt?.started_at || new Date().toISOString(),
        submitted_at: new Date().toISOString(),
        graded_at: new Date().toISOString(),
        results: results,
      });
    } else {
      if (attempt) {
        attempt.status = 'grading';
        attempt.submitted_at = new Date().toISOString();
        attempt.graded_at = null;
        attempt.total_score = null;
        attempt.results = [];
        (attempt as any)._pendingResults = results;
        (attempt as any)._pendingTotalScore = totalScore;
        (attempt as any)._pendingMaxScore = totalMax;
        (attempt as any)._pendingPercentage = percentage;
      }
      attemptGradingCompletedAt[attemptId] = Date.now() + 5000;

      return envelope({
        id: attemptId,
        user_id: MOCK_STUDENT_USER.id,
        question_bank_id: attempt?.bank_id || MOCK_QUESTION_BANKS[0].id,
        status: 'grading',
        total_score: null,
        max_score: totalMax,
        percentage: null,
        started_at: attempt?.started_at || new Date().toISOString(),
        submitted_at: new Date().toISOString(),
        graded_at: null,
        results: [],
      });
    }
  }

  const singleAttemptMatch = cleanPath.match(/^\/api\/v1\/practice\/attempts\/([^/]+)$/);
  if (singleAttemptMatch && method === 'GET') {
    const attemptId = singleAttemptMatch[1];
    const attempt = dynamicAttempts.find((a) => a.id === attemptId);
    if (attempt) {
      if (attempt.status === 'grading' && attemptGradingCompletedAt[attemptId]) {
        if (Date.now() >= attemptGradingCompletedAt[attemptId]) {
          attempt.status = 'graded';
          attempt.graded_at = new Date().toISOString();
          attempt.total_score = (attempt as any)._pendingTotalScore ?? 8.5;
          attempt.results = (attempt as any)._pendingResults ?? MOCK_ATTEMPTS[0].results;
          delete attemptGradingCompletedAt[attemptId];

          dynamicNotifications.unshift({
            id: crypto.randomUUID(),
            user_id: MOCK_STUDENT_USER.id,
            notification_type: 'attempt_graded',
            category: 'academic',
            title: 'Bài làm đã được chấm',
            content: `Bài thi "${attempt.bank_name}" của bạn đã có kết quả: ${attempt.total_score} điểm.`,
            channel: 'in_app',
            target_url: `/practice/${attempt.bank_id}/attempt?attempt_id=${attempt.id}`,
            is_read: false,
            created_at: new Date().toISOString(),
          });
        }
      }
      return envelope(attempt);
    }
    return envelope({ ...MOCK_ATTEMPTS[0], id: attemptId });
  }

  // Study Plans
  if (cleanPath === '/api/v1/study-plans/generate' && method === 'POST') {
    const planId = crypto.randomUUID();
    const startDate =
      typeof bodyObj.start_date === 'string' && bodyObj.start_date
        ? bodyObj.start_date
        : '2026-11-10';
    const endDate =
      typeof bodyObj.end_date === 'string' && bodyObj.end_date
        ? bodyObj.end_date
        : '2026-11-24';
    const targetGoals =
      typeof bodyObj.target_goals === 'string' && bodyObj.target_goals.trim()
        ? bodyObj.target_goals.trim()
        : 'Nắm vững lý thuyết trọng tâm và giải thành thạo các dạng bài tập tự luận - trắc nghiệm.';
    const planName =
      typeof bodyObj.name === 'string' && bodyObj.name.trim()
        ? bodyObj.name.trim()
        : `Lộ trình AI đề xuất (${startDate.split('-').reverse().join('/')} - ${endDate.split('-').reverse().join('/')})`;

    const defaultCourseId = dynamicCourses[0]?.id || MOCK_COURSES[0].id;
    const generatedPlan: StudyPlanDTO = {
      id: planId,
      user_id: MOCK_STUDENT_USER.id,
      name: planName,
      description: `Mục tiêu: ${targetGoals}`,
      start_date: startDate,
      end_date: endDate,
      status: 'active',
      generated_by_ai: true,
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
      items: [
        {
          id: crypto.randomUUID(),
          study_plan_id: planId,
          course_id: defaultCourseId,
          title: 'Chặng 1: Hệ thống hóa lý thuyết cốt lõi & công thức trọng tâm',
          description: `Bám sát mục tiêu: ${targetGoals}`,
          scheduled_start: `${startDate}T09:00:00Z`,
          scheduled_end: `${startDate}T10:30:00Z`,
          status: 'pending',
          completed_at: null,
          accepted_at: null,
          display_order: 1,
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
        },
        {
          id: crypto.randomUUID(),
          study_plan_id: planId,
          course_id: defaultCourseId,
          title: 'Chặng 2: Luyện giải bộ câu hỏi phân loại và kiểm tra tốc độ',
          description: 'Thực hành đề trắc nghiệm kết hợp tự luận ngắn và đối chiếu đáp án chi tiết.',
          scheduled_start: `${endDate}T19:00:00Z`,
          scheduled_end: `${endDate}T20:30:00Z`,
          status: 'pending',
          completed_at: null,
          accepted_at: null,
          display_order: 2,
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
        },
      ],
    };
    dynamicStudyPlans.unshift(generatedPlan);
    return envelope(generatedPlan, 'Đã tạo kế hoạch ôn tập bằng AI thành công.');
  }

  if (cleanPath === '/api/v1/study-plans') {
    if (method === 'GET') {
      const queryParams = new URLSearchParams((ctx.queryString || '').replace(/^\?/, ''));
      const statusParam = queryParams.get('status');
      let plans = [...dynamicStudyPlans];
      if (statusParam) {
        plans = plans.filter((p) => p.status === statusParam);
      }
      return envelope(plans, 'Study plans retrieved successfully.', null);
    }
    if (method === 'POST') {
      const planId = crypto.randomUUID();
      const created: StudyPlanDTO = {
        id: planId,
        user_id: MOCK_STUDENT_USER.id,
        name: typeof bodyObj.name === 'string' ? bodyObj.name : 'Kế hoạch học tập mới',
        description: typeof bodyObj.description === 'string' ? bodyObj.description : null,
        start_date: typeof bodyObj.start_date === 'string' ? bodyObj.start_date : '2026-11-10',
        end_date: typeof bodyObj.end_date === 'string' ? bodyObj.end_date : '2026-11-20',
        status: 'active',
        generated_by_ai: false,
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
        items: Array.isArray(bodyObj.items) ? (bodyObj.items as StudyPlanItemDTO[]) : [],
      };
      dynamicStudyPlans.unshift(created);
      return envelope(created, 'Tạo kế hoạch học tập thành công.');
    }
  }

  const planItemActionMatch = cleanPath.match(
    /^\/api\/v1\/study-plans\/([^/]+)\/items\/([^/]+)\/(accept|dismiss|complete)$/
  );
  if (planItemActionMatch && method === 'POST') {
    const planId = planItemActionMatch[1];
    const itemId = planItemActionMatch[2];
    const action = planItemActionMatch[3];
    const nextStatus =
      action === 'accept' ? 'accepted' : action === 'dismiss' ? 'dismissed' : 'completed';

    const plan = dynamicStudyPlans.find((p) => p.id === planId);
    let updatedItem: StudyPlanItemDTO | undefined;
    if (plan && plan.items) {
      const item = plan.items.find((i) => i.id === itemId);
      if (item) {
        item.status = nextStatus;
        if (action === 'accept') item.accepted_at = new Date().toISOString();
        if (action === 'complete') item.completed_at = new Date().toISOString();
        item.updated_at = new Date().toISOString();
        updatedItem = { ...item };
      }
    }

    return envelope(
      updatedItem || {
        ...MOCK_STUDY_PLANS[0].items![0],
        study_plan_id: planId,
        id: itemId,
        status: nextStatus,
      },
      'Cập nhật chặng học tập thành công.'
    );
  }

  const planItemBulkMatch = cleanPath.match(/^\/api\/v1\/study-plans\/([^/]+)\/items\/bulk$/);
  if (planItemBulkMatch && method === 'POST') {
    const planId = planItemBulkMatch[1];
    const action = typeof bodyObj.action === 'string' ? bodyObj.action : 'accept';
    const itemIds = Array.isArray(bodyObj.item_ids) ? (bodyObj.item_ids as string[]) : null;
    const nextStatus =
      action === 'accept' ? 'accepted' : action === 'dismiss' ? 'dismissed' : 'completed';

    let updatedCount = 0;
    const plan = dynamicStudyPlans.find((p) => p.id === planId);
    if (plan && plan.items) {
      plan.items.forEach((item) => {
        if (
          (itemIds && itemIds.includes(item.id)) ||
          (!itemIds && item.status === 'pending')
        ) {
          item.status = nextStatus;
          if (action === 'accept') item.accepted_at = new Date().toISOString();
          if (action === 'complete') item.completed_at = new Date().toISOString();
          item.updated_at = new Date().toISOString();
          updatedCount++;
        }
      });
    }
    return envelope({ updated_count: updatedCount }, `Đã cập nhật ${updatedCount} chặng học tập.`);
  }

  const planItemPatchMatch = cleanPath.match(/^\/api\/v1\/study-plans\/([^/]+)\/items\/([^/]+)$/);
  if (planItemPatchMatch && method === 'PATCH') {
    const planId = planItemPatchMatch[1];
    const itemId = planItemPatchMatch[2];
    const nextStatus = typeof bodyObj.status === 'string' ? bodyObj.status : 'accepted';

    const plan = dynamicStudyPlans.find((p) => p.id === planId);
    let updatedItem: StudyPlanItemDTO | undefined;
    if (plan && plan.items) {
      const item = plan.items.find((i) => i.id === itemId);
      if (item) {
        item.status = nextStatus;
        item.updated_at = new Date().toISOString();
        updatedItem = { ...item };
      }
    }

    return envelope(
      updatedItem || {
        ...MOCK_STUDY_PLANS[0].items![0],
        study_plan_id: planId,
        id: itemId,
        status: nextStatus,
      }
    );
  }

  const singleStudyPlanMatch = cleanPath.match(/^\/api\/v1\/study-plans\/([^/]+)$/);
  if (singleStudyPlanMatch) {
    const planId = singleStudyPlanMatch[1];
    const idx = dynamicStudyPlans.findIndex((p) => p.id === planId);
    if (method === 'GET') {
      const found = idx >= 0 ? dynamicStudyPlans[idx] : { ...MOCK_STUDY_PLANS[0], id: planId };
      return envelope(found);
    }
    if (method === 'DELETE') {
      if (idx >= 0) {
        dynamicStudyPlans.splice(idx, 1);
      }
      return { success: true, data: null, message: 'Đã xóa kế hoạch học tập.' };
    }
  }

  // Progress
  if (cleanPath === '/api/v1/progress/dashboard' && method === 'GET') {
    return envelope(MOCK_DASHBOARD_PROGRESS);
  }

  if (cleanPath === '/api/v1/progress/courses' && method === 'GET') {
    return envelope(MOCK_COURSE_PROGRESS);
  }

  if (cleanPath === '/api/v1/progress/recalculate' && method === 'POST') {
    return envelope(MOCK_COURSE_PROGRESS);
  }

  const singleCourseProgressMatch = cleanPath.match(/^\/api\/v1\/progress\/courses\/([^/]+)$/);
  if (singleCourseProgressMatch && method === 'GET') {
    return envelope({
      ...MOCK_COURSE_PROGRESS[0],
      course_id: singleCourseProgressMatch[1],
    });
  }

  // Jobs
  const singleJobMatch = cleanPath.match(/^\/api\/v1\/jobs\/([^/]+)$/);
  if (singleJobMatch && method === 'GET') {
    return envelope({ ...MOCK_JOB, id: singleJobMatch[1] });
  }

  // Notifications
  if (cleanPath === '/api/v1/notifications' && method === 'GET') {
    const queryParams = new URLSearchParams((ctx.queryString || '').replace(/^\?/, ''));
    const isReadParam = queryParams.get('is_read');
    const categoryParam = queryParams.get('category');
    const skip = Number(queryParams.get('skip') || 0);
    const limit = Number(queryParams.get('limit') || 50);

    let filtered = [...dynamicNotifications];
    if (isReadParam === 'true') {
      filtered = filtered.filter((n) => n.is_read === true);
    } else if (isReadParam === 'false') {
      filtered = filtered.filter((n) => n.is_read === false);
    }
    if (categoryParam && categoryParam !== 'all') {
      filtered = filtered.filter((n) => n.category === categoryParam);
    }

    return envelope({
      items: filtered.slice(skip, skip + limit),
      total: filtered.length,
      skip,
      limit,
    });
  }

  if (cleanPath === '/api/v1/notifications/unread-count' && method === 'GET') {
    const unread = dynamicNotifications.filter((n) => !n.is_read).length;
    return envelope({ unread_count: unread });
  }

  if (cleanPath === '/api/v1/notifications/mark-all-read' && method === 'POST') {
    dynamicNotifications.forEach((n) => {
      n.is_read = true;
    });
    return envelope({ updated_count: dynamicNotifications.length }, 'Đã đánh dấu đọc tất cả thông báo.');
  }

  const markReadMatch = cleanPath.match(/^\/api\/v1\/notifications\/([^/]+)\/read$/);
  if (markReadMatch && method === 'PATCH') {
    const notif = dynamicNotifications.find((n) => n.id === markReadMatch[1]);
    if (notif) notif.is_read = true;
    return envelope(
      notif || {
        ...MOCK_NOTIFICATIONS[0],
        id: markReadMatch[1],
        is_read: true,
      },
      'Đã đánh dấu đã đọc.'
    );
  }

  const singleNotificationMatch = cleanPath.match(/^\/api\/v1\/notifications\/([^/]+)$/);
  if (singleNotificationMatch && method === 'DELETE') {
    const idx = dynamicNotifications.findIndex((n) => n.id === singleNotificationMatch[1]);
    if (idx >= 0) {
      dynamicNotifications.splice(idx, 1);
    }
    return { success: true, message: 'Đã xóa thông báo.' };
  }

  // Payments
  if (cleanPath === '/api/v1/payments/create-qr' && method === 'POST') {
    const planCode = typeof bodyObj.plan_code === 'string' ? bodyObj.plan_code : 'pro';
    const paymentId = crypto.randomUUID();
    const refCode = `EDUPRO_${Math.floor(100000 + Math.random() * 900000)}`;
    const qrData: PaymentQRData = {
      payment_id: paymentId,
      reference_code: refCode,
      amount_vnd: 50000,
      qr_url: `https://img.vietqr.io/image/MB-0123456789-compact2.png?amount=50000&addInfo=${refCode}`,
      account_number: '0123456789',
      bank_name: 'MBBank',
      status: 'pending',
    };
    dynamicPayments[paymentId] = {
      payment_id: paymentId,
      reference_code: refCode,
      amount_vnd: 50000,
      status: 'pending',
      paid_at: null,
      plan_code: planCode,
    };
    // Simulate payment completing after ~6 seconds (2 polling intervals of 3s)
    paymentCompletedAt[paymentId] = Date.now() + 6000;
    return envelope(qrData, 'Đã khởi tạo mã VietQR thanh toán.');
  }

  const paymentStatusMatch = cleanPath.match(/^\/api\/v1\/payments\/([^/]+)\/status$/);
  if (paymentStatusMatch && method === 'GET') {
    const paymentId = paymentStatusMatch[1];
    const currentPayment = dynamicPayments[paymentId] || {
      ...MOCK_PAYMENT_STATUS,
      payment_id: paymentId,
    };

    if (
      currentPayment.status === 'pending' &&
      paymentCompletedAt[paymentId] &&
      Date.now() >= paymentCompletedAt[paymentId]
    ) {
      currentPayment.status = 'completed';
      currentPayment.paid_at = new Date().toISOString();
      delete paymentCompletedAt[paymentId];

      // Upgrade subscription to Pro
      const nowIso = new Date().toISOString();
      const endsIso = new Date(Date.now() + 30 * 86400000).toISOString();
      dynamicSubscription = {
        id: crypto.randomUUID(),
        plan_code: 'pro',
        plan_name: 'Gói Nâng Cao (Pro)',
        status: 'active',
        starts_at: nowIso,
        ends_at: endsIso,
        is_active: true,
        days_remaining: 30,
      };
      MOCK_STUDENT_USER.current_plan_code = 'pro';
      dynamicSubscriptionHistory.unshift({ ...dynamicSubscription });
    }

    return envelope(currentPayment);
  }

  if (cleanPath === '/api/v1/payments/sepay/webhook' && method === 'POST') {
    return envelope({ processed: true, status: 'completed', outcome: 'upgraded_to_pro' });
  }

  // Subscriptions
  if (cleanPath === '/api/v1/subscriptions/current' && method === 'GET') {
    return envelope(dynamicSubscription);
  }

  if (cleanPath === '/api/v1/subscriptions/history' && method === 'GET') {
    return envelope(dynamicSubscriptionHistory);
  }

  if (cleanPath === '/api/v1/subscriptions/cancel' && method === 'POST') {
    dynamicSubscription = {
      id: crypto.randomUUID(),
      plan_code: 'free',
      plan_name: 'Gói Miễn Phí (Free)',
      status: 'active',
      starts_at: new Date().toISOString(),
      ends_at: null,
      is_active: true,
      days_remaining: 0,
    };
    MOCK_STUDENT_USER.current_plan_code = 'free';
    dynamicSubscriptionHistory.unshift({ ...dynamicSubscription });
    return envelope(dynamicSubscription, 'Đã hủy gói Pro và chuyển về gói Miễn Phí.');
  }

  // Admin Users
  if (cleanPath === '/api/v1/admin/users' && method === 'GET') {
    const queryParams = new URLSearchParams((ctx.queryString || '').replace(/^\?/, ''));
    const page = Math.max(1, Number(queryParams.get('page') || 1));
    const pageSize = Math.max(1, Number(queryParams.get('page_size') || 20));
    const search = queryParams.get('search')?.trim().toLowerCase() || '';
    const isActiveParam = queryParams.get('is_active');
    const planCodeParam = queryParams.get('plan_code');

    let filtered = [...dynamicAdminStudents];
    if (search) {
      filtered = filtered.filter(
        (s) =>
          s.full_name.toLowerCase().includes(search) ||
          s.email.toLowerCase().includes(search) ||
          (s.display_name && s.display_name.toLowerCase().includes(search))
      );
    }
    if (isActiveParam === 'true') {
      filtered = filtered.filter((s) => s.is_active === true);
    } else if (isActiveParam === 'false') {
      filtered = filtered.filter((s) => s.is_active === false);
    }
    if (planCodeParam) {
      filtered = filtered.filter((s) => s.current_plan_code === planCodeParam);
    }

    const totalCount = filtered.length;
    const totalPages = Math.max(1, Math.ceil(totalCount / pageSize));
    const startIdx = (page - 1) * pageSize;
    const pagedItems = filtered.slice(startIdx, startIdx + pageSize);

    const meta: PaginationMeta = {
      page,
      page_size: pageSize,
      total_count: totalCount,
      total_pages: totalPages,
    };
    return envelope(pagedItems, 'Student accounts retrieved successfully.', meta);
  }

  const adminUserStatusMatch = cleanPath.match(/^\/api\/v1\/admin\/users\/([^/]+)\/status$/);
  if (adminUserStatusMatch && method === 'PATCH') {
    const userId = adminUserStatusMatch[1];
    const nextActive = typeof bodyObj.is_active === 'boolean' ? bodyObj.is_active : true;
    const target = dynamicAdminStudents.find((s) => s.id === userId);
    if (target) {
      target.is_active = nextActive;
    }
    const detail: StudentDetailData = {
      ...MOCK_ADMIN_STUDENT_DETAIL,
      ...(target || {}),
      id: userId,
      is_active: nextActive,
      updated_at: new Date().toISOString(),
    };
    return envelope(detail, 'Cập nhật trạng thái tài khoản thành công.');
  }

  const adminUserPlanMatch = cleanPath.match(/^\/api\/v1\/admin\/users\/([^/]+)\/plan$/);
  if (adminUserPlanMatch && method === 'PATCH') {
    const userId = adminUserPlanMatch[1];
    const nextPlan = typeof bodyObj.plan_code === 'string' ? bodyObj.plan_code : 'pro';
    const durationDays = typeof bodyObj.duration_days === 'number' ? bodyObj.duration_days : 30;
    const target = dynamicAdminStudents.find((s) => s.id === userId);
    if (target) {
      target.current_plan_code = nextPlan;
    }
    const detail: StudentDetailData = {
      ...MOCK_ADMIN_STUDENT_DETAIL,
      ...(target || {}),
      id: userId,
      current_plan_code: nextPlan,
      updated_at: new Date().toISOString(),
      subscription: {
        id: MOCK_ADMIN_STUDENT_DETAIL.subscription?.id || crypto.randomUUID(),
        plan_code: nextPlan,
        plan_name: nextPlan === 'pro' ? 'Gói Nâng Cao (Pro)' : 'Gói Miễn Phí (Free)',
        status: 'active',
        starts_at: new Date().toISOString(),
        ends_at:
          nextPlan === 'pro'
            ? new Date(Date.now() + durationDays * 86400000).toISOString()
            : null,
        is_active: true,
        days_remaining: nextPlan === 'pro' ? durationDays : 0,
      },
    };
    return envelope(detail, 'Đổi gói dịch vụ thành công.');
  }

  const adminUserDetailMatch = cleanPath.match(/^\/api\/v1\/admin\/users\/([^/]+)$/);
  if (adminUserDetailMatch && method === 'GET') {
    const userId = adminUserDetailMatch[1];
    const target = dynamicAdminStudents.find((s) => s.id === userId);
    const detail: StudentDetailData = {
      ...MOCK_ADMIN_STUDENT_DETAIL,
      ...(target || {}),
      id: userId,
      profile: {
        ...MOCK_STUDENT_PROFILE,
        user_id: userId,
        full_name: target?.full_name || MOCK_ADMIN_STUDENT_DETAIL.full_name,
        display_name: target?.display_name || MOCK_ADMIN_STUDENT_DETAIL.display_name,
        university: target?.university || MOCK_STUDENT_PROFILE.university,
        major: target?.major || MOCK_STUDENT_PROFILE.major,
      },
      subscription: {
        ...MOCK_SUBSCRIPTION_CURRENT,
        plan_code: target?.current_plan_code || MOCK_ADMIN_STUDENT_DETAIL.current_plan_code,
        plan_name:
          (target?.current_plan_code || MOCK_ADMIN_STUDENT_DETAIL.current_plan_code) === 'pro'
            ? 'Gói Nâng Cao (Pro)'
            : 'Gói Miễn Phí (Free)',
        days_remaining:
          (target?.current_plan_code || MOCK_ADMIN_STUDENT_DETAIL.current_plan_code) === 'pro'
            ? 30
            : 0,
      },
    };
    return envelope(detail);
  }

  // Admin Quotas & AI Quotas
  if (
    (cleanPath === '/api/v1/admin/ai/quotas' || cleanPath === '/api/v1/admin/quotas') &&
    method === 'GET'
  ) {
    return envelope(dynamicQuotaPolicies);
  }

  const quotaUpdateMatch = cleanPath.match(
    /^\/api\/v1\/admin\/(?:ai\/)?quotas\/([^/]+)$/
  );
  if (quotaUpdateMatch && method === 'PATCH') {
    const planCode = quotaUpdateMatch[1];
    const idx = dynamicQuotaPolicies.findIndex((q) => q.plan_code === planCode);
    const found = idx >= 0 ? dynamicQuotaPolicies[idx] : dynamicQuotaPolicies[0];
    const updated: QuotaPolicyData = {
      ...found,
      plan_code: planCode,
      ...(bodyObj as Partial<QuotaPolicyData>),
      updated_at: new Date().toISOString(),
    };
    if (idx >= 0) {
      dynamicQuotaPolicies[idx] = updated;
    }
    return envelope(updated, 'Cập nhật chính sách hạn mức thành công.');
  }

  if (cleanPath === '/api/v1/admin/ai/analytics' && method === 'GET') {
    return envelope(MOCK_AI_ANALYTICS, 'AI usage analytics retrieved successfully.', null);
  }

  if (cleanPath === '/api/v1/admin/ai/top-users' && method === 'GET') {
    const queryParams = new URLSearchParams((ctx.queryString || '').replace(/^\?/, ''));
    const limit = Math.max(1, Number(queryParams.get('limit') || 10));
    return envelope(
      MOCK_TOP_AI_USERS.slice(0, limit),
      'Top AI consumers retrieved successfully.',
      null
    );
  }

  if (cleanPath === '/api/v1/admin/ai/logs' && method === 'GET') {
    const queryParams = new URLSearchParams((ctx.queryString || '').replace(/^\?/, ''));
    const page = Math.max(1, Number(queryParams.get('page') || 1));
    const pageSize = Math.max(1, Number(queryParams.get('page_size') || 50));
    const featureParam = queryParams.get('feature');
    const statusParam = queryParams.get('request_status') || queryParams.get('status');
    const userIdParam = queryParams.get('user_id');

    let filtered = [...MOCK_AI_LOGS];
    if (featureParam) {
      filtered = filtered.filter((l) => l.feature === featureParam);
    }
    if (statusParam) {
      filtered = filtered.filter((l) => l.request_status === statusParam);
    }
    if (userIdParam) {
      filtered = filtered.filter((l) => l.user_id.includes(userIdParam));
    }

    const totalCount = filtered.length;
    const totalPages = Math.max(1, Math.ceil(totalCount / pageSize));
    const startIdx = (page - 1) * pageSize;
    const paged = filtered.slice(startIdx, startIdx + pageSize);

    const meta: PaginationMeta = {
      page,
      page_size: pageSize,
      total_count: totalCount,
      total_pages: totalPages,
    };
    return envelope(paged, 'AI telemetry logs retrieved successfully.', meta);
  }

  // Admin System
  if (cleanPath === '/api/v1/admin/system/overview' && method === 'GET') {
    return envelope(MOCK_SYSTEM_OVERVIEW, 'System overview retrieved successfully.', {});
  }

  if (cleanPath === '/api/v1/admin/system/storage' && method === 'GET') {
    return envelope(MOCK_SYSTEM_STORAGE, 'System storage report retrieved successfully.', {});
  }

  if (cleanPath === '/api/v1/admin/system/storage/top-users' && method === 'GET') {
    const queryParams = new URLSearchParams((ctx.queryString || '').replace(/^\?/, ''));
    const limit = Math.max(1, Number(queryParams.get('limit') || 10));
    return envelope(
      MOCK_TOP_STORAGE_USERS.slice(0, limit),
      'Top storage users retrieved successfully.',
      {}
    );
  }

  if (cleanPath === '/api/v1/admin/system/jobs' && method === 'GET') {
    const queryParams = new URLSearchParams((ctx.queryString || '').replace(/^\?/, ''));
    const days = Number(queryParams.get('days') || 30);
    return envelope(
      { ...MOCK_SYSTEM_JOBS, days },
      'System jobs telemetry report retrieved successfully.',
      {}
    );
  }

  return envelope({}, 'Mock endpoint processed.');
}
