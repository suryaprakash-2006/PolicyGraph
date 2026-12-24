import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import { LandingPage } from "./pages/LandingPage";
import { OverviewPage } from "./pages/OverviewPage";
import { PolicyExplorerPage } from "./pages/PolicyExplorerPage";
import { PayerComparisonPage } from "./pages/PayerComparisonPage";
import { EvidenceViewerPage } from "./pages/EvidenceViewerPage";
import { ReasoningGraphPage } from "./pages/ReasoningGraphPage";
import { PaymentIntegrityPage } from "./pages/PaymentIntegrityPage";
import { VersionTimelinePage } from "./pages/VersionTimelinePage";
import { ValidationPage } from "./pages/ValidationPage";

export function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<LandingPage />} />

        <Route element={<Layout />}>
          <Route path="dashboard" element={<OverviewPage />} />
          <Route path="policies" element={<PolicyExplorerPage />} />
          <Route path="compare" element={<PayerComparisonPage />} />
          <Route path="evidence" element={<EvidenceViewerPage />} />
          <Route path="evidence/:evidenceId" element={<EvidenceViewerPage />} />
          <Route path="graph" element={<ReasoningGraphPage />} />
          <Route path="graph/:policyId" element={<ReasoningGraphPage />} />
          <Route path="payment-integrity" element={<PaymentIntegrityPage />} />
          <Route path="versions" element={<VersionTimelinePage />} />
          <Route path="versions/:policyId" element={<VersionTimelinePage />} />
          <Route path="validation" element={<ValidationPage />} />
        </Route>

        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}

export default App;
