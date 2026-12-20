import React, { useEffect, useMemo, useState } from 'react';
import { useAuth } from '../../context/AuthContext';
import { Role } from '../../types/auth';
import {
  LayoutDashboard,
  Users,
  UserPlus,
  FileText,
  GitBranch,
  Clock,
  CalendarDays,
  Receipt,
  Banknote,
  ShieldAlert,
  FileCheck,
  Calendar,
  Megaphone,
  Briefcase,
  Building2,
  Target,
  FileQuestion,
  UserMinus,
  BarChart3,
  User,
  Settings,
  ChevronDown,
  PanelLeftClose,
  PanelLeftOpen,
  X,
} from 'lucide-react';
import { VetanAILogo } from '../common/vetanai_logo';

interface SidebarProps {
  activeTab: string;
  onSelectTab: (tabId: string) => void;
  /** Desktop: narrow icon-only rail instead of the full menu. */
  collapsed: boolean;
  onToggleCollapsed: () => void;
  /** Mobile: the menu slides in from the right as a drawer. */
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

interface NavItem {
  id: string;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
  roles: Role[];
  badge?: string;
}

interface NavSection {
  id: string;
  title: string;
  items: NavItem[];
  flat?: boolean;
}

export const Sidebar: React.FC<SidebarProps> = ({
  activeTab,
  onSelectTab,
  collapsed,
  onToggleCollapsed,
  mobileOpen,
  onCloseMobile,
}) => {
  const { user } = useAuth();
  const role: Role = user?.role || 'EMPLOYEE';

  const sections: NavSection[] = useMemo(
    () => [
      {
        id: 'home',
        title: 'Home',
        flat: true,
        items: [
          { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard, roles: ['ADMIN', 'EMPLOYEE'] },
          { id: 'profile', label: 'My Profile', icon: User, roles: ['ADMIN', 'EMPLOYEE'] },
          { id: 'settings', label: 'System Settings', icon: Settings, roles: ['ADMIN'] },
        ],
      },
      {
        id: 'people',
        title: 'People',
        items: [
          { id: 'employees', label: 'Employees Directory', icon: Users, roles: ['ADMIN'] },
          { id: 'organization', label: 'Departments & Org', icon: Building2, roles: ['ADMIN'] },
          { id: 'onboarding', label: 'Onboarding Queue', icon: UserPlus, roles: ['ADMIN'], badge: '1 New' },
          { id: 'documents', label: 'Employee Documents', icon: FileText, roles: ['ADMIN', 'EMPLOYEE'] },
          { id: 'lifecycle', label: 'Employee Lifecycle', icon: GitBranch, roles: ['ADMIN', 'EMPLOYEE'] },
          { id: 'recruitment', label: 'Recruitment & Referrals', icon: Briefcase, roles: ['ADMIN', 'EMPLOYEE'] },
        ],
      },
      {
        id: 'time',
        title: 'Time',
        items: [
          { id: 'attendance', label: 'Attendance & Overtime', icon: Clock, roles: ['ADMIN', 'EMPLOYEE'] },
          { id: 'shifts', label: 'Work Shifts & Rosters', icon: Calendar, roles: ['ADMIN'] },
        ],
      },
      {
        id: 'payroll',
        title: 'Payroll',
        items: [
          { id: 'leave', label: 'Leave Management', icon: CalendarDays, roles: ['ADMIN', 'EMPLOYEE'] },
          { id: 'expenses', label: 'Expense Claims', icon: Receipt, roles: ['ADMIN', 'EMPLOYEE'] },
          {
            id: 'payroll',
            label: role === 'EMPLOYEE' ? 'My Payslips' : 'Payroll Management',
            icon: Banknote,
            roles: ['ADMIN', 'HR', 'EMPLOYEE'],
          },
          {
            id: 'tax',
            label: role === 'EMPLOYEE' ? 'My Tax & Form 16' : 'Tax & Form 16',
            icon: FileCheck,
            roles: ['ADMIN', 'HR', 'EMPLOYEE'],
          },
        ],
      },
      {
        id: 'compliance',
        title: 'Compliance',
        items: [
          { id: 'policies', label: 'Company Policies', icon: FileCheck, roles: ['ADMIN', 'EMPLOYEE'] },
          // Rule 21: Highly confidential, not visible to managers or employees
          { id: 'posh', label: 'POSH Committee', icon: ShieldAlert, roles: ['ADMIN'] },
          { id: 'holidays', label: 'Public Holidays', icon: Calendar, roles: ['ADMIN', 'EMPLOYEE'] },
          { id: 'announcements', label: 'Announcements', icon: Megaphone, roles: ['ADMIN', 'EMPLOYEE'] },
        ],
      },
      {
        id: 'talent',
        title: 'Talent',
        items: [
          { id: 'performance', label: 'Performance Reviews', icon: Target, roles: ['ADMIN'] },
          { id: 'hr_requests', label: 'HR Service Desk', icon: FileQuestion, roles: ['ADMIN', 'EMPLOYEE'] },
          { id: 'full_final', label: 'Full & Final Settlement', icon: UserMinus, roles: ['ADMIN'] },
        ],
      },
      {
        id: 'insights',
        title: 'Insights',
        items: [
          { id: 'reports', label: 'Reports & Analytics', icon: BarChart3, roles: ['ADMIN'] },
          // Restricted to Admin
          { id: 'audit_logs', label: 'Security & Audit Logs', icon: ShieldAlert, roles: ['ADMIN'] },
        ],
      },
    ],
    [role]
  );

  const [openSections, setOpenSections] = useState<Set<string>>(new Set());

  // Keep the section containing the active tab expanded.
  useEffect(() => {
    const owner = sections.find((s) => s.items.some((i) => i.id === activeTab));
    if (owner) {
      setOpenSections((prev) => {
        if (prev.has(owner.id)) return prev;
        const next = new Set(prev);
        next.add(owner.id);
        return next;
      });
    }
  }, [activeTab, sections]);

  const toggleSection = (sectionId: string) => {
    setOpenSections((prev) => {
      const next = new Set(prev);
      if (next.has(sectionId)) next.delete(sectionId);
      else next.add(sectionId);
      return next;
    });
  };

  const select = (tabId: string) => {
    onSelectTab(tabId);
    onCloseMobile();
  };

  const renderItem = (item: NavItem, compact = false) => {
    const Icon = item.icon;
    const isActive = activeTab === item.id;

    if (compact) {
      return (
        <button
          key={item.id}
          onClick={() => select(item.id)}
          title={item.label}
          aria-label={item.label}
          aria-current={isActive ? 'page' : undefined}
          className={`relative w-10 h-10 mx-auto flex items-center justify-center rounded-lg transition-colors cursor-pointer ${
            isActive ? 'bg-[#ea580c] text-white shadow-xs' : 'text-slate-300 hover:bg-[#f75f00]/20 hover:text-white'
          }`}
        >
          <Icon className="w-[18px] h-[18px]" />
          {item.badge && <span className="absolute top-1.5 right-1.5 w-1.5 h-1.5 rounded-full bg-amber-400" />}
        </button>
      );
    }

    return (
      <button
        key={item.id}
        onClick={() => select(item.id)}
        aria-current={isActive ? 'page' : undefined}
        className={`w-full flex items-center justify-between px-3 py-2.5 lg:py-2 rounded-lg text-sm lg:text-xs font-medium transition-colors cursor-pointer text-left ${
          isActive
            ? 'bg-[#ea580c] text-white shadow-xs font-semibold'
            : 'text-slate-200 hover:bg-[#f75f00]/20 hover:text-white'
        }`}
      >
        <div className="flex items-center gap-2.5 truncate">
          <Icon className={`w-4 h-4 shrink-0 ${isActive ? 'text-white' : 'text-slate-300'}`} />
          <span className="truncate">{item.label}</span>
        </div>
        {item.badge && (
          <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-amber-500/20 text-amber-300 border border-amber-500/30">
            {item.badge}
          </span>
        )}
      </button>
    );
  };

  const visibleSections = sections
    .map((section) => ({ ...section, items: section.items.filter((item) => item.roles.includes(role)) }))
    .filter((section) => section.items.length > 0);

  /** Full menu with collapsible groups (desktop expanded, and the mobile drawer). */
  const fullMenu = (
    <div className="py-4 space-y-1">
      {visibleSections.map((section) => {
        if (section.flat) {
          return (
            <div key={section.id} className="px-3 pb-1">
              {section.items.map((item) => renderItem(item))}
            </div>
          );
        }

        const isExpanded = openSections.has(section.id);
        const hasActive = section.items.some((i) => i.id === activeTab);
        const hasBadge = section.items.some((i) => i.badge);

        return (
          <div key={section.id} className="px-3">
            <button
              onClick={() => toggleSection(section.id)}
              aria-expanded={isExpanded}
              className={`w-full flex items-center justify-between px-3 py-2.5 lg:py-2 rounded-lg text-[11px] font-bold tracking-wider uppercase transition-colors cursor-pointer ${
                hasActive && !isExpanded ? 'text-white bg-[#f75f00]/30' : 'text-slate-300 hover:text-white hover:bg-white/5'
              }`}
            >
              <span className="flex items-center gap-2">
                {section.title}
                {hasBadge && !isExpanded && <span className="w-1.5 h-1.5 rounded-full bg-amber-400" />}
              </span>
              <ChevronDown className={`w-3.5 h-3.5 transition-transform duration-200 ${isExpanded ? 'rotate-180' : ''}`} />
            </button>

            {isExpanded && <div className="space-y-0.5 mt-1 mb-2">{section.items.map((item) => renderItem(item))}</div>}
          </div>
        );
      })}
    </div>
  );

  /** Icon rail for the collapsed desktop sidebar: every page as an icon, groups separated by a rule. */
  const compactMenu = (
    <div className="py-3 space-y-1">
      {visibleSections.map((section, idx) => (
        <div key={section.id} className={`space-y-1 ${idx > 0 ? 'pt-2 mt-2 border-t border-white/10 mx-3' : ''}`}>
          {section.items.map((item) => renderItem(item, true))}
        </div>
      ))}
    </div>
  );

  return (
    <>
      {/* Desktop: left sidebar, full or collapsed to an icon rail */}
      <aside
        className={`hidden lg:flex flex-col bg-[#001c5d] text-slate-200 h-[calc(100vh-4rem)] sticky top-16 self-start select-none shrink-0 border-r border-[#f75f00]/30 transition-[width] duration-200 ease-in-out ${
          collapsed ? 'w-16' : 'w-64'
        }`}
      >
        <nav className="flex-1 overflow-y-auto overflow-x-hidden no-scrollbar" aria-label="Main">
          {collapsed ? compactMenu : fullMenu}
        </nav>

        <div className="border-t border-[#f75f00]/30 bg-[#00123f] p-2">
          <button
            onClick={onToggleCollapsed}
            title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            aria-expanded={!collapsed}
            className={`w-full flex items-center gap-2.5 px-3 py-2 rounded-lg text-xs font-medium text-slate-300 hover:text-white hover:bg-white/10 transition-colors cursor-pointer ${
              collapsed ? 'justify-center px-0' : ''
            }`}
          >
            {collapsed ? <PanelLeftOpen className="w-4 h-4" /> : <PanelLeftClose className="w-4 h-4" />}
            {!collapsed && <span>Collapse sidebar</span>}
          </button>
        </div>
      </aside>

      {/* Mobile: drawer from the right */}
      <div
        className={`lg:hidden fixed inset-0 z-40 bg-slate-900/50 backdrop-blur-[1px] transition-opacity duration-200 ${
          mobileOpen ? 'opacity-100' : 'opacity-0 pointer-events-none'
        }`}
        onClick={onCloseMobile}
        aria-hidden="true"
      />
      <aside
        id="mobile-menu"
        role="dialog"
        aria-modal="true"
        aria-label="Main menu"
        aria-hidden={!mobileOpen}
        className={`lg:hidden fixed top-0 right-0 z-50 h-full w-72 max-w-[85vw] flex flex-col bg-[#001c5d] text-slate-200 shadow-2xl border-l border-[#f75f00]/30 transition-transform duration-200 ease-out ${
          mobileOpen ? 'translate-x-0' : 'translate-x-full invisible'
        }`}
      >
        <div className="h-16 shrink-0 flex items-center justify-between px-4 border-b border-[#f75f00]/30">
          <div className="bg-white px-2.5 py-1 rounded-lg">
            <VetanAILogo size="xs" variant="horizontal" />
          </div>
          <button
            onClick={onCloseMobile}
            aria-label="Close menu"
            className="p-2 -mr-2 rounded-lg text-slate-200 hover:text-white hover:bg-white/10 cursor-pointer"
          >
            <X className="w-5 h-5" />
          </button>
        </div>
        <nav className="flex-1 overflow-y-auto overscroll-contain" aria-label="Main">
          {fullMenu}
        </nav>
      </aside>
    </>
  );
};
