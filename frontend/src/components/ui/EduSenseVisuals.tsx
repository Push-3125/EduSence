import React from 'react';
import { BookOpen, FileText, Sparkles, CheckCircle2, Clock, AlertCircle } from 'lucide-react';

import hero3dImg from '../../assets/images/edusense_hero_3d_1794239729002.jpg';
import rag3dImg from '../../assets/images/edusense_rag_3d_1794239728951.jpg';
import mastery3dImg from '../../assets/images/edusense_mastery_3d_1794239730742.jpg';
import quiz3dImg from '../../assets/images/edusense_quiz_3d_1794239769192.jpg';

export const EDUSENSE_3D_ASSETS = {
  hero: hero3dImg,
  rag: rag3dImg,
  mastery: mastery3dImg,
  quiz: quiz3dImg,
} as const;

interface CourseCoverBannerProps {
  courseCode?: string | null;
  courseName: string;
  status?: 'active' | 'archived' | string;
  semester?: string | null;
  academicYear?: string | null;
  index?: number;
}

const COVER_PALETTES = [
  {
    bg: 'from-[#6D28D9] via-[#7C3AED] to-[#5B21B6]',
    accent: '#EDE9FE',
    orb: 'bg-white/15',
  },
  {
    bg: 'from-[#5B21B6] via-[#6D28D9] to-[#7C3AED]',
    accent: '#EDE9FE',
    orb: 'bg-[#EDE9FE]/20',
  },
  {
    bg: 'from-[#4C1D95] via-[#6D28D9] to-[#7C3AED]',
    accent: '#EDE9FE',
    orb: 'bg-white/15',
  },
];

export const CourseCoverBanner: React.FC<CourseCoverBannerProps> = ({
  courseCode,
  status = 'active',
  semester,
  academicYear,
  index = 0,
}) => {
  const palette = COVER_PALETTES[index % COVER_PALETTES.length];
  const isArchived = status === 'archived';

  return (
    <div
      className={`relative h-28 w-full rounded-2xl overflow-hidden p-4 flex flex-col justify-between ${
        isArchived
          ? 'bg-gradient-to-br from-slate-600 via-slate-700 to-slate-800 text-white'
          : `bg-gradient-to-br ${palette.bg} text-white`
      }`}
    >
      {/* Bespoke Isometric 3D-inspired Vector Motif */}
      <svg
        className="absolute right-0 bottom-0 w-36 h-28 opacity-25 pointer-events-none"
        viewBox="0 0 160 120"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        aria-hidden="true"
      >
        <rect
          x="74"
          y="18"
          width="68"
          height="46"
          rx="10"
          transform="rotate(-8 74 18)"
          fill="white"
          fillOpacity="0.35"
        />
        <rect
          x="52"
          y="42"
          width="76"
          height="52"
          rx="12"
          transform="rotate(6 52 42)"
          fill="white"
          fillOpacity="0.55"
        />
        <circle cx="126" cy="34" r="14" fill="#EDE9FE" fillOpacity="0.6" />
        <path
          d="M64 62 H108 M64 74 H94"
          stroke="#6D28D9"
          strokeWidth="3"
          strokeLinecap="round"
        />
      </svg>

      {/* Top Row: Course Code Pill & Status */}
      <div className="relative z-10 flex items-center justify-between gap-2">
        <span className="px-2.5 py-1 rounded-lg bg-white/20 backdrop-blur-xs border border-white/25 text-xs font-mono font-extrabold tracking-wider text-white">
          {courseCode || 'CHUNG'}
        </span>

        <span
          className={`px-2.5 py-0.5 rounded-lg text-[11px] font-bold border ${
            isArchived
              ? 'bg-white/15 border-white/20 text-slate-100'
              : 'bg-emerald-400/20 border-emerald-300/40 text-emerald-100'
          }`}
        >
          {isArchived ? 'Đã lưu trữ' : 'Đang học'}
        </span>
      </div>

      {/* Bottom Row: Semester & Online Tag */}
      <div className="relative z-10 flex items-center justify-between text-[11px] font-mono text-[#EDE9FE]/90">
        <span>
          {semester || 'HK1'} • {academicYear || '2026-2027'}
        </span>
        <span className="inline-flex items-center gap-1 font-semibold">
          <BookOpen className="w-3.5 h-3.5" />
          <span>Trực tuyến</span>
        </span>
      </div>
    </div>
  );
};

interface DocumentPreviewThumbnailProps {
  fileType?: string | null;
  status?: string | null;
  isReady?: boolean;
  chunksProcessed?: number | null;
  totalChunks?: number | null;
  pageCount?: number | null;
  fileSizeBytes?: number | null;
  processingErrorCode?: string | null;
}

export const DocumentPreviewThumbnail: React.FC<DocumentPreviewThumbnailProps> = ({
  fileType,
  status,
  isReady,
  chunksProcessed = 0,
  totalChunks = 1,
  pageCount,
  fileSizeBytes,
  processingErrorCode,
}) => {
  const lowerType = (fileType || '').toLowerCase();
  const isPptx = lowerType.includes('presentation') || lowerType.includes('powerpoint') || lowerType.includes('pptx');
  const isPdf = lowerType.includes('pdf');
  const isDocx = lowerType.includes('word') || lowerType.includes('doc');
  const isImage = lowerType.includes('image');
  const formatLabel = isPptx
    ? 'PPTX'
    : isPdf
    ? 'PDF'
    : isDocx
    ? 'DOCX'
    : isImage
    ? 'IMG'
    : 'TXT';
  const sizeMb = fileSizeBytes ? (fileSizeBytes / (1024 * 1024)).toFixed(1) : '1.2';
  const isEmbedded = status ? status === 'embedded' : Boolean(isReady);
  const isFailed = status === 'failed';
  const isProcessing = status === 'processing' || status === 'pending' || (!isEmbedded && !isFailed);
  const progressPercent =
    totalChunks && totalChunks > 0
      ? Math.min(100, Math.round(((chunksProcessed || 0) / totalChunks) * 100))
      : 0;

  return (
    <div className="relative rounded-2xl bg-gradient-to-br from-[#EDE9FE]/80 via-[#F3F4F6] to-[#EDE9FE]/40 dark:from-surface-container dark:via-surface-container-low dark:to-surface-container border border-[#7C3AED]/15 dark:border-border p-3.5 flex items-center justify-between gap-3 overflow-hidden">
      {/* Left: Mini 3D-styled Document Page Sheet Mockup */}
      <div className="flex items-center gap-3 min-w-0">
        <div className="w-11 h-14 rounded-xl bg-white border border-[#7C3AED]/25 shadow-2xs p-2 flex flex-col justify-between shrink-0 relative">
          <div className="flex items-center justify-between">
            <span
              className={`px-1.5 py-0.2 rounded text-white text-[8px] font-mono font-extrabold ${
                isPptx
                  ? 'bg-amber-600'
                  : isPdf
                  ? 'bg-rose-600'
                  : isDocx
                  ? 'bg-blue-600'
                  : 'bg-[#7C3AED]'
              }`}
            >
              {formatLabel}
            </span>
            <FileText className="w-3 h-3 text-[#7C3AED]" />
          </div>
          <div className="space-y-1">
            <div className="h-1 w-full rounded-full bg-[#EDE9FE]" />
            <div className="h-1 w-4/5 rounded-full bg-slate-200" />
            <div className="h-1 w-3/5 rounded-full bg-slate-200" />
          </div>
        </div>

        <div className="min-w-0 space-y-1">
          <div className="flex items-center gap-1.5 flex-wrap">
            {isEmbedded ? (
              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-emerald-50 border border-emerald-200/80 text-emerald-700 dark:bg-emerald-950/60 dark:border-emerald-700/60 dark:text-emerald-300 text-[10px] font-bold">
                <CheckCircle2 className="w-3 h-3" />
                <span>Đã nhúng AI</span>
              </span>
            ) : isFailed ? (
              <span
                className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-rose-50 border border-rose-200/80 text-rose-700 dark:bg-rose-950/60 dark:border-rose-700/60 dark:text-rose-300 text-[10px] font-bold"
                title={
                  processingErrorCode === 'PAGE_LIMIT_EXCEEDED'
                    ? 'Tài liệu vượt quá giới hạn số trang cho phép'
                    : processingErrorCode === 'QUOTA_EXCEEDED'
                    ? 'Hạn mức AI tạm thời bị quá tải (429 Rate Limit), vui lòng thử lại sau'
                    : processingErrorCode === 'EMPTY_DOCUMENT'
                    ? 'Tài liệu rỗng hoặc không có văn bản có thể trích xuất'
                    : processingErrorCode === 'CORRUPT_FILE'
                    ? 'Tệp tin bị hỏng hoặc không thể đọc'
                    : 'Lỗi bóc tách tài liệu'
                }
              >
                <AlertCircle className="w-3 h-3" />
                <span>
                  {processingErrorCode === 'PAGE_LIMIT_EXCEEDED'
                    ? 'Quá số trang'
                    : processingErrorCode === 'QUOTA_EXCEEDED'
                    ? 'Quá tải AI'
                    : 'Lỗi bóc tách'}
                </span>
              </span>
            ) : (
              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-amber-50 border border-amber-200/80 text-amber-700 dark:bg-amber-950/60 dark:border-amber-700/60 dark:text-amber-300 text-[10px] font-bold">
                <Clock className="w-3 h-3" />
                <span>
                  {status === 'pending' ? 'Đang tải lên...' : `Xử lý ${chunksProcessed || 0}/${totalChunks || 1}`}
                </span>
              </span>
            )}
          </div>
          {isProcessing && (
            <div className="w-full bg-slate-200/80 h-1.5 rounded-full overflow-hidden mt-1">
              <div
                className="bg-amber-500 h-full rounded-full transition-all duration-300"
                style={{ width: `${progressPercent}%` }}
              />
            </div>
          )}
          <p className="text-[11px] font-mono text-[#64748B] tabular-nums">
            {sizeMb} MB {pageCount ? `• ${pageCount} ${isPptx ? 'slide' : 'trang'}` : ''}
          </p>
        </div>
      </div>

      {/* Right: Subtle AI Vector Badge */}
      <div className="hidden sm:flex flex-col items-end text-right shrink-0">
        <span className="inline-flex items-center gap-1 text-[10px] font-mono font-bold text-[#6D28D9] bg-white/90 dark:bg-surface-container-high px-2 py-1 rounded-lg border border-[#7C3AED]/15 dark:border-border">
          <Sparkles className="w-3 h-3 text-[#7C3AED]" />
          <span>RAG Vector</span>
        </span>
      </div>
    </div>
  );
};
