import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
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
        <Route element={<Layout />}>
          <Route index element={<OverviewPage />} />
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
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}

export default App;
