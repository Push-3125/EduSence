/**
 * Chuyển đổi câu trả lời từ giao diện người dùng thành chuỗi answer_text chuẩn gửi lên API:
 * POST /api/v1/practice/attempts/{attempt_id}/submit với body { answers: [{ question_id, answer_text }] }
 *
 * Căn cứ xác minh trong Backend:
 * - backend/app/services/grading_service.py (dòng 625-672: `_is_mcq_answer_correct`):
 *   1. Dòng 640: So khớp chính xác chuỗi (case-insensitive) giữa student_ans và correct_ans.
 *   2. Dòng 644-652: Nhận diện nếu student_ans là ký hiệu chữ cái A/B/C/D (regex ^([a-d])[\.\)\:\-]?\s*$),
 *      tính index tương ứng trong options (idx = ord(letter) - ord('a')) để so với correct_ans.
 *   3. Dòng 655-663: Nếu correct_ans là ký tự A/B/C/D còn student_ans là toàn bộ nội dung option text,
 *      backend tra options[idx] để so khớp.
 *   4. Dòng 666-671: So sánh sau khi loại bỏ tiền tố dạng "A. ", "B) ".
 * - backend/app/services/question_generation_service.py (dòng 115, 555, 837-870):
 *   options là mảng chuỗi list[str]. correct_answer trong DB được _resolve_mcq_correct_answer
 *   chuẩn hóa lưu theo đúng chuỗi option text trong options.
 *
 * Vì vậy, gửi nội dung option đã chọn (chuỗi đầy đủ) hoặc ký hiệu A/B/C/D đều được Backend chấp nhận.
 * Hàm này chuẩn hóa chuỗi đáp án (trim whitespace), xử lý cả trường hợp truyền option text lẫn index số.
 */
export function buildAnswerText(
  questionType: string | undefined | null,
  rawAnswer: string | number | string[] | undefined | null
): string {
  if (rawAnswer === undefined || rawAnswer === null) {
    return '';
  }

  // Nếu câu trả lời dạng mảng (nhiều lựa chọn)
  if (Array.isArray(rawAnswer)) {
    return rawAnswer.map((item) => String(item).trim()).filter(Boolean).join(', ');
  }

  // Nếu người dùng chọn theo index số (0, 1, 2, 3), map thành ký tự tương ứng 'A', 'B', 'C', 'D'
  if (typeof rawAnswer === 'number' && questionType === 'multiple_choice') {
    if (rawAnswer >= 0 && rawAnswer <= 3) {
      return String.fromCharCode(65 + rawAnswer); // 0 -> 'A', 1 -> 'B', 2 -> 'C', 3 -> 'D'
    }
  }

  // Chuỗi hoặc số khác
  const trimmed = String(rawAnswer).trim();

  // Với câu trắc nghiệm (multiple_choice):
  // Trả về chuỗi nội dung đáp án đã chọn (khớp Case 1, 3, 4) hoặc ký hiệu A/B/C/D (khớp Case 2)
  if (questionType === 'multiple_choice') {
    return trimmed;
  }

  // Với câu tự luận (essay) hoặc các loại khác: giữ nguyên văn bản trả lời
  return trimmed;
}

/**
 * Kiểm tra xem một câu hỏi đã được trả lời hay chưa
 */
export function isQuestionAnswered(
  answer: string | number | string[] | undefined | null
): boolean {
  if (answer === undefined || answer === null) {
    return false;
  }
  if (Array.isArray(answer)) {
    return answer.length > 0;
  }
  return String(answer).trim().length > 0;
}
