import React from 'react';
import { Monitor, Moon, Sun } from 'lucide-react';
import { ThemePreference, useTheme } from '../context/ThemeContext';

interface ThemeSwitcherProps {
  compact?: boolean;
}

export const ThemeSwitcher: React.FC<ThemeSwitcherProps> = ({ compact = false }) => {
  const { preference, setPreference } = useTheme();

  const options: Array<{ id: ThemePreference; label: string; icon: React.ReactNode }> = [
    { id: 'dark', label: 'Dark', icon: <Moon size={13} /> },
    { id: 'light', label: 'Light', icon: <Sun size={13} /> },
    { id: 'system', label: 'Auto', icon: <Monitor size={13} /> },
  ];

  return (
    <div className="theme-switcher" role="group" aria-label="Color theme switcher">
      {options.map((opt) => (
        <button
          key={opt.id}
          type="button"
          className={`theme-btn ${preference === opt.id ? 'active' : ''}`}
          onClick={() => setPreference(opt.id)}
          title={`${opt.label} theme`}
          aria-pressed={preference === opt.id}
        >
          {opt.icon}
          {!compact && <span>{opt.label}</span>}
        </button>
      ))}
    </div>
  );
};
