import React from 'react';
import {
  Home,
  Layers,
  Leaf,
  MapPin,
  Menu,
  User,
  X,
} from 'lucide-react';
import { ActivePage, UserProfile } from '../types';

interface SidebarProps {
  activePage: ActivePage;
  onSelectPage: (page: ActivePage) => void;
  user: UserProfile;
  savedCount: number;
  onLogout: () => void;
}

export const Sidebar: React.FC<SidebarProps> = ({
  activePage,
  onSelectPage,
  savedCount,
  onLogout,
}) => {
  const [mobileOpen, setMobileOpen] = React.useState(false);

  const navItems: { id: ActivePage; label: string; icon: React.ReactNode; badge?: number }[] = [
    { id: 'research', label: 'Research Platform', icon: <Layers className="w-[18px] h-[18px]" strokeWidth={1.8} /> },
    { id: 'nass-stats', label: 'AP Cotton Statistics', icon: <Layers className="w-[18px] h-[18px]" strokeWidth={1.8} /> },
    { id: 'field-review', label: 'AP Field Review', icon: <Leaf className="w-[18px] h-[18px]" strokeWidth={1.8} /> },
    { id: 'prototype', label: 'Cotton Prototype', icon: <Layers className="w-[18px] h-[18px]" strokeWidth={1.8} /> },
    { id: 'home', label: 'Home', icon: <Home className="w-[18px] h-[18px]" strokeWidth={1.8} /> },
    {
      id: 'statewide',
      label: 'Statewide (26 Districts)',
      icon: (
        <div className="relative">
          <Layers className="w-[18px] h-[18px]" strokeWidth={1.8} />
        </div>
      ),
    },
    {
      id: 'explore',
      label: 'Explore',
      icon: (
        <div className="relative">
          <MapPin className="w-[18px] h-[18px]" strokeWidth={1.8} />
        </div>
      ),
    },
    {
      id: 'farms',
      label: 'Farms',
      icon: <MapPin className="w-[18px] h-[18px]" strokeWidth={1.8} />,
      badge: savedCount,
    },
    { id: 'profile', label: 'Profile', icon: <User className="w-[18px] h-[18px]" strokeWidth={1.8} /> },
  ];

  const handleNav = (id: ActivePage) => {
    onSelectPage(id);
    setMobileOpen(false);
  };

  return (
    <>
      {/* Mobile Header Bar */}
      <div className="lg:hidden flex items-center justify-between bg-white border-b border-stone-200 px-4 py-2.5 z-40">
        <div className="flex items-center gap-2.5">
          <div className="w-9 h-9 rounded-xl bg-[#4a6b49] flex items-center justify-center text-white shadow-sm">
            <Leaf className="w-5 h-5" />
          </div>
          <span className="font-bold text-sm text-stone-800">Cotton Field Detection</span>
        </div>
        <button
          onClick={() => setMobileOpen(!mobileOpen)}
          className="p-2 rounded-lg text-stone-600 hover:bg-stone-100"
          aria-label="Toggle Navigation"
        >
          {mobileOpen ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
        </button>
      </div>

      {mobileOpen && (
        <div
          className="fixed inset-0 bg-black/30 z-40 lg:hidden"
          onClick={() => setMobileOpen(false)}
        />
      )}

      {/* Minimal Narrow White Vertical Sidebar matching Screenshots 2, 3 & 5 */}
      <aside
        className={`fixed lg:static inset-y-0 left-0 z-50 w-[68px] bg-white border-r border-stone-200/90 flex flex-col items-center justify-between py-4 transition-transform duration-200 ease-in-out select-none shrink-0 ${
          mobileOpen ? 'translate-x-0' : '-translate-x-full lg:translate-x-0'
        }`}
      >
        {/* Top Leaf Logo & Stacked Icon+Label Navigation */}
        <div className="flex flex-col items-center w-full space-y-5">
          {/* Rounded Square Olive-Green Leaf Icon */}
          <button
            onClick={() => handleNav('home')}
            className="w-10 h-10 rounded-xl bg-[#4a6b49] hover:bg-[#3d5a3c] flex items-center justify-center text-white shadow-sm transition"
            title="Cotton Field Detection Home"
          >
            <Leaf className="w-5 h-5" strokeWidth={2} />
          </button>

          {/* Vertical Nav Buttons */}
          <nav className="flex flex-col items-center w-full space-y-2 px-1.5">
            {navItems.map((item) => {
              const isActive = activePage === item.id;
              return (
                <button
                  key={item.id}
                  onClick={() => handleNav(item.id)}
                  className={`relative w-full py-2.5 px-1 rounded-xl flex flex-col items-center justify-center gap-1 transition-all ${
                    isActive
                      ? 'bg-[#e9efe7] text-[#2f4b2e] font-semibold'
                      : 'text-stone-500 hover:text-stone-800 hover:bg-stone-100/70 font-medium'
                  }`}
                >
                  {item.icon}
                  <span className="text-[11px] leading-none tracking-tight">{item.label}</span>
                  {item.badge !== undefined && item.badge > 0 && (
                    <span className="absolute top-1.5 right-2 w-4 h-4 rounded-full bg-[#4a6b49] text-white text-[9px] font-bold flex items-center justify-center">
                      {item.badge}
                    </span>
                  )}
                </button>
              );
            })}
          </nav>
        </div>

        {/* Bottom Status Dot / Quick Sign-out indicator matching screenshot */}
        <div className="flex flex-col items-center gap-3">
          <button
            onClick={onLogout}
            title="Active Session — Click to Sign Out"
            className="w-7 h-7 rounded-full hover:bg-stone-100 flex items-center justify-center transition group"
          >
            <span className="w-2.5 h-2.5 rounded-full bg-[#4a6b49] group-hover:bg-red-600 transition-colors" />
          </button>
        </div>
      </aside>
    </>
  );
};
