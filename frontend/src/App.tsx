import React, { useEffect, useState } from 'react';
import {
  BookOpen,
  CalendarDays,
  History,
  Settings,
  UtensilsCrossed,
} from 'lucide-react';
import { api } from './api';
import { describeDietSummary } from './labels';
import { DishesPage } from './pages/DishesPage';
import { HistoryPage } from './pages/HistoryPage';
import { PlannerPage } from './pages/PlannerPage';
import { SettingsPage } from './pages/SettingsPage';
import type { SettingsModel } from './types';

type TabKey = 'planner' | 'dishes' | 'history' | 'settings';

export function App() {
  const [tab, setTab] = useState<TabKey>('planner');
  const [settings, setSettings] = useState<SettingsModel | null>(null);

  useEffect(() => {
    api.getSettings().then(setSettings).catch(console.error);
  }, []);

  const handleSaveSettings = async (updated: SettingsModel) => {
    const saved = await api.updateSettings(updated);
    setSettings(saved);
  };

  const navItems: Array<{ key: TabKey; label: string; icon: React.ReactNode }> = [
    {
      key: 'planner',
      label: 'Menus',
      icon: <CalendarDays className="w-4 h-4" />,
    },
    {
      key: 'dishes',
      label: 'Carnet de plats',
      icon: <BookOpen className="w-4 h-4" />,
    },
    {
      key: 'history',
      label: 'Historique',
      icon: <History className="w-4 h-4" />,
    },
    {
      key: 'settings',
      label: 'Réglages',
      icon: <Settings className="w-4 h-4" />,
    },
  ];

  return (
    <div className="min-h-screen bg-linen text-charcoal pb-20 md:pb-10">
      {/* Top Navbar */}
      <header className="sticky top-0 z-30 bg-white/90 backdrop-blur-md border-b border-warmborder">
        <div className="max-w-[1600px] mx-auto px-4 sm:px-6 h-14 flex items-center justify-between gap-4">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-xl bg-terracotta flex items-center justify-center text-white shadow-sm">
              <UtensilsCrossed className="w-4 h-4" />
            </div>
            <div>
              <h1 className="font-bold text-base leading-none text-charcoal">
                Menu Maison
              </h1>
              <p className="text-[11px] text-stone-500 hidden sm:block">
                {settings
                  ? `${settings.household.adults} adultes · ${settings.household.children} enfants · ${describeDietSummary(settings.rules.allowed_proteins)}`
                  : 'Menus familiaux équilibrés'}
              </p>
            </div>
          </div>

          {/* Desktop Navigation */}
          <nav className="hidden md:flex items-center gap-1 bg-linen p-1 rounded-xl border border-warmborder">
            {navItems.map((item) => (
              <button
                key={item.key}
                type="button"
                onClick={() => setTab(item.key)}
                className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-semibold transition ${
                  tab === item.key
                    ? 'bg-white text-terracotta shadow-sm'
                    : 'text-stone-600 hover:text-charcoal'
                }`}
              >
                {item.icon}
                {item.label}
              </button>
            ))}
          </nav>
        </div>
      </header>

      {/* Main Content */}
      <main className="max-w-[1600px] mx-auto px-4 sm:px-6 py-5">
        {!settings ? (
          <div className="text-center py-16 text-sm text-stone-500">
            Connexion à Menu Maison...
          </div>
        ) : (
          <>
            {tab === 'planner' && <PlannerPage settings={settings} />}
            {tab === 'dishes' && <DishesPage settings={settings} />}
            {tab === 'history' && <HistoryPage />}
            {tab === 'settings' && (
              <SettingsPage
                settings={settings}
                onSaveSettings={handleSaveSettings}
              />
            )}
          </>
        )}
      </main>

      {/* Mobile Bottom Navigation */}
      <nav className="md:hidden fixed bottom-0 inset-x-0 z-30 bg-white border-t border-warmborder grid grid-cols-4 py-1.5 px-2">
        {navItems.map((item) => (
          <button
            key={item.key}
            type="button"
            onClick={() => setTab(item.key)}
            className={`flex flex-col items-center justify-center gap-0.5 py-1 rounded-lg text-[11px] font-medium ${
              tab === item.key ? 'text-terracotta' : 'text-stone-500'
            }`}
          >
            {item.icon}
            <span>{item.label}</span>
          </button>
        ))}
      </nav>
    </div>
  );
}

export default App;
