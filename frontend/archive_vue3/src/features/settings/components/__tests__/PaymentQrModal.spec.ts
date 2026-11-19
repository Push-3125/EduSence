import { mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'

import type { Schemas } from '@/api/schema'
import PaymentQrModal from '@/features/settings/components/PaymentQrModal.vue'

describe('PaymentQrModal.vue unit tests (Mục D)', () => {
  const samplePayment: Schemas['PaymentQRData'] = {
    payment_id: '123e4567-e89b-12d3-a456-426614174000',
    reference_code: 'EDUTEST99',
    amount_vnd: 50000,
    qr_url: 'https://qr.sepay.vn/img?acc=0359791713&bank=MBBank&amount=50000&des=EDUTEST99',
    account_number: '0359791713',
    bank_name: 'MBBank',
    status: 'pending',
  }

  it('renders QR code and order details with reference code (not payment_id)', () => {
    const wrapper = mount(PaymentQrModal, {
      props: {
        payment: samplePayment,
        status: 'pending',
      },
    })

    expect(wrapper.text()).toContain('Thanh toán gói Pro qua VietQR')
    expect(wrapper.text()).toContain('50.000 đ')
    expect(wrapper.text()).toContain('MBBank')
    expect(wrapper.text()).toContain('0359791713')
    expect(wrapper.text()).toContain('EDUTEST99')
    // Internal UUID must never be exposed
    expect(wrapper.text()).not.toContain('123e4567-e89b-12d3-a456-426614174000')
    expect(wrapper.text()).toContain('Đang chờ xác nhận thanh toán...')
  })

  it('copies reference code to clipboard and updates button state on success', async () => {
    const writeTextMock = vi.fn<(text: string) => Promise<void>>().mockResolvedValue(undefined)
    Object.assign(navigator, {
      clipboard: {
        writeText: writeTextMock,
      },
    })

    const wrapper = mount(PaymentQrModal, {
      props: {
        payment: samplePayment,
        status: 'pending',
      },
    })

    const copyBtn = wrapper.find('button[title*="Sao chép"]')
    expect(copyBtn.exists()).toBe(true)
    await copyBtn.trigger('click')

    expect(writeTextMock).toHaveBeenCalledWith('EDUTEST99')
    expect(wrapper.text()).toContain('Đã chép')
  })

  it('handles clipboard failure: sets copyError and displays error state', async () => {
    const writeTextMock = vi.fn<(text: string) => Promise<void>>().mockRejectedValue(new Error('Permission denied'))
    Object.assign(navigator, {
      clipboard: {
        writeText: writeTextMock,
      },
    })

    const wrapper = mount(PaymentQrModal, {
      props: {
        payment: samplePayment,
        status: 'pending',
      },
    })

    const copyBtn = wrapper.find('button[title*="Sao chép"]')
    await copyBtn.trigger('click')

    expect(wrapper.text()).not.toContain('Đã chép')
    expect(wrapper.text()).toContain('Lỗi sao chép')
  })

  it('handles missing clipboard API gracefully', async () => {
    Object.assign(navigator, {
      clipboard: undefined,
    })

    const wrapper = mount(PaymentQrModal, {
      props: {
        payment: samplePayment,
        status: 'pending',
      },
    })

    const copyBtn = wrapper.find('button[title*="Sao chép"]')
    await copyBtn.trigger('click')

    expect(wrapper.text()).not.toContain('Đã chép')
    expect(wrapper.text()).toContain('Lỗi sao chép')
  })

  it('displays needs_review warning notice with revised instruction', () => {
    const wrapper = mount(PaymentQrModal, {
      props: {
        payment: samplePayment,
        status: 'needs_review',
      },
    })

    expect(wrapper.text()).toContain('Chúng tôi đã nhận được giao dịch và đang kiểm tra.')
    expect(wrapper.text()).toContain('Vui lòng chưa chuyển thêm, chúng tôi sẽ liên hệ nếu cần bổ sung.')
    // No internal technical detail leaks
    expect(wrapper.text()).not.toContain('review_reason')
    expect(wrapper.text()).not.toContain('amount_overpaid')
  })

  it('displays neutral error notice for other final states (failed, refunded, unknown)', () => {
    const wrapper = mount(PaymentQrModal, {
      props: {
        payment: samplePayment,
        status: 'failed',
      },
    })

    expect(wrapper.text()).toContain('Chưa xác nhận được thanh toán. Nếu bạn đã chuyển tiền, hãy liên hệ hỗ trợ kèm mã đơn EDUTEST99.')
  })

  it('displays expired message when isExpired is true', () => {
    const wrapper = mount(PaymentQrModal, {
      props: {
        payment: samplePayment,
        status: 'expired',
        isExpired: true,
      },
    })

    expect(wrapper.text()).toContain('Chưa nhận được thanh toán. Nếu bạn đã chuyển tiền, hãy liên hệ hỗ trợ kèm mã đơn')
    expect(wrapper.text()).toContain('EDUTEST99')
  })

  it('displays connection lost notice after 5 consecutive failures without closing modal', () => {
    const wrapper = mount(PaymentQrModal, {
      props: {
        payment: samplePayment,
        status: 'pending',
        connectionLost: true,
      },
    })

    expect(wrapper.text()).toContain('Mất kết nối với máy chủ. Đơn thanh toán của bạn vẫn còn hiệu lực.')
  })

  it('displays completed message when status is completed', () => {
    const wrapper = mount(PaymentQrModal, {
      props: {
        payment: samplePayment,
        status: 'completed',
      },
    })

    expect(wrapper.text()).toContain('Thanh toán thành công!')
  })

  it('renders spinner icon and pending status message when status is pending', () => {
    const wrapper = mount(PaymentQrModal, {
      props: {
        payment: samplePayment,
        status: 'pending',
      },
    })

    expect(wrapper.text()).toContain('Đang chờ xác nhận thanh toán...')
    const spinner = wrapper.find('.animate-spin')
    expect(spinner.exists()).toBe(true)
  })

  it('renders "Kiểm tra lại" button and emits "retry" on click when isExpired is true', async () => {
    const wrapper = mount(PaymentQrModal, {
      props: {
        payment: samplePayment,
        status: 'pending',
        isExpired: true,
      },
    })
    const retryBtn = wrapper.findAll('button').find((b) => b.text().includes('Kiểm tra lại'))
    expect(retryBtn).toBeDefined()
    await retryBtn?.trigger('click')
    expect(wrapper.emitted('retry')).toHaveLength(1)
  })
})
