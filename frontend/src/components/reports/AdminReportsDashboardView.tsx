import React, { useState, useMemo, useEffect } from 'react';
import {
  ShieldCheck,
  Search,
  Download,
  FileText,
  Eye,
  X,
  RotateCcw,
  ChevronDown,
  Trash2,
  AlertTriangle,
  CheckSquare,
  Square,
  Users,
  Archive,
  CheckCircle2,
  Activity
} from 'lucide-react';
import { jsPDF } from 'jspdf';
import { useShipment } from '../../context/ShipmentContext';
import { ReportItem } from '../../types';

export const AdminReportsDashboardView: React.FC = () => {
  const { reports, deleteReport, deleteReportsBulk } = useShipment();

  const [searchQuery, setSearchQuery] = useState('');
  const [userFilter, setUserFilter] = useState('All');
  const [lifecycleFilter, setLifecycleFilter] = useState<'All' | 'Active' | 'Deleted'>('All');
  const [statusFilter, setStatusFilter] = useState('All');
  const [sortBy, setSortBy] = useState('Newest first');

  const [selectedReportIds, setSelectedReportIds] = useState<string[]>([]);
  const [selectedReport, setSelectedReport] = useState<ReportItem | null>(null);
  const [reportToDelete, setReportToDelete] = useState<ReportItem | null>(null);
  const [isBulkDeleteOpen, setIsBulkDeleteOpen] = useState(false);
  const [toastMessage, setToastMessage] = useState<string | null>(null);

  useEffect(() => {
    const validIds = new Set(reports.map((r) => r.reportId));
    setSelectedReportIds((prev) => prev.filter((id) => validIds.has(id)));
  }, [reports]);

  // Executive KPI Metrics
  const kpis = useMemo(() => {
    const total = reports.length;
    const active = reports.filter((r) => !r.isDeletedByUser).length;
    const deletedByUsers = reports.filter((r) => Boolean(r.isDeletedByUser)).length;
    const avgScore =
      total > 0
        ? Math.round(reports.reduce((acc, r) => acc + (r.readinessScore || 0), 0) / total)
        : 0;
    const passed = reports.filter((r) => r.status === 'Passed').length;
    const needsReview = reports.filter((r) => r.status === 'Needs Review').length;
    const failed = reports.filter((r) => r.status === 'Failed').length;
    return { total, active, deletedByUsers, avgScore, passed, needsReview, failed };
  }, [reports]);

  // Distinct Submitters Breakdown (User 1, User 3, etc.)
  const userBreakdown = useMemo(() => {
    const map = new Map<
      string,
      {
        userName: string;
        role: string;
        total: number;
        active: number;
        deleted: number;
        scoreSum: number;
      }
    >();

    reports.forEach((r) => {
      const name = (r.createdByUserName || 'Unassigned User').trim();
      const role = (r.createdByRole || 'Operational User').trim();
      const existing = map.get(name) || {
        userName: name,
        role,
        total: 0,
        active: 0,
        deleted: 0,
        scoreSum: 0
      };
      existing.total += 1;
      if (r.isDeletedByUser) existing.deleted += 1;
      else existing.active += 1;
      existing.scoreSum += r.readinessScore || 0;
      map.set(name, existing);
    });

    return Array.from(map.values()).map((u) => ({
      ...u,
      avgScore: u.total > 0 ? Math.round(u.scoreSum / u.total) : 0
    }));
  }, [reports]);

  const submitterOptions = useMemo(() => {
    const names = Array.from(new Set(reports.map((r) => r.createdByUserName || 'Unassigned User')));
    return names.sort();
  }, [reports]);

  const filteredReports = useMemo(() => {
    const filtered = reports.filter((report) => {
      const submitter = report.createdByUserName || 'Unassigned User';
      if (userFilter !== 'All' && submitter !== userFilter) return false;

      if (lifecycleFilter === 'Active' && report.isDeletedByUser) return false;
      if (lifecycleFilter === 'Deleted' && !report.isDeletedByUser) return false;

      if (statusFilter !== 'All' && report.status !== statusFilter) return false;

      if (searchQuery.trim()) {
        const q = searchQuery.toLowerCase().trim();
        const matches =
          report.reportId.toLowerCase().includes(q) ||
          report.shipmentId.toLowerCase().includes(q) ||
          report.invoiceName.toLowerCase().includes(q) ||
          submitter.toLowerCase().includes(q) ||
          (report.createdByRole || '').toLowerCase().includes(q) ||
          report.seller.toLowerCase().includes(q) ||
          report.buyer.toLowerCase().includes(q);
        if (!matches) return false;
      }
      return true;
    });

    const sorted = [...filtered];
    if (sortBy === 'Oldest first') {
      sorted.sort((a, b) => a.generatedDateTime.localeCompare(b.generatedDateTime));
    } else if (sortBy === 'Lowest score') {
      sorted.sort((a, b) => a.readinessScore - b.readinessScore);
    } else {
      sorted.sort((a, b) => b.generatedDateTime.localeCompare(a.generatedDateTime));
    }
    return sorted;
  }, [reports, userFilter, lifecycleFilter, statusFilter, searchQuery, sortBy]);

  const allFilteredSelected =
    filteredReports.length > 0 && filteredReports.every((r) => selectedReportIds.includes(r.reportId));

  const toggleReportSelection = (reportId: string) => {
    setSelectedReportIds((prev) =>
      prev.includes(reportId) ? prev.filter((id) => id !== reportId) : [...prev, reportId]
    );
  };

  const handleToggleSelectAll = () => {
    if (filteredReports.length === 0) return;
    if (allFilteredSelected) {
      setSelectedReportIds([]);
    } else {
      setSelectedReportIds(filteredReports.map((r) => r.reportId));
    }
  };

  const appendReportToPdf = (doc: jsPDF, report: ReportItem, isFirstReport: boolean, indexNum?: number, totalNum?: number) => {
    if (!isFirstReport) {
      doc.addPage();
    }

    doc.setFillColor(53, 28, 21);
    doc.rect(0, 0, 210, 24, 'F');
    doc.setTextColor(255, 181, 0);
    doc.setFontSize(14);
    const headerTitle =
      indexNum && totalNum
        ? `CrossBorder Ready [Admin Audit] - ${report.reportId} (${indexNum} of ${totalNum})`
        : `CrossBorder Ready [Admin Audit] - ${report.reportId}`;
    doc.text(headerTitle, 14, 16);

    doc.setTextColor(40, 40, 40);
    doc.setFontSize(10.5);
    let y = 34;
    const addMetaLine = (label: string, val: string) => {
      const lines = doc.splitTextToSize(`${label}: ${val}`, 180);
      lines.forEach((ln: string) => {
        if (y > 278) {
          doc.addPage();
          y = 20;
        }
        doc.text(ln, 14, y);
        y += 6;
      });
    };

    addMetaLine('Submitted By', `${report.createdByUserName || 'Unknown'}${report.createdByRole ? ` (${report.createdByRole})` : ''}`);
    addMetaLine('Record Status', report.isDeletedByUser ? `${report.userLifecycleStatus || 'Deleted by User'}${report.deletedByUserAt ? ` on ${report.deletedByUserAt}` : ''}` : 'Active');
    addMetaLine('Shipment', report.shipmentId);
    addMetaLine('Invoice', report.invoiceName);
    addMetaLine('Generated', report.generatedDateTime);
    addMetaLine('Route', report.route);
    addMetaLine('Compliance Status', report.status);
    addMetaLine('Readiness Score', `${report.readinessScore} / 100`);

    y += 2;
    doc.setDrawColor(220, 220, 220);
    doc.line(14, y, 196, y);
    y += 8;

    doc.setFontSize(12);
    doc.setTextColor(20, 20, 20);
    doc.text('Invoice & Entity Particulars', 14, y);
    y += 7;
    doc.setFontSize(10);
    doc.setTextColor(80, 80, 80);
    addMetaLine('Seller', report.seller);
    addMetaLine('Buyer / Consignee', report.buyer);
    addMetaLine('Declared Cargo', report.lineItems);

    y += 4;
    if (y > 265) {
      doc.addPage();
      y = 20;
    }
    doc.setFontSize(12);
    doc.setTextColor(20, 20, 20);
    doc.text('Audit Findings & Validation Notes', 14, y);
    y += 7;
    doc.setFontSize(9);
    doc.setTextColor(90, 90, 90);
    (report.detectedIssues || []).forEach((issue) => {
      const wrapped = doc.splitTextToSize(`• ${issue}`, 180);
      wrapped.forEach((line: string) => {
        if (y > 278) {
          doc.addPage();
          y = 20;
        }
        doc.text(line, 14, y);
        y += 5.5;
      });
    });

    if (report.auditRecords && report.auditRecords.length > 0) {
      y += 4;
      if (y > 265) {
        doc.addPage();
        y = 20;
      }
      doc.setFontSize(12);
      doc.setTextColor(20, 20, 20);
      doc.text('Audit Trail & Corrections Applied', 14, y);
      y += 7;
      doc.setFontSize(9);
      doc.setTextColor(90, 90, 90);
      report.auditRecords.forEach((rec) => {
        const lineText = `• ${rec.field}: "${rec.original}" -> "${rec.corrected}" [${rec.status}]${rec.note ? ` (Note: ${rec.note})` : ''}`;
        const wrapped = doc.splitTextToSize(lineText, 180);
        wrapped.forEach((line: string) => {
          if (y > 278) {
            doc.addPage();
            y = 20;
          }
          doc.text(line, 14, y);
          y += 5.5;
        });
      });
    }
  };

  const handleDownloadSinglePdf = (report: ReportItem) => {
    try {
      const doc = new jsPDF();
      appendReportToPdf(doc, report, true);
      doc.save(`${report.reportId}_Admin_Audit_Report.pdf`);
      setToastMessage(`Downloaded ${report.reportId}.pdf`);
      setTimeout(() => setToastMessage(null), 3000);
    } catch (e) {
      console.error(e);
      alert('Unable to generate PDF');
    }
  };

  const handleExportSelectedPdf = () => {
    if (selectedReportIds.length === 0) return;
    const chosen = filteredReports.filter((r) => selectedReportIds.includes(r.reportId));
    const listToExport = chosen.length > 0 ? chosen : reports.filter((r) => selectedReportIds.includes(r.reportId));
    if (listToExport.length === 0) return;

    try {
      const doc = new jsPDF();
      listToExport.forEach((rpt, idx) => {
        appendReportToPdf(doc, rpt, idx === 0, idx + 1, listToExport.length);
      });
      doc.save(`Admin_Selected_${listToExport.length}_Reports.pdf`);
      setToastMessage(`Exported ${listToExport.length} selected report(s) into a single PDF`);
      setTimeout(() => setToastMessage(null), 3500);
    } catch (e) {
      console.error(e);
      alert('Unable to generate combined PDF');
    }
  };

  const handleExportAllPdf = () => {
    if (reports.length === 0) return;
    try {
      const doc = new jsPDF();
      reports.forEach((rpt, idx) => {
        appendReportToPdf(doc, rpt, idx === 0, idx + 1, reports.length);
      });
      doc.save('Admin_All_Customs_Reports.pdf');
      setToastMessage(`Exported all ${reports.length} report(s) into a single PDF`);
      setTimeout(() => setToastMessage(null), 3500);
    } catch (e) {
      console.error(e);
      alert('Unable to generate combined PDF');
    }
  };

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-6 relative">
      {/* Executive Admin Banner */}
      <div className="rounded-3xl bg-gradient-to-r from-cb-brown via-[#4a281e] to-[#2e1710] text-white p-6 sm:p-7 shadow-lg border border-amber-900/40">
        <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-5">
          <div className="space-y-1.5">
            <div className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-cb-gold/20 border border-cb-gold/40 text-cb-gold text-[11px] font-bold uppercase tracking-wider">
              <ShieldCheck className="w-3.5 h-3.5" />
              <span>Admin Compliance Vault · Separate Oversight Database</span>
            </div>
            <h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight text-white">
              Admin Reports Oversight Dashboard
            </h1>
            <p className="text-xs sm:text-sm text-amber-100/80 max-w-2xl">
              Review every report submitted by Shippers and Customs Brokers, monitor active vs. user-deleted records, and manage permanent removals across both databases.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2.5 self-start lg:self-auto">
            <button
              type="button"
              onClick={handleToggleSelectAll}
              disabled={filteredReports.length === 0}
              className={`inline-flex items-center gap-1.5 px-3.5 py-2.5 rounded-xl border font-bold text-xs shadow-sm transition-all disabled:opacity-40 ${
                allFilteredSelected && filteredReports.length > 0
                  ? 'border-cb-gold bg-cb-gold text-cb-brown'
                  : 'border-white/25 bg-white/10 hover:bg-white/20 text-white'
              }`}
            >
              {allFilteredSelected && filteredReports.length > 0 ? (
                <CheckSquare className="w-3.5 h-3.5" />
              ) : (
                <Square className="w-3.5 h-3.5" />
              )}
              <span>{allFilteredSelected && filteredReports.length > 0 ? 'Deselect All' : 'Select'}</span>
            </button>

            {selectedReportIds.length > 0 && (
              <>
                <button
                  type="button"
                  onClick={() => setIsBulkDeleteOpen(true)}
                  className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl border border-rose-300 bg-rose-50 hover:bg-rose-100 text-rose-700 font-extrabold text-xs shadow-sm transition-all animate-in fade-in"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                  <span>Delete ({selectedReportIds.length})</span>
                </button>

                <button
                  type="button"
                  onClick={handleExportSelectedPdf}
                  className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl border border-amber-300 bg-amber-50 hover:bg-amber-100 text-cb-brown font-extrabold text-xs shadow-sm transition-all animate-in fade-in"
                >
                  <FileText className="w-3.5 h-3.5 text-red-500" />
                  <span>Export PDF ({selectedReportIds.length})</span>
                </button>
              </>
            )}

            <button
              type="button"
              onClick={handleExportAllPdf}
              disabled={reports.length === 0}
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-cb-gold hover:bg-cb-gold-hover text-cb-brown font-extrabold text-xs shadow-sm transition-all disabled:opacity-40"
            >
              <Download className="w-3.5 h-3.5" />
              <span>Export All</span>
            </button>
          </div>
        </div>
      </div>

      {/* Toast Notification */}
      {toastMessage && (
        <div className="p-3 bg-emerald-50 border border-emerald-300 rounded-xl text-xs font-semibold text-emerald-900 animate-in fade-in flex items-center justify-between shadow-sm">
          <span>✓ {toastMessage}</span>
        </div>
      )}

      {/* 4 Oversight Metric Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-white rounded-2xl p-5 border border-gray-200 shadow-card flex items-center justify-between">
          <div>
            <span className="text-xs font-semibold text-gray-500 block">Total Admin Archive</span>
            <span className="text-3xl font-extrabold text-gray-950 mt-1 block">{kpis.total}</span>
            <span className="text-[11px] text-gray-400 mt-0.5 block">All submitted records</span>
          </div>
          <div className="w-10 h-10 rounded-full bg-amber-50 text-cb-brown flex items-center justify-center">
            <FileText className="w-5 h-5" />
          </div>
        </div>

        <div className="bg-white rounded-2xl p-5 border border-emerald-200/80 shadow-card flex items-center justify-between">
          <div>
            <span className="text-xs font-semibold text-gray-500 block">Active User Reports</span>
            <span className="text-3xl font-extrabold text-emerald-700 mt-1 block">{kpis.active}</span>
            <span className="text-[11px] text-emerald-600 mt-0.5 block">Live in user dashboards</span>
          </div>
          <div className="w-10 h-10 rounded-full bg-emerald-50 text-emerald-600 flex items-center justify-center">
            <CheckCircle2 className="w-5 h-5" />
          </div>
        </div>

        <div className="bg-white rounded-2xl p-5 border border-rose-200/80 shadow-card flex items-center justify-between">
          <div>
            <span className="text-xs font-semibold text-gray-500 block">Deleted by Users</span>
            <span className="text-3xl font-extrabold text-rose-600 mt-1 block">{kpis.deletedByUsers}</span>
            <span className="text-[11px] text-rose-500 mt-0.5 block">Retained in Admin DB</span>
          </div>
          <div className="w-10 h-10 rounded-full bg-rose-50 text-rose-600 flex items-center justify-center">
            <Archive className="w-5 h-5" />
          </div>
        </div>

        <div className="bg-white rounded-2xl p-5 border border-gray-200 shadow-card flex items-center justify-between">
          <div>
            <span className="text-xs font-semibold text-gray-500 block">Avg Readiness Score</span>
            <span className="text-3xl font-extrabold text-gray-950 mt-1 block">
              {kpis.avgScore}
              <span className="text-sm font-medium text-gray-400"> / 100</span>
            </span>
            <span className="text-[11px] text-gray-400 mt-0.5 block">
              {kpis.passed} Passed · {kpis.needsReview} Review · {kpis.failed} Failed
            </span>
          </div>
          <div className="w-10 h-10 rounded-full bg-blue-50 text-blue-600 flex items-center justify-center">
            <Activity className="w-5 h-5" />
          </div>
        </div>
      </div>

      {/* Submitter Activity Cards (shows who submitted what) */}
      {userBreakdown.length > 0 && (
        <div className="bg-white rounded-3xl p-5 border border-gray-200 shadow-card space-y-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Users className="w-4 h-4 text-cb-brown" />
              <h2 className="text-sm font-bold text-gray-900">Submissions by User</h2>
            </div>
            {userFilter !== 'All' && (
              <button
                type="button"
                onClick={() => setUserFilter('All')}
                className="text-xs font-semibold text-cb-brown hover:underline"
              >
                Show all users
              </button>
            )}
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
            {userBreakdown.map((u) => {
              const isSelected = userFilter === u.userName;
              return (
                <button
                  key={u.userName}
                  type="button"
                  onClick={() => setUserFilter(isSelected ? 'All' : u.userName)}
                  className={`text-left p-4 rounded-2xl border transition-all flex items-center justify-between ${
                    isSelected
                      ? 'bg-amber-50 border-cb-gold shadow-sm'
                      : 'bg-gray-50/60 border-gray-200 hover:border-cb-gold/70 hover:bg-amber-50/30'
                  }`}
                >
                  <div className="space-y-1">
                    <div className="font-bold text-xs text-gray-900">{u.userName}</div>
                    <div className="text-[11px] text-gray-500">{u.role}</div>
                    <div className="flex items-center gap-2 pt-1 text-[10px] font-semibold">
                      <span className="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800">
                        {u.active} Active
                      </span>
                      {u.deleted > 0 && (
                        <span className="px-2 py-0.5 rounded-full bg-rose-100 text-rose-800">
                          {u.deleted} Deleted by user
                        </span>
                      )}
                    </div>
                  </div>
                  <div className="text-right">
                    <div className="text-xl font-extrabold text-gray-950">{u.total}</div>
                    <div className="text-[10px] text-gray-500">Avg {u.avgScore}/100</div>
                  </div>
                </button>
              );
            })}
          </div>
        </div>
      )}

      {/* Oversight Filters */}
      <div className="bg-white rounded-3xl p-5 border border-gray-200 shadow-card space-y-4">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-12 gap-3 items-end">
          <div className="lg:col-span-4">
            <label className="block text-xs font-medium text-gray-600 mb-1">
              Search report ID, invoice, submitter or party
            </label>
            <div className="relative">
              <Search className="w-3.5 h-3.5 text-gray-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search RPT-#, user name, invoice..."
                className="w-full pl-9 pr-3.5 py-2.5 rounded-xl border border-gray-300 focus:border-cb-gold outline-none text-xs"
              />
            </div>
          </div>

          <div className="lg:col-span-3">
            <label className="block text-xs font-medium text-gray-600 mb-1">Submitted By</label>
            <div className="relative">
              <select
                value={userFilter}
                onChange={(e) => setUserFilter(e.target.value)}
                className="w-full px-3.5 py-2.5 rounded-xl border border-gray-300 focus:border-cb-gold outline-none text-xs bg-white appearance-none"
              >
                <option value="All">All Users</option>
                {submitterOptions.map((name) => (
                  <option key={name} value={name}>
                    {name}
                  </option>
                ))}
              </select>
              <ChevronDown className="w-4 h-4 text-gray-400 absolute right-3 top-1/2 -translate-y-1/2 pointer-events-none" />
            </div>
          </div>

          <div className="lg:col-span-2">
            <label className="block text-xs font-medium text-gray-600 mb-1">Record Lifecycle</label>
            <div className="relative">
              <select
                value={lifecycleFilter}
                onChange={(e) => setLifecycleFilter(e.target.value as any)}
                className="w-full px-3.5 py-2.5 rounded-xl border border-gray-300 focus:border-cb-gold outline-none text-xs bg-white appearance-none"
              >
                <option value="All">All (Active & Deleted)</option>
                <option value="Active">Active only</option>
                <option value="Deleted">Deleted by user</option>
              </select>
              <ChevronDown className="w-4 h-4 text-gray-400 absolute right-3 top-1/2 -translate-y-1/2 pointer-events-none" />
            </div>
          </div>

          <div className="lg:col-span-2">
            <label className="block text-xs font-medium text-gray-600 mb-1">Compliance</label>
            <div className="relative">
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="w-full px-3.5 py-2.5 rounded-xl border border-gray-300 focus:border-cb-gold outline-none text-xs bg-white appearance-none"
              >
                <option value="All">All statuses</option>
                <option value="Passed">Passed</option>
                <option value="Needs Review">Needs Review</option>
                <option value="Failed">Failed</option>
              </select>
              <ChevronDown className="w-4 h-4 text-gray-400 absolute right-3 top-1/2 -translate-y-1/2 pointer-events-none" />
            </div>
          </div>

          <div className="lg:col-span-1">
            <button
              type="button"
              onClick={() => {
                setSearchQuery('');
                setUserFilter('All');
                setLifecycleFilter('All');
                setStatusFilter('All');
              }}
              title="Reset filters"
              className="w-full py-2.5 px-3 rounded-xl border border-gray-300 bg-white hover:bg-gray-50 text-gray-700 font-semibold text-xs inline-flex items-center justify-center"
            >
              <RotateCcw className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </div>

      {/* Admin Audit Ledger Table */}
      <div className="bg-white rounded-3xl border border-gray-200 shadow-card overflow-hidden">
        <div className="p-5 border-b border-gray-200 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <div>
            <h2 className="text-base font-bold text-gray-900">All Submitted Reports Ledger</h2>
            <span className="text-xs text-gray-500">
              Showing {filteredReports.length} of {reports.length} records stored in Admin Database
            </span>
          </div>

          <div className="flex items-center gap-2">
            <span className="text-xs text-gray-500">Sort by</span>
            <div className="relative">
              <select
                value={sortBy}
                onChange={(e) => setSortBy(e.target.value)}
                className="text-xs font-semibold text-gray-700 bg-gray-50 border border-gray-300 rounded-xl px-3 py-1.5 outline-none pr-7 appearance-none"
              >
                <option value="Newest first">Newest first</option>
                <option value="Oldest first">Oldest first</option>
                <option value="Lowest score">Lowest score</option>
              </select>
              <ChevronDown className="w-3.5 h-3.5 text-gray-400 absolute right-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
            </div>
          </div>
        </div>

        {reports.length === 0 ? (
          <div className="py-20 text-center px-4 flex flex-col items-center justify-center">
            <div className="w-16 h-16 rounded-full bg-amber-50 flex items-center justify-center text-amber-700 mb-4 border border-amber-200">
              <ShieldCheck className="w-8 h-8" />
            </div>
            <h3 className="text-base font-bold text-gray-900">No reports in Admin Archive yet</h3>
            <p className="text-xs text-gray-500 mt-1 max-w-md">
              When shippers or customs brokers submit clearance reports, every record appears here with full attribution and lifecycle tracking.
            </p>
          </div>
        ) : filteredReports.length === 0 ? (
          <div className="py-16 text-center px-4">
            <p className="text-sm font-bold text-gray-800">No reports match the current filters</p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-gray-50 text-gray-500 font-semibold uppercase tracking-wider text-[10px] border-b border-gray-200">
                <tr>
                  <th className="py-3 pl-4 pr-2 w-9">
                    <input
                      type="checkbox"
                      checked={allFilteredSelected}
                      onChange={handleToggleSelectAll}
                      title="Select all visible reports"
                      className="w-4 h-4 rounded border-gray-300 accent-amber-500 cursor-pointer"
                    />
                  </th>
                  <th className="py-3 px-3">REPORT ID</th>
                  <th className="py-3 px-3">SUBMITTED BY</th>
                  <th className="py-3 px-3">INVOICE / SHIPMENT</th>
                  <th className="py-3 px-3">DATE & ROUTE</th>
                  <th className="py-3 px-3">SCORE & STATUS</th>
                  <th className="py-3 px-3">USER RECORD STATE</th>
                  <th className="py-3 px-4 text-right">ADMIN ACTIONS</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {filteredReports.map((report) => {
                  const isChecked = selectedReportIds.includes(report.reportId);
                  return (
                    <tr
                      key={report.id}
                      className={`transition-colors ${
                        isChecked
                          ? 'bg-amber-50/70'
                          : report.isDeletedByUser
                          ? 'bg-rose-50/20 hover:bg-rose-50/40'
                          : 'hover:bg-amber-50/30'
                      }`}
                    >
                      <td className="py-3.5 pl-4 pr-2">
                        <input
                          type="checkbox"
                          checked={isChecked}
                          onChange={() => toggleReportSelection(report.reportId)}
                          className="w-4 h-4 rounded border-gray-300 accent-amber-500 cursor-pointer"
                        />
                      </td>
                      <td className="py-3.5 px-3 font-mono font-bold text-gray-900">
                        {report.reportId}
                      </td>
                      <td className="py-3.5 px-3">
                        <div className="font-bold text-gray-900">
                          {report.createdByUserName || 'Unassigned User'}
                        </div>
                        <div className="text-[10px] text-gray-500">
                          {report.createdByRole || 'User'}
                        </div>
                      </td>
                      <td className="py-3.5 px-3">
                        <div className="font-semibold text-gray-800">{report.invoiceName}</div>
                        <div className="text-[10px] font-mono text-gray-500">{report.shipmentId}</div>
                      </td>
                      <td className="py-3.5 px-3">
                        <div className="font-mono text-gray-700">{report.generatedDateTime}</div>
                        <div className="text-[10px] text-gray-500">{report.route}</div>
                      </td>
                      <td className="py-3.5 px-3">
                        <div className="flex items-center gap-1.5">
                          <span className="font-extrabold text-gray-900">{report.readinessScore}/100</span>
                          {report.status === 'Passed' && (
                            <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
                              Passed
                            </span>
                          )}
                          {report.status === 'Needs Review' && (
                            <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-amber-100 text-amber-900 border border-amber-300">
                              Needs Review
                            </span>
                          )}
                          {report.status === 'Failed' && (
                            <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-red-50 text-red-700 border border-red-200">
                              Failed
                            </span>
                          )}
                        </div>
                      </td>
                      <td className="py-3.5 px-3">
                        {report.isDeletedByUser ? (
                          <div>
                            <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-rose-50 text-rose-700 border border-rose-200">
                              <span className="w-1.5 h-1.5 rounded-full bg-rose-500" />
                              {report.userLifecycleStatus || `Deleted by ${report.createdByUserName || 'User'}`}
                            </span>
                            {report.deletedByUserAt && (
                              <div className="text-[10px] text-gray-400 font-mono mt-0.5">
                                {report.deletedByUserAt}
                              </div>
                            )}
                          </div>
                        ) : (
                          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[10px] font-bold bg-emerald-50 text-emerald-700 border border-emerald-200">
                            <span className="w-1.5 h-1.5 rounded-full bg-emerald-600" />
                            Active
                          </span>
                        )}
                      </td>
                      <td className="py-3.5 px-4 text-right">
                        <div className="flex items-center justify-end space-x-2">
                          <button
                            onClick={() => setSelectedReport(report)}
                            className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-gray-200 hover:border-cb-gold hover:bg-amber-50/50 text-gray-700 font-semibold text-xs transition-colors"
                          >
                            <Eye className="w-3.5 h-3.5 text-gray-500" />
                            <span>View</span>
                          </button>
                          <button
                            onClick={() => handleDownloadSinglePdf(report)}
                            className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-gray-200 hover:border-cb-gold hover:bg-amber-50/50 text-gray-700 font-semibold text-xs transition-colors"
                          >
                            <Download className="w-3.5 h-3.5 text-gray-500" />
                            <span>PDF</span>
                          </button>
                          <button
                            onClick={() => setReportToDelete(report)}
                            className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-rose-200 bg-rose-50/70 hover:bg-rose-100 text-rose-700 font-semibold text-xs transition-colors"
                            title="Delete from Admin & User dashboards"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                            <span>Delete</span>
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Admin Slide-Over Report Details Drawer */}
      {selectedReport && (
        <div className="fixed inset-0 z-50 overflow-hidden">
          <div
            className="absolute inset-0 bg-black/40 backdrop-blur-xs"
            onClick={() => setSelectedReport(null)}
          />
          <div className="fixed inset-y-0 right-0 max-w-full flex pl-10">
            <div className="w-screen max-w-md bg-white shadow-2xl border-l border-gray-200 flex flex-col justify-between overflow-y-auto">
              <div className="p-6 space-y-5">
                <div className="flex items-start justify-between pb-4 border-b border-gray-200">
                  <div>
                    <div className="flex items-center gap-2">
                      <h2 className="text-lg font-bold text-gray-900">{selectedReport.reportId}</h2>
                      {selectedReport.isDeletedByUser ? (
                        <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-rose-50 text-rose-700 border border-rose-200">
                          {selectedReport.userLifecycleStatus || 'Deleted by User'}
                        </span>
                      ) : (
                        <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-50 text-emerald-700 border border-emerald-200">
                          Active
                        </span>
                      )}
                    </div>
                    <p className="text-xs text-gray-500 mt-1">
                      Submitted by <strong>{selectedReport.createdByUserName || 'User'}</strong> ({selectedReport.createdByRole || 'Operational'})
                    </p>
                  </div>
                  <button
                    onClick={() => setSelectedReport(null)}
                    className="p-1 rounded-lg text-gray-400 hover:text-gray-700 hover:bg-gray-100"
                  >
                    <X className="w-5 h-5" />
                  </button>
                </div>

                <div className="space-y-2 text-xs">
                  <div className="flex justify-between py-1 border-b border-gray-100">
                    <span className="text-gray-500">Shipment / Invoice</span>
                    <span className="font-semibold text-gray-900">
                      {selectedReport.shipmentId} · {selectedReport.invoiceName}
                    </span>
                  </div>
                  <div className="flex justify-between py-1 border-b border-gray-100">
                    <span className="text-gray-500">Generated</span>
                    <span className="font-mono text-gray-900">{selectedReport.generatedDateTime}</span>
                  </div>
                  <div className="flex justify-between py-1 border-b border-gray-100">
                    <span className="text-gray-500">Route</span>
                    <span className="font-semibold text-gray-900">{selectedReport.route}</span>
                  </div>
                  <div className="flex justify-between py-1 border-b border-gray-100">
                    <span className="text-gray-500">Seller</span>
                    <span className="font-semibold text-gray-900">{selectedReport.seller}</span>
                  </div>
                  <div className="flex justify-between py-1 border-b border-gray-100">
                    <span className="text-gray-500">Buyer</span>
                    <span className="font-semibold text-gray-900">{selectedReport.buyer}</span>
                  </div>
                  <div className="flex justify-between py-1 border-b border-gray-100">
                    <span className="text-gray-500">Readiness Score</span>
                    <span className="font-extrabold text-gray-900">{selectedReport.readinessScore} / 100</span>
                  </div>
                </div>

                <div className="space-y-2">
                  <h3 className="text-xs font-bold text-gray-500 uppercase tracking-wider">Detected Findings</h3>
                  <div className="space-y-1.5 text-xs">
                    {selectedReport.detectedIssues.map((issue, idx) => (
                      <div key={idx} className="p-2 rounded-lg bg-gray-50 border border-gray-200 text-gray-700">
                        {issue}
                      </div>
                    ))}
                  </div>
                </div>
              </div>

              <div className="p-5 border-t border-gray-200 bg-gray-50 flex items-center gap-3">
                <button
                  onClick={() => handleDownloadSinglePdf(selectedReport)}
                  className="flex-1 inline-flex items-center justify-center gap-2 py-2.5 px-4 rounded-xl border border-gray-300 bg-white hover:bg-gray-50 text-gray-800 font-bold text-xs"
                >
                  <Download className="w-4 h-4 text-red-500" />
                  <span>Download PDF</span>
                </button>
                <button
                  onClick={() => {
                    setReportToDelete(selectedReport);
                    setSelectedReport(null);
                  }}
                  className="inline-flex items-center justify-center gap-1.5 py-2.5 px-3 rounded-xl border border-rose-200 bg-rose-50 hover:bg-rose-100 text-rose-700 font-bold text-xs"
                >
                  <Trash2 className="w-4 h-4" />
                  <span>Permanent Delete</span>
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Admin Permanent Delete Confirmation Modal */}
      {reportToDelete && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/40 backdrop-blur-xs">
          <div className="bg-white rounded-3xl max-w-md w-full border border-rose-200 shadow-2xl overflow-hidden">
            <div className="bg-rose-50 px-6 py-4 border-b border-rose-100 flex items-center justify-between">
              <div className="flex items-center gap-2.5 text-rose-800">
                <div className="w-9 h-9 rounded-full bg-rose-100 border border-rose-200 flex items-center justify-center text-rose-600">
                  <AlertTriangle className="w-5 h-5" />
                </div>
                <div>
                  <h3 className="text-sm font-extrabold text-rose-900">Permanent Admin Delete</h3>
                  <p className="text-[11px] text-rose-700">
                    {reportToDelete.reportId} · Submitted by {reportToDelete.createdByUserName || 'User'}
                  </p>
                </div>
              </div>
              <button
                onClick={() => setReportToDelete(null)}
                className="p-1.5 rounded-full text-rose-400 hover:text-rose-700 hover:bg-rose-100/70"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="p-6 space-y-4">
              <div className="p-3.5 rounded-2xl bg-rose-50/70 border border-rose-200/80 text-xs text-rose-800 leading-relaxed">
                Deleting this report as Admin will <strong>permanently remove it from the Admin Database AND from {reportToDelete.createdByUserName || 'the user'}&apos;s report dashboard</strong>. This action cannot be undone.
              </div>

              <div className="flex items-center justify-end gap-2.5">
                <button
                  type="button"
                  onClick={() => setReportToDelete(null)}
                  className="px-4 py-2 rounded-xl border border-gray-300 bg-white hover:bg-gray-50 text-gray-700 font-semibold text-xs"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  onClick={async () => {
                    const idToRemove = reportToDelete.reportId || reportToDelete.id;
                    const ok = await deleteReport(idToRemove);
                    setReportToDelete(null);
                    setToastMessage(
                      ok
                        ? `Permanently deleted ${idToRemove} from Admin and User databases`
                        : `Could not delete ${idToRemove}: backend database did not confirm deletion. Restart the .NET API on port 5000.`
                    );
                    setTimeout(() => setToastMessage(null), 4000);
                  }}
                  className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-rose-600 hover:bg-rose-700 text-white font-bold text-xs shadow-sm"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                  <span>Delete Permanently</span>
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Admin Bulk Permanent Delete Confirmation Modal */}
      {isBulkDeleteOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/40 backdrop-blur-xs">
          <div className="bg-white rounded-3xl max-w-md w-full border border-rose-200 shadow-2xl overflow-hidden">
            <div className="bg-rose-50 px-6 py-4 border-b border-rose-100 flex items-center justify-between">
              <div className="flex items-center gap-2.5 text-rose-800">
                <div className="w-9 h-9 rounded-full bg-rose-100 border border-rose-200 flex items-center justify-center text-rose-600">
                  <AlertTriangle className="w-5 h-5" />
                </div>
                <div>
                  <h3 className="text-sm font-extrabold text-rose-900">Permanent Bulk Delete</h3>
                  <p className="text-[11px] text-rose-700">{selectedReportIds.length} report(s) selected</p>
                </div>
              </div>
              <button
                onClick={() => setIsBulkDeleteOpen(false)}
                className="p-1.5 rounded-full text-rose-400 hover:text-rose-700 hover:bg-rose-100/70"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="p-6 space-y-4">
              <div className="p-3.5 rounded-2xl bg-rose-50/70 border border-rose-200/80 text-xs text-rose-800 leading-relaxed">
                Deleting <strong>{selectedReportIds.length} selected report(s)</strong> as Admin will <strong>permanently remove them from the Admin Database AND from every submitting user&apos;s report dashboard</strong>. This action cannot be undone.
              </div>

              <div className="flex items-center justify-end gap-2.5">
                <button
                  type="button"
                  onClick={() => setIsBulkDeleteOpen(false)}
                  className="px-4 py-2 rounded-xl border border-gray-300 bg-white hover:bg-gray-50 text-gray-700 font-semibold text-xs"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  onClick={async () => {
                    const count = selectedReportIds.length;
                    const ids = [...selectedReportIds];
                    const ok = await deleteReportsBulk(ids);
                    setIsBulkDeleteOpen(false);
                    if (ok) {
                      setSelectedReportIds([]);
                      setToastMessage(`Permanently deleted ${count} selected report(s) from Admin and User databases`);
                    } else {
                      setToastMessage('Bulk delete failed in backend database. Restart the .NET API on port 5000 and retry.');
                    }
                    setTimeout(() => setToastMessage(null), 4000);
                  }}
                  className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-rose-600 hover:bg-rose-700 text-white font-bold text-xs shadow-sm"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                  <span>Delete {selectedReportIds.length} Permanently</span>
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
