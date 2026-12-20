import { Routes, Route, Navigate } from "react-router-dom";
import LoginGate from "./components/LoginGate";
import Sidebar from "./components/Sidebar";
import SettingsPage from "./pages/SettingsPage";
import SuggestionsView from "./pages/SuggestionsView";
import ActivityPage from "./pages/ActivityPage";
import MissingView from "./pages/MissingView";
import TastePage from "./pages/TastePage";

export default function App() {
  return (
    <LoginGate>
      <div className="flex h-screen bg-bg text-fg">
        <Sidebar />
        <main className="flex-1 overflow-auto">
          <Routes>
            <Route index element={<Navigate to="/discover" replace />} />
            <Route path="/discover" element={<SuggestionsView state="pending" title="Discover" />} />
            <Route path="/approved" element={<SuggestionsView state="approved" title="Approved" />} />
            <Route path="/banned" element={<SuggestionsView state="banned" title="Banned" />} />
            <Route path="/removed" element={<SuggestionsView state="removed" title="Removed" />} />
            <Route path="/missing" element={<MissingView />} />
            <Route path="/taste" element={<TastePage />} />
            <Route path="/settings" element={<SettingsPage />} />
            <Route path="/activity" element={<ActivityPage />} />
          </Routes>
        </main>
      </div>
    </LoginGate>
  );
}
