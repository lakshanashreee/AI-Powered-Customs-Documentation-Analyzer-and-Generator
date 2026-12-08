import React, { useState } from 'react';
import {
  CheckCircle2,
  AlertTriangle,
  ArrowLeft,
  FileText,
  Lock,
  Unlock,
  Sparkles,
  ShieldAlert,
  Save,
  Check,
  Send,
  Loader2,
  RotateCcw
} from 'lucide-react';
import { useShipment } from '../../context/ShipmentContext';
import { Badge } from '../common/Badge';
import { SubmissionModal } from '../common/SubmissionModal';
import { jsPDF } from 'jspdf';
import { formatMoney } from '../../utils/currency';
import { computeScoreBreakdown } from '../../utils/scoreBreakdown';

export const Step4ReportSubmit: React.FC = () => {
  const {
    shipmentDetails,
    auditRecords,
    exceptionReason,
    setExceptionReason,
    isNoteSaved,
    saveExceptionNote,
    setStep,
    submitForCustomsClearance,
    isSubmitting,
    isSubmitted,
    submissionRef,
    resetDemo,
    readinessScore,
    criticalCount,
    warningsCount,
    checksPassedCount,
    issues,
    lastExtractedFields,
    isOriginManual,
    isDestinationManual,
    aiNotes,
    hasExtractedDocument
  } = useShipment();

  const [isSubmissionModalOpen, setIsSubmissionModalOpen] = useState(false);
  const [downloadToast, setDownloadToast] = useState<string | null>(null);
  const [showExtractedData, setShowExtractedData] = useState(false);

  const scoreBreakdown = computeScoreBreakdown(issues);
  const correctedCriticals = issues.filter(i => i.severity === 'critical' && i.status === 'corrected').length;
  const correctedWarnings = issues.filter(i => i.severity === 'warning' && (i.status === 'corrected' || i.status === 'updated' || i.status === 'added')).length;
  const ignoredWarnings = issues.filter(i => i.status === 'ignored').length;
  const sellerIssue = issues.find(i => i.field === 'seller_name' || i.field === 'seller_company');
  const buyerIssue = issues.find(i => i.field === 'buyer_name' || i.field === 'buyer_company');
  const valIssue = issues.find(i => i.field === 'declared_value');
  const isPartiesReady = (!sellerIssue || sellerIssue.severity === 'passed' || sellerIssue.status === 'corrected' || sellerIssue.status === 'updated' || sellerIssue.status === 'added')
    && (!buyerIssue || buyerIssue.severity === 'passed' || buyerIssue.status === 'corrected' || buyerIssue.status === 'updated' || buyerIssue.status === 'added');
  const isValReady = valIssue ? (valIssue.severity === 'passed' || valIssue.status === 'corrected' || valIssue.status === 'updated' || valIssue.status === 'added') : Number(shipmentDetails.declaredValue) > 0;

  const handleSaveNote = (e: React.FormEvent) => {
    e.preventDefault();
    if (!exceptionReason.trim()) return;
    saveExceptionNote();
  };

  const handlePreFillSuggestedReason = () => {
    if (scoreBreakdown.deductions.length > 0) {
      setExceptionReason(
        `Acknowledged ${scoreBreakdown.deductions.length} open item(s) (${scoreBreakdown.deductions.map(d => `${d.field}: ${d.points} pts`).join('; ')}). Document analyzed strictly from uploaded fields.`
      );
    } else {
      setExceptionReason('All customs fields verified and complete.');
    }
  };

  const handleDownloadPdf = () => {
    try {
      const doc = new jsPDF();
      doc.setFont('helvetica');

      // Header Banner
      doc.setFillColor(53, 28, 21); // Dark brown header
      doc.rect(0, 0, 210, 25, 'F');
      doc.setTextColor(255, 181, 0); // Gold accent
      doc.setFontSize(16);
      doc.text('CrossBorder Ready - Customs Correction Report', 14, 16);

      // Shipment details
      doc.setTextColor(40, 40, 40);
      doc.setFontSize(11);
      doc.text(`Shipment Reference: #${shipmentDetails.shipmentNumber}`, 14, 35);
      doc.text(`Date & Time of Audit: ${new Date().toLocaleString()}`, 14, 42);
      const origTxt = shipmentDetails.originCountry
        ? `${shipmentDetails.originCountry}${isOriginManual ? ' (Manual)' : ''}`
        : 'Not specified';
      const destTxt = shipmentDetails.destinationCountry
        ? `${shipmentDetails.destinationCountry}${isDestinationManual ? ' (Manual)' : ''}`
        : 'Not specified';
      doc.text(`Route: ${origTxt} to ${destTxt}`, 14, 49);
      const eligibilityStatus = criticalCount === 0 ? (warningsCount > 0 ? 'Ready (Warnings Logged)' : 'Ready') : 'Review Required';
      doc.text(`Readiness Score: ${readinessScore} / 100 (${eligibilityStatus}) | Open Critical: ${criticalCount} | Open Warnings: ${warningsCount} | Total: ${formatMoney(shipmentDetails.declaredValue, shipmentDetails.currency)}`, 14, 56);
      doc.setFontSize(9);
      doc.setTextColor(90, 60, 20);
      const reasonLines = doc.splitTextToSize(`Score Calculation: ${scoreBreakdown.formulaText} — ${scoreBreakdown.summaryReason}`, 182);
      doc.text(reasonLines, 14, 62);

      // Section
      const sectionStartY = 64 + reasonLines.length * 4;
      doc.setDrawColor(200, 200, 200);
      doc.line(14, sectionStartY, 196, sectionStartY);
      doc.setTextColor(40, 40, 40);
      doc.setFontSize(13);
      doc.text('Field-by-Field Corrections Audit Trail', 14, sectionStartY + 8);

      // Table rows
      let y = sectionStartY + 18;
      auditRecords.forEach((record) => {
        doc.setFontSize(10);
        doc.setTextColor(20, 20, 20);
        doc.text(`${record.field}:`, 14, y);
        doc.setTextColor(80, 80, 80);
        doc.text(`Original: ${record.original.replace(/\n/g, ' ')}`, 60, y);
        doc.text(`Corrected: ${record.corrected.replace(/\n/g, ' ')}`, 110, y);
        doc.setTextColor(record.status === 'Needs note' ? 180 : 20, 100, 20);
        doc.text(`[${record.status}]`, 175, y);
        y += 10;
      });

      // Notes section
      if (exceptionReason) {
        y += 6;
        doc.setFontSize(11);
        doc.setTextColor(40, 40, 40);
        doc.text('Documented Exception Justification:', 14, y);
        y += 7;
        doc.setFontSize(9);
        doc.setTextColor(70, 70, 70);
        const splitText = doc.splitTextToSize(exceptionReason, 180);
        doc.text(splitText, 14, y);
      }

      // Footer
      doc.setFontSize(8);
      doc.setTextColor(150, 150, 150);
      doc.text('Certified by CrossBorder Ready AI Customs Documentation Analyzer Engine.', 14, 280);

      doc.save(`Correction_Report_Shipment_${shipmentDetails.shipmentNumber}.pdf`);
      setDownloadToast('PDF document generated and downloaded');
      setTimeout(() => setDownloadToast(null), 3000);
    } catch (e) {
      console.error(e);
      alert('Error generating PDF, CSV fallback is available.');
    }
  };

  const isReadyToSubmit = criticalCount === 0;

  const handleSubmit = async () => {
    if (!isReadyToSubmit || criticalCount > 0 || isSubmitted || isSubmitting) return;
    if (exceptionReason.trim() && !isNoteSaved) {
      saveExceptionNote();
    }
    await submitForCustomsClearance();
    setIsSubmissionModalOpen(true);
  };

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-6">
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
        <span className="text-gray-500">Report & submit</span>
      </div>

      {/* Page Title & Status Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
        <div>
          <h1 className="text-2xl sm:text-3xl font-extrabold text-gray-950 tracking-tight">
            Correction report
          </h1>
          <p className="text-xs sm:text-sm text-gray-600 mt-1">
            Review the changes and document any exceptions before submitting.
          </p>
        </div>
        <div className="self-start sm:self-auto">
          {isSubmitted ? (
            <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-bold bg-emerald-100 text-emerald-800 border border-emerald-300">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-600" />
              Submitted for clearance
            </span>
          ) : (
            <Badge variant="not_submitted" label="Not submitted" />
          )}
        </div>
      </div>

      {/* Download Toast Notification */}
      {downloadToast && (
        <div className="p-3 bg-emerald-50 border border-emerald-300 rounded-xl text-xs font-semibold text-emerald-900 animate-in fade-in flex items-center justify-between">
          <span>✓ {downloadToast}</span>
        </div>
      )}

      {/* Main 2-Column Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        {/* Left Column: Report Preview (8 cols) */}
        <div className="lg:col-span-8 space-y-5">
          {/* Section 1: Extracted Document Attributes */}
          <div className="bg-white rounded-3xl p-5 border border-gray-200 shadow-card space-y-3">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <FileText className="w-4 h-4 text-cb-gold-dark" />
                <h3 className="text-sm font-bold text-gray-900">
                  1. Extracted Document Attributes
                </h3>
                <span className="text-[11px] text-gray-500">
                  ({lastExtractedFields?.structuredFields?.length || 8} dynamic attributes)
                </span>
              </div>
              <button
                type="button"
                onClick={() => setShowExtractedData(!showExtractedData)}
                className="text-xs font-semibold text-cb-brown hover:text-cb-gold-dark transition-colors"
              >
                {showExtractedData ? 'Hide Details' : 'View Extracted Attributes'}
              </button>
            </div>

            {showExtractedData && (
              <div className="pt-2 border-t border-gray-100">
                <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5 text-xs">
                  {lastExtractedFields?.structuredFields?.map((f: any, idx: number) => (
                    <div key={idx} className="p-2.5 rounded-xl bg-gray-50 border border-gray-100">
                      <span className="text-[10px] text-gray-400 block font-medium uppercase tracking-wider">{f.normalizedLabel}</span>
                      <span className="text-xs font-bold text-gray-800 truncate block mt-0.5">{f.value}</span>
                      <span className="inline-block mt-1 text-[9px] px-1.5 py-0.2 rounded bg-white text-gray-600 border border-gray-200">
                        {f.category}
                      </span>
                    </div>
                  )) || (
                    <div className="col-span-3 text-xs text-gray-500 py-2">
                      Extracted fields: Invoice #{shipmentDetails.invoiceNumber || shipmentDetails.shipmentNumber}, Products: {shipmentDetails.productDescription || 'None'}, Total: {formatMoney(shipmentDetails.declaredValue, shipmentDetails.currency)}.
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>

          {/* Section 2: Readiness After Fixes & Customs Clearance Eligibility */}
          <div className="bg-white rounded-3xl p-6 border border-gray-200 shadow-card space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
              <div>
                <div className="flex items-center gap-2">
                  <span className="text-xs font-bold text-gray-400 uppercase tracking-wider">
                    2. AI Compliance Analysis
                  </span>
                  <span className="text-xs font-semibold text-gray-700">
                    Shipment #{shipmentDetails.shipmentNumber}
                  </span>
                </div>
                <h2 className="text-lg font-bold text-gray-950 mt-1">
                  Readiness after fixes
                </h2>
                <div className="mt-2">
                  {criticalCount === 0 ? (
                    <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-bold bg-emerald-100 text-emerald-800 border border-emerald-300">
                      <CheckCircle2 className="w-3.5 h-3.5 text-emerald-700" />
                      ELIGIBLE FOR ELECTRONIC CUSTOMS ENTRY (ACE / CDS)
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-bold bg-red-100 text-red-800 border border-red-300">
                      <AlertTriangle className="w-3.5 h-3.5 text-red-700" />
                      STATUTORY HOLD: {criticalCount} CRITICAL ISSUE(S) MUST BE RESOLVED
                    </span>
                  )}
                </div>
              </div>

              {/* Score Delta Display */}
              <div className="flex items-baseline gap-2 bg-amber-50/80 px-4 py-3 rounded-2xl border border-amber-200/80 self-start sm:self-auto">
                <span className={`text-3xl font-extrabold ${readinessScore >= 90 ? 'text-emerald-700' : 'text-amber-700'}`}>{readinessScore}</span>
                <span className="text-xs font-semibold text-gray-400">/ 100</span>
              </div>
            </div>

            {/* Precise Score Calculation & Reason Breakdown */}
            <div className="p-3.5 rounded-2xl bg-amber-50/60 border border-amber-200/80 space-y-2 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-bold text-cb-brown">
                  Why is the score {readinessScore} / 100?
                </span>
                <span className="font-mono font-bold text-gray-900 bg-white px-2.5 py-0.5 rounded-lg border border-amber-200">
                  {scoreBreakdown.formulaText}
                </span>
              </div>
              {scoreBreakdown.deductions.length > 0 ? (
                <ul className="space-y-1 text-gray-700">
                  {scoreBreakdown.deductions.map((d) => (
                    <li key={d.id} className="flex items-center justify-between gap-2 bg-white/80 px-2.5 py-1 rounded-lg border border-amber-100">
                      <span>
                        <strong className="text-gray-900">{d.field}</strong>
                        <span className="text-gray-500"> — {d.reason}</span>
                      </span>
                      <span className={`font-mono font-bold flex-shrink-0 ${d.severity === 'critical' ? 'text-red-600' : 'text-amber-700'}`}>
                        {d.points} pts
                      </span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-emerald-800 font-medium">
                  No point deductions — all mandatory and advisory checks passed or resolved.
                </p>
              )}
            </div>
          </div>

          {/* Summary by Severity (3 cards row) */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            {/* Critical issues */}
            <div className="bg-white rounded-2xl p-4 border border-gray-200 shadow-card">
              <span className="text-xs font-semibold text-gray-500 block">Critical issues</span>
              <span className={`text-base font-extrabold block mt-1 ${criticalCount > 0 ? 'text-red-600' : 'text-emerald-700'}`}>
                {criticalCount} open {criticalCount > 0 ? `(−${scoreBreakdown.criticalPenalty} pts)` : ''}
              </span>
              <span className="text-[11px] text-gray-500 block mt-0.5">
                {correctedCriticals} corrected · {criticalCount > 0 ? 'Must resolve to submit' : 'No critical issues remaining'}
              </span>
            </div>

            {/* Warnings */}
            <div className="bg-white rounded-2xl p-4 border border-gray-200 shadow-card">
              <span className="text-xs font-semibold text-gray-500 block">Warnings</span>
              <span className={`text-base font-extrabold block mt-1 ${warningsCount > 0 || ignoredWarnings > 0 ? 'text-amber-700' : 'text-emerald-700'}`}>
                {warningsCount} open {warningsCount > 0 ? `(−${scoreBreakdown.warningPenalty} pts)` : ''}
              </span>
              <span className="text-[11px] text-amber-700/90 block mt-0.5">
                {correctedWarnings} corrected · {ignoredWarnings} ignored {ignoredWarnings > 0 ? `(−${scoreBreakdown.ignoredPenalty} pts)` : ''} · {isNoteSaved ? 'Note attached' : (warningsCount > 0 ? 'Review or submit as-is' : 'Clear')}
              </span>
            </div>

            {/* Checks passed */}
            <div className="bg-white rounded-2xl p-4 border border-gray-200 shadow-card">
              <span className="text-xs font-semibold text-gray-500 block">Checks passed</span>
              <span className="text-base font-extrabold text-emerald-700 block mt-1">
                {checksPassedCount} passed
              </span>
              <span className="text-[11px] text-gray-400 block mt-0.5">
                Verified against tariff schedules
              </span>
            </div>
          </div>

          {/* Field-by-field corrections Table */}
          <div className="bg-white rounded-3xl border border-gray-200 shadow-card overflow-hidden">
            <div className="p-4 sm:p-5 border-b border-gray-200">
              <h3 className="text-sm font-bold text-gray-900">
                Field-by-field corrections
              </h3>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-gray-50 text-gray-500 font-semibold uppercase tracking-wider text-[10px] border-b border-gray-200">
                  <tr>
                    <th className="py-2.5 px-4">Field</th>
                    <th className="py-2.5 px-3">Original</th>
                    <th className="py-2.5 px-4">Corrected / Review Outcome</th>
                    <th className="py-2.5 px-4">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-100">
                  {auditRecords.map((record, index) => {
                    const isNeedsNote = record.field === 'Gross weight';

                    return (
                      <tr
                        key={index}
                        className={`transition-colors ${
                          isNeedsNote && !isNoteSaved
                            ? 'bg-amber-50/70'
                            : 'hover:bg-gray-50/50'
                        }`}
                      >
                        <td className="py-3 px-4 font-semibold text-gray-900">
                          {record.field}
                        </td>
                        <td className="py-3 px-3 text-gray-600 font-mono">
                          {record.original}
                        </td>
                        <td className="py-3 px-4 text-gray-800 font-medium whitespace-pre-line">
                          {record.corrected}
                          {isNeedsNote && isNoteSaved && (
                            <span className="block text-[11px] text-emerald-700 font-normal italic mt-0.5">
                              Note: "{exceptionReason}"
                            </span>
                          )}
                        </td>
                        <td className="py-3 px-4">
                          {isNeedsNote ? (
                            isNoteSaved ? (
                              <Badge variant="corrected" label="Note attached" />
                            ) : (
                              <Badge variant="needs_note" label="Needs note" />
                            )
                          ) : record.status === 'Corrected' ? (
                            <Badge variant="corrected" label="Corrected" />
                          ) : record.status === 'Added' ? (
                            <Badge variant="added" label="Added" />
                          ) : record.status === 'Updated' ? (
                            <Badge variant="updated" label="Updated" />
                          ) : record.status === 'Passed' ? (
                            <Badge variant="passed" label="Passed" />
                          ) : record.status === 'Needs verification' ? (
                            <Badge variant="needs_note" label="Needs manual verification (−6 pts)" />
                          ) : record.status === 'Ignored' ? (
                            <Badge variant="needs_note" label="Ignored (−3 pts)" />
                          ) : (
                            <Badge
                              variant="needs_note"
                              label={
                                scoreBreakdown.deductions.some((d) => d.field === record.field && d.severity === 'critical')
                                  ? 'Critical (−20 pts)'
                                  : 'Open warning (−6 pts)'
                              }
                            />
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>

          {/* AI explanations & compliance notes Box */}
          <div className="bg-white rounded-3xl p-6 border border-gray-200 shadow-card space-y-3">
            <div className="flex items-center gap-2">
              <Sparkles className="w-4 h-4 text-cb-gold-dark" />
              <h3 className="text-sm font-bold text-gray-900">
                AI explanations & compliance notes
              </h3>
            </div>

            <div className="text-xs text-gray-700 space-y-2.5 leading-relaxed bg-gray-50/70 p-4 rounded-2xl border border-gray-200">
              <p>
                Extracted value of <strong>{formatMoney(shipmentDetails.declaredValue, shipmentDetails.currency)}</strong> verified from the uploaded document.
                {lastExtractedFields?.items && lastExtractedFields.items.length > 0 && (
                  <> Individual items ({lastExtractedFields.items.length}): {lastExtractedFields.items.map((p: any, idx: number) => `Product ${p.productIndex ?? idx + 1}: ${p.description} (${formatMoney(p.totalPrice, p.currency || shipmentDetails.currency)})`).join('; ')}.</>
                )}
              </p>
              <p>
                Locations: Source = <strong>{shipmentDetails.originCountry || 'Not specified in document'}{isOriginManual ? ' (Manual)' : ''}</strong> · Destination = <strong>{shipmentDetails.destinationCountry || 'Not specified in document'}{isDestinationManual ? ' (Manual)' : ''}</strong>.
              </p>
              {aiNotes.length > 0 && (
                <ul className="list-disc pl-5 space-y-1 text-gray-700">
                  {aiNotes.map((n, i) => (
                    <li key={i}>{n}</li>
                  ))}
                </ul>
              )}
              {exceptionReason && (
                <p className="text-emerald-800 font-semibold bg-emerald-50 p-2.5 rounded-xl border border-emerald-200">
                  Documented Note: "{exceptionReason}"
                </p>
              )}
            </div>
          </div>
        </div>

        {/* Right Column: Verification & Submission Controls (4 cols) */}
        <div className="lg:col-span-4 space-y-5">
          {/* Before You Submit Card */}
          <div className="bg-white rounded-3xl p-6 border border-gray-200 shadow-card space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-gray-100">
              <h3 className="text-sm font-bold text-gray-900">Before you submit</h3>
              <span className="text-[11px] font-bold text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded-full border border-emerald-200">
                ✓ Ready
              </span>
            </div>

            {/* Verification Checklist */}
            <ul className="space-y-2 text-xs">
              <li className="flex items-center gap-2 text-gray-800">
                {isValReady ? (
                  <CheckCircle2 className="w-4 h-4 text-emerald-600 flex-shrink-0" />
                ) : (
                  <AlertTriangle className="w-4 h-4 text-amber-500 flex-shrink-0" />
                )}
                <span>
                  {isValReady
                    ? `Declared value verified (${formatMoney(shipmentDetails.declaredValue, shipmentDetails.currency)})`
                    : 'Declared transaction value not detected (optional)'}
                </span>
              </li>
              <li className="flex items-center gap-2 text-gray-800">
                {isPartiesReady ? (
                  <CheckCircle2 className="w-4 h-4 text-emerald-600 flex-shrink-0" />
                ) : (
                  <AlertTriangle className="w-4 h-4 text-amber-500 flex-shrink-0" />
                )}
                <span>
                  {isPartiesReady
                    ? 'Seller & Buyer details verified'
                    : 'Seller / Buyer entity details pending review (optional)'}
                </span>
              </li>
              <li className="flex items-center gap-2 text-gray-800">
                {isNoteSaved || !exceptionReason.trim() ? (
                  <CheckCircle2 className="w-4 h-4 text-emerald-600 flex-shrink-0" />
                ) : (
                  <AlertTriangle className="w-4 h-4 text-amber-500 flex-shrink-0" />
                )}
                <span className={isNoteSaved ? 'text-gray-800' : (exceptionReason.trim() ? 'text-amber-800 font-medium' : 'text-gray-800')}>
                  {isNoteSaved ? 'Exception note documented' : (exceptionReason.trim() ? 'Exception note pending save' : `${warningsCount} advisory notice(s) open (optional)`)}
                </span>
              </li>
              <li className="flex items-center gap-2 text-gray-800">
                {criticalCount === 0 ? (
                  <CheckCircle2 className="w-4 h-4 text-emerald-600 flex-shrink-0" />
                ) : (
                  <AlertTriangle className="w-4 h-4 text-red-500 flex-shrink-0" />
                )}
                <span className={criticalCount === 0 ? 'text-gray-800 font-semibold' : 'text-red-700 font-bold'}>
                  {criticalCount === 0 ? 'All statutory clearance checks passed' : `${criticalCount} statutory blockers remaining`}
                </span>
              </li>
            </ul>

            {/* Reason for Ignoring / Missing Fields Form */}
            <form onSubmit={handleSaveNote} className="space-y-3 pt-2 border-t border-gray-100">
              <div className="flex items-center justify-between">
                <label className="block text-xs font-bold text-gray-800">
                  Additional Note / Justification <span className="text-gray-400 font-normal">(Optional)</span>
                </label>
                {!exceptionReason && (
                  <button
                    type="button"
                    onClick={handlePreFillSuggestedReason}
                    className="text-[10px] text-cb-brown underline hover:text-black font-semibold"
                  >
                    Suggest note
                  </button>
                )}
              </div>

              <textarea
                value={exceptionReason}
                onChange={(e) => setExceptionReason(e.target.value)}
                rows={3}
                placeholder="Optional: add context for any missing fields or advisory notices before saving report..."
                className="w-full p-3 rounded-xl border border-gray-300 focus:border-cb-gold focus:ring-2 focus:ring-cb-gold/20 outline-none text-xs text-gray-800 transition-all placeholder:text-gray-400"
              />

              {warningsCount > 0 && (
                <div className="flex items-start gap-1.5 text-[11px] text-amber-800 bg-amber-50 p-2.5 rounded-xl border border-amber-200">
                  <ShieldAlert className="w-3.5 h-3.5 flex-shrink-0 mt-0.5 text-amber-700" />
                  <span>
                    {warningsCount} optional notice(s) remain open and will be documented in your submitted report. Adding a note is optional.
                  </span>
                </div>
              )}

              <button
                type="submit"
                disabled={!exceptionReason.trim()}
                className={`w-full py-2 px-3 rounded-xl text-xs font-bold transition-all flex items-center justify-center gap-1.5 ${
                  isNoteSaved
                    ? 'bg-emerald-50 text-emerald-800 border border-emerald-200'
                    : exceptionReason.trim()
                    ? 'bg-gray-900 text-white hover:bg-black shadow-sm'
                    : 'bg-gray-100 text-gray-400 cursor-not-allowed'
                }`}
              >
                {isNoteSaved ? (
                  <>
                    <Check className="w-3.5 h-3.5 text-emerald-600" />
                    <span>Note saved & attached</span>
                  </>
                ) : (
                  <>
                    <Save className="w-3.5 h-3.5" />
                    <span>Save note</span>
                  </>
                )}
              </button>
            </form>
          </div>

          {/* Download Correction Report Button */}
          <div className="bg-white rounded-3xl p-5 border border-gray-200 shadow-card space-y-3">
            <h4 className="text-xs font-bold text-gray-700 uppercase tracking-wider">
              Download correction report
            </h4>
            <button
              type="button"
              onClick={handleDownloadPdf}
              className="w-full flex items-center justify-center gap-1.5 py-2.5 px-3 rounded-xl border border-gray-300 bg-white hover:bg-gray-50 text-gray-800 font-semibold text-xs shadow-sm transition-colors"
            >
              <FileText className="w-4 h-4 text-red-500" />
              <span>Download PDF</span>
            </button>
          </div>

          {/* Primary Submit CTA */}
          <div className="space-y-2.5">
            {isSubmitted ? (
              <>
                <button
                  type="button"
                  disabled
                  className="w-full py-3.5 px-4 rounded-2xl font-extrabold text-sm bg-emerald-100 text-emerald-800 border border-emerald-200 cursor-not-allowed flex items-center justify-center gap-2"
                >
                  <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                  <span>Submitted ({submissionRef || 'Recorded'})</span>
                </button>
                <button
                  type="button"
                  onClick={resetDemo}
                  className="w-full py-2.5 px-4 rounded-xl font-bold text-xs bg-cb-brown hover:bg-gray-800 text-white shadow-sm transition-colors flex items-center justify-center gap-1.5"
                >
                  <RotateCcw className="w-3.5 h-3.5" />
                  <span>Start Another Shipment Check</span>
                </button>
              </>
            ) : (
              <button
                type="button"
                onClick={handleSubmit}
                disabled={isSubmitting || !hasExtractedDocument || !isReadyToSubmit || criticalCount > 0}
                className={`w-full py-3.5 px-4 rounded-2xl font-extrabold text-sm shadow-md transition-all flex items-center justify-center gap-2 ${
                  hasExtractedDocument && isReadyToSubmit && criticalCount === 0 && !isSubmitting
                    ? 'bg-cb-gold hover:bg-cb-gold-hover text-cb-brown active:scale-95 cursor-pointer'
                    : 'bg-gray-200 text-gray-400 cursor-not-allowed shadow-none'
                }`}
              >
                {isSubmitting ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin text-cb-brown" />
                    <span>Submitting to Customs Brokerage...</span>
                  </>
                ) : hasExtractedDocument && isReadyToSubmit && criticalCount === 0 ? (
                  <>
                    <Unlock className="w-4 h-4" />
                    <span>Submit for customs clearance</span>
                    <Send className="w-4 h-4" />
                  </>
                ) : (
                  <>
                    <Lock className="w-4 h-4" />
                    <span>Submit for customs clearance</span>
                  </>
                )}
              </button>
            )}

            <p className="text-[11px] text-gray-500 text-center">
              {isSubmitted
                ? 'This report has been permanently submitted and locked against duplicate filing.'
                : criticalCount > 0
                ? 'Mandatory critical issues remain. Resolve in Step 3 before submission.'
                : warningsCount > 0
                ? `All mandatory checks cleared (${warningsCount} optional warning(s) will be logged in the report).`
                : 'All customs requirements verified. Click to generate report and submit.'}
            </p>
          </div>
        </div>
      </div>

      {/* Bottom Bar */}
      <div className="pt-4 border-t border-gray-200 flex flex-col sm:flex-row items-center justify-between gap-4">
        {!isSubmitted ? (
          <button
            type="button"
            onClick={() => setStep(3)}
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-gray-600 hover:text-gray-900 transition-colors"
          >
            <ArrowLeft className="w-4 h-4" />
            <span>Back to review & fix</span>
          </button>
        ) : (
          <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-emerald-700">
            <CheckCircle2 className="w-4 h-4" />
            <span>Submission finalized · {submissionRef || 'Saved to Reports'}</span>
          </span>
        )}

        <div className="text-xs font-medium text-gray-500">
          {isSubmitted
            ? 'Locked after submission to prevent duplicate entries'
            : criticalCount === 0
            ? (warningsCount > 0 ? `Ready to submit · ${warningsCount} optional warning(s) noted` : 'Ready to submit · Clearance verification complete')
            : 'Resolve mandatory critical errors to submit'}
        </div>
      </div>

      {/* Footer Legal Disclaimer */}
      <div className="pt-2 flex flex-col sm:flex-row items-center justify-between text-[11px] text-gray-400 border-t border-gray-100 gap-2">
        <span>Readiness is an AI review indicator, not a guarantee of customs clearance or regulatory compliance.</span>
        <span>CrossBorder Ready</span>
      </div>

      {/* Submission Success Modal */}
      <SubmissionModal
        isOpen={isSubmissionModalOpen}
        onClose={() => setIsSubmissionModalOpen(false)}
      />
    </div>
  );
};
