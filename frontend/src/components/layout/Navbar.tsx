import React, { useState } from 'react';
import { useAuth } from '../../context/AuthContext';
import { Role } from '../../types/auth';
import { Bell, LogOut, ChevronDown } from 'lucide-react';
import { AnusyutiLogo } from '../common/anusyuti_logo';

interface NavbarProps {
  onOpenNotifications: () => void;
  unreadCount?: number;
  currentSectionTitle?: string;
  isSidebarOpen: boolean;
  onToggleSidebar: () => void;
}

export const Navbar: React.FC<NavbarProps> = ({
  onOpenNotifications,
  unreadCount = 0,
  currentSectionTitle = 'Indmark HRMS',
  isSidebarOpen,
  onToggleSidebar,
}) => {
  const { user, logout } = useAuth();
  const [isProfileOpen, setIsProfileOpen] = useState(false);
  const getRoleBadgeStyle = (role: Role) => {
    switch (role) {
      case 'ADMIN':
        return 'bg-gradient-to-r from-purple-500/20 to-indigo-500/20 text-purple-200 border-purple-400/40 shadow-xs';
      case 'EMPLOYEE':
        return 'bg-gradient-to-r from-teal-500/20 to-cyan-500/20 text-teal-200 border-teal-400/40 shadow-xs';
    }
  };

  return (
    <header className="h-16 bg-[#023b77] border-b border-[#039583]/40 sticky top-0 z-30 px-6 flex items-center justify-between text-white shadow-md">
      {/* Zone 1: Logo (toggles sidebar) & Current Breadcrumb */}
      <div className="flex items-center gap-4">
        <button
          type="button"
          onClick={onToggleSidebar}
          aria-label={isSidebarOpen ? 'Close sidebar' : 'Open sidebar'}
          title={isSidebarOpen ? 'Close sidebar' : 'Open sidebar'}
          className="flex items-center gap-3 group cursor-pointer focus:outline-none"
        >
          <div className="bg-white px-3 py-1.5 rounded-xl shadow-md border border-slate-200/90 flex items-center justify-center group-hover:ring-2 group-hover:ring-[#039583] transition">
            <AnusyutiLogo size="sm" variant="horizontal" theme="light" />
          </div>
        </button>
        <div className="h-4 w-[1px] bg-slate-500 hidden sm:block" />
        <span className="text-xs font-medium text-slate-200 hidden sm:block">
          {currentSectionTitle}
        </span>
      </div>

      {/* Zone 3: Actions (Notifications, Profile) */}
      <div className="flex items-center gap-3">
        <button
          onClick={onOpenNotifications}
          className="relative p-2 text-slate-200 hover:text-white hover:bg-white/10 rounded-lg transition-colors cursor-pointer"
          title="View Notifications"
        >
          <Bell className="w-4 h-4" />
          {unreadCount > 0 && (
            <span className="absolute top-1.5 right-1.5 w-2 h-2 bg-[#039583] rounded-full animate-pulse" />
          )}
        </button>

        <div className="h-4 w-[1px] bg-slate-500" />

        <div className="relative">
          <button
            onClick={() => setIsProfileOpen(!isProfileOpen)}
            className="flex items-center gap-2.5 p-1.5 rounded-xl hover:bg-white/10 transition-colors cursor-pointer border border-transparent hover:border-white/10"
          >
            <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-[#039583] to-[#023b77] text-white font-bold text-xs flex items-center justify-center shadow-xs ring-2 ring-white/20">
              {user ? `${user.firstName[0]}${user.lastName[0]}` : 'U'}
            </div>
            <div className="text-left hidden lg:block">
              <p className="text-xs font-bold text-white leading-tight">
                {user?.firstName} {user?.lastName}
              </p>
              <div className="flex items-center gap-1 mt-0.5">
                <span
                  className={`text-[10px] font-bold px-2 py-0.5 rounded-md border tracking-wide uppercase ${
                    user ? getRoleBadgeStyle(user.role) : ''
                  }`}
                >
                  {user?.role === 'ADMIN' ? 'Administrator' : 'Employee'}
                </span>
              </div>
            </div>
            <ChevronDown className="w-3.5 h-3.5 text-slate-300" />
          </button>

          {isProfileOpen && (
            <div className="absolute right-0 mt-2 w-72 bg-white rounded-2xl shadow-2xl border border-slate-200 py-3 z-50 text-slate-900 animate-in fade-in zoom-in-95 duration-150">
              <div className="px-4 py-2.5 border-b border-slate-100">
                <p className="text-sm font-bold text-slate-900">
                  {user?.firstName} {user?.lastName}
                </p>
                <p className="text-xs text-slate-500 truncate">{user?.email}</p>
                <div className="mt-2.5 flex items-center gap-2 bg-slate-50 p-2 rounded-xl border border-slate-100">
                  <span className="text-[11px] font-mono text-slate-600 font-semibold">
                    ID: {user?.employee?.employeeCode || 'PENDING'}
                  </span>
                  <span className="text-slate-300">·</span>
                  <span className="text-[11px] text-slate-600 truncate">
                    {user?.employee?.department || 'Operations'}
                  </span>
                </div>
              </div>

              <div className="px-2 pt-2">
                <button
                  onClick={() => {
                    setIsProfileOpen(false);
                    logout();
                  }}
                  className="w-full flex items-center gap-2 px-3 py-2 text-xs font-semibold text-rose-600 hover:bg-rose-50 rounded-xl transition-colors cursor-pointer"
                >
                  <LogOut className="w-4 h-4" />
                  Sign Out
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </header>
  );
};