export type LearnerPersonaId = 'it_student' | 'cert_learner' | 'working_pro';

export interface PersonaShowcaseData {
  id: LearnerPersonaId;
  label: string;
  roleDescription: string;
  courseCode: string;
  courseName: string;
  progressPercent: number;
  documentName: string;
  documentChunks: string;
  summaryConceptTerm: string;
  summaryConceptDef: string;
  sampleQuestion: string;
  sampleAnswer: string;
  upcomingTask: string;
  upcomingDate: string;
  urgencyLevel: 'safe' | 'warning' | 'danger';
}

export interface WorkflowStepData {
  stepNumber: string;
  id: 'upload' | 'rag_chat' | 'practice' | 'study_plan';
  title: string;
  subtitle: string;
  description: string;
  outcomes: string[];
}

export const PERSONA_SHOWCASES: PersonaShowcaseData[] = [
  {
    id: 'it_student',
    label: 'Sinh viên & Tự học',
    roleDescription: 'Hệ thống hóa giáo trình thuật toán, cơ sở dữ liệu và luyện giải bài tập tuần.',
    courseCode: 'CS201',
    courseName: 'Cấu trúc Dữ liệu và Giải thuật',
    progressPercent: 70,
    documentName: 'Giao_Trinh_Cau_Truc_Du_Lieu_AVL.pdf',
    documentChunks: '24/24 phân đoạn • Đã nhúng vector',
    summaryConceptTerm: 'Cây nhị phân tự cân bằng (AVL Tree)',
    summaryConceptDef:
      'Cây tìm kiếm nhị phân duy trì hiệu chiều cao giữa hai cây con của mọi nút không vượt quá 1, đảm bảo tìm kiếm O(log n).',
    sampleQuestion: 'Khi nào cần thực hiện phép quay kép Trái-Phải (Left-Right Rotation) trên cây AVL?',
    sampleAnswer:
      'Phép quay kép Trái-Phải được thực hiện khi nút mất cân bằng có hệ số cân bằng +2 (lệch trái) nhưng cây con trái của nó lại có hệ số cân bằng -1 (lệch phải).',
    upcomingTask: 'Bài tập lớn số 1: Cài đặt Cây đỏ đen (Red-Black Tree)',
    upcomingDate: '12/11/2026',
    urgencyLevel: 'warning',
  },
  {
    id: 'cert_learner',
    label: 'Ôn thi Chứng chỉ',
    roleDescription: 'Tóm tắt tài liệu ôn thi chuyên ngành, tự động sinh đề trắc nghiệm kiểm tra từng chương.',
    courseCode: 'CLOUD102',
    courseName: 'Kiến trúc Điện toán Đám mây & Bảo mật',
    progressPercent: 82,
    documentName: 'Tai_Lieu_Thiet_Ke_Ha_Tang_Cloud.pdf',
    documentChunks: '32/32 phân đoạn • Đã nhúng vector',
    summaryConceptTerm: 'Nguyên lý Đặc quyền Tối thiểu (Least Privilege)',
    summaryConceptDef:
      'Cấp cho mỗi định danh (người dùng hoặc dịch vụ) đúng những quyền hạn tối thiểu cần thiết để thực hiện tác vụ.',
    sampleQuestion: 'Sự khác biệt cốt lõi giữa Security Group và Network ACL trong mạng đám mây là gì?',
    sampleAnswer:
      'Security Group hoạt động ở cấp độ máy ảo và có trạng thái (stateful), trong khi Network ACL hoạt động ở cấp độ phân mạng (subnet) và không lưu trạng thái (stateless).',
    upcomingTask: 'Đề thi thử tổng hợp: Bảo mật Hạ tầng & Phân quyền IAM',
    upcomingDate: '20/11/2026',
    urgencyLevel: 'safe',
  },
  {
    id: 'working_pro',
    label: 'Người đi làm',
    roleDescription: 'Lập lộ trình tự học buổi tối, hỏi đáp nhanh tài liệu kỹ thuật và kiểm tra mức độ nắm bài.',
    courseCode: 'DATA305',
    courseName: 'Tối ưu hóa Truy vấn & Phân tích Dữ liệu',
    progressPercent: 58,
    documentName: 'ToiUuHoa_TruyVan_BTree_Index.pdf',
    documentChunks: '18/18 phân đoạn • Đã nhúng vector',
    summaryConceptTerm: 'Chỉ mục kết hợp (Composite B-Tree Index)',
    summaryConceptDef:
      'Chỉ mục được tạo trên nhiều cột theo thứ tự ưu tiên từ trái sang phải, giúp tăng tốc truy vấn lọc kết hợp và sắp xếp.',
    sampleQuestion: 'Tại sao mệnh đề WHERE chỉ lọc cột thứ hai trong Composite Index lại không tận dụng được B-Tree?',
    sampleAnswer:
      'Vì B-Tree sắp xếp khóa theo thứ tự cột đầu tiên trước; nếu bỏ qua cột dẫn đầu (leftmost prefix), hệ thống không thể thu hẹp phạm vi nhánh tìm kiếm.',
    upcomingTask: 'Thực hành phân tích EXPLAIN ANALYZE trên bảng 1 triệu dòng',
    upcomingDate: '08/11/2026',
    urgencyLevel: 'danger',
  },
];

export const WORKFLOW_STEPS: WorkflowStepData[] = [
  {
    stepNumber: '01',
    id: 'upload',
    title: 'Tập trung khóa học & tài liệu học tập',
    subtitle: 'Quản lý môn học & Kho tài liệu trực tuyến',
    description:
      'Tạo khóa học trực tuyến theo từng đợt học, tải lên giáo trình PDF/DOCX/TXT và gắn nhãn phân loại. Hệ thống tự động bóc tách phân đoạn (chunks) và lập chỉ mục phục vụ tra cứu.',
    outcomes: [
      'Theo dõi trạng thái xử lý tài liệu trực tiếp (tổng số phân đoạn đã xử lý)',
      'Tự động bóc tách phân đoạn (chunks) và nhúng vector phục vụ tra cứu thông minh',
      'Quản lý nhãn (tags) và lọc tài liệu tức thì theo môn học, định dạng, trạng thái',
    ],
  },
  {
    stepNumber: '02',
    id: 'rag_chat',
    title: 'Hỏi đáp chuyên sâu bám sát tài liệu (RAG AI)',
    subtitle: 'Trợ lý AI cá nhân hóa theo ngữ cảnh tài liệu',
    description:
      'Chọn một hoặc nhiều tài liệu cụ thể trong khóa học để đặt câu hỏi. Trợ lý AI phân tích ngữ cảnh từ chính tài liệu bạn cung cấp để giải thích khái niệm, công thức và ví dụ.',
    outcomes: [
      'Bộ chọn đa tài liệu linh hoạt ngay trong khung hội thoại',
      'Lưu trữ lịch sử hội thoại theo từng chủ đề để ôn tập lại bất cứ lúc nào',
      'Hiển thị minh bạch mô hình AI xử lý và khuyến nghị học thuật rõ ràng',
    ],
  },
  {
    stepNumber: '03',
    id: 'practice',
    title: 'Sinh đề tự động & Luyện tập chủ động',
    subtitle: 'Ngân hàng đề trắc nghiệm, tự luận & chấm điểm AI',
    description:
      'Khởi tạo bộ đề luyện tập trực tiếp từ tài liệu đã sẵn sàng hoặc theo chủ đề tự chọn. Hỗ trợ câu hỏi trắc nghiệm, tự luận hoặc kết hợp với số lượng và độ khó tùy chỉnh.',
    outcomes: [
      'Làm bài trực tuyến có đồng hồ bấm giờ và bảng chuyển nhanh câu hỏi',
      'Chấm điểm tự động kèm giải thích chi tiết và nhận xét cho từng câu trả lời',
      'Thống kê điểm trung bình, điểm cao nhất và lịch sử các lượt làm bài',
    ],
  },
  {
    stepNumber: '04',
    id: 'study_plan',
    title: 'Hoạch định lộ trình & Quản lý hạn nộp',
    subtitle: 'Kế hoạch học tập AI, Bài tập & Thời khóa biểu',
    description:
      'Nhập mục tiêu và khoảng thời gian để AI đề xuất lộ trình ôn tập chia theo từng nhiệm vụ cụ thể. Kết hợp quản lý hạn bài tập, lịch kiểm tra trực tuyến và thời khóa biểu.',
    outcomes: [
      'Duyệt, chấp nhận hoặc điều chỉnh từng nhiệm vụ trong kế hoạch học tập do AI sinh',
      'Cảnh báo hạn nộp trực quan bằng biểu tượng đồng hồ 3 mức độ (Xanh, Vàng, Đỏ)',
      'Theo dõi tiến độ hoàn thành từng khóa học trực quan trên bảng điều khiển Bento',
    ],
  },
];

export function getPersonaShowcase(id: LearnerPersonaId): PersonaShowcaseData {
  return PERSONA_SHOWCASES.find((p) => p.id === id) ?? PERSONA_SHOWCASES[0];
}

export function getWorkflowStep(id: WorkflowStepData['id']): WorkflowStepData {
  return WORKFLOW_STEPS.find((s) => s.id === id) ?? WORKFLOW_STEPS[0];
}
