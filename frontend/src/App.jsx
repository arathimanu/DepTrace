import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import Sidebar from "./components/Sidebar";
import Navbar from "./components/Navbar";
import Dashboard from "./pages/Dashboard";
import ScanResults from "./pages/ScanResults";
import EcosystemExplorer from "./pages/EcosystemExplorer";
import "./App.css";

function App() {
  return (
    <BrowserRouter>
      <div className="app-layout">
        <Sidebar />

        <div className="main-area">
          <Navbar />

          <main className="page-content">
            <Routes>
              <Route path="/" element={<Dashboard />} />
              <Route path="/results/:resolutionId" element={<ScanResults />} />
              <Route path="/results" element={<Navigate to="/" replace />} />
              <Route path="/ecosystem" element={<EcosystemExplorer />} />
            </Routes>
          </main>
        </div>
      </div>
    </BrowserRouter>
  );
}

export default App;
