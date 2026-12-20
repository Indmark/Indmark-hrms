import React, { useState } from 'react';
import { useAuth } from '../../context/AuthContext';
import { Role } from '../../types/auth';
import { Bell, LogOut, ChevronDown, Menu, PanelLeftClose, PanelLeftOpen } from 'lucide-react';
import { VetanAILogo } from '../common/vetanai_logo';

interface NavbarProps {
  onOpenNotifications: () => void;
  unreadCount?: number;
  currentSectionTitle?: string;
  isSidebarCollapsed?: boolean;
  /** Desktop: collapse / expand the left sidebar. */
  onToggleSidebar?: () => void;
  isMobileMenuOpen?: boolean;
  /** Mobile: open the right-hand menu drawer. */
  onOpenMobileMenu?: () => void;
}

export const Navbar: React.FC<NavbarProps> = ({
  onOpenNotifications,
  unreadCount = 0,
  currentSectionTitle = 'VetanAI',
  isSidebarCollapsed = false,
  onToggleSidebar,
  isMobileMenuOpen = false,
  onOpenMobileMenu,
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
    <header className="h-16 bg-[#001c5d] border-b border-[#f75f00]/40 sticky top-0 z-30 px-3 sm:px-6 flex items-center justify-between gap-2 text-white shadow-md">
      {/* Zone 1: sidebar toggle (desktop), logo & current section */}
      <div className="flex items-center gap-2 sm:gap-4 min-w-0">
        <button
          type="button"
          onClick={onToggleSidebar}
          aria-label={isSidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          title={isSidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          className="hidden lg:inline-flex p-2 -ml-2 rounded-lg text-slate-200 hover:text-white hover:bg-white/10 transition-colors cursor-pointer"
        >
          {isSidebarCollapsed ? <PanelLeftOpen className="w-5 h-5" /> : <PanelLeftClose className="w-5 h-5" />}
        </button>
        <div className="bg-white px-2 sm:px-3 py-1 sm:py-1.5 rounded-xl shadow-md border border-slate-200/90 flex items-center justify-center shrink-0">
          <VetanAILogo size="sm" variant="horizontal" className="!h-6 sm:!h-8" />
        </div>
        <div className="h-4 w-[1px] bg-slate-500 hidden md:block" />
        <span className="text-xs font-medium text-slate-200 hidden md:block truncate">
          {currentSectionTitle}
        </span>
      </div>

      {/* Zone 3: Actions (Notifications, Profile) */}
      <div className="flex items-center gap-1 sm:gap-3 shrink-0">
        <button
          onClick={onOpenNotifications}
          className="relative p-2 text-slate-200 hover:text-white hover:bg-white/10 rounded-lg transition-colors cursor-pointer"
          title="View Notifications"
        >
          <Bell className="w-4 h-4" />
          {unreadCount > 0 && (
            <span className="absolute top-1.5 right-1.5 w-2 h-2 bg-[#ea580c] rounded-full animate-pulse" />
          )}
        </button>

        <div className="h-4 w-[1px] bg-slate-500 hidden sm:block" />

        <div className="relative">
          <button
            onClick={() => setIsProfileOpen(!isProfileOpen)}
            className="flex items-center gap-2.5 p-1.5 rounded-xl hover:bg-white/10 transition-colors cursor-pointer border border-transparent hover:border-white/10"
          >
            <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-[#f75f00] to-[#c2410c] text-white font-bold text-xs flex items-center justify-center shadow-xs ring-2 ring-white/20">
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
            <ChevronDown className="w-3.5 h-3.5 text-slate-300 hidden sm:block" />
          </button>

          {isProfileOpen && (
            <div className="absolute right-0 mt-2 w-72 max-w-[calc(100vw-1.5rem)] bg-white rounded-2xl shadow-2xl border border-slate-200 py-3 z-50 text-slate-900 animate-in fade-in zoom-in-95 duration-150">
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

        <button
          type="button"
          onClick={onOpenMobileMenu}
          aria-label="Open menu"
          aria-controls="mobile-menu"
          aria-expanded={isMobileMenuOpen}
          className="lg:hidden p-2 -mr-1 rounded-lg text-slate-100 hover:text-white hover:bg-white/10 transition-colors cursor-pointer"
        >
          <Menu className="w-5 h-5" />
        </button>
      </div>
    </header>
  );
};