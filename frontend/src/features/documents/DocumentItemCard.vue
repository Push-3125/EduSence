<script setup lang="ts">
import { computed } from 'vue';
import {
  FileText,
  Download,
  Tag as TagIcon,
  Trash2,
  RotateCw,
  AlertCircle,
} from 'lucide-vue-next';
import Card from '../../components/ui/Card.vue';
import Button from '../../components/ui/Button.vue';
import Badge from '../../components/ui/Badge.vue';
import DocumentPreviewThumbnail from '../../components/ui/DocumentPreviewThumbnail.vue';
import { DOCUMENT_ROLE_OPTIONS, type DocumentData } from '../../types';

const props = defineProps<{
  doc: DocumentData;
  courseName?: string | null;
  courseCode?: string | null;
  isRetrying?: boolean;
}>();

const emit = defineEmits<{
  (e: 'download'): void;
  (e: 'manage-tag'): void;
  (e: 'delete'): void;
  (e: 'retry'): void;
}>();

const isReady = computed(() => props.doc.status === 'embedded');
const roleLabel = computed(
  () =>
    DOCUMENT_ROLE_OPTIONS.find((opt) => opt.value === props.doc.document_role)?.label ??
    'Bài giảng từng buổi',
);
</script>

<template>
  <Card hoverable class="space-y-3 flex flex-col justify-between rounded-2xl">
    <div class="space-y-2.5">
      <DocumentPreviewThumbnail
        :file-type="doc.file_type"
        :status="doc.status"
        :is-ready="isReady"
        :chunks-processed="doc.chunks_processed"
        :total-chunks="doc.total_chunks"
        :page-count="doc.page_count"
        :file-size-bytes="doc.file_size_bytes"
        :processing-error-code="doc.processing_error_code"
      />

      <div class="flex items-center justify-between gap-2 pt-0.5">
        <p v-if="courseCode" class="text-[11px] font-mono font-bold text-primary-text truncate">
          {{ courseCode }} {{ courseName ? `• ${courseName}` : '' }}
        </p>
        <span v-else />
        <Badge :variant="doc.document_role === 'syllabus' ? 'primary' : 'lavender'" class="shrink-0">
          {{ roleLabel }}
        </Badge>
      </div>

      <div class="flex items-start gap-2.5 pt-0.5">
        <FileText class="w-5 h-5 text-primary-text shrink-0 mt-0.5" :stroke-width="2.2" aria-hidden="true" />
        <div class="min-w-0">
          <h3 class="text-sm font-bold text-text-primary line-clamp-2 leading-snug" :title="doc.title">
            {{ doc.title }}
          </h3>
          <p class="text-[11px] text-text-muted mt-0.5 truncate">{{ doc.original_file_name }}</p>
        </div>
      </div>

      <div
        v-if="doc.status === 'failed'"
        class="rounded-xl bg-error-container border border-error-border p-2.5 text-xs text-on-error-container flex items-start gap-2"
      >
        <AlertCircle class="w-4 h-4 shrink-0 mt-0.5 text-error" aria-hidden="true" />
        <div class="min-w-0">
          <p class="font-bold">
            {{
              doc.processing_error_code === 'SCANNED_PDF_NOT_SUPPORTED'
                ? 'Tài liệu dạng ảnh scan chưa được hỗ trợ. Vui lòng dùng PDF có thể chọn/copy được chữ.'
                : doc.processing_error_code === 'PAGE_LIMIT_EXCEEDED'
                  ? 'Vượt quá giới hạn số trang cho phép (tối đa 200 trang).'
                  : doc.processing_error_code === 'QUOTA_EXCEEDED'
                    ? 'Hạn mức AI tạm thời bị nghẽn (429 Rate Limit).'
                    : doc.processing_error_code === 'EMPTY_DOCUMENT'
                      ? 'Tài liệu không có văn bản có thể trích xuất.'
                      : doc.processing_error_code === 'CORRUPT_FILE'
                        ? 'Tệp tin bị hỏng hoặc mã hóa không đọc được.'
                        : 'Bóc tách tài liệu gặp lỗi trong quá trình xử lý.'
            }}
          </p>
          <p class="text-[11px] mt-0.5 opacity-90">
            {{
              doc.processing_error_code === 'SCANNED_PDF_NOT_SUPPORTED'
                ? 'Hệ thống hiện chỉ hỗ trợ tệp PDF có lớp văn bản. Vui lòng dùng bản PDF có thể chọn chữ.'
                : doc.processing_error_code === 'PAGE_LIMIT_EXCEEDED'
                  ? 'Hệ thống đã nâng giới hạn xử lý lên 200 trang. Hãy bấm Thử lại để AI xử lý.'
                  : doc.processing_error_code === 'QUOTA_EXCEEDED'
                    ? 'Hệ thống đã có cơ chế tự động chờ quota. Hãy bấm Thử lại để AI hoàn tất nhúng vector.'
                    : 'Bạn có thể bấm nút Thử lại để kích hoạt xử lý lại tài liệu này.'
            }}
          </p>
        </div>
      </div>
    </div>

    <div class="pt-3 border-t border-border flex items-center justify-between text-xs gap-2">
      <button
        type="button"
        class="flex items-center gap-1 text-primary-text hover:underline font-medium truncate cursor-pointer max-w-[140px]"
        title="Bấm để quản lý nhãn"
        @click="emit('manage-tag')"
      >
        <TagIcon class="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
        <span class="truncate">{{ doc.tags?.join(', ') || 'Gắn nhãn' }}</span>
      </button>

      <div class="flex items-center gap-1 shrink-0">
        <Button
          v-if="doc.status === 'failed'"
          variant="secondary"
          size="sm"
          :is-loading="isRetrying"
          @click="emit('retry')"
        >
          <template #leftIcon>
            <RotateCw class="w-3.5 h-3.5" />
          </template>
          Thử lại
        </Button>

        <Button variant="outline" size="sm" @click="emit('download')">
          <template #leftIcon>
            <Download class="w-3.5 h-3.5" />
          </template>
          Tải về
        </Button>

        <button
          type="button"
          :aria-label="`Xóa tài liệu ${doc.title}`"
          class="relative p-1.5 rounded-lg text-text-muted hover:text-error hover:bg-error-container transition-colors cursor-pointer after:absolute after:-inset-2 sm:after:inset-0"
          title="Xóa tài liệu"
          @click="emit('delete')"
        >
          <Trash2 class="w-3.5 h-3.5" aria-hidden="true" />
        </button>
      </div>
    </div>
  </Card>
</template>
