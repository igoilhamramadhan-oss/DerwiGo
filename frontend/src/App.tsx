import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';

import { AppShell } from './components/AppShell';
import { DemoSessionProvider } from './context/DemoSessionContext';
import { AuditLogsPage } from './pages/AuditLogsPage';
import { CommandPage } from './pages/CommandPage';
import { InventoryPage } from './pages/InventoryPage';
import { LogisticsPage } from './pages/LogisticsPage';

export default function App() {
  return (
    <BrowserRouter>
      <DemoSessionProvider>
        <AppShell>
          <Routes>
            <Route path="/" element={<CommandPage />} />
            <Route path="/inventory" element={<InventoryPage />} />
            <Route path="/logistics" element={<LogisticsPage />} />
            <Route path="/audit-logs" element={<AuditLogsPage />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </AppShell>
      </DemoSessionProvider>
    </BrowserRouter>
  );
}
