import React, { useEffect, useState } from 'react';
import { request } from '../../services/api';
import { Navbar } from './Navbar';
import { Sidebar } from './Sidebar';
import { ChatbotDrawer } from './ChatbotDrawer';
import { NotificationDrawer } from './NotificationDrawer';

interface BaseLayoutProps {
  children: React.ReactNode;
  activeTab: string;
  onSelectTab: (tabId: string) => void;
  sectionTitle?: string;
}

export const BaseLayout: React.FC<BaseLayoutProps> = ({
  children,
  activeTab,
  onSelectTab,
  sectionTitle,
}) => {
  const [isChatOpen, setIsChatOpen] = useState(false);
  const [isNotificationsOpen, setIsNotificationsOpen] = useState(false);
  // Desktop: collapsed icon rail, remembered between visits. Mobile: right-hand drawer.
  const [isSidebarCollapsed, setIsSidebarCollapsed] = useState(
    () => typeof window !== 'undefined' && window.localStorage.getItem('vetanai_sidebar_collapsed') === '1'
  );
  const [isMobileMenuOpen, setIsMobileMenuOpen] = useState(false);

  const toggleCollapsed = () =>
    setIsSidebarCollapsed((prev) => {
      window.localStorage.setItem('vetanai_sidebar_collapsed', prev ? '0' : '1');
      return !prev;
    });

  // Mobile drawer: Esc closes it, the page behind does not scroll, and it closes if the screen becomes desktop-wide.
  useEffect(() => {
    if (!isMobileMenuOpen) return;
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setIsMobileMenuOpen(false);
    const desktop = window.matchMedia('(min-width: 1024px)');
    const onWide = () => desktop.matches && setIsMobileMenuOpen(false);
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    window.addEventListener('keydown', onKey);
    desktop.addEventListener('change', onWide);
    return () => {
      document.body.style.overflow = previousOverflow;
      window.removeEventListener('keydown', onKey);
      desktop.removeEventListener('change', onWide);
    };
  }, [isMobileMenuOpen]);
  const [unreadCount, setUnreadCount] = useState(0);

  // Unread badge on the bell: refreshed on load and whenever the drawer is closed.
  useEffect(() => {
    if (isNotificationsOpen) return;
    request<{ notifications: { isRead?: boolean }[] }>('/notifications')
      .then((res) => setUnreadCount(res.notifications.filter((n) => !n.isRead).length))
      .catch(() => setUnreadCount(0));
  }, [isNotificationsOpen]);

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 flex flex-col font-sans">
      <Navbar
        onOpenNotifications={() => setIsNotificationsOpen(true)}
        unreadCount={unreadCount}
        currentSectionTitle={sectionTitle}
        isSidebarCollapsed={isSidebarCollapsed}
        onToggleSidebar={toggleCollapsed}
        isMobileMenuOpen={isMobileMenuOpen}
        onOpenMobileMenu={() => setIsMobileMenuOpen(true)}
      />

      <div className="flex-1 flex min-h-[calc(100vh-4rem)]">
        <Sidebar
          activeTab={activeTab}
          onSelectTab={onSelectTab}
          collapsed={isSidebarCollapsed}
          onToggleCollapsed={toggleCollapsed}
          mobileOpen={isMobileMenuOpen}
          onCloseMobile={() => setIsMobileMenuOpen(false)}
        />

        <main className="flex-1 min-w-0 p-3 sm:p-6 lg:p-8">
          <div className="max-w-7xl mx-auto">{children}</div>
        </main>
      </div>

      <ChatbotDrawer isOpen={isChatOpen} onToggle={() => setIsChatOpen(!isChatOpen)} onClose={() => setIsChatOpen(false)} />
      <NotificationDrawer isOpen={isNotificationsOpen} onClose={() => setIsNotificationsOpen(false)} />
    </div>
  );
};
