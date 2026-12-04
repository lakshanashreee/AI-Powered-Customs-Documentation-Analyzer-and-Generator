import React from 'react';

/**
 * Strips raw markdown symbols (###, **, *, `, ---) and renders clean, structured
 * typography for both the Copilot AI widget and the Help & Support chatbot.
 */
function stripInlineSymbols(text: string): string {
  return text
    .replace(/\*\*([^*]+)\*\*/g, '$1')
    .replace(/__([^_]+)__/g, '$1')
    .replace(/`([^`]+)`/g, '$1')
    .replace(/(^|\s)\*([^\s*][^*]*)\*(?=\s|$|[.,;:!?])/g, '$1$2')
    .replace(/\*\*/g, '')
    .replace(/`/g, '');
}

function renderInlineFormatted(text: string): React.ReactNode {
  // Split **bold** and `code` segments cleanly without showing literal symbols
  const tokenRegex = /(\*\*[^*]+\*\*|`[^`]+`)/g;
  const parts = text.split(tokenRegex);

  return parts.map((part, idx) => {
    if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
      return (
        <strong key={idx} className="font-semibold text-gray-900">
          {stripInlineSymbols(part.slice(2, -2))}
        </strong>
      );
    }
    if (part.startsWith('`') && part.endsWith('`') && part.length > 2) {
      return (
        <span key={idx} className="font-mono font-semibold text-amber-900 bg-amber-50 px-1 py-0.5 rounded">
          {stripInlineSymbols(part.slice(1, -1))}
        </span>
      );
    }
    return <React.Fragment key={idx}>{stripInlineSymbols(part)}</React.Fragment>;
  });
}

export const FormattedChatMessage: React.FC<{ text: string; isUser?: boolean }> = ({ text, isUser }) => {
  if (!text) return null;
  if (isUser) {
    return <div className="whitespace-pre-wrap">{text}</div>;
  }

  const lines = text.replace(/\r\n/g, '\n').split('\n');

  return (
    <div className="space-y-1.5 leading-relaxed">
      {lines.map((rawLine, idx) => {
        const trimmed = rawLine.trim();
        if (!trimmed) {
          return <div key={idx} className="h-1" />;
        }

        // Skip horizontal markdown rules like --- or ***
        if (/^[-*_]{3,}$/.test(trimmed)) {
          return <div key={idx} className="border-t border-gray-200/80 my-1" />;
        }

        // Strip markdown headings (### Title) -> clean bold section heading
        const headingMatch = trimmed.match(/^#{1,6}\s+(.+)$/);
        if (headingMatch) {
          return (
            <div key={idx} className="font-bold text-gray-950 text-[12px] pt-1">
              {renderInlineFormatted(headingMatch[1])}
            </div>
          );
        }

        // Clean bullet lines (- Item, * Item, + Item, • Item)
        const bulletMatch = trimmed.match(/^(?:[-*+•])\s+(.+)$/);
        if (bulletMatch) {
          return (
            <div key={idx} className="flex items-start gap-2 pl-1">
              <span className="w-1.5 h-1.5 rounded-full bg-cb-gold-dark mt-1.5 flex-shrink-0" />
              <div className="flex-1">{renderInlineFormatted(bulletMatch[1])}</div>
            </div>
          );
        }

        // Clean numbered lines (1. Item)
        const numMatch = trimmed.match(/^(\d+)\.\s+(.+)$/);
        if (numMatch) {
          return (
            <div key={idx} className="flex items-start gap-1.5 pl-0.5">
              <span className="font-bold text-cb-brown flex-shrink-0">{numMatch[1]}.</span>
              <div className="flex-1">{renderInlineFormatted(numMatch[2])}</div>
            </div>
          );
        }

        // Key: Value single line highlight
        const kvMatch = trimmed.match(/^([A-Za-z][A-Za-z0-9\s/&()-]{1,32}):\s+(.+)$/);
        if (kvMatch) {
          return (
            <div key={idx}>
              <span className="font-semibold text-gray-900">{stripInlineSymbols(kvMatch[1])}: </span>
              <span>{renderInlineFormatted(kvMatch[2])}</span>
            </div>
          );
        }

        return <div key={idx}>{renderInlineFormatted(trimmed)}</div>;
      })}
    </div>
  );
};
