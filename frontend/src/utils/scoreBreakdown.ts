import { ValidationIssue } from '../types';

export interface ScoreDeductionItem {
  id: string;
  field: string;
  severity: 'critical' | 'warning';
  status: 'open' | 'ignored' | 'needs_verification';
  points: number; // negative points deducted (e.g., -20, -6, -3)
  reason: string;
}

export interface ScoreBreakdown {
  baseScore: number;
  score: number;
  rawScore: number;
  clampedToFloor: boolean;
  openCriticalCount: number;
  openWarningCount: number;
  ignoredCount: number;
  resolvedCount: number;
  passedCount: number;
  criticalPenalty: number;
  warningPenalty: number;
  ignoredPenalty: number;
  totalDeductions: number;
  deductions: ScoreDeductionItem[];
  formulaText: string;
  summaryReason: string;
}

export function computeScoreBreakdown(issues: ValidationIssue[]): ScoreBreakdown {
  const baseScore = 100;

  if (!issues || issues.length === 0) {
    return {
      baseScore,
      score: 0,
      rawScore: 0,
      clampedToFloor: false,
      openCriticalCount: 0,
      openWarningCount: 0,
      ignoredCount: 0,
      resolvedCount: 0,
      passedCount: 0,
      criticalPenalty: 0,
      warningPenalty: 0,
      ignoredPenalty: 0,
      totalDeductions: 0,
      deductions: [],
      formulaText: 'No validation checks run yet',
      summaryReason: 'Upload and validate a document to calculate the readiness score.'
    };
  }

  const openCriticals = issues.filter((i) => i.severity === 'critical' && i.status === 'open');
  const openWarnings = issues.filter(
    (i) => i.severity === 'warning' && (i.status === 'open' || i.status === 'needs_verification')
  );
  const ignoredIssues = issues.filter((i) => i.status === 'ignored');
  const resolvedCount = issues.filter(
    (i) => i.status === 'corrected' || i.status === 'updated' || i.status === 'added'
  ).length;
  const passedCount = issues.filter(
    (i) => i.severity === 'passed' || i.status === 'corrected' || i.status === 'updated' || i.status === 'added'
  ).length;

  const criticalPenalty = openCriticals.length * 20;
  const warningPenalty = openWarnings.length * 6;
  const ignoredPenalty = ignoredIssues.length * 3;
  const totalDeductions = criticalPenalty + warningPenalty + ignoredPenalty;

  const rawScore = baseScore - totalDeductions;
  const clampedToFloor = rawScore < 10;
  const score = Math.max(10, Math.min(100, rawScore));

  const deductions: ScoreDeductionItem[] = [
    ...openCriticals.map((i) => ({
      id: i.id,
      field: i.displayName,
      severity: 'critical' as const,
      status: 'open' as const,
      points: -20,
      reason: i.invoiceValue && i.invoiceValue !== '—' ? `Missing / ${i.invoiceValue}` : i.title
    })),
    ...openWarnings.map((i) => ({
      id: i.id,
      field: i.displayName,
      severity: 'warning' as const,
      status: (i.status === 'needs_verification' ? 'needs_verification' : 'open') as 'needs_verification' | 'open',
      points: -6,
      reason:
        i.status === 'needs_verification'
          ? `AI HS applied (${i.enteredValue}) — Needs Manual Verification`
          : i.invoiceValue && i.invoiceValue !== '—'
          ? i.invoiceValue
          : i.title
    })),
    ...ignoredIssues.map((i) => ({
      id: i.id,
      field: i.displayName,
      severity: i.severity === 'critical' ? ('critical' as const) : ('warning' as const),
      status: 'ignored' as const,
      points: -3,
      reason: 'Ignored without entering value'
    }))
  ];

  const formulaParts: string[] = [];
  if (openCriticals.length > 0) {
    formulaParts.push(`${openCriticals.length} critical × 20 = −${criticalPenalty}`);
  }
  if (openWarnings.length > 0) {
    formulaParts.push(`${openWarnings.length} open warning${openWarnings.length > 1 ? 's' : ''} × 6 = −${warningPenalty}`);
  }
  if (ignoredIssues.length > 0) {
    formulaParts.push(`${ignoredIssues.length} ignored × 3 = −${ignoredPenalty}`);
  }

  const formulaText =
    totalDeductions === 0
      ? `100 base − 0 deductions = ${score} / 100`
      : `100 base − ${totalDeductions} pts (${formulaParts.join(' · ')}) = ${score} / 100${clampedToFloor ? ' (min floor 10)' : ''}`;

  const summaryReason =
    deductions.length === 0
      ? 'Perfect 100/100: all mandatory and optional checks passed or resolved.'
      : `Reduced by ${totalDeductions} pt${totalDeductions === 1 ? '' : 's'} due to: ${deductions
          .map((d) => `${d.field} (${d.points} pts)`)
          .join(', ')}.`;

  return {
    baseScore,
    score,
    rawScore,
    clampedToFloor,
    openCriticalCount: openCriticals.length,
    openWarningCount: openWarnings.length,
    ignoredCount: ignoredIssues.length,
    resolvedCount,
    passedCount,
    criticalPenalty,
    warningPenalty,
    ignoredPenalty,
    totalDeductions,
    deductions,
    formulaText,
    summaryReason
  };
}
