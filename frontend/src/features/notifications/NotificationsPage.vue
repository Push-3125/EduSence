<script setup lang="ts">
import { computed, ref } from 'vue';
import { useRouter } from 'vue-router';
import {
  Bell,
  CheckCheck,
  Trash2,
  Check,
  ExternalLink,
  AlertCircle,
  BellOff,
} from 'lucide-vue-next';
import Card from '../../components/ui/Card.vue';
import Button from '../../components/ui/Button.vue';
import Badge from '../../components/ui/Badge.vue';
import Tabs from '../../components/ui/Tabs.vue';
import Skeleton from '../../components/ui/Skeleton.vue';
import { useUIStore } from '../../stores/ui';
import type { NotificationData } from '../../types/notifications';
import {
  useNotifications,
  useMarkNotificationRead,
  useMarkAllNotificationsRead,
  useDeleteNotification,
} from './composables';
import { resolveNotificationTargetUrl } from './notificationUtils';

const router = useRouter();
const uiStore = useUIStore();

const readFilter = ref<'all' | 'unread' | 'read'>('all');
const categoryFilter = ref<string>('all');

const queryParams = computed(() => ({
  is_read:
    readFilter.value === 'unread'
      ? false
      : readFilter.value === 'read'
        ? true
        : undefined,
  category: categoryFilter.value !== 'all' ? categoryFilter.value : undefined,
  skip: 0,
  limit: 50,
}));

const {
  data: notifData,
  isLoading,
  isError,
  refetch,
} = useNotifications(queryParams);
const { data: allNotifData } = useNotifications({ skip: 0, limit: 100 });

const markReadMutation = useMarkNotificationRead();
const markAllReadMutation = useMarkAllNotificationsRead();
const deleteMutation = useDeleteNotification();

const notifications = computed(() => notifData.value?.items || []);
const allNotifications = computed(
  () => allNotifData.value?.items || notifications.value
);

const tabItems = computed(() => [
  { id: 'all', label: 'Tất cả', badgeCount: allNotifications.value.length },
  {
    id: 'unread',
    label: 'Chưa đọc',
    badgeCount: allNotifications.value.filter((n) => !n.is_read).length,
  },
  {
    id: 'read',
    label: 'Đã đọc',
    badgeCount: allNotifications.value.filter((n) => n.is_read).length,
  },
]);

const allRead = computed(() => allNotifications.value.every((n) => n.is_read));

const handleMarkAllRead = () => {
  markAllReadMutation.mutate(undefined, {
    onSuccess: () => {
      uiStore.addToast({
        title: 'Đã đọc tất cả thông báo',
        description: 'Mọi thông báo chưa đọc đã được đánh dấu hoàn tất.',
        variant: 'success',
      });
    },
    onError: () => {
      uiStore.addToast({
        title: 'Không thể cập nhật thông báo',
        description: 'Đã xảy ra lỗi khi đánh dấu tất cả đã đọc.',
        variant: 'error',
      });
    },
  });
};

const handleMarkSingleRead = (n: NotificationData) => {
  if (n.is_read) return;
  markReadMutation.mutate(n.id, {
    onSuccess: () => {
      uiStore.addToast({
        title: 'Đã đánh dấu đã đọc',
        description: `"${n.title}" đã được đánh dấu đã đọc.`,
        variant: 'info',
      });
    },
  });
};

const handleClickNotification = (n: NotificationData) => {
  if (!n.is_read) {
    markReadMutation.mutate(n.id);
  }
  const targetUrl = resolveNotificationTargetUrl(n);
  router.push(targetUrl);
};

const handleDelete = (n: NotificationData) => {
  deleteMutation.mutate(n.id, {
    onSuccess: () => {
      uiStore.addToast({
        title: 'Đã xóa thông báo',
        description: `Đã xóa thông báo "${n.title}".`,
        variant: 'info',
      });
    },
    onError: () => {
      uiStore.addToast({
        title: 'Không thể xóa thông báo',
        description: 'Đã xảy ra lỗi khi xóa thông báo.',
        variant: 'error',
      });
    },
  });
};

const getCategoryLabel = (cat?: string | null) => {
  if (cat === 'assignments' || cat === 'deadline') return 'Bài tập';
  if (cat === 'exam') return 'Kiểm tra';
  if (cat === 'practice') return 'Luyện đề';
  if (cat === 'study_plan') return 'Lộ trình';
  if (cat === 'academic') return 'Học tập';
  if (cat === 'ai') return 'Trợ lý AI';
  if (cat === 'system') return 'Hệ thống';
  return cat || 'Chung';
};
</script>

<template>
  <div class="space-y-6 max-w-4xl mx-auto">
    <!-- Header -->
    <div
      class="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 bg-white p-6 rounded-2xl border border-[#E5E7EB] shadow-2xs"
    >
      <div>
        <h1 class="text-xl sm:text-2xl font-extrabold text-[#334155]">Thông báo</h1>
        <p class="text-xs sm:text-sm text-[#64748B] mt-0.5">
          Nhấn vào thông báo bất kỳ để chuyển thẳng đến nội dung bài tập, lịch kiểm tra hoặc khóa học tương ứng.
        </p>
      </div>

      <Button
        variant="outline"
        size="sm"
        class="whitespace-nowrap shrink-0"
        :is-loading="markAllReadMutation.isPending.value"
        :disabled="allRead"
        @click="handleMarkAllRead"
      >
        <template #leftIcon>
          <CheckCheck class="w-4.5 h-4.5 text-emerald-600" />
        </template>
        Đánh dấu tất cả đã đọc
      </Button>
    </div>

    <!-- Filters: is_read & category -->
    <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
      <Tabs
        :active-id="readFilter"
        :items="tabItems"
        @change="readFilter = $event as 'all' | 'unread' | 'read'"
      />

      <select
        v-model="categoryFilter"
        aria-label="Lọc theo danh mục thông báo"
        class="px-3.5 py-2 rounded-xl border border-[#E5E7EB] bg-white text-xs font-medium text-[#334155] focus:outline-none focus:ring-2 focus:ring-[#7C3AED]"
      >
        <option value="all">Tất cả danh mục</option>
        <option value="practice">Luyện đề</option>
        <option value="ai">Trợ lý AI</option>
        <option value="assignments">Bài tập &amp; Hạn nộp</option>
        <option value="exam">Kiểm tra</option>
        <option value="study_plan">Lộ trình học</option>
        <option value="academic">Kết quả học tập</option>
        <option value="system">Hệ thống</option>
      </select>
    </div>

    <!-- State 1: Loading -->
    <div v-if="isLoading" class="space-y-3">
      <Card v-for="n in 3" :key="n" class="p-5 flex items-start justify-between gap-4">
        <div class="space-y-2 flex-1">
          <Skeleton class-name="h-4 w-32" />
          <Skeleton class-name="h-5 w-2/3" />
          <Skeleton class-name="h-4 w-full" />
        </div>
        <Skeleton class-name="h-8 w-8 rounded-lg" />
      </Card>
    </div>

    <!-- State 2: Error -->
    <Card
      v-if="isError && !isLoading"
      class="p-8 text-center space-y-3 border-red-200 bg-red-50/40"
    >
      <AlertCircle class="w-10 h-10 text-[#EF4444] mx-auto" />
      <h2 class="text-base font-bold text-[#334155]">Không thể tải thông báo</h2>
      <p class="text-xs text-[#64748B]">
        Đã xảy ra lỗi khi tải danh sách thông báo. Vui lòng thử lại.
      </p>
      <div>
        <Button variant="primary" size="sm" @click="refetch()">
          Thử tải lại
        </Button>
      </div>
    </Card>

    <!-- State 3: Empty -->
    <Card
      v-if="!isLoading && !isError && notifications.length === 0"
      class="p-10 text-center space-y-3"
    >
      <BellOff class="w-10 h-10 text-[#7C3AED] mx-auto" :stroke-width="2" />
      <h2 class="text-base font-bold text-[#334155]">Không có thông báo nào</h2>
      <p class="text-xs text-[#64748B] max-w-md mx-auto">
        Bạn đã xem hết các thông báo trong bộ lọc hiện tại.
      </p>
      <div v-if="readFilter !== 'all' || categoryFilter !== 'all'" class="pt-1">
        <Button
          variant="outline"
          size="sm"
          @click="
            readFilter = 'all';
            categoryFilter = 'all';
          "
        >
          Xem tất cả thông báo
        </Button>
      </div>
    </Card>

    <!-- State 4: Data List -->
    <div v-if="!isLoading && !isError && notifications.length > 0" class="space-y-3">
      <Card
        v-for="n in notifications"
        :key="n.id"
        hoverable
        :class="[
          'flex items-start justify-between gap-4 transition-all cursor-pointer',
          !n.is_read ? 'border-l-4 border-l-[#7C3AED] bg-white' : 'bg-white/80',
        ]"
        @click="handleClickNotification(n)"
      >
        <div class="flex items-start gap-3.5 min-w-0 flex-1">
          <Bell
            :class="[
              'w-6 h-6 shrink-0 mt-1',
              !n.is_read ? 'text-[#7C3AED]' : 'text-[#64748B]',
            ]"
            :stroke-width="2.2"
          />

          <div class="min-w-0 flex-1">
            <div class="flex flex-wrap items-center gap-2 mb-1">
              <Badge :variant="n.is_read ? 'neutral' : 'lavender'">
                {{ n.is_read ? 'Đã đọc' : 'Mới' }}
              </Badge>
              <Badge variant="neutral">{{ getCategoryLabel(n.category) }}</Badge>
              <span class="text-xs font-mono text-[#94A3B8]">
                {{ new Date(n.created_at).toLocaleDateString('vi-VN') }}
              </span>
            </div>

            <h2
              class="text-sm sm:text-base font-bold text-[#334155] flex items-center gap-1.5 group-hover:text-[#7C3AED]"
            >
              <span>{{ n.title }}</span>
              <ExternalLink
                v-if="resolveNotificationTargetUrl(n)"
                class="w-4 h-4 text-[#7C3AED] shrink-0"
              />
            </h2>
            <p class="text-xs text-[#64748B] mt-1 leading-relaxed">{{ n.content }}</p>
          </div>
        </div>

        <div class="flex items-center gap-1.5 shrink-0">
          <button
            v-if="!n.is_read"
            type="button"
            :aria-label="`Đánh dấu đã đọc ${n.title}`"
            title="Đánh dấu đã đọc"
            class="text-[#7C3AED] hover:bg-[#EDE9FE] p-2 rounded-lg transition-colors cursor-pointer"
            @click.stop="handleMarkSingleRead(n)"
          >
            <Check class="w-4 h-4" />
          </button>

          <button
            type="button"
            :aria-label="`Xóa thông báo ${n.title}`"
            title="Xóa thông báo"
            class="text-[#94A3B8] hover:text-[#EF4444] p-2 rounded-lg hover:bg-red-50 transition-colors cursor-pointer"
            @click.stop="handleDelete(n)"
          >
            <Trash2 class="w-4.5 h-4.5" />
          </button>
        </div>
      </Card>
    </div>
  </div>
</template>
