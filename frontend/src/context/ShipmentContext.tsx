import React, { createContext, useContext, useState, useMemo, useEffect } from 'react';
import {
  ShipmentDetails,
  UploadedDocument,
  ValidationIssue,
  AuditRecord,
  ReportItem
} from '../types';
import {
  INITIAL_SHIPMENT_DETAILS,
  INITIAL_DOCUMENTS,
  INITIAL_ISSUES,
  INITIAL_AUDIT_RECORDS,
  ApiService
} from '../services/api';
import { formatMoney } from '../utils/currency';

interface ShipmentContextType {
  currentStep: number;
  maxReachedStep: number;
  hasExtractedDocument: boolean;
  canAccessStep: (step: number) => boolean;
  setStep: (step: number) => void;
  activeNavTab: 'shipments' | 'reports' | 'help' | 'account';
  setActiveNavTab: (tab: 'shipments' | 'reports' | 'help' | 'account') => void;

  authUser: any | null;
  loginUser: (user: any) => void;
  updateAuthUser: (partial: Record<string, any>) => void;
  logoutUser: () => void;

  shipmentDetails: ShipmentDetails;
  updateShipmentDetails: (data: Partial<ShipmentDetails>) => void;
  isOriginManual: boolean;
  isDestinationManual: boolean;
  setManualOriginCountry: (value: string) => void;
  setManualDestinationCountry: (value: string) => void;
  customInvoiceName: string;
  setCustomInvoiceName: (value: string) => void;
  aiNotes: string[];

  documents: UploadedDocument[];
  addDocument: (file: File) => void;
  removeDocument: (id: string) => void;

  issues: ValidationIssue[];
  selectedIssue: ValidationIssue | undefined;
  selectedIssueId: string;
  setSelectedIssueId: (id: string) => void;
  filterSeverity: 'all' | 'critical' | 'warning' | 'passed';
  setFilterSeverity: (f: 'all' | 'critical' | 'warning' | 'passed') => void;

  acceptFix: (issueId: string) => void;
  editManually: (issueId: string, customValue: string) => void;
  ignoreIssue: (issueId: string) => void;

  exceptionReason: string;
  setExceptionReason: (val: string) => void;
  isNoteSaved: boolean;
  saveExceptionNote: () => void;

  auditRecords: AuditRecord[];
  readinessScore: number;
  criticalCount: number;
  warningsCount: number;
  ignoredCount: number;
  resolvedCount: number;
  checksPassedCount: number;

  reports: ReportItem[];
  addReport: (report: ReportItem) => void;
  deleteReport: (id: string) => Promise<boolean>;
  deleteReportsBulk: (ids: string[]) => Promise<boolean>;

  lastExtractedFields: any | null;

  isValidating: boolean;
  triggerRevalidation: () => Promise<void>;

  isSubmitting: boolean;
  isSubmitted: boolean;
  submissionRef: string | null;
  submitForCustomsClearance: () => Promise<void>;
  resetDemo: () => void;
}

const ShipmentContext = createContext<ShipmentContextType | undefined>(undefined);

export const ShipmentProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [authUser, setAuthUser] = useState<any>(() => {
    try {
      const stored = localStorage.getItem('crossborder_user');
      return stored ? JSON.parse(stored) : null;
    } catch {
      return null;
    }
  });

  const scrollToTop = () => {
    window.scrollTo({ top: 0, left: 0, behavior: 'auto' });
    document.documentElement.scrollTop = 0;
    document.body.scrollTop = 0;
  };

  const isAdminUser = (user: any): boolean => {
    if (!user) return false;
    return String(user.id || '').toLowerCase() === 'user-2' || String(user.role || '').toLowerCase().includes('admin');
  };

  const filterReportsForUser = (list: ReportItem[], user: any): ReportItem[] => {
    if (!user) return [];
    if (isAdminUser(user)) return list;
    return list.filter((r) => String(r.createdByUserId || '').toLowerCase() === String(user.id || '').toLowerCase());
  };

  const loginUser = (user: any) => {
    localStorage.setItem('crossborder_user', JSON.stringify(user));
    setAuthUser(user);
    setActiveNavTabState(isAdminUser(user) ? 'reports' : 'shipments');
    setCurrentStep(1);
    setMaxReachedStep(1);
    scrollToTop();
  };

  const updateAuthUser = (partial: Record<string, any>) => {
    setAuthUser((prev: any) => {
      if (!prev) return prev;
      const next = { ...prev, ...partial };
      localStorage.setItem('crossborder_user', JSON.stringify(next));
      return next;
    });
  };

  const logoutUser = () => {
    setAuthUser(null);
    localStorage.removeItem('crossborder_user');
    localStorage.removeItem('crossborder_token');
    setReports([]);
    setActiveNavTabState('shipments');
    resetDemo();
    scrollToTop();
  };

  const [currentStep, setCurrentStep] = useState<number>(1);
  const [maxReachedStep, setMaxReachedStep] = useState<number>(1);
  const [activeNavTab, setActiveNavTabState] = useState<'shipments' | 'reports' | 'help' | 'account'>(() => {
    try {
      const saved = localStorage.getItem('crossborder_user');
      const parsed = saved ? JSON.parse(saved) : null;
      return isAdminUser(parsed) ? 'reports' : 'shipments';
    } catch {
      return 'shipments';
    }
  });

  const setActiveNavTab = (tab: 'shipments' | 'reports' | 'help' | 'account') => {
    const resolvedTab = isAdminUser(authUser) && (tab === 'shipments' || tab === 'help') ? 'reports' : tab;
    setActiveNavTabState(resolvedTab);
    scrollToTop();
  };

  const [shipmentDetails, setShipmentDetails] = useState<ShipmentDetails>(INITIAL_SHIPMENT_DETAILS);
  const [isOriginManual, setIsOriginManual] = useState<boolean>(false);
  const [isDestinationManual, setIsDestinationManual] = useState<boolean>(false);
  const [customInvoiceName, setCustomInvoiceName] = useState<string>('');
  const [aiNotes, setAiNotes] = useState<string[]>([]);
  const [documents, setDocuments] = useState<UploadedDocument[]>(INITIAL_DOCUMENTS);
  const [issues, setIssues] = useState<ValidationIssue[]>(INITIAL_ISSUES);
  const [selectedIssueId, setSelectedIssueId] = useState<string>('issue-1');
  const [filterSeverity, setFilterSeverity] = useState<'all' | 'critical' | 'warning' | 'passed'>('all');

  const [exceptionReason, setExceptionReason] = useState<string>('');
  const [isNoteSaved, setIsNoteSaved] = useState<boolean>(false);
  const [auditRecords, setAuditRecords] = useState<AuditRecord[]>(INITIAL_AUDIT_RECORDS);

  // Stored Reports: Scoped per user in localStorage (Admin sees all; others see only their own active reports)
  const [reports, setReports] = useState<ReportItem[]>(() => {
    try {
      const savedUser = localStorage.getItem('crossborder_user');
      const parsedUser = savedUser ? JSON.parse(savedUser) : null;
      if (!parsedUser?.id) return [];
      const saved = localStorage.getItem(`crossborder_reports_${parsedUser.id}`);
      const parsedReports: ReportItem[] = saved ? JSON.parse(saved) : [];
      return isAdminUser(parsedUser)
        ? parsedReports
        : parsedReports.filter((r) => String(r.createdByUserId || '').toLowerCase() === String(parsedUser.id || '').toLowerCase());
    } catch {
      return [];
    }
  });

  // Load from backend SQLite database whenever authenticated user changes
  useEffect(() => {
    if (!authUser?.id) {
      setReports([]);
      return;
    }
    const fetchDbReports = async () => {
      try {
        const data = await ApiService.getReports(authUser.id, authUser.role);
        if (data?.reports && Array.isArray(data.reports)) {
          const scoped = filterReportsForUser(data.reports, authUser);
          setReports(scoped);
          localStorage.setItem(`crossborder_reports_${authUser.id}`, JSON.stringify(scoped));
        }
      } catch {
        // Fallback to local scoped cache
      }
    };
    fetchDbReports();
  }, [authUser?.id, authUser?.role]);

  // Last extracted document fields for comparison
  const [lastExtractedFields, setLastExtractedFields] = useState<any>(null);

  const [isValidating, setIsValidating] = useState<boolean>(false);
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);
  const [isSubmitted, setIsSubmitted] = useState<boolean>(false);
  const [submissionRef, setSubmissionRef] = useState<string | null>(null);

  // Compute live issue counts
  const criticalCount = useMemo(() => {
    return issues.filter((i) => i.severity === 'critical' && i.status === 'open').length;
  }, [issues]);

  const warningsCount = useMemo(() => {
    return issues.filter(
      (i) => i.severity === 'warning' && (i.status === 'open' || i.status === 'needs_verification')
    ).length;
  }, [issues]);

  const ignoredCount = useMemo(() => {
    return issues.filter((i) => i.status === 'ignored').length;
  }, [issues]);

  const resolvedCount = useMemo(() => {
    return issues.filter((i) => i.status === 'corrected' || i.status === 'updated' || i.status === 'added').length;
  }, [issues]);

  const checksPassedCount = useMemo(() => {
    return issues.filter(
      (i) => i.severity === 'passed' || i.status === 'corrected' || i.status === 'updated' || i.status === 'added'
    ).length;
  }, [issues]);

  // Unified proportional Readiness Score (aligned 1:1 across Python, .NET, Review, Submit, and Reports)
  const readinessScore = useMemo(() => {
    if (issues.length === 0) return 0;
    let score = 100 - (criticalCount * 20) - (warningsCount * 6) - (ignoredCount * 3);
    if (score < 10) score = 10;
    if (score > 100) score = 100;
    return score;
  }, [issues, criticalCount, warningsCount, ignoredCount]);

  const selectedIssue = useMemo(() => {
    return issues.find((i) => i.id === selectedIssueId) || issues[0];
  }, [issues, selectedIssueId]);

  const updateShipmentDetails = (data: Partial<ShipmentDetails>) => {
    setShipmentDetails((prev) => ({ ...prev, ...data }));
  };

  const setManualOriginCountry = (value: string) => {
    setIsOriginManual(value.trim().length > 0);
    setShipmentDetails((prev) => ({ ...prev, originCountry: value }));
  };

  const setManualDestinationCountry = (value: string) => {
    setIsDestinationManual(value.trim().length > 0);
    setShipmentDetails((prev) => ({ ...prev, destinationCountry: value }));
  };

  const addReport = (newReport: ReportItem) => {
    setReports((prev) => {
      const deduped = prev.filter((r) => r.reportId !== newReport.reportId);
      const updated = [newReport, ...deduped];
      if (authUser?.id) {
        localStorage.setItem(`crossborder_reports_${authUser.id}`, JSON.stringify(updated));
      }
      return updated;
    });
  };

  const deleteReport = async (id: string): Promise<boolean> => {
    const ok = await ApiService.deleteReport(id);
    if (!ok) {
      return false;
    }
    setReports((prev) => {
      const updated = prev.filter((r) => r.id !== id && r.reportId !== id);
      if (authUser?.id) {
        localStorage.setItem(`crossborder_reports_${authUser.id}`, JSON.stringify(updated));
      }
      return updated;
    });
    return true;
  };

  const deleteReportsBulk = async (ids: string[]): Promise<boolean> => {
    if (!ids || ids.length === 0) return false;
    const res = await ApiService.deleteReportsBulk(ids);
    if (!res.success) {
      return false;
    }
    const idSet = new Set(ids.map((x) => x.toLowerCase()));
    setReports((prev) => {
      const updated = prev.filter(
        (r) => !idSet.has((r.id || '').toLowerCase()) && !idSet.has((r.reportId || '').toLowerCase())
      );
      if (authUser?.id) {
        localStorage.setItem(`crossborder_reports_${authUser.id}`, JSON.stringify(updated));
      }
      return updated;
    });
    return true;
  };

  // Add Single Document (replaces any previous document) & Run Dynamic Extraction
  const addDocument = async (file: File) => {
    const ext = file.name.split('.').pop()?.toLowerCase() || '';
    const fileType = ext === 'pdf' ? 'pdf' : ext === 'csv' ? 'csv' : (ext === 'png' ? 'png' : 'jpg');

    documents.forEach((d) => {
      if (d.previewUrl) URL.revokeObjectURL(d.previewUrl);
    });

    const previewUrl = URL.createObjectURL(file);
    let previewText: string | undefined = undefined;
    if (['csv', 'tsv', 'txt', 'json'].includes(ext)) {
      try {
        previewText = await file.text();
      } catch {
        // ignore text read error
      }
    }

    const newDoc: UploadedDocument = {
      id: `doc-${Date.now()}`,
      fileName: file.name,
      fileSize: file.size < 1024 * 1024 ? `${(file.size / 1024).toFixed(1)} KB` : `${(file.size / (1024 * 1024)).toFixed(1)} MB`,
      fileType: fileType as any,
      status: 'processing',
      progress: 50,
      uploadedAt: 'Just now',
      previewUrl,
      previewText,
      mimeType: file.type
    };

    // Single-file workflow: replace previous document & reset prior validation/submission state
    setDocuments([newDoc]);
    setLastExtractedFields(null);
    setIssues([]);
    setAuditRecords([]);
    setAiNotes([]);
    setIsSubmitted(false);
    setSubmissionRef(null);
    setExceptionReason('');
    setIsNoteSaved(false);
    setMaxReachedStep(1);
    setCustomInvoiceName(file.name);

    try {
      const ocrRes = await ApiService.extractDocumentWithPaddleOcr(file, shipmentDetails.shipmentNumber);
      setLastExtractedFields(ocrRes.extractedFields);

      setDocuments((prev) =>
        prev.map((d) =>
          d.id === newDoc.id
            ? {
                ...d,
                status: 'extracted',
                progress: 100,
                extractedSummary: {
                  invoiceNumber: ocrRes.extractedFields.invoiceNo || 'Unnumbered',
                  seller: ocrRes.extractedFields.sellerName || 'Not specified',
                  buyer: ocrRes.extractedFields.buyerName || 'Not specified',
                  totalAmount: ocrRes.extractedFields.totalAmount ? formatMoney(ocrRes.extractedFields.totalAmount, ocrRes.extractedFields.currency) : 'Not declared',
                  currency: ocrRes.extractedFields.currency || ''
                }
              }
            : d
        )
      );

      // Auto-fill shipment details directly from the extracted invoice without fake placeholders
      const item = ocrRes.extractedFields.items?.[0];
      const rawNum = ocrRes.extractedFields.invoiceNo ? ocrRes.extractedFields.invoiceNo.replace(/\D/g, '') : '';
      const shipNum = rawNum ? rawNum.slice(-4) : (shipmentDetails.shipmentNumber || '0412');

      const extractedDesc = ocrRes.extractedFields.lineItemDescription || item?.description || '';
      const extractedQty = ocrRes.extractedFields.totalQuantity || item?.quantity || 0;
      const extractedWeight = ocrRes.extractedFields.grossWeightKg || 0;
      const extractedAmount = ocrRes.extractedFields.totalAmount || 0;
      const extractedCurrency = ocrRes.extractedFields.currency || '';
      const extractedSeller = ocrRes.extractedFields.sellerName || '';
      const extractedBuyer = ocrRes.extractedFields.buyerName || '';
      const extractedOrigin = ocrRes.extractedFields.originCountry || ocrRes.extractedFields.allFields?.["origin_country"] || '';
      const extractedDest = ocrRes.extractedFields.destinationCountry || ocrRes.extractedFields.allFields?.["destination_country"] || '';

      setIsOriginManual(false);
      setIsDestinationManual(false);

      setShipmentDetails({
        shipmentNumber: shipNum,
        productDescription: extractedDesc,
        quantity: extractedQty,
        totalWeight: extractedWeight,
        length: 0,
        width: 0,
        height: 0,
        declaredValue: extractedAmount,
        currency: extractedCurrency,
        originCountry: extractedOrigin,
        destinationCountry: extractedDest,
        invoiceNumber: ocrRes.extractedFields.invoiceNo || '',
        seller: extractedSeller,
        buyer: extractedBuyer
      });
    } catch {
      setDocuments((prev) =>
        prev.map((d) => (d.id === newDoc.id ? { ...d, status: 'error' } : d))
      );
    }
  };

  const hasExtractedDocument = useMemo(() => {
    return documents.some((d) => d.status === 'extracted') && lastExtractedFields !== null;
  }, [documents, lastExtractedFields]);

  const removeDocument = (id: string) => {
    setDocuments((prev) => {
      prev.filter((d) => d.id === id).forEach((d) => {
        if (d.previewUrl) URL.revokeObjectURL(d.previewUrl);
      });
      const remaining = prev.filter((d) => d.id !== id);
      if (!remaining.some((d) => d.status === 'extracted')) {
        setLastExtractedFields(null);
        setIssues([]);
        setAuditRecords([]);
        setAiNotes([]);
        setCustomInvoiceName('');
        setShipmentDetails(INITIAL_SHIPMENT_DETAILS);
        setIsOriginManual(false);
        setIsDestinationManual(false);
        setIsSubmitted(false);
        setSubmissionRef(null);
        setMaxReachedStep(1);
        setCurrentStep(1);
      }
      return remaining;
    });
  };

  // Re-generate issues dynamically (only when a document has been extracted)
  const triggerRevalidation = async () => {
    if (!documents.some((d) => d.status === 'extracted') && lastExtractedFields === null) {
      return;
    }
    setIsValidating(true);
    try {
      const qwenRes = await ApiService.runQwenComplianceAnalysis(shipmentDetails, lastExtractedFields, {
        originManual: isOriginManual,
        destManual: isDestinationManual
      });
      setIssues(qwenRes.issues);
      setAiNotes(qwenRes.aiNotes || []);
      if (qwenRes.issues.length > 0) {
        setSelectedIssueId(qwenRes.issues[0].id);
      }

      // Sync audit records accurately (keep passed checks as 'Passed', AI-applied HS as 'Needs verification', ignored as 'Ignored', open notices as 'Needs note')
      const records: AuditRecord[] = qwenRes.issues.map((i) => ({
        field: i.displayName,
        original: i.enteredValue,
        corrected:
          i.severity === 'passed'
            ? i.invoiceValue
            : i.status === 'needs_verification'
            ? `${i.enteredValue} (AI — Needs Manual Verification)`
            : i.status === 'corrected' || i.status === 'updated' || i.status === 'added'
            ? i.enteredValue || i.invoiceValue
            : i.status === 'ignored'
            ? `${i.enteredValue} (Ignored)`
            : 'Pending review',
        status:
          i.severity === 'passed'
            ? 'Passed'
            : i.status === 'needs_verification'
            ? 'Needs verification'
            : i.status === 'corrected'
            ? 'Corrected'
            : i.status === 'updated'
            ? 'Updated'
            : i.status === 'added'
            ? 'Added'
            : i.status === 'ignored'
            ? 'Ignored'
            : 'Needs note',
        statusType:
          i.severity === 'passed' || i.status === 'corrected' || i.status === 'updated' || i.status === 'added'
            ? 'success'
            : 'warning',
        note: i.field.includes('weight') ? exceptionReason : undefined
      }));
      setAuditRecords(records);
    } finally {
      setIsValidating(false);
    }
  };

  const canAccessStep = (step: number): boolean => {
    if (step <= 1) return true;
    if (!hasExtractedDocument) return false;
    if (isSubmitted) return step === 4;
    if (step === 2) return true;
    if (step === 3) return maxReachedStep >= 2;
    if (step === 4) return maxReachedStep >= 3 || (maxReachedStep >= 2 && criticalCount === 0);
    return false;
  };

  // Strict sequential pipeline step transition
  const setStep = (step: number) => {
    if (!canAccessStep(step)) {
      if (!hasExtractedDocument) {
        setCurrentStep(1);
        setMaxReachedStep(1);
        scrollToTop();
      }
      return;
    }
    setCurrentStep(step);
    setMaxReachedStep((prev) => Math.max(prev, step));
    scrollToTop();
    if (step === 2 || (step === 3 && issues.length === 0)) {
      triggerRevalidation();
    }
  };

  // Issue Action: Accept Fix
  const acceptFix = async (issueId: string) => {
    ApiService.applyFix(shipmentDetails.shipmentNumber, issueId).catch(() => {});

    const extractSuggested = (iss: ValidationIssue) => {
      if (
        iss.invoiceValue !== 'Missing' &&
        iss.invoiceValue !== 'Missing / $0.00' &&
        iss.invoiceValue !== 'Not in document' &&
        iss.invoiceValue !== 'Not specified in document' &&
        iss.invoiceValue !== 'Not detected'
      ) {
        return iss.invoiceValue;
      }
      return iss.suggestedCorrection || 'Verified';
    };

    const targetIss = issues.find((i) => i.id === issueId);
    const resolvedVal = targetIss ? extractSuggested(targetIss) : 'Verified';

    setIssues((prev) =>
      prev.map((iss) => {
        if (iss.id !== issueId) return iss;
        const cleanValue = resolvedVal.replace(/[^\d.]/g, '');

        if (iss.field === 'declared_value' && cleanValue) {
          setShipmentDetails((s) => ({ ...s, declaredValue: parseFloat(cleanValue) }));
        } else if (iss.field === 'gross_weight' && cleanValue) {
          setShipmentDetails((s) => ({ ...s, totalWeight: parseFloat(cleanValue) }));
        } else if (iss.field === 'quantity' && cleanValue) {
          setShipmentDetails((s) => ({ ...s, quantity: parseInt(cleanValue, 10) }));
        }

        return {
          ...iss,
          status: 'corrected',
          enteredValue: resolvedVal,
          isBlocking: false
        };
      })
    );

    setAuditRecords((prev) =>
      prev.map((rec) => {
        if (targetIss && rec.field === targetIss.displayName) {
          return {
            ...rec,
            corrected: resolvedVal,
            status: 'Corrected',
            statusType: 'success'
          };
        }
        return rec;
      })
    );
  };

  // Issue Action: Edit Manually (always marks verified/updated & restores points)
  const editManually = async (issueId: string, customValue: string) => {
    ApiService.editManually(shipmentDetails.shipmentNumber, issueId, customValue).catch(() => {});

    const targetIssue = issues.find((i) => i.id === issueId);
    if (targetIssue) {
      const cleanNum = customValue.replace(/[^\d.]/g, '');
      if (targetIssue.field === 'declared_value' && cleanNum) {
        setShipmentDetails((s) => ({ ...s, declaredValue: parseFloat(cleanNum) }));
      } else if (targetIssue.field === 'gross_weight' && cleanNum) {
        setShipmentDetails((s) => ({ ...s, totalWeight: parseFloat(cleanNum) }));
      } else if (targetIssue.field === 'quantity' && cleanNum) {
        setShipmentDetails((s) => ({ ...s, quantity: parseInt(cleanNum, 10) }));
      } else if (targetIssue.field === 'seller_company' || targetIssue.field === 'seller_name') {
        setShipmentDetails((s) => ({ ...s, seller: customValue }));
      } else if (targetIssue.field === 'buyer_company' || targetIssue.field === 'buyer_name') {
        setShipmentDetails((s) => ({ ...s, buyer: customValue }));
      } else if (targetIssue.field === 'trade_corridor') {
        const parts = customValue.split(/->|to|,/i).map((p) => p.trim()).filter(Boolean);
        if (parts.length >= 2) {
          setManualOriginCountry(parts[0]);
          setManualDestinationCountry(parts[1]);
        } else if (parts.length === 1) {
          setManualDestinationCountry(parts[0]);
        }
      }
    }

    setIssues((prev) =>
      prev.map((iss) => {
        if (iss.id === issueId) {
          return {
            ...iss,
            status: 'updated',
            enteredValue: customValue,
            isBlocking: false
          };
        }
        return iss;
      })
    );

    setAuditRecords((prev) =>
      prev.map((rec) => {
        if (targetIssue && rec.field === targetIssue.displayName) {
          return {
            ...rec,
            corrected: customValue,
            status: 'Updated',
            statusType: 'success'
          };
        }
        return rec;
      })
    );
  };

  // Issue Action: Ignore
  const ignoreIssue = async (issueId: string) => {
    ApiService.ignoreIssue(shipmentDetails.shipmentNumber, issueId).catch(() => {});

    setIssues((prev) =>
      prev.map((iss) => {
        if (iss.id === issueId) {
          return {
            ...iss,
            status: 'ignored',
            isBlocking: false
          };
        }
        return iss;
      })
    );

    setAuditRecords((prev) =>
      prev.map((rec) => {
        const matchingIssue = issues.find((i) => i.id === issueId);
        if (matchingIssue && rec.field === matchingIssue.displayName) {
          return {
            ...rec,
            corrected: `${matchingIssue.enteredValue || '—'} (Ignored)`,
            status: 'Ignored',
            statusType: 'warning'
          };
        }
        return rec;
      })
    );
  };

  const saveExceptionNote = () => {
    if (!exceptionReason.trim()) return;
    setIsNoteSaved(true);

    ApiService.saveExceptionNote(shipmentDetails.shipmentNumber, exceptionReason);

    setAuditRecords((prev) =>
      prev.map((rec) => {
        if (rec.field.toLowerCase().includes('weight')) {
          return {
            ...rec,
            note: exceptionReason,
            status: 'Ignored',
            statusType: 'warning'
          };
        }
        return rec;
      })
    );
  };

  const formatLocalDateTime = (d: Date) => {
    const pad = (n: number) => String(n).padStart(2, '0');
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
  };

  const getNextLocalReportId = () => {
    let maxSeq = 0;
    for (const r of reports) {
      const m = (r.reportId || '').match(/^RPT-(\d+)$/);
      if (m) {
        const n = parseInt(m[1], 10);
        if (n > maxSeq) maxSeq = n;
      }
    }
    return `RPT-${maxSeq + 1}`;
  };

  const submitForCustomsClearance = async () => {
    if (!hasExtractedDocument || isSubmitting || isSubmitted) return;
    setIsSubmitting(true);
    try {
      const localDateTime = formatLocalDateTime(new Date());
      const resolvedInvoiceName = customInvoiceName.trim() || documents[0]?.fileName || `${shipmentDetails.invoiceNumber || 'uploaded_document'}`;
      const origRoute = shipmentDetails.originCountry
        ? `${shipmentDetails.originCountry}${isOriginManual ? ' (Manual)' : ''}`
        : 'Unspecified';
      const destRoute = shipmentDetails.destinationCountry
        ? `${shipmentDetails.destinationCountry}${isDestinationManual ? ' (Manual)' : ''}`
        : 'Unspecified';

      const snapshotPayload = {
        invoiceName: resolvedInvoiceName,
        originCountry: shipmentDetails.originCountry || '',
        destinationCountry: shipmentDetails.destinationCountry || '',
        originManual: isOriginManual,
        destinationManual: isDestinationManual,
        generatedDateTime: localDateTime,
        readinessScore,
        criticalIssues: criticalCount,
        warnings: warningsCount,
        passedChecks: checksPassedCount,
        issues: issues.map((i) => ({
          id: i.id,
          field: i.field,
          displayName: i.displayName,
          severity: i.severity,
          invoiceValue: i.invoiceValue,
          enteredValue: i.enteredValue,
          title: i.title,
          description: i.description,
          whyItMatters: i.whyItMatters,
          correctionGuidance: i.correctionGuidance,
          suggestedCorrection: i.suggestedCorrection,
          sourceReference: i.sourceReference,
          status: i.status,
          isBlocking: Boolean(i.isBlocking),
          boxId: i.boxId || null
        })),
        exceptionReason: exceptionReason || undefined,
        aiNotes: aiNotes.length > 0 ? aiNotes : ['Document analyzed cleanly without rigid mandatory blocks.'],
        seller: shipmentDetails.seller || 'Not specified',
        buyer: shipmentDetails.buyer || 'Not specified',
        lineItems: shipmentDetails.productDescription || 'Not specified',
        createdByUserId: authUser?.id || '',
        createdByUserName: authUser?.fullName || '',
        createdByRole: authUser?.role || ''
      };

      const res = await ApiService.submitCustomsClearance(
        shipmentDetails.shipmentNumber || '0412',
        [
          {
            field: 'gross_weight',
            reason: exceptionReason || 'Verified shipment documentation',
            savedAt: localDateTime,
            author: authUser?.fullName || 'Verified Broker / Shipper'
          }
        ],
        auditRecords,
        snapshotPayload
      );

      setSubmissionRef(res.submissionReference);
      setIsSubmitted(true);

      if (res.report && res.report.reportId) {
        addReport(res.report);
      } else {
        const nextId = getNextLocalReportId();
        const detectedIssues = issues
          .filter((i) => i.severity !== 'passed' || i.status !== 'open')
          .map((i) => `[${i.status === 'open' ? `UNRESOLVED ${i.severity.toUpperCase()}` : i.status.toUpperCase()}] ${i.displayName}: Invoice='${i.invoiceValue}' | Final='${i.enteredValue}'`);
        const newReport: ReportItem = {
          id: nextId,
          reportId: nextId,
          shipmentId: `#${shipmentDetails.shipmentNumber || '0412'}`,
          invoiceName: resolvedInvoiceName,
          generatedDateTime: localDateTime,
          route: `${origRoute} → ${destRoute}`,
          status: criticalCount > 0 ? 'Failed' : (warningsCount > 0 ? 'Needs Review' : 'Passed'),
          issuesCount: criticalCount + warningsCount,
          seller: shipmentDetails.seller || 'Not specified',
          buyer: shipmentDetails.buyer || 'Not specified',
          lineItems: shipmentDetails.productDescription || 'Not specified',
          readinessScore: readinessScore,
          criticalIssues: criticalCount,
          warnings: warningsCount,
          passedChecks: checksPassedCount,
          detectedIssues: detectedIssues.length > 0 ? detectedIssues : ['All validation checks cleared successfully.'],
          suggestedCorrections: aiNotes.length > 0 ? aiNotes : ['Document analyzed cleanly without rigid mandatory blocks.'],
          auditRecords: auditRecords,
          submissionReference: res.submissionReference,
          createdByUserId: authUser?.id || '',
          createdByUserName: authUser?.fullName || '',
          createdByRole: authUser?.role || ''
        };
        addReport(newReport);
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  const resetDemo = () => {
    setCurrentStep(1);
    setMaxReachedStep(1);
    setShipmentDetails(INITIAL_SHIPMENT_DETAILS);
    setDocuments(INITIAL_DOCUMENTS);
    setLastExtractedFields(null);
    setCustomInvoiceName('');
    setIsOriginManual(false);
    setIsDestinationManual(false);
    setAiNotes([]);
    setIssues([]);
    setAuditRecords([]);
    setSelectedIssueId('issue-1');
    setExceptionReason('');
    setIsNoteSaved(false);
    setIsSubmitted(false);
    setSubmissionRef(null);
    scrollToTop();
  };

  return (
    <ShipmentContext.Provider
      value={{
        currentStep,
        maxReachedStep,
        hasExtractedDocument,
        canAccessStep,
        setStep,
        activeNavTab,
        setActiveNavTab,

        authUser,
        loginUser,
        updateAuthUser,
        logoutUser,

        shipmentDetails,
        updateShipmentDetails,
        isOriginManual,
        isDestinationManual,
        setManualOriginCountry,
        setManualDestinationCountry,
        customInvoiceName,
        setCustomInvoiceName,
        aiNotes,

        documents,
        addDocument,
        removeDocument,

        issues,
        selectedIssue,
        selectedIssueId,
        setSelectedIssueId,
        filterSeverity,
        setFilterSeverity,

        acceptFix,
        editManually,
        ignoreIssue,

        exceptionReason,
        setExceptionReason,
        isNoteSaved,
        saveExceptionNote,

        auditRecords,
        readinessScore,
        criticalCount,
        warningsCount,
        ignoredCount,
        resolvedCount,
        checksPassedCount,

        reports,
        addReport,
        deleteReport,
        deleteReportsBulk,

        lastExtractedFields,

        isValidating,
        triggerRevalidation,

        isSubmitting,
        isSubmitted,
        submissionRef,
        submitForCustomsClearance,
        resetDemo
      }}
    >
      {children}
    </ShipmentContext.Provider>
  );
};

export const useShipment = () => {
  const context = useContext(ShipmentContext);
  if (!context) {
    throw new Error('useShipment must be used within a ShipmentProvider');
  }
  return context;
};
