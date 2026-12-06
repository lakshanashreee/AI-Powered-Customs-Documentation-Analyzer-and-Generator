import React from 'react';
import {
  AlertCircle,
  AlertTriangle,
  RefreshCw,
  Download,
  ArrowRight,
  Wrench
} from 'lucide-react';
import { useShipment } from '../../context/ShipmentContext';
import { Badge } from '../common/Badge';
import { ValidationIssue } from '../../types';
import { formatMoney } from '../../utils/currency';
import { computeScoreBreakdown } from '../../utils/scoreBreakdown';

export const Step2ValidationSummary: React.FC = () => {
  const {
    shipmentDetails,
    issues,
    criticalCount,
    warningsCount,
    checksPassedCount,
    setStep,
    setSelectedIssueId,
    triggerRevalidation,
    isValidating,
    aiNotes,
    lastExtractedFields,
    isOriginManual,
    isDestinationManual
  } = useShipment();

  const breakdown = computeScoreBreakdown(issues);

  // Top 3 issues (sorted highest priority first: criticals first, then warnings)
  const top3Issues = issues.slice(0, 3);

  const handleFixClick = (issue: ValidationIssue) => {
    setSelectedIssueId(issue.id);
    setStep(3); // Navigate directly to Review & Fix workbench
  };

  const handleDownloadReport = () => {
    // Generate simple text report summary
    const content = `CrossBorder Ready - Validation Results
Shipment #${shipmentDetails.shipmentNumber}
Date: ${new Date().toLocaleDateString()}

Critical Issues: ${criticalCount}
Warnings: ${warningsCount}

Issues:
${issues.map((i) => `- [${i.severity.toUpperCase()}] ${i.displayName}: ${i.description}`).join('\n')}
`;
    const blob = new Blob([content], { type: 'text/plain' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `Validation_Results_Shipment_${shipmentDetails.shipmentNumber}.txt`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-6">
      {/* Breadcrumb Navigation */}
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
        <span className="text-gray-500">AI validation</span>
      </div>

      {/* Page Title */}
      <div>
        <h1 className="text-2xl sm:text-3xl font-extrabold text-gray-950 tracking-tight">
          Validation results · Shipment #{shipmentDetails.shipmentNumber}
        </h1>
      </div>

      {/* Top Banner Card */}
      <div className="bg-white rounded-2xl p-5 sm:p-6 border border-gray-200 shadow-card flex items-start justify-between">
        <div>
          <h2 className="text-lg font-bold text-gray-900">
            {criticalCount > 0
              ? 'Validation failed'
              : warningsCount > 0
              ? 'Validation needs review'
              : 'Validation passed'}
          </h2>
          <p className="text-sm text-gray-600 mt-1">
            {criticalCount > 0
              ? `AI validation completed. Resolve the ${criticalCount} critical issues before submitting this shipment.`
              : warningsCount > 0
              ? `AI validation completed with ${warningsCount} warnings. Document exceptions or update line items before submission.`
              : 'All validation checks cleared successfully. Ready for customs clearance filing.'}
          </p>
        </div>
        <div>
          {criticalCount > 0 ? (
            <Badge variant="fail" label="Fail" />
          ) : warningsCount > 0 ? (
            <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-bold bg-amber-100 text-amber-900 border border-amber-300">
              Needs Review
            </span>
          ) : (
            <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-bold bg-emerald-100 text-emerald-800 border border-emerald-300">
              Passed
            </span>
          )}
        </div>
      </div>

      {/* 3 Summary KPI Stat Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        {/* Readiness Score */}
        <div className="bg-white rounded-2xl p-6 border border-gray-200 shadow-card flex flex-col justify-between">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-gray-500">
              Readiness Score
            </span>
            <span className="text-[11px] font-bold px-2 py-0.5 rounded-full bg-amber-50 text-amber-800 border border-amber-200">
              {breakdown.totalDeductions === 0 ? 'Perfect' : `-${breakdown.totalDeductions} pts`}
            </span>
          </div>
          <div className="mt-1 flex items-baseline gap-1">
            <span className={`text-4xl font-extrabold ${breakdown.score >= 90 ? 'text-emerald-600' : 'text-amber-600'}`}>
              {breakdown.score}
            </span>
            <span className="text-sm font-semibold text-gray-400">/ 100</span>
          </div>
          <span className="text-[11px] text-gray-500 mt-1">{checksPassedCount} checks passed</span>
        </div>

        {/* Errors - Critical issues */}
        <div className="bg-white rounded-2xl p-6 border border-gray-200 shadow-card flex items-center justify-between">
          <div>
            <span className="text-xs font-semibold uppercase tracking-wider text-gray-500 block">
              Errors - Critical issues
            </span>
            <span className="text-4xl font-extrabold text-red-600 mt-1 block">
              {criticalCount}
            </span>
            <span className="text-[11px] text-gray-400 block mt-1">−20 pts each</span>
          </div>
          <div className="w-12 h-12 rounded-full bg-red-50 text-red-600 flex items-center justify-center">
            <AlertCircle className="w-7 h-7" />
          </div>
        </div>

        {/* Warnings */}
        <div className="bg-white rounded-2xl p-6 border border-gray-200 shadow-card flex items-center justify-between">
          <div>
            <span className="text-xs font-semibold uppercase tracking-wider text-gray-500 block">
              Advisory / Optional Notices
            </span>
            <span className="text-4xl font-extrabold text-amber-500 mt-1 block">
              {warningsCount}
            </span>
            <span className="text-[11px] text-gray-400 block mt-1">−6 pts per open warning</span>
          </div>
          <div className="w-12 h-12 rounded-full bg-amber-50 text-amber-500 flex items-center justify-center">
            <AlertTriangle className="w-7 h-7" />
          </div>
        </div>
      </div>

      {/* Precise Score Breakdown Reason Box */}
      <div className="bg-amber-50/60 rounded-2xl p-4 sm:p-5 border border-amber-200/80 space-y-2.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="text-xs font-bold text-cb-brown uppercase tracking-wider">
            Why the score is {breakdown.score} / 100
          </span>
          <span className="text-xs font-mono font-bold text-gray-800 bg-white px-2.5 py-1 rounded-lg border border-amber-200">
            {breakdown.formulaText}
          </span>
        </div>
        {breakdown.deductions.length > 0 ? (
          <div className="flex flex-wrap gap-2">
            {breakdown.deductions.map((d) => (
              <span
                key={d.id}
                className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-medium border ${
                  d.severity === 'critical'
                    ? 'bg-red-50 text-red-800 border-red-200'
                    : 'bg-white text-amber-900 border-amber-300'
                }`}
              >
                <span className="font-bold">{d.points} pts</span>
                <span>{d.field}</span>
                <span className="text-[11px] text-gray-500">({d.reason})</span>
              </span>
            ))}
          </div>
        ) : (
          <p className="text-xs text-emerald-800 font-medium">
            No deductions applied — every check passed or was resolved.
          </p>
        )}
      </div>

      {/* Live Extracted Data & Autonomous AI Analysis Summary */}
      {(aiNotes.length > 0 || (lastExtractedFields?.items && lastExtractedFields.items.length > 0)) && (
        <div className="bg-white rounded-2xl p-5 sm:p-6 border border-gray-200 shadow-card space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-base font-bold text-gray-900">
              AI Document Analysis (Using All Extracted Info)
            </h2>
            <div className="text-xs text-gray-600">
              Total: <strong>{formatMoney(shipmentDetails.declaredValue, shipmentDetails.currency)}</strong>
              {shipmentDetails.originCountry && (
                <> · From: <strong>{shipmentDetails.originCountry}{isOriginManual ? ' (Manual)' : ''}</strong></>
              )}
              {shipmentDetails.destinationCountry && (
                <> · To: <strong>{shipmentDetails.destinationCountry}{isDestinationManual ? ' (Manual)' : ''}</strong></>
              )}
            </div>
          </div>

          {lastExtractedFields?.items && lastExtractedFields.items.length > 0 && (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
              {lastExtractedFields.items.map((item: any, idx: number) => (
                <div key={idx} className="p-3 rounded-xl bg-amber-50/50 border border-amber-200/70 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-cb-brown">Product {item.productIndex ?? idx + 1}</span>
                    <span className="font-extrabold text-gray-950">
                      {formatMoney(item.totalPrice, item.currency || shipmentDetails.currency)}
                    </span>
                  </div>
                  <div className="font-semibold text-gray-900 mt-0.5">{item.description}</div>
                  {item.quantityText && (
                    <div className="text-[11px] text-gray-500">Qty: {item.quantityText}{item.rate ? ` @ ${item.rate}` : ''}</div>
                  )}
                </div>
              ))}
            </div>
          )}

          {aiNotes.length > 0 && (
            <ul className="space-y-1.5 text-xs text-gray-700 bg-gray-50 p-3.5 rounded-xl border border-gray-200 list-disc pl-6">
              {aiNotes.map((note, idx) => (
                <li key={idx} className="leading-relaxed whitespace-pre-line">{note}</li>
              ))}
            </ul>
          )}
        </div>
      )}

      {/* Top 3 issues Section */}
      <div className="space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-bold text-gray-900">Top 3 issues</h2>
          <span className="text-xs font-medium text-gray-500">Highest priority first</span>
        </div>

        <div className="space-y-4">
          {top3Issues.map((issue) => (
            <div
              key={issue.id}
              className="bg-white rounded-2xl p-5 sm:p-6 border border-gray-200 shadow-card hover:shadow-card-hover transition-all"
            >
              <div className="flex flex-col md:flex-row md:items-start justify-between gap-4">
                <div className="space-y-3 flex-1">
                  {/* Issue Title & Severity Badge */}
                  <div className="flex items-center gap-3">
                    <h3 className="text-base font-bold text-gray-900">{issue.displayName}</h3>
                    <Badge variant={issue.severity} />
                    {issue.status !== 'open' && (
                      <span className="text-xs font-semibold text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded-full border border-emerald-200">
                        ✓ {issue.status}
                      </span>
                    )}
                  </div>

                  {/* Description */}
                  <p className="text-sm text-gray-700 leading-relaxed">{issue.description}</p>

                  {/* WHY IT MATTERS */}
                  <div>
                    <span className="text-[11px] font-bold text-gray-500 tracking-wider uppercase block">
                      Why it matters
                    </span>
                    <p className="text-xs text-gray-600 mt-0.5 leading-relaxed">
                      {issue.whyItMatters}
                    </p>
                  </div>

                  {/* CORRECTION GUIDANCE box */}
                  <div className="p-3.5 rounded-xl bg-amber-50/70 border border-amber-200/90 text-xs">
                    <span className="font-bold text-[10px] text-amber-800 uppercase tracking-wider block mb-0.5">
                      Correction Guidance
                    </span>
                    <p className="font-semibold text-gray-900 leading-relaxed">
                      {issue.correctionGuidance}
                    </p>
                  </div>
                </div>

                {/* Fix Button on Right */}
                <div className="self-start md:self-center">
                  <button
                    onClick={() => handleFixClick(issue)}
                    className="inline-flex items-center justify-center gap-1.5 px-6 py-2 rounded-xl bg-white border border-gray-300 hover:border-cb-gold hover:bg-amber-50/50 text-gray-800 font-bold text-sm shadow-sm transition-all"
                  >
                    <Wrench className="w-3.5 h-3.5 text-cb-gold-dark" />
                    <span>Fix</span>
                  </button>
                </div>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Bottom Navigation Bar */}
      <div className="pt-4 border-t border-gray-200 flex flex-col md:flex-row items-center justify-between gap-4">
        {/* Left Action Buttons */}
        <div className="flex items-center space-x-3 w-full md:w-auto">
          <button
            type="button"
            onClick={handleDownloadReport}
            className="flex-1 md:flex-initial inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl border border-gray-300 bg-white hover:bg-gray-50 text-gray-700 font-semibold text-xs shadow-sm transition-colors"
          >
            <Download className="w-3.5 h-3.5 text-gray-500" />
            <span>Download report</span>
          </button>

          <button
            type="button"
            onClick={triggerRevalidation}
            disabled={isValidating}
            className="flex-1 md:flex-initial inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl border border-gray-300 bg-white hover:bg-gray-50 text-gray-700 font-semibold text-xs shadow-sm transition-colors disabled:opacity-50"
          >
            <RefreshCw className={`w-3.5 h-3.5 text-gray-500 ${isValidating ? 'animate-spin' : ''}`} />
            <span>{isValidating ? 'Rechecking...' : 'Recheck corrections'}</span>
          </button>
        </div>

        {/* Center / Non-blocking vs Blocking Status Message */}
        <div className="flex items-center gap-2 text-xs text-gray-600 text-center md:text-left">
          {criticalCount > 0 ? (
            <>
              <Badge variant="blocking" />
              <span>
                {criticalCount} mandatory critical issue(s) remain. Click Review & Fix to resolve before submission.
              </span>
            </>
          ) : warningsCount > 0 ? (
            <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-amber-50 border border-amber-200 text-amber-900 font-medium">
              0 critical errors · {warningsCount} optional notice(s) — you can fix them or submit directly (warnings will appear in report).
            </span>
          ) : (
            <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-emerald-50 border border-emerald-200 text-emerald-800 font-medium">
              0 critical errors · Ready for report generation & submission.
            </span>
          )}
        </div>

        {/* Right CTA Buttons */}
        <div className="flex items-center gap-2.5 w-full md:w-auto">
          <button
            type="button"
            onClick={() => setStep(3)}
            className="flex-1 md:flex-initial inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-xl border border-gray-300 bg-white hover:bg-amber-50/40 text-gray-800 font-bold text-sm shadow-sm transition-all active:scale-95"
          >
            <span>Review & Fix</span>
          </button>
          {criticalCount === 0 && (
            <button
              type="button"
              onClick={() => setStep(4)}
              className="flex-1 md:flex-initial inline-flex items-center justify-center gap-2 px-6 py-2.5 rounded-xl bg-cb-gold hover:bg-cb-gold-hover text-cb-brown font-extrabold text-sm shadow-md transition-all active:scale-95"
            >
              <span>Proceed to Report</span>
              <ArrowRight className="w-4 h-4" />
            </button>
          )}
        </div>
      </div>
    </div>
  );
};

