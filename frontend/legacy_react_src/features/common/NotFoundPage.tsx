import React from 'react';
import { Link } from 'react-router-dom';
import { Compass, Home } from 'lucide-react';
import { Card } from '../../components/ui/Card';
import { Button } from '../../components/ui/Button';

export const NotFoundPage: React.FC = () => {
  return (
    <div className="min-h-screen bg-[#F3F4F6] flex items-center justify-center p-6">
      <Card className="max-w-md w-full text-center p-8">
        <Compass className="w-16 h-16 text-[#6D28D9] mx-auto mb-4" strokeWidth={1.8} />
        <h1 className="text-3xl font-extrabold text-[#334155] mb-2">404</h1>
        <h2 className="text-base font-bold text-[#334155] mb-2">Không tìm thấy trang</h2>
        <p className="text-xs sm:text-sm text-[#94A3B8] mb-6">
          Đường dẫn bạn yêu cầu không tồn tại hoặc đã được thay đổi trong hệ thống EduSense.
        </p>
        <Link to="/dashboard">
          <Button variant="primary" className="w-full" leftIcon={<Home className="w-4 h-4" />}>
            Quay về Bảng điều khiển
          </Button>
        </Link>
      </Card>
    </div>
  );
};
