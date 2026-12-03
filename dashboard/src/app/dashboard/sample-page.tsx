/* Sample Dashboard Page — Integrates all 6 built UI components from YemenSmart NEXUS design */
import React, { useState, useEffect } from 'react';
import { Header } from '@/components/header/Header';
import { ModularBar } from '@/components/modularbar/ModularBar';
import { TickerWire } from '@/components/tickerwire/TickerWire';
import { SessionBar } from '@/components/sessionbar/SessionBar';
import { PnLBars } from '@/components/pnlbars/PnLBars';
import { PosGuards } from '@/components/posguards/PosGuards';

/* Sample data for the dashboard */
const mockTickerItems = [
  { text: 'BTC/USD ↑ 2.3%', urgent: true },
  { text: 'ETH/USD ↑ 1.1%', urgent: false },
  { text: 'Gold ↑ 0.5%', urgent: true },
  { text: 'US10Y ↑ 0.3%', urgent: false },
];

const mockPnLValues = [1250, -320, 890, -150, 500];

const mockModules = ['Home', 'Trading', 'Analysis', 'Settings'];

export default function SampleDashboard() {
  const [position, setPosition] = useState<'long' | 'flat' | 'short'>('flat');
  const [date] = useState(new Date().toISOString().split('T')[0]);

  return (
    <div style={{ padding: '20px', maxWidth: '1400px', margin: '0 auto' }}>
      {/* Header with balance */}
      <Header
        balance={12458.75}
        onNotificationsClick={() => alert('Notifications clicked')}
        onSettingsClick={() => alert('Settings clicked')}
      />

      {/* Modular Bar */}
      <ModularBar
        modules={mockModules}
        activeIndex={1}
        onSelect={(index) => { window.alert(`Module ${index} selected`) }}
      />

      {/* Ticker Wire */}
      <TickerWire items={mockTickerItems} speed={42} />

      {/* Session Bar */}
      <SessionBar date={date} startHour={9} endHour={17} showNowMarker={true} />

      {/* PnL Bars */}
      <PnLBars values={mockPnLValues} showProfitLoss showTrack />

      {/* PosGuards */}
      <PosGuards
        position={position}
        onPositionChange={(newPos) => setPosition(newPos)}
      />
    </div>
  );
}