import React, { useEffect } from 'react';
import { Header } from './components/common/Header';
import { Stepper } from './components/common/Stepper';
import { Step1UploadDetails } from './components/step1_upload/Step1UploadDetails';
import { Step2ValidationSummary } from './components/step2_validation_summary/Step2ValidationSummary';
import { Step3ReviewWorkbench } from './components/step3_review_workbench/Step3ReviewWorkbench';
import { Step4ReportSubmit } from './components/step4_report_submit/Step4ReportSubmit';
import { GeneratedReportsView } from './components/reports/GeneratedReportsView';
import { AdminReportsDashboardView } from './components/reports/AdminReportsDashboardView';
import { HelpSupportView } from './components/help/HelpSupportView';
import { AccountProfileView } from './components/account/AccountProfileView';
import { LoginPage } from './components/auth/LoginPage';
import { FloatingAiChatWidget } from './components/common/FloatingAiChatWidget';
import { useShipment } from './context/ShipmentContext';

export const AppContent: React.FC = () => {
  const { currentStep, activeNavTab, authUser, loginUser, hasExtractedDocument } = useShipment();

  useEffect(() => {
    window.scrollTo({ top: 0, left: 0, behavior: 'auto' });
    document.documentElement.scrollTop = 0;
    document.body.scrollTop = 0;
  }, [activeNavTab, currentStep, authUser?.id]);

  // If user is not authenticated, render the Login Page
  if (!authUser) {
    return <LoginPage onLoginSuccess={loginUser} />;
  }

  const isAdmin =
    String(authUser?.id || '').toLowerCase() === 'user-2' ||
    String(authUser?.role || '').toLowerCase().includes('admin');

  return (
    <div className="min-h-screen flex flex-col bg-cb-bg-page text-gray-900 font-sans selection:bg-cb-gold selection:text-black">
      {/* Top Header */}
      <Header />

      {/* Main Content Area */}
      <main className="flex-1 pb-16">
        {/* Render Reports View: Admin gets special Admin Reports Oversight Dashboard; Users get their own Reports View */}
        {(activeNavTab === 'reports' || (isAdmin && activeNavTab !== 'account')) && (
          isAdmin ? <AdminReportsDashboardView /> : <GeneratedReportsView />
        )}

        {/* Render Help & Support View (hidden for Admin) */}
        {!isAdmin && activeNavTab === 'help' && <HelpSupportView />}

        {/* Render Account Profile */}
        {activeNavTab === 'account' && <AccountProfileView />}

        {/* Render Shipments Workflow (Steps 1 to 4, hidden for Admin) */}
        {!isAdmin && activeNavTab === 'shipments' && (
          <>
            {/* 4-Step Stepper Ribbon */}
            <Stepper />

            {/* Step 1: Upload & Details (enforced whenever no document has been extracted yet) */}
            {(currentStep === 1 || !hasExtractedDocument) && <Step1UploadDetails />}

            {/* Step 2: AI Validation */}
            {hasExtractedDocument && currentStep === 2 && <Step2ValidationSummary />}

            {/* Step 3: Review & Fix */}
            {hasExtractedDocument && currentStep === 3 && <Step3ReviewWorkbench />}

            {/* Step 4: Report & Submit */}
            {hasExtractedDocument && currentStep === 4 && <Step4ReportSubmit />}
          </>
        )}
      </main>

      {/* Global Application Footer */}
      <footer className="bg-white border-t border-gray-200 py-4 px-6 text-center text-xs text-gray-400">
        <div className="max-w-7xl mx-auto flex flex-col sm:flex-row items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <span className="font-bold text-cb-brown">CrossBorder Ready</span>
            <span>·</span>
            <span>AI Customs Documentation Analyzer & Generator</span>
          </div>
        </div>
      </footer>

      {/* Global Floating AI Customs Copilot */}
      <FloatingAiChatWidget />
    </div>
  );
};

export const App: React.FC = () => {
  return <AppContent />;
};

export default App;
