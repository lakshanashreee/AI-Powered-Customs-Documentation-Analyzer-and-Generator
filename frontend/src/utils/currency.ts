const CURRENCY_SYMBOLS: Record<string, string> = {
  INR: '₹',
  GBP: '£',
  EUR: '€',
  JPY: '¥',
  CNY: '¥',
  USD: '$',
  CAD: 'CA$',
  AUD: 'A$',
  SGD: 'S$'
};

export function getCurrencySymbol(currency?: string): string {
  const c = (currency || '').trim().toUpperCase();
  return CURRENCY_SYMBOLS[c] || '';
}

export function formatMoney(amount: number | string | undefined | null, currency?: string): string {
  const num = typeof amount === 'number' ? amount : parseFloat(String(amount ?? 0));
  if (isNaN(num)) return '0';
  const c = (currency || '').trim().toUpperCase();
  const sym = getCurrencySymbol(c);
  const formatted = Number.isInteger(num)
    ? num.toLocaleString()
    : num.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });

  if (!c) return formatted;
  return `${sym}${formatted} ${c}`;
}
