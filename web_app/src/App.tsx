import React, { useEffect, useState } from 'react';
import { App as CapApp } from '@capacitor/app';
import { Network } from '@capacitor/network';
import { StatusBar, Style } from '@capacitor/status-bar';
import {
  deleteSavedFarm,
  fetchSavedFarms,
  saveFieldToFarms,
} from './api';
import { ExplorePage } from './components/ExplorePage';
import { FarmsPage } from './components/FarmsPage';
import { HomeDashboard } from './components/HomeDashboard';
import { LoginPage } from './components/LoginPage';
import { ProfilePage } from './components/ProfilePage';
import { ResearchPlatform } from './components/ResearchPlatform';
import { FieldCandidateReviewPage } from './components/FieldCandidateReviewPage';
import { PrototypeDashboardPage } from './components/PrototypeDashboardPage';
import { CottonStatisticsPage } from './components/CottonStatisticsPage';
import { Sidebar } from './components/Sidebar';
import { StatewideDashboard } from './components/StatewideDashboard';
import {
  ActivePage,
  FieldFeature,
  SavedFarm,
  UserProfile,
} from './types';

const SESSION_STORAGE_KEY = 'agrisense_ap_cotton_session_v1';

export const App: React.FC = () => {
  const [user, setUser] = useState<UserProfile | null>(() => {
    try {
      const raw = localStorage.getItem(SESSION_STORAGE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw);
        return parsed.user || null;
      }
    } catch {}
    return null;
  });

  const [activePage, setActivePage] = useState<ActivePage>('explore');
  const [exploreDistrict, setExploreDistrict] = useState<string>('YSR');
  const [focusFarm, setFocusFarm] = useState<SavedFarm | null>(null);
  const [savedFarms, setSavedFarms] = useState<SavedFarm[]>([]);
  const [isOffline, setIsOffline] = useState(false);

  // Capacitor Native Listeners (Back button, Status bar, Network)
  useEffect(() => {
    // Status bar configuration
    try {
      StatusBar.setStyle({ style: Style.Dark });
      StatusBar.setBackgroundColor({ color: '#2f4b2e' });
    } catch {}

    // Network status listener
    Network.getStatus().then((status) => {
      setIsOffline(!status.connected);
    }).catch(() => {});

    const netListener = Network.addListener('networkStatusChange', (status) => {
      setIsOffline(!status.connected);
    });

    // Hardware back navigation handler on Android
    const backListener = CapApp.addListener('backButton', ({ canGoBack }) => {
      if (activePage !== 'explore') {
        setActivePage('explore');
      } else if (!canGoBack) {
        CapApp.exitApp();
      }
    });

    return () => {
      netListener.then((h) => h.remove()).catch(() => {});
      backListener.then((h) => h.remove()).catch(() => {});
    };
  }, [activePage]);

  const loadFarms = async () => {
    try {
      const res = await fetchSavedFarms();
      setSavedFarms(res.farms);
    } catch {}
  };

  useEffect(() => {
    if (user) {
      loadFarms();
    }
  }, [user]);

  const handleLoginSuccess = (loggedInUser: UserProfile, token: string) => {
    localStorage.setItem(
      SESSION_STORAGE_KEY,
      JSON.stringify({ user: loggedInUser, token })
    );
    setUser(loggedInUser);
    setActivePage('explore');
  };

  const handleLogout = () => {
    localStorage.removeItem(SESSION_STORAGE_KEY);
    setUser(null);
    setActivePage('home');
  };

  const handleNavigate = (page: ActivePage, initialDistrict?: string) => {
    if (initialDistrict) {
      setExploreDistrict(initialDistrict);
    }
    setActivePage(page);
  };

  const handleOpenFarmOnMap = (farm: SavedFarm) => {
    setExploreDistrict(farm.district || 'Kadapa(YSR)');
    setFocusFarm(farm);
    setActivePage('explore');
  };

  const handleSaveFarm = async (feature: FieldFeature) => {
    const p = feature.properties;
    const res = await saveFieldToFarms({
      field_id: p.field_id,
      name: p.name || `${p.district.split('(')[0].trim()} Field ${p.field_id}`,
      crop_type: p.crop_label,
      country: p.country,
      state: p.state,
      district: p.district,
      area_ha: p.area_ha,
      latitude: p.latitude,
      longitude: p.longitude,
      candidate_score: p.candidate_score,
      priority_level: p.priority_level,
      classification: p.classification,
      ndvi: p.ndvi,
      evi: p.evi,
      savi: p.savi,
      ndre: p.ndre,
      ndwi: p.ndwi,
      source_scene: p.source_scene,
      acquisition_date: p.acquisition_date,
      geometry: feature.geometry,
    });
    setSavedFarms(res.farms);
  };

  const handleDeleteFarm = async (farmId: string) => {
    const res = await deleteSavedFarm(farmId);
    setSavedFarms(res.farms);
  };

  if (!user) {
    return <LoginPage onLoginSuccess={handleLoginSuccess} />;
  }

  return (
    <div className="min-h-screen flex flex-col lg:flex-row bg-[#f7f7f2] text-stone-900">
      {isOffline && (
        <div className="bg-amber-600 text-white text-xs font-semibold px-4 py-1.5 text-center fixed top-0 left-0 right-0 z-50 shadow-md">
          Offline Mode: Showing cached candidate data. Network connection unavailable.
        </div>
      )}
      <Sidebar
        activePage={activePage}
        onSelectPage={(page) => setActivePage(page)}
        user={user}
        savedCount={savedFarms.length}
        onLogout={handleLogout}
      />

      <main className="flex-1 flex flex-col min-w-0 overflow-x-hidden">
        {activePage === 'research' && <ResearchPlatform />}
        {activePage === 'field-review' && <FieldCandidateReviewPage />}
        {activePage === 'prototype' && <PrototypeDashboardPage />}
        {activePage === 'nass-stats' && <CottonStatisticsPage />}
        {activePage === 'home' && (
          <HomeDashboard
            user={user}
            onNavigate={handleNavigate}
            onOpenFarmOnMap={handleOpenFarmOnMap}
          />
        )}

        {activePage === 'statewide' && (
          <StatewideDashboard
            onNavigateExplore={(dist) => {
              setExploreDistrict(dist);
              setActivePage('explore');
            }}
          />
        )}

        {activePage === 'explore' && (
          <ExplorePage
            initialDistrict={exploreDistrict}
            initialFocusFarm={focusFarm}
            savedFarms={savedFarms}
            onSaveFarm={handleSaveFarm}
            onClearFocusFarm={() => setFocusFarm(null)}
            onNavigate={(p) => setActivePage(p)}
          />
        )}

        {activePage === 'farms' && (
          <FarmsPage
            farms={savedFarms}
            onOpenOnMap={handleOpenFarmOnMap}
            onDeleteFarm={handleDeleteFarm}
            onNavigateExplore={() => setActivePage('explore')}
          />
        )}

        {activePage === 'profile' && (
          <ProfilePage
            user={user}
            savedFarmsCount={savedFarms.length}
            onLogout={handleLogout}
          />
        )}
      </main>
    </div>
  );
};
export default App;
