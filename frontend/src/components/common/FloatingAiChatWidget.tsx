import React, { useState, useRef, useEffect } from 'react';
import {
  Sparkles,
  X,
  Send,
  Bot,
  RotateCcw
} from 'lucide-react';
import { useShipment } from '../../context/ShipmentContext';
import { ApiService } from '../../services/api';
import { FormattedChatMessage } from '../../utils/formatChatMessage';
import { computeScoreBreakdown } from '../../utils/scoreBreakdown';

interface ChatMessage {
  id: string;
  sender: 'assistant' | 'user';
  text: string;
  timestamp: string;
}

export const FloatingAiChatWidget: React.FC = () => {
  const {
    shipmentDetails,
    issues,
    criticalCount,
    warningsCount,
    readinessScore,
    currentStep,
    lastExtractedFields,
    documents,
    reports,
    auditRecords,
    customInvoiceName,
    activeNavTab,
    authUser
  } = useShipment();

  const isAdmin =
    String(authUser?.id || '').toLowerCase() === 'user-2' ||
    String(authUser?.role || '').toLowerCase().includes('admin');

  const [isOpen, setIsOpen] = useState(false);
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: 'welcome',
      sender: 'assistant',
      text: 'Hello! I am your CrossBorder AI Copilot. Ask me anything about the dashboard, saved reports, score breakdowns, uploaded invoices, customs compliance, or general out-of-box questions.',
      timestamp: 'Just now'
    }
  ]);
  const [inputText, setInputText] = useState('');
  const [isTyping, setIsTyping] = useState(false);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  useEffect(() => {
    if (isOpen) {
      scrollToBottom();
    }
  }, [messages, isOpen]);

  // Construct complete real-time shipment + OCR extracted fields + live reports context
  const buildCurrentContext = () => {
    const fixedIssues = issues
      .filter((i) => i.status === 'corrected' || i.status === 'updated' || i.status === 'added')
      .map((i) => `${i.displayName}: '${i.enteredValue}' (${i.status})`)
      .join('; ');

    const ignoredIssues = issues
      .filter((i) => i.status === 'ignored')
      .map((i) => i.displayName)
      .join('; ');

    const openIssues = issues
      .filter((i) => i.status === 'open' && i.severity !== 'passed')
      .map((i) => `${i.displayName} (${i.severity}): ${i.description}`)
      .join('; ');

    const extractedEntries = lastExtractedFields?.allFields
      ? Object.entries(lastExtractedFields.allFields)
        .slice(0, 25)
        .map(([k, v]) => `${k}=${v}`)
        .join(', ')
      : 'None uploaded yet';

    const docNames = documents.map((d) => d.fileName).join(', ') || 'None';
    const scoreBreakdown = computeScoreBreakdown(issues);
    const reportsSummary = reports.length > 0
      ? reports.slice(0, 10).map((r) => `${r.reportId} (${r.invoiceName}, ${r.generatedDateTime}, ${r.status}, ${r.readinessScore}/100, Warn=${r.warnings})`).join(' | ')
      : 'None saved yet';

    return [
      `Current View: ${activeNavTab} (Active Step: ${currentStep})`,
      `Shipment #${shipmentDetails.shipmentNumber}`,
      `Stored Invoice Name: ${customInvoiceName || documents[0]?.fileName || 'None'}`,
      `Invoice Number: ${shipmentDetails.invoiceNumber || 'Not listed'}`,
      `Seller / Exporter: ${shipmentDetails.seller || 'Not listed in document'}`,
      `Buyer / Consignee: ${shipmentDetails.buyer || 'Not listed in document'}`,
      `Cargo: "${shipmentDetails.productDescription || 'Not listed'}"`,
      `Quantity: ${shipmentDetails.quantity || 0}`,
      `Declared Value: ${shipmentDetails.declaredValue || 0} ${shipmentDetails.currency || 'Unspecified'}`,
      `Weight: ${shipmentDetails.totalWeight || 0} kg`,
      `Corridor: ${shipmentDetails.originCountry || 'Unspecified'} -> ${shipmentDetails.destinationCountry || 'Unspecified'}`,
      `Products: ${lastExtractedFields?.items?.map((p: any, i: number) => `Product ${p.productIndex ?? i + 1}: ${p.description} (${p.totalPrice} ${p.currency || shipmentDetails.currency || ''})`).join('; ') || 'None'}`,
      `Readiness Score: ${readinessScore}/100 (${scoreBreakdown.formulaText}) [Critical=${criticalCount}, OpenWarnings=${warningsCount}]`,
      `Score Deductions: ${scoreBreakdown.deductions.map((d) => `${d.field} (${d.points} pts: ${d.reason})`).join('; ') || 'None'}`,
      `Fixed in Active Session: ${fixedIssues || 'None'}`,
      `Ignored in Active Session: ${ignoredIssues || 'None'}`,
      `Open Discrepancies: ${openIssues || 'None'}`,
      `Audit Trail Records: ${auditRecords.map((a) => `${a.field} [${a.status}] -> ${a.corrected}`).join('; ') || 'None'}`,
      `Uploaded Documents: ${docNames}`,
      `Extracted OCR Fields: ${extractedEntries}`,
      `Live Reports List (${reports.length}): ${reportsSummary}`
    ].join('; ');
  };

  const handleSendMessage = async (textOverride?: string) => {
    const text = (textOverride || inputText).trim();
    if (!text || isTyping) return;

    const userMsg: ChatMessage = {
      id: `usr-${Date.now()}`,
      sender: 'user',
      text,
      timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
    };

    setMessages((prev) => [...prev, userMsg]);
    setInputText('');
    setIsTyping(true);

    try {
      const context = buildCurrentContext();
      const history = messages
        .filter((m) => m.id !== 'welcome')
        .slice(-6)
        .map((m) => ({ sender: m.sender, content: m.text }));
      const res = await ApiService.askAiAssistant(text, context, history, 'copilot');
      const assistantMsg: ChatMessage = {
        id: `asst-${Date.now()}`,
        sender: 'assistant',
        text: res.response || 'No response generated by AI service.',
        timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
      };
      setMessages((prev) => [...prev, assistantMsg]);
    } catch {
      const fallbackMsg: ChatMessage = {
        id: `asst-err-${Date.now()}`,
        sender: 'assistant',
        text: 'Customs AI analysis: CrossBorder Ready monitors statutory tariff requirements, value consistency, and SOLAS weights. You can inspect and resolve flagged items in Step 3 (Review & Fix Workbench).',
        timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
      };
      setMessages((prev) => [...prev, fallbackMsg]);
    } finally {
      setIsTyping(false);
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      handleSendMessage();
    }
  };

  const handleClear = () => {
    setMessages([
      {
        id: `welcome-${Date.now()}`,
        sender: 'assistant',
        text: 'Chat cleared. Ask me any question about your customs invoice, tariff classification, or compliance checks.',
        timestamp: 'Just now'
      }
    ]);
  };

  const quickPrompts = isAdmin
    ? [
        'List all saved reports with submitter and status',
        'Which reports were deleted by users?',
        'What are the issues in the recent report?'
      ]
    : [
        'What issues are in my current invoice?',
        'Why is my readiness score at its value?',
        'List all saved reports and their scores',
        'What are the issues in the recent report?'
      ];

  return (
    <div className="fixed bottom-6 right-6 z-50 font-sans">
      {/* Floating Toggle Button */}
      {!isOpen && (
        <button
          onClick={() => setIsOpen(true)}
          className="group flex items-center gap-2.5 px-4 py-3 rounded-full bg-cb-brown text-white shadow-2xl hover:bg-cb-brown-dark transition-all duration-300 hover:scale-105 border-2 border-cb-gold"
          aria-label="Open AI Customs Copilot"
        >
          <div className="relative">
            <Bot className="w-5 h-5 text-cb-gold animate-pulse" />
            <span className="absolute -top-1 -right-1 w-2.5 h-2.5 bg-emerald-400 rounded-full border-2 border-cb-brown" />
          </div>
          <span className="text-xs font-bold tracking-wide">AI Customs Copilot</span>
          <span className="px-1.5 py-0.5 rounded-full text-[10px] font-extrabold bg-cb-gold text-cb-brown">
            Qwen
          </span>
        </button>
      )}

      {/* Floating Chat Modal */}
      {isOpen && (
        <div className="w-[380px] sm:w-[420px] h-[550px] max-h-[85vh] bg-white rounded-3xl shadow-2xl border border-gray-200 flex flex-col overflow-hidden animate-in fade-in slide-in-from-bottom-5 duration-200">
          {/* Header */}
          <div className="px-5 py-4 bg-gradient-to-r from-cb-brown to-cb-brown-dark text-white flex items-center justify-between border-b border-cb-gold/30">
            <div className="flex items-center gap-3">
              <div className="w-9 h-9 rounded-2xl bg-amber-500/20 border border-cb-gold/40 flex items-center justify-center">
                <Sparkles className="w-5 h-5 text-cb-gold" />
              </div>
              <div>
                <div className="flex items-center gap-2">
                  <h3 className="text-sm font-bold tracking-tight">AI Customs Copilot</h3>
                  <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-amber-400/20 text-amber-200 border border-amber-400/30">
                    Qwen 2.5
                  </span>
                </div>
                <p className="text-[11px] text-amber-200/80">Autonomous Customs Reasoner</p>
              </div>
            </div>

            <div className="flex items-center gap-1">
              <button
                onClick={handleClear}
                title="Clear chat history"
                className="p-1.5 rounded-xl hover:bg-white/10 text-white/80 hover:text-white transition-colors"
              >
                <RotateCcw className="w-4 h-4" />
              </button>
              <button
                onClick={() => setIsOpen(false)}
                title="Minimize assistant"
                className="p-1.5 rounded-xl hover:bg-white/10 text-white/80 hover:text-white transition-colors"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
          </div>

          {/* Admin Oversight Banner */}
          {isAdmin && (
            <div className="px-4 py-2 bg-amber-50/90 border-b border-amber-200/70 flex items-center justify-between text-[11px]">
              <div className="flex items-center gap-1.5 truncate max-w-[240px]">
                <span className="font-bold text-amber-900">Admin Vault:</span>
                <span className="text-amber-800 truncate">{reports.length} report(s)</span>
              </div>
              <div className="flex items-center gap-1 flex-shrink-0">
                <span className="px-1.5 py-0.5 rounded font-bold bg-emerald-100 text-emerald-800 text-[10px]">
                  {reports.filter((r) => !r.isDeletedByUser).length} Active
                </span>
                <span className="px-1.5 py-0.5 rounded font-bold bg-rose-100 text-rose-800 text-[10px]">
                  {reports.filter((r) => r.isDeletedByUser).length} Deleted
                </span>
              </div>
            </div>
          )}

          {/* Messages Scroll Area */}
          <div className="flex-1 overflow-y-auto p-4 space-y-3.5 bg-gray-50/40 text-xs">
            {messages.map((m) => (
              <div
                key={m.id}
                className={`flex gap-2.5 ${m.sender === 'user' ? 'justify-end' : 'justify-start'}`}
              >
                {m.sender === 'assistant' && (
                  <div className="w-7 h-7 rounded-full bg-amber-100 border border-amber-300 flex items-center justify-center text-amber-900 flex-shrink-0 mt-0.5">
                    <Bot className="w-4 h-4 text-cb-brown" />
                  </div>
                )}
                <div
                  className={`max-w-[80%] rounded-2xl px-3.5 py-2.5 shadow-xs leading-relaxed ${m.sender === 'user'
                    ? 'bg-cb-brown text-white rounded-br-xs'
                    : 'bg-white text-gray-800 border border-gray-200/90 rounded-bl-xs'
                    }`}
                >
                  <FormattedChatMessage text={m.text} isUser={m.sender === 'user'} />
                  <div
                    className={`text-[9px] mt-1 text-right ${m.sender === 'user' ? 'text-amber-200/70' : 'text-gray-400'
                      }`}
                  >
                    {m.timestamp}
                  </div>
                </div>
              </div>
            ))}

            {isTyping && (
              <div className="flex gap-2.5 items-center text-xs text-gray-500">
                <div className="w-7 h-7 rounded-full bg-amber-100 border border-amber-300 flex items-center justify-center flex-shrink-0">
                  <Bot className="w-4 h-4 text-cb-brown" />
                </div>
                <div className="bg-white border border-gray-200 rounded-2xl px-3.5 py-2 flex items-center gap-1.5">
                  <span className="w-1.5 h-1.5 bg-cb-gold rounded-full animate-bounce [animation-delay:-0.3s]" />
                  <span className="w-1.5 h-1.5 bg-cb-gold rounded-full animate-bounce [animation-delay:-0.15s]" />
                  <span className="w-1.5 h-1.5 bg-cb-gold rounded-full animate-bounce" />
                  <span className="text-[10px] text-gray-400 ml-1 font-medium">Qwen analyzing...</span>
                </div>
              </div>
            )}
            <div ref={messagesEndRef} />
          </div>

          {/* Quick Prompts Chips */}
          <div className="px-3 py-2 bg-white border-t border-gray-100 flex items-center gap-1.5 overflow-x-auto no-scrollbar">
            {quickPrompts.map((q, idx) => (
              <button
                key={idx}
                type="button"
                onClick={() => handleSendMessage(q)}
                className="flex-shrink-0 px-2.5 py-1 rounded-full bg-gray-100 hover:bg-amber-50 hover:border-amber-300 border border-gray-200 text-gray-700 hover:text-amber-900 text-[10px] font-medium transition-colors"
              >
                {q}
              </button>
            ))}
          </div>

          {/* Input Footer */}
          <div className="p-3 bg-white border-t border-gray-200">
            <div className="flex items-center gap-2">
              <input
                type="text"
                value={inputText}
                onChange={(e) => setInputText(e.target.value)}
                onKeyDown={handleKeyDown}
                placeholder="Ask customs compliance question..."
                className="flex-1 px-3.5 py-2 text-xs rounded-xl border border-gray-200 focus:border-cb-gold focus:ring-1 focus:ring-cb-gold outline-none"
              />
              <button
                type="button"
                onClick={() => handleSendMessage()}
                disabled={!inputText.trim() || isTyping}
                className="p-2 rounded-xl bg-cb-brown text-white hover:bg-cb-brown-dark disabled:opacity-40 transition-colors shadow-xs"
                aria-label="Send message"
              >
                <Send className="w-4 h-4 text-cb-gold" />
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
