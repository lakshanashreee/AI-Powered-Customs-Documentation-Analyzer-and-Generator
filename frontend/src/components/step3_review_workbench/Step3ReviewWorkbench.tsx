import React, { useState } from 'react';
import {
  CheckCircle2,
  AlertCircle,
  AlertTriangle,
  RefreshCw,
  Download,
  ArrowRight,
  ArrowLeft,
  Sparkles,
  Check,
  Edit3,
  ChevronRight,
  ListFilter,
  FileText
} from 'lucide-react';
import { useShipment } from '../../context/ShipmentContext';
import { Badge } from '../common/Badge';
import { ManualEditModal } from '../common/ManualEditModal';
import { formatMoney } from '../../utils/currency';
import { computeScoreBreakdown } from '../../utils/scoreBreakdown';

export const Step3ReviewWorkbench: React.FC = () => {
  const {
    shipmentDetails,
    documents,
    issues,
    selectedIssue,
    selectedIssueId,
    setSelectedIssueId,
    filterSeverity,
    setFilterSeverity,
    readinessScore,
    criticalCount,
    warningsCount,
    checksPassedCount,
    acceptFix,
    editManually,
    ignoreIssue,
    setStep,
    triggerRevalidation,
    isValidating,
    lastExtractedFields,
    isOriginManual,
    isDestinationManual
  } = useShipment();

  const [isEditModalOpen, setIsEditModalOpen] = useState(false);
  const [actionFeedback, setActionFeedback] = useState<string | null>(null);
  const scoreBreakdown = computeScoreBreakdown(issues);

  const quantityIssue = issues.find((i) => i.field === 'quantity');
  const weightIssue = issues.find((i) => i.field === 'gross_weight');
  const sellerIssue = issues.find((i) => i.field === 'seller_name' || i.field === 'seller_company');
  const decValIssue = issues.find((i) => i.field === 'declared_value');

  // Filter issues
  const filteredIssues = issues.filter((issue) => {
    if (filterSeverity === 'all') return true;
    return issue.severity === filterSeverity;
  });

  const advanceToNextIssue = (actedIssueId: string, treatHsAsPendingVerification = false) => {
    const nextOpen = issues.find(
      (i) => i.id !== actedIssueId && i.severity !== 'passed' && i.status === 'open'
    );
    if (nextOpen) {
      setSelectedIssueId(nextOpen.id);
      return;
    }
    const nextNeedsVerify = issues.find(
      (i) => i.id !== actedIssueId && i.status === 'needs_verification'
    );
    if (nextNeedsVerify) {
      setSelectedIssueId(nextNeedsVerify.id);
      return;
    }
    if (treatHsAsPendingVerification) {
      setSelectedIssueId(actedIssueId);
    }
  };

  const handleAcceptFix = (issueId: string) => {
    const target = issues.find((i) => i.id === issueId);
    if (!target) return;

    const needsManualInput =
      target.invoiceValue === 'Not in document' ||
      target.invoiceValue === 'Not specified in document' ||
      target.invoiceValue === 'Not detected' ||
      target.invoiceValue === 'Missing';

    if (needsManualInput) {
      setIsEditModalOpen(true);
      return;
    }

    acceptFix(issueId);
    setActionFeedback('✓ Fix applied! Field updated & readiness score increased.');
    advanceToNextIssue(issueId);
    setTimeout(() => setActionFeedback(null), 3500);
  };

  const handleIgnore = (issueId: string) => {
    ignoreIssue(issueId);
    setActionFeedback('⚠️ Issue ignored (−3 pts).');
    advanceToNextIssue(issueId);
    setTimeout(() => setActionFeedback(null), 3000);
  };

  const handleDownloadCorrectionReport = () => {
    const csvContent =
      'data:text/csv;charset=utf-8,' +
      ['Field,Original,Corrected,Status', ...issues.map((i) => `"${i.displayName}","${i.enteredValue}","${i.invoiceValue}","${i.status}"`)].join('\n');
    const encodedUri = encodeURI(csvContent);
    const link = document.createElement('a');
    link.setAttribute('href', encodedUri);
    link.setAttribute('download', `Correction_Report_Shipment_${shipmentDetails.shipmentNumber}.csv`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  };

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-6">
      {/* Breadcrumbs Navigation */}
      <div className="flex items-center space-x-1.5 text-xs text-gray-500">
        <span
          onClick={() => setStep(1)}
          className="hover:text-gray-900 cursor-pointer font-medium"
        >
          Shipments
        </span>
        <span>/</span>
        <span className="font-semibold text-gray-800">
          #{shipmentDetails.shipmentNumber}
        </span>
        <span>/</span>
        <span className="text-gray-500">Review & fix</span>
      </div>

      {/* Page Title & Action Buttons */}
      <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-3xl font-extrabold text-gray-950 tracking-tight">
            Validation results · Shipment #{shipmentDetails.shipmentNumber}
          </h1>
          <div className="flex items-center gap-2 mt-1 text-xs sm:text-sm text-gray-600">
            <CheckCircle2 className="w-4 h-4 text-emerald-600 flex-shrink-0" />
            <span>AI validation completed - Review the highlighted differences below.</span>
          </div>
        </div>

        <div className="flex items-center space-x-2.5">
          <button
            type="button"
            onClick={triggerRevalidation}
            disabled={isValidating}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-gray-300 bg-white hover:bg-gray-50 text-gray-700 font-semibold text-xs shadow-sm transition-colors disabled:opacity-50"
          >
            <RefreshCw className={`w-3.5 h-3.5 text-gray-500 ${isValidating ? 'animate-spin' : ''}`} />
            <span>{isValidating ? 'Re-validating...' : 'Re-validate'}</span>
          </button>

          <button
            type="button"
            onClick={handleDownloadCorrectionReport}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-gray-300 bg-white hover:bg-gray-50 text-gray-700 font-semibold text-xs shadow-sm transition-colors"
          >
            <Download className="w-3.5 h-3.5 text-gray-500" />
            <span>Download correction report</span>
          </button>
        </div>
      </div>

      {/* Feedback Toast */}
      {actionFeedback && (
        <div className="p-3 bg-amber-50 border border-amber-300 rounded-xl text-xs font-semibold text-amber-900 animate-in fade-in flex items-center justify-between">
          <span>{actionFeedback}</span>
        </div>
      )}

      {/* 4 KPI Metric Cards in a Row */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {/* Clearance readiness */}
        <div className="bg-white rounded-2xl p-5 border border-gray-200 shadow-card flex flex-col justify-between">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-gray-500">Clearance readiness</span>
            <span className="text-[10px] font-bold text-amber-800 bg-amber-100 px-2 py-0.5 rounded-full border border-amber-200">
              {readinessScore >= 90 ? 'Ready' : 'Needs review'}
            </span>
          </div>

          <div className="my-2 flex items-baseline gap-1">
            <span className="text-3xl font-extrabold text-gray-950">{readinessScore}</span>
            <span className="text-sm font-semibold text-gray-400">/ 100</span>
          </div>

          {/* Progress gauge bar */}
          <div className="w-full bg-gray-100 rounded-full h-2 overflow-hidden">
            <div
              className={`h-full transition-all duration-500 ${
                readinessScore >= 90 ? 'bg-emerald-500' : 'bg-amber-400'
              }`}
              style={{ width: `${readinessScore}%` }}
            />
          </div>
          <span className="text-[11px] font-mono text-gray-500 mt-1.5">
            {scoreBreakdown.totalDeductions === 0 ? '100 base − 0' : `100 − ${scoreBreakdown.totalDeductions} pts`}
          </span>
        </div>

        {/* Critical issues */}
        <div className="bg-white rounded-2xl p-5 border border-gray-200 shadow-card flex items-center justify-between">
          <div>
            <span className="text-xs font-semibold text-gray-500 block">Critical issues</span>
            <span className="text-3xl font-extrabold text-red-600 mt-1 block">
              {criticalCount}
            </span>
          </div>
          <div className="w-10 h-10 rounded-full bg-red-50 text-red-600 flex items-center justify-center">
            <AlertCircle className="w-6 h-6" />
          </div>
        </div>

        {/* Warnings */}
        <div className="bg-white rounded-2xl p-5 border border-gray-200 shadow-card flex items-center justify-between">
          <div>
            <span className="text-xs font-semibold text-gray-500 block">Warnings</span>
            <span className="text-3xl font-extrabold text-amber-500 mt-1 block">
              {warningsCount}
            </span>
          </div>
          <div className="w-10 h-10 rounded-full bg-amber-50 text-amber-500 flex items-center justify-center">
            <AlertTriangle className="w-6 h-6" />
          </div>
        </div>

        {/* Checks passed */}
        <div className="bg-white rounded-2xl p-5 border border-gray-200 shadow-card flex items-center justify-between">
          <div>
            <span className="text-xs font-semibold text-gray-500 block">Checks passed</span>
            <span className="text-3xl font-extrabold text-emerald-600 mt-1 block">
              {checksPassedCount}
            </span>
          </div>
          <div className="w-10 h-10 rounded-full bg-emerald-50 text-emerald-600 flex items-center justify-center">
            <CheckCircle2 className="w-6 h-6" />
          </div>
        </div>
      </div>

      {/* Precise Score Breakdown Reason Strip */}
      <div className="bg-amber-50/70 rounded-2xl px-4 py-3 border border-amber-200/80 flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs">
        <div className="space-y-0.5">
          <span className="font-bold text-cb-brown">
            Score Breakdown ({readinessScore} / 100):
          </span>{' '}
          <span className="font-mono text-gray-800">{scoreBreakdown.formulaText}</span>
          {scoreBreakdown.deductions.length > 0 && (
            <div className="text-[11px] text-amber-900 mt-1">
              Deductions: {scoreBreakdown.deductions.map((d) => `${d.field} (${d.points} pts)`).join(' · ')}
            </div>
          )}
        </div>
        {scoreBreakdown.deductions.length > 0 && (
          <span className="text-[11px] font-semibold text-gray-600 flex-shrink-0">
            Accepting/editing an issue restores its deducted points.
          </span>
        )}
      </div>

      {/* Main 2-Column Split Workbench Area */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        {/* Left Column: Issues Table (7 cols) */}
        <div className="lg:col-span-7 bg-white rounded-3xl border border-gray-200 shadow-card overflow-hidden">
          {/* Table Header Controls */}
          <div className="p-4 sm:p-5 border-b border-gray-200 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <h2 className="text-base font-bold text-gray-900">Issues found</h2>
              <span className="text-xs text-gray-500">({filteredIssues.length} shown)</span>
            </div>

            {/* Filter Dropdown */}
            <div className="flex items-center gap-1.5">
              <ListFilter className="w-3.5 h-3.5 text-gray-400" />
              <select
                value={filterSeverity}
                onChange={(e) => setFilterSeverity(e.target.value as any)}
                className="text-xs font-semibold text-gray-700 bg-gray-50 border border-gray-300 rounded-lg px-2.5 py-1 outline-none focus:border-cb-gold"
              >
                <option value="all">Filter: All</option>
                <option value="critical">Critical</option>
                <option value="warning">Warning</option>
                <option value="passed">Passed</option>
              </select>
            </div>
          </div>

          {/* Issues Table */}
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-gray-50/80 text-gray-500 font-semibold uppercase tracking-wider text-[10px] border-b border-gray-200">
                <tr>
                  <th className="py-2.5 px-4">Severity</th>
                  <th className="py-2.5 px-3">Field</th>
                  <th className="py-2.5 px-3">Invoice</th>
                  <th className="py-2.5 px-3">Entered</th>
                  <th className="py-2.5 px-3 text-right"></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {filteredIssues.map((issue) => {
                  const isSelected = selectedIssueId === issue.id;

                  return (
                    <tr
                      key={issue.id}
                      onClick={() => setSelectedIssueId(issue.id)}
                      className={`cursor-pointer transition-colors ${
                        isSelected
                          ? 'bg-amber-100/60 font-medium'
                          : 'hover:bg-amber-50/40'
                      }`}
                    >
                      <td className="py-3 px-4">
                        <Badge variant={issue.severity} />
                      </td>
                      <td className="py-3 px-3 font-semibold text-gray-900">
                        {issue.displayName}
                        {(issue.status === 'corrected' || issue.status === 'updated' || issue.status === 'added') && (
                          <span className="ml-1.5 text-[10px] text-emerald-600">
                            ✓ {issue.status}
                          </span>
                        )}
                        {issue.status === 'ignored' && (
                          <span className="ml-1.5 text-[10px] text-amber-700">· ignored (−3 pts)</span>
                        )}
                      </td>
                      <td className="py-3 px-3 text-gray-700 font-mono">
                        {issue.invoiceValue}
                      </td>
                      <td className="py-3 px-3 text-gray-700 font-mono">
                        {issue.enteredValue}
                      </td>
                      <td className="py-3 px-3 text-right text-gray-400">
                        <ChevronRight className={`w-4 h-4 ml-auto transition-transform ${isSelected ? 'text-cb-brown translate-x-0.5' : ''}`} />
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>

        {/* Right Column: AI Explanation & Action Card (5 cols) */}
        <div className="lg:col-span-5 bg-white rounded-3xl p-6 border border-gray-200 shadow-card space-y-4">
          {selectedIssue ? (
            <>
              {/* Card Header */}
              <div className="flex items-center justify-between pb-3 border-b border-gray-100">
                <div className="flex items-center gap-1.5 text-xs font-bold text-gray-600 uppercase tracking-wider">
                  <Sparkles className="w-4 h-4 text-cb-gold-dark" />
                  <span>AI Explanation</span>
                </div>
                <Badge variant={selectedIssue.severity} />
              </div>

              {/* Title & Body */}
              <div>
                <h3 className="text-lg font-extrabold text-gray-950">
                  {selectedIssue.displayName}
                </h3>
                <p className="text-xs sm:text-sm text-gray-600 mt-2 leading-relaxed">
                  {selectedIssue.description}
                </p>
              </div>

              {/* Suggested Correction Box (yellow/gold background) */}
              <div className="p-4 rounded-2xl bg-amber-50/80 border border-amber-200/90 text-xs space-y-1">
                <span className="font-bold text-[10px] text-amber-800 uppercase tracking-wider block">
                  Suggested Correction
                </span>
                <p className="font-bold text-gray-950 text-sm">
                  {selectedIssue.suggestedCorrection}
                </p>
              </div>

              {/* Action Buttons Row */}
              <div className="flex flex-wrap items-center gap-2 pt-2">
                {selectedIssue.status === 'open' && selectedIssue.severity !== 'passed' ? (
                  <>
                    <button
                      type="button"
                      onClick={() => handleAcceptFix(selectedIssue.id)}
                      className="flex-1 inline-flex items-center justify-center gap-1.5 py-2.5 px-3 rounded-xl bg-cb-gold hover:bg-cb-gold-hover text-cb-brown font-extrabold text-xs shadow-sm transition-all active:scale-95"
                    >
                      <Check className="w-4 h-4 stroke-[2.5]" />
                      <span>Accept fix</span>
                    </button>

                    <button
                      type="button"
                      onClick={() => setIsEditModalOpen(true)}
                      className="inline-flex items-center justify-center gap-1.5 py-2.5 px-3 rounded-xl border border-gray-300 bg-white hover:bg-gray-50 text-gray-700 font-semibold text-xs shadow-sm transition-colors"
                    >
                      <Edit3 className="w-3.5 h-3.5 text-gray-500" />
                      <span>Edit manually</span>
                    </button>

                    <button
                      type="button"
                      onClick={() => handleIgnore(selectedIssue.id)}
                      className="py-2.5 px-3 text-xs font-semibold text-gray-500 hover:text-gray-900 transition-colors"
                    >
                      Ignore
                    </button>
                  </>
                ) : (
                  <div className="flex items-center justify-between w-full p-2.5 rounded-xl bg-emerald-50 border border-emerald-200 text-xs text-emerald-800 font-semibold">
                    <span>✓ Resolved ({selectedIssue.enteredValue})</span>
                    {selectedIssue.severity !== 'passed' && (
                      <button
                        type="button"
                        onClick={() => setIsEditModalOpen(true)}
                        className="text-cb-brown underline font-bold"
                      >
                        Edit again
                      </button>
                    )}
                  </div>
                )}
              </div>

              {/* Footnote Source */}
              <div className="pt-2 text-[11px] text-gray-400 font-mono">
                Source: {selectedIssue.sourceReference}
              </div>
            </>
          ) : (
            <div className="py-12 text-center text-gray-400 text-xs">
              Select an issue from the list to view the AI explanation and resolution guidance.
            </div>
          )}
        </div>
      </div>

      {/* Bottom Section: Invoice Preview (Interactive Document) */}
      <div className="bg-white rounded-3xl p-6 border border-gray-200 shadow-card space-y-4">
        {/* Header & Legend */}
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 pb-3 border-b border-gray-100">
          <div>
            <div className="flex items-center gap-2">
              <FileText className="w-4 h-4 text-cb-gold-dark" />
              <h2 className="text-base font-bold text-gray-900">Invoice preview</h2>
              <span className="text-xs text-gray-500 font-mono">
                {documents[0]?.fileName || shipmentDetails.invoiceNumber || 'commercial_invoice'} · Extracted View
              </span>
            </div>
            <p className="text-xs text-gray-500 mt-0.5">
              Highlighted fields correspond to the issues above. Click any highlight to jump to that issue.
            </p>
          </div>

          {/* Legend */}
          <div className="flex items-center gap-2 text-xs font-medium text-gray-600 bg-amber-50/60 px-3 py-1.5 rounded-lg border border-amber-200/60 self-start sm:self-auto">
            <span className="w-3.5 h-3.5 border-2 border-cb-gold bg-amber-100/50 rounded-sm inline-block" />
            <span>{selectedIssue ? `${selectedIssue.displayName} selected` : 'Declared value selected'}</span>
          </div>
        </div>

        {/* Clean Commercial Invoice Visualizer */}
        <div className="border border-gray-200 rounded-2xl p-5 bg-[#FCFBF8] font-sans text-xs text-gray-800 space-y-4 shadow-inner relative">
          {/* Document Header */}
          <div className="flex justify-between items-start border-b border-gray-200 pb-3">
            <div>
              <span className="text-sm font-extrabold tracking-wider uppercase text-gray-900">
                COMMERCIAL INVOICE
              </span>
              <p className="text-[11px] text-gray-500">Document Scan · Customs Manifest</p>
            </div>
            <div className="text-right">
              <span className="font-mono font-bold text-gray-700">
                Invoice: {shipmentDetails.invoiceNumber || `INV-${shipmentDetails.shipmentNumber}`}
              </span>
              <p className="text-[11px] text-gray-500">
                Date: {new Date().toLocaleDateString('en-US', { month: 'long', day: 'numeric', year: 'numeric' })}
              </p>
            </div>
          </div>

          {/* Seller / Buyer / Line Items Row */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs text-gray-600 border-b border-gray-200 pb-3">
            <div>
              <span className="text-gray-400 block text-[10px] uppercase font-bold">Seller / Exporter:</span>
              <span className="font-semibold text-gray-800">
                {shipmentDetails.seller || <span className="text-amber-600 italic">Unspecified (Flagged)</span>}
              </span>
              <p className="text-[10px] text-gray-500 truncate">
                {lastExtractedFields?.sellerAddress || (shipmentDetails.seller ? 'Document Shipper of Record' : 'Missing address')}
              </p>
            </div>
            <div>
              <span className="text-gray-400 block text-[10px] uppercase font-bold">Buyer / Consignee:</span>
              <span className="font-semibold text-gray-800">
                {shipmentDetails.buyer || <span className="text-amber-600 italic">Unspecified (Flagged)</span>}
              </span>
              <p className="text-[10px] text-gray-500 truncate">
                {lastExtractedFields?.buyerAddress || (shipmentDetails.buyer ? 'Document Consignee of Record' : 'Missing address')}
              </p>
            </div>
            <div>
              <span className="text-gray-400 block text-[10px] uppercase font-bold">Line Items:</span>
              <span className="font-semibold text-gray-800">{shipmentDetails.productDescription || 'Unspecified'}</span>
              <p className="text-[10px] text-gray-500">
                Origin: {shipmentDetails.originCountry || 'Not specified'}{isOriginManual ? ' (Manual)' : ''} · Dest: {shipmentDetails.destinationCountry || 'Not specified'}{isDestinationManual ? ' (Manual)' : ''}
              </p>
            </div>
          </div>

          {/* Interactive Bounding Boxes Layout */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-1">
            {/* Quantity box */}
            <div
              onClick={() => quantityIssue && setSelectedIssueId(quantityIssue.id)}
              className={`p-3 rounded-xl border-2 transition-all cursor-pointer ${
                quantityIssue && selectedIssueId === quantityIssue.id
                  ? 'border-cb-gold bg-amber-100/60 ring-2 ring-cb-gold shadow-sm'
                  : 'border-amber-300 bg-amber-50/50 hover:bg-amber-100/40'
              }`}
            >
              <span className="text-[10px] font-bold text-gray-500 uppercase block">Quantity</span>
              <span className="text-base font-extrabold text-gray-900">
                {quantityIssue ? quantityIssue.invoiceValue : shipmentDetails.quantity}
              </span>
              <span className="text-[10px] text-amber-800 block mt-0.5">
                {quantityIssue ? `Entered: ${quantityIssue.enteredValue}` : 'Match'}
              </span>
            </div>

            {/* Gross weight box */}
            <div
              onClick={() => weightIssue && setSelectedIssueId(weightIssue.id)}
              className={`p-3 rounded-xl border-2 transition-all cursor-pointer ${
                weightIssue && selectedIssueId === weightIssue.id
                  ? 'border-cb-gold bg-amber-100/60 ring-2 ring-cb-gold shadow-sm'
                  : 'border-amber-300 bg-amber-50/50 hover:bg-amber-100/40'
              }`}
            >
              <span className="text-[10px] font-bold text-gray-500 uppercase block">Gross weight</span>
              <span className="text-base font-extrabold text-gray-900">
                {weightIssue ? weightIssue.invoiceValue : `${shipmentDetails.totalWeight} kg`}
              </span>
              <span className="text-[10px] text-amber-800 block mt-0.5">
                {weightIssue ? `Entered: ${weightIssue.enteredValue}` : 'Match'}
              </span>
            </div>

            {/* Seller / Issuer box */}
            <div
              onClick={() => sellerIssue && setSelectedIssueId(sellerIssue.id)}
              className={`p-3 rounded-xl border-2 transition-all cursor-pointer ${
                sellerIssue && selectedIssueId === sellerIssue.id
                  ? 'border-cb-gold bg-amber-100/60 ring-2 ring-cb-gold shadow-sm'
                  : sellerIssue?.severity === 'warning' && sellerIssue?.status === 'open'
                  ? 'border-amber-300 bg-amber-50/50 hover:bg-amber-100/40'
                  : 'border-emerald-300 bg-emerald-50/50'
              }`}
            >
              <span className="text-[10px] font-bold text-gray-600 uppercase block">Seller / Issuer</span>
              <span className={`text-sm font-extrabold block truncate ${sellerIssue?.severity === 'warning' && sellerIssue?.status === 'open' ? 'text-amber-700' : 'text-emerald-700'}`}>
                {shipmentDetails.seller || (sellerIssue?.enteredValue !== '—' ? sellerIssue?.enteredValue : 'Not in document')}
              </span>
              <span className="text-[10px] text-gray-500 block mt-0.5">
                {sellerIssue?.status === 'open' && sellerIssue?.severity === 'warning' ? 'Click to add / review' : 'Verified'}
              </span>
            </div>

            {/* Invoice total box */}
            <div
              onClick={() => decValIssue && setSelectedIssueId(decValIssue.id)}
              className={`p-3 rounded-xl border-2 transition-all cursor-pointer ${
                decValIssue && selectedIssueId === decValIssue.id
                  ? 'border-cb-gold bg-amber-100/80 ring-2 ring-cb-gold shadow-md'
                  : 'border-amber-400 bg-amber-50/70 hover:bg-amber-100/50'
              }`}
            >
              <span className="text-[10px] font-bold text-gray-700 uppercase block">
                Invoice Total ({shipmentDetails.currency || 'Native'})
              </span>
              <span className="text-base font-extrabold text-gray-950">
                {decValIssue ? decValIssue.invoiceValue : formatMoney(shipmentDetails.declaredValue, shipmentDetails.currency)}
              </span>
              <span className="text-[10px] text-amber-900 font-semibold block mt-0.5">
                {decValIssue ? `Entered: ${decValIssue.enteredValue}` : 'Match'}
              </span>
            </div>
          </div>
        </div>
      </div>

      {/* Bottom Bar Navigation */}
      <div className="pt-4 border-t border-gray-200 flex flex-col sm:flex-row items-center justify-between gap-4">
        <button
          type="button"
          onClick={() => setStep(2)}
          className="inline-flex items-center gap-1.5 text-xs font-semibold text-gray-600 hover:text-gray-900 transition-colors"
        >
          <ArrowLeft className="w-4 h-4" />
          <span>Back to AI validation</span>
        </button>

        <div className="flex items-center gap-3">
          {criticalCount === 0 ? (
            <span className="text-xs font-medium text-emerald-700 bg-emerald-50 border border-emerald-200 px-3 py-1 rounded-full">
              {warningsCount > 0 ? `0 mandatory errors · ${warningsCount} optional warning(s) noted` : 'All checks verified'}
            </span>
          ) : (
            <span className="text-xs font-medium text-red-700 bg-red-50 border border-red-200 px-3 py-1 rounded-full">
              Resolve {criticalCount} mandatory critical issue(s) first
            </span>
          )}
          <button
            type="button"
            disabled={criticalCount > 0}
            onClick={() => setStep(4)}
            className="inline-flex items-center justify-center gap-2 px-6 py-2.5 rounded-xl bg-cb-gold hover:bg-cb-gold-hover text-cb-brown font-extrabold text-sm shadow-md transition-all active:scale-95 disabled:opacity-40 disabled:pointer-events-none"
          >
            <span>Review & Submit Report</span>
            <ArrowRight className="w-4 h-4" />
          </button>
        </div>
      </div>

      {/* Footer Legal Disclaimer */}
      <div className="pt-2 flex flex-col sm:flex-row items-center justify-between text-[11px] text-gray-400 border-t border-gray-100 gap-2">
        <span>AI guidance supports review and does not confirm regulatory compliance.</span>
        <span>CrossBorder Ready</span>
      </div>

      {/* Manual Edit Modal */}
      <ManualEditModal
        isOpen={isEditModalOpen}
        issue={selectedIssue}
        onClose={() => setIsEditModalOpen(false)}
        onSave={(issueId, newVal) => {
          editManually(issueId, newVal);
          setActionFeedback('✓ Value manually updated & verified! Score increased.');
          advanceToNextIssue(issueId);
          setTimeout(() => setActionFeedback(null), 3500);
        }}
      />
    </div>
  );
};
