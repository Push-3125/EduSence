import type { CourseData, CourseSummaryData, DocumentData } from '../../types';

export interface SuggestedPromptsParams {
  selectedCourse?: CourseData | null;
  summary?: CourseSummaryData | null;
  documents?: DocumentData[];
  courses?: CourseData[];
}

/**
 * Strips common file extensions (.pdf, .docx, .txt, etc.) from document titles for clean presentation.
 */
export function cleanDocumentTitle(title?: string | null): string {
  if (!title) return '';
  return title.replace(/\.(pdf|docx|txt|pptx|xlsx)$/i, '').trim();
}

/**
 * Builds dynamic, course-aware suggested prompts based on the selected course,
 * its extracted summary (chapters & key concepts), ready documents, or student courses.
 */
export function buildSuggestedPrompts(params: SuggestedPromptsParams): string[] {
  const { selectedCourse, summary, documents = [], courses = [] } = params;

  // Case 1: A specific course is selected
  if (selectedCourse) {
    const prompts: string[] = [];
    const courseName = selectedCourse.name;

    // 1. Prompts from Key Concepts (if available)
    if (summary?.key_concepts && summary.key_concepts.length > 0) {
      for (const item of summary.key_concepts) {
        if (!item?.concept) continue;
        const concept = item.concept.trim();
        // If concept matches the course name closely, format as foundational doctrine
        if (concept.toLowerCase() === courseName.toLowerCase()) {
          prompts.push(
            `Khái quát bản chất và các nguồn gốc hình thành của ${concept} theo giáo trình`
          );
        } else {
          prompts.push(`Phân tích luận điểm "${concept}" trong môn ${courseName}`);
        }
        if (prompts.length >= 2) break;
      }
    }

    // 2. Prompts from Chapters (if available)
    if (summary?.chapters && summary.chapters.length > 0) {
      for (const ch of summary.chapters) {
        if (!ch?.title) continue;
        const chTitle = ch.title.trim();
        prompts.push(`Nội dung cốt lõi và trọng tâm ôn thi của "${chTitle}"`);
        if (prompts.length >= 3) break;
      }
    }

    // 3. Prompts from Uploaded Ready Documents
    if (documents.length > 0) {
      const docTitle = cleanDocumentTitle(documents[0].title);
      if (docTitle) {
        prompts.push(`Tóm tắt các luận điểm trọng tâm trong tài liệu "${docTitle}"`);
      }
      if (documents.length > 1 && prompts.length < 4) {
        const docTitle2 = cleanDocumentTitle(documents[1].title);
        if (docTitle2) {
          prompts.push(`Những câu hỏi ôn tập then chốt từ tài liệu "${docTitle2}"`);
        }
      }
    }

    // 4. Fallback prompts specific to this course
    if (prompts.length < 3) {
      prompts.push(`Trọng tâm ôn thi và kiến thức cốt lõi của môn ${courseName}`);
      prompts.push(`Những câu hỏi tự luận hay gặp trong môn ${courseName}`);
      prompts.push(`Phương pháp và lộ trình ôn tập hiệu quả cho môn ${courseName}`);
    }

    return Array.from(new Set(prompts)).slice(0, 4);
  }

  // Case 2: "All courses" / General scope with enrolled courses
  if (courses && courses.length > 0) {
    const prompts: string[] = [];
    prompts.push(`Tóm tắt kiến thức cốt lõi của môn ${courses[0].name}`);
    if (courses.length > 1) {
      prompts.push(`Trọng tâm ôn thi và các câu hỏi thường gặp môn ${courses[1].name}`);
    }
    if (courses.length > 2) {
      prompts.push(`Tổng hợp các vấn đề trọng tâm môn ${courses[2].name}`);
    } else {
      prompts.push('Lập kế hoạch phân bổ thời gian và phương pháp tự học các môn học kỳ này');
    }
    return prompts.slice(0, 3);
  }

  // Case 3: Default fallback if student has no courses yet
  return [
    'Tóm tắt các luận điểm chính trong giáo trình đã tải lên',
    'Gợi ý các câu hỏi tự luận trọng tâm giúp ôn thi hiệu quả',
    'Hướng dẫn phương pháp hệ thống hóa kiến thức môn học',
  ];
}
