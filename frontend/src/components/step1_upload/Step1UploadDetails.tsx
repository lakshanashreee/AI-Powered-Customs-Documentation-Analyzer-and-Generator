import React, { useRef, useState } from 'react';
import {
  Upload,
  FileText,
  Image as ImageIcon,
  CheckCircle2,
  Trash2,
  Sparkles,
  ArrowRight,
  FileSpreadsheet,
  Camera,
  Layers,
  Building,
  UserCheck,
  Scale,
  DollarSign,
  Globe2,
  Tag,
  Loader2,
  Search,
  Table as TableIcon,
  Pencil
} from 'lucide-react';
import { useShipment } from '../../context/ShipmentContext';
import { ExtractedCustomsField } from '../../types';
import { formatMoney } from '../../utils/currency';

export const Step1UploadDetails: React.FC = () => {
  const {
    shipmentDetails,
    documents,
    addDocument,
    removeDocument,
    setStep,
    lastExtractedFields,
    isOriginManual,
    isDestinationManual,
    setManualOriginCountry,
    setManualDestinationCountry,
    customInvoiceName,
    setCustomInvoiceName
  } = useShipment();

  const [editingOrigin, setEditingOrigin] = useState(false);
  const [editingDest, setEditingDest] = useState(false);
  const [editingInvoiceName, setEditingInvoiceName] = useState(false);

  const fileInputRef = useRef<HTMLInputElement>(null);
  const [isDragging, setIsDragging] = useState(false);
  const [activeTab, setActiveTab] = useState<'summary' | 'all_fields' | 'spreadsheet'>('summary');
  const [categoryFilter, setCategoryFilter] = useState<string>('All');
  const [searchQuery, setSearchQuery] = useState<string>('');

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files[0]) {
      addDocument(e.target.files[0]);
    }
  };

  const handleLoadSampleCsv = () => {
    const sampleCsvContent = `InvoiceNumber,InvoiceDate,SellerName,SellerAddress,BuyerName,BuyerAddress,ItemDescription,HsCode,Quantity,UnitPrice,TotalAmount,Currency,GrossWeightKg,NetWeightKg,OriginCountry,DestinationCountry
INV-2026-8841,2026-04-12,Apex Industrial Supplies Ltd.,74 Industrial Zone New Delhi 110020 India,TransGlobal Logistics Inc.,500 Gateway Blvd Dallas TX 75261 USA,Industrial Carbon Steel Ball Bearings,8482.10,500,12.50,6250.00,USD,145.00,132.50,India,USA`;
    const sampleFile = new File([sampleCsvContent], 'commercial_invoice_sample.csv', { type: 'text/csv' });
    addDocument(sampleFile);
  };

  const handleLoadB2BDatasetSample = () => {
    const b2bCsvContent = `business_code,cust_number,name_customer,clear_date,buisness_year,doc_id,posting_date,document_create_date,due_in_date,invoice_currency,document type,total_open_amount,cust_payment_terms,invoice_id,item_description,gross_weight_kg
U001,0200769623,WAL-MAR corp,2020-02-11 00:00:00,2020.0,1930438491.0,2020-01-26,2020-01-25,2020-02-10,USD,RV,54273.28,NAH4,1930438491.0,Commercial Retail Packaged Goods,385.5
U001,0200980828,BEN E Enterprise,2019-08-08 00:00:00,2019.0,1929646410.0,2019-07-22,2019-07-22,2019-08-11,USD,RV,79656.60,NAD1,1929646410.0,Industrial Food Preparation Equipment,640.0
CA02,0140105686,SYSC Logistics LLC,,2020.0,2960623488.0,2020-03-30,2020-03-30,2020-04-10,CAD,RV,3299.70,CA10,2960623488.0,Bulk Foodservice Consumables,120.0`;
    const b2bFile = new File([b2bCsvContent], 'dataset_b2b_invoices.csv', { type: 'text/csv' });
    addDocument(b2bFile);
  };

  const handleDragOver = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(true);
  };

  const handleDragLeave = () => {
    setIsDragging(false);
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      addDocument(e.dataTransfer.files[0]);
    }
  };

  const activeDoc = documents[0];
  const isProcessing = activeDoc?.status === 'processing';
  const hasExtracted = activeDoc?.status === 'extracted';

  // Dynamic schema-less fields
  const structuredFields: ExtractedCustomsField[] = lastExtractedFields?.structuredFields || [];
  const tabularRows: Array<Record<string, string>> = lastExtractedFields?.tabularRows || [];

  // Filter structured fields by category and search
  const filteredFields = structuredFields.filter((f) => {
    const matchesCat = categoryFilter === 'All' || f.category === categoryFilter;
    const matchesSearch =
      searchQuery === '' ||
      f.normalizedLabel.toLowerCase().includes(searchQuery.toLowerCase()) ||
      f.key.toLowerCase().includes(searchQuery.toLowerCase()) ||
      f.value.toLowerCase().includes(searchQuery.toLowerCase());
    return matchesCat && matchesSearch;
  });

  const categories = ['All', 'Products', 'Compliance', 'Financial', 'Logistics', 'Parties', 'Identification', 'Custom'];

  const getCategoryBadgeClass = (cat: string) => {
    switch (cat) {
      case 'Products':
        return 'bg-indigo-50 text-indigo-700 border-indigo-200';
      case 'Compliance':
        return 'bg-purple-50 text-purple-700 border-purple-200';
      case 'Financial':
        return 'bg-emerald-50 text-emerald-700 border-emerald-200';
      case 'Logistics':
        return 'bg-blue-50 text-blue-700 border-blue-200';
      case 'Parties':
        return 'bg-amber-50 text-amber-800 border-amber-200';
      case 'Identification':
        return 'bg-gray-100 text-gray-800 border-gray-300';
      default:
        return 'bg-gray-50 text-gray-600 border-gray-200';
    }
  };

  return (
    <div className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-6">
      {/* Page Title & Vision Header */}
      <div className="bg-white rounded-3xl p-6 sm:p-7 border border-gray-200/90 shadow-card flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div className="flex items-center gap-4">
          <div className="w-12 h-12 rounded-2xl bg-amber-50 border border-amber-200 flex items-center justify-center text-amber-700 shadow-xs flex-shrink-0">
            <Sparkles className="w-6 h-6 text-cb-gold-dark" />
          </div>

          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-2xl font-extrabold text-gray-950 tracking-tight">
                AI Customs Invoice Analyzer
              </h1>
              <span className="px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-amber-100 text-amber-900 border border-amber-300">
                PaddleOCR v4 + Qwen Engine
              </span>
            </div>
            <p className="text-gray-500 mt-0.5 text-xs sm:text-sm">
              Upload any unstructured, unformatted, handwritten, or multi-column commercial invoice. Every field is extracted dynamically without rigid mandatory templates.
            </p>
          </div>
        </div>

        {/* Quick Format Badges */}
        <div className="flex flex-wrap items-center gap-2 text-xs text-gray-500">
          <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-gray-50 border border-gray-200 font-medium">
            <Camera className="w-3.5 h-3.5 text-gray-600" />
            Photos & Scans
          </span>
          <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-gray-50 border border-gray-200 font-medium">
            <FileText className="w-3.5 h-3.5 text-gray-600" />
            Handwritten & PDF
          </span>
          <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-gray-50 border border-gray-200 font-medium">
            <FileSpreadsheet className="w-3.5 h-3.5 text-gray-600" />
            CSV & Excel
          </span>
        </div>
      </div>

      {/* Main Single-Focused Upload Card */}
      <div className="bg-white rounded-3xl p-6 sm:p-8 border border-gray-200/90 shadow-card space-y-6">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-bold text-gray-900 mb-1 flex items-center gap-2">
              <span>Upload Commercial Document</span>
            </h2>
            <p className="text-xs text-gray-500">
              Supports photos taken with mobile, handwritten notes, PDFs, or 20+ column spreadsheets. No manual data entry required.
            </p>
          </div>

          {/* Sample Load Buttons */}
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={handleLoadSampleCsv}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-amber-200 bg-amber-50 hover:bg-amber-100 text-amber-900 text-xs font-semibold shadow-xs transition-colors"
            >
              <FileSpreadsheet className="w-3.5 h-3.5 text-cb-gold-dark" />
              <span>Sample Invoice (CSV)</span>
            </button>
            <button
              type="button"
              onClick={handleLoadB2BDatasetSample}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-blue-200 bg-blue-50 hover:bg-blue-100 text-blue-900 text-xs font-semibold shadow-xs transition-colors"
            >
              <TableIcon className="w-3.5 h-3.5 text-blue-700" />
              <span>B2B Multi-Column Dataset</span>
            </button>
          </div>
        </div>

        {/* Drag and Drop Zone */}
        <div
          onDragOver={handleDragOver}
          onDragLeave={handleDragLeave}
          onDrop={handleDrop}
          onClick={() => fileInputRef.current?.click()}
          className={`border-2 border-dashed rounded-3xl p-8 sm:p-10 text-center cursor-pointer transition-all duration-200 flex flex-col items-center justify-center relative overflow-hidden ${
            isDragging
              ? 'border-cb-gold bg-amber-50/70 scale-[0.99]'
              : 'border-gray-300 hover:border-cb-gold/80 hover:bg-amber-50/20'
          }`}
        >
          <input
            ref={fileInputRef}
            type="file"
            className="hidden"
            accept="*/*"
            onChange={handleFileChange}
          />

          <div className="w-16 h-16 rounded-2xl bg-amber-50 border border-amber-200 flex items-center justify-center text-gray-800 mb-3 shadow-inner">
            <Upload className="w-8 h-8 text-cb-brown" />
          </div>

          <h3 className="text-sm font-bold text-gray-900">
            Drag & drop your commercial invoice here
          </h3>
          <p className="text-xs text-gray-500 mt-1 max-w-md">
            Works with photos of handwritten invoices, screenshots, PDFs, bills of lading, CSVs, or unformatted text files
          </p>

          <button
            type="button"
            className="mt-4 px-5 py-2 rounded-xl bg-cb-gold hover:bg-cb-gold-hover text-cb-brown font-extrabold text-xs shadow-sm transition-all"
            onClick={(e) => {
              e.stopPropagation();
              fileInputRef.current?.click();
            }}
          >
            Browse Files
          </button>
        </div>

        {/* Uploaded Documents List */}
        {documents.length > 0 && (
          <div className="space-y-3 pt-2">
            <h3 className="text-xs font-bold text-gray-500 uppercase tracking-wider">
              Uploaded Document
            </h3>
            <div className="space-y-2">
              {documents.map((doc) => (
                <div
                  key={doc.id}
                  className="flex items-center justify-between p-3.5 rounded-2xl border border-gray-200 bg-gray-50/60 text-xs"
                >
                  <div className="flex items-center space-x-3">
                    <div className="w-9 h-9 rounded-xl bg-amber-100 flex items-center justify-center text-cb-brown">
                      {doc.fileName.endsWith('.pdf') ? (
                        <FileText className="w-5 h-5 text-red-600" />
                      ) : doc.fileName.endsWith('.csv') || doc.fileName.endsWith('.tsv') ? (
                        <FileSpreadsheet className="w-5 h-5 text-emerald-600" />
                      ) : (
                        <ImageIcon className="w-5 h-5 text-blue-600" />
                      )}
                    </div>
                    <div>
                      <span className="font-bold text-gray-900 block">
                        {doc.fileName}
                      </span>
                      <span className="text-[11px] text-gray-500">
                        {doc.fileSize} · {doc.uploadedAt}
                      </span>
                    </div>
                  </div>

                  <div className="flex items-center space-x-3">
                    {doc.status === 'processing' ? (
                      <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-bold bg-amber-100 text-amber-900 animate-pulse">
                        <Loader2 className="w-3.5 h-3.5 animate-spin text-amber-700" />
                        Extracting with PaddleOCR...
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-bold bg-emerald-50 text-emerald-700 border border-emerald-200">
                        <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
                        Extracted by PaddleOCR
                      </span>
                    )}

                    <button
                      onClick={() => removeDocument(doc.id)}
                      className="text-gray-400 hover:text-red-600 p-1.5 rounded-lg hover:bg-red-50 transition-colors"
                      title="Remove file"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Live Extracted Customs Manifest Details Card */}
        <div className="pt-2">
          {isProcessing ? (
            <div className="p-8 rounded-3xl bg-amber-50/60 border border-amber-200 text-center space-y-3 animate-pulse">
              <Loader2 className="w-8 h-8 text-amber-700 animate-spin mx-auto" />
              <h4 className="text-sm font-bold text-gray-950">
                PaddleOCR & Qwen Model Extracting Invoice Data...
              </h4>
              <p className="text-xs text-gray-500 max-w-md mx-auto">
                Transcribing document text, reading all custom columns, identifying quantities, declared values, and trade entities.
              </p>
            </div>
          ) : hasExtracted ? (
            <div className="bg-gradient-to-br from-[#FCFBF8] to-amber-50/30 rounded-3xl p-6 sm:p-7 border border-amber-200/90 shadow-sm space-y-5">
              {/* Header with Tab Switcher */}
              <div className="flex flex-col md:flex-row md:items-center justify-between gap-3 pb-4 border-b border-gray-200/80">
                <div className="flex items-center gap-2.5">
                  <div className="w-7 h-7 rounded-xl bg-amber-100 text-amber-900 flex items-center justify-center">
                    <Sparkles className="w-4 h-4 text-cb-gold-dark" />
                  </div>
                  <div>
                    <h3 className="text-sm font-extrabold text-gray-950 flex items-center gap-2">
                      <span>Live Extracted Customs Manifest</span>
                      <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-amber-100 text-amber-900 border border-amber-300">
                        {structuredFields.length > 0 ? `${structuredFields.length} Fields Detected` : 'Manifest Ready'}
                      </span>
                    </h3>
                    <p className="text-[11px] text-gray-500">
                      Extracted from {activeDoc?.fileName} via dynamic schema-less PaddleOCR engine
                    </p>
                  </div>
                </div>

                {/* View Mode Switcher Tabs */}
                <div className="flex items-center bg-gray-100/80 p-1 rounded-xl text-xs font-semibold">
                  <button
                    type="button"
                    onClick={() => setActiveTab('summary')}
                    className={`px-3 py-1.5 rounded-lg transition-all ${
                      activeTab === 'summary'
                        ? 'bg-white text-gray-950 shadow-xs'
                        : 'text-gray-600 hover:text-gray-950'
                    }`}
                  >
                    Customs Summary
                  </button>
                  <button
                    type="button"
                    onClick={() => setActiveTab('all_fields')}
                    className={`px-3 py-1.5 rounded-lg transition-all flex items-center gap-1.5 ${
                      activeTab === 'all_fields'
                        ? 'bg-white text-gray-950 shadow-xs'
                        : 'text-gray-600 hover:text-gray-950'
                    }`}
                  >
                    <span>All Extracted Fields</span>
                    <span className="text-[10px] px-1.5 py-0.2 rounded-full bg-amber-100 text-amber-900 font-bold">
                      {structuredFields.length}
                    </span>
                  </button>
                  {tabularRows.length > 0 && (
                    <button
                      type="button"
                      onClick={() => setActiveTab('spreadsheet')}
                      className={`px-3 py-1.5 rounded-lg transition-all flex items-center gap-1.5 ${
                        activeTab === 'spreadsheet'
                          ? 'bg-white text-gray-950 shadow-xs'
                          : 'text-gray-600 hover:text-gray-950'
                      }`}
                    >
                      <TableIcon className="w-3.5 h-3.5 text-blue-600" />
                      <span>Sheet Data ({tabularRows.length} rows)</span>
                    </button>
                  )}
                </div>
              </div>

              {/* TAB 1: Core Customs Summary Cards */}
              {activeTab === 'summary' && (
                <div className="space-y-4">
                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4 text-xs">
                    {/* 1. Commercial Invoice # & Optional Stored Invoice Name */}
                    <div className="bg-white p-4 rounded-2xl border border-gray-200 shadow-xs space-y-1.5">
                      <span className="text-[10px] uppercase font-bold text-gray-400 flex items-center gap-1">
                        <Tag className="w-3 h-3 text-gray-400" />
                        Invoice / Document Number
                      </span>
                      <span className="text-sm font-extrabold text-gray-950 block">
                        {shipmentDetails.invoiceNumber || (
                          <span className="text-gray-400 font-medium italic text-xs">Not listed</span>
                        )}
                      </span>
                      <span className="text-[11px] text-gray-500 block">
                        Date: {lastExtractedFields?.invoiceDate || 'Not listed'}
                      </span>
                      <div className="pt-1 border-t border-gray-100">
                        <div className="flex items-center justify-between gap-1">
                          <span className="text-[10px] font-semibold text-gray-500">
                            Rename Invoice Name:
                          </span>
                          <button
                            type="button"
                            onClick={() => setEditingInvoiceName(!editingInvoiceName)}
                            className="text-[10px] font-semibold text-cb-brown hover:underline flex items-center gap-0.5"
                          >
                            <Pencil className="w-2.5 h-2.5" />
                            {editingInvoiceName ? 'Done' : 'Rename (Optional)'}
                          </button>
                        </div>
                        {editingInvoiceName ? (
                          <input
                            type="text"
                            value={customInvoiceName}
                            onChange={(e) => setCustomInvoiceName(e.target.value)}
                            placeholder="Optional — enter custom name for reports"
                            className="mt-1 w-full px-2.5 py-1.5 rounded-lg border border-gray-200 focus:border-cb-gold outline-none text-[11px] text-gray-800 bg-gray-50/60"
                          />
                        ) : (
                          <span className="text-[11px] font-semibold text-gray-700 block mt-0.5 truncate" title={customInvoiceName || activeDoc?.fileName}>
                            {customInvoiceName || activeDoc?.fileName || 'Default filename'}
                          </span>
                        )}
                      </div>
                    </div>

                    {/* 2. Exporter / Seller + Optional Manual Source/Origin */}
                    <div className="bg-white p-4 rounded-2xl border border-gray-200 shadow-xs space-y-1.5">
                      <div className="flex items-center justify-between">
                        <span className="text-[10px] uppercase font-bold text-gray-400 flex items-center gap-1">
                          <Building className="w-3 h-3 text-gray-400" />
                          Exporter / Seller
                        </span>
                        {isOriginManual && (
                          <span className="text-[9px] font-bold px-1.5 py-0.5 rounded bg-emerald-50 text-emerald-700 border border-emerald-200">
                            Manual
                          </span>
                        )}
                      </div>
                      <span className="text-sm font-extrabold text-gray-950 block truncate">
                        {shipmentDetails.seller || (
                          <span className="text-gray-500 font-medium italic text-xs">
                            Not in document (Optional)
                          </span>
                        )}
                      </span>
                      {lastExtractedFields?.sellerAddress && (
                        <span className="text-[11px] text-gray-500 block truncate" title={lastExtractedFields.sellerAddress}>
                          {lastExtractedFields.sellerAddress}
                        </span>
                      )}
                      <div className="pt-1 border-t border-gray-100">
                        <div className="flex items-center justify-between gap-1">
                          <span className="text-[10px] font-semibold text-gray-500">
                            Source / Origin:
                          </span>
                          <button
                            type="button"
                            onClick={() => setEditingOrigin(!editingOrigin)}
                            className="text-[10px] font-semibold text-cb-brown hover:underline flex items-center gap-0.5"
                          >
                            <Pencil className="w-2.5 h-2.5" />
                            {editingOrigin ? 'Done' : (shipmentDetails.originCountry ? 'Edit' : 'Add (Optional)')}
                          </button>
                        </div>
                        {editingOrigin || !shipmentDetails.originCountry ? (
                          <input
                            type="text"
                            value={shipmentDetails.originCountry}
                            onChange={(e) => setManualOriginCountry(e.target.value)}
                            placeholder="Optional — enter source place if known"
                            className="mt-1 w-full px-2.5 py-1.5 rounded-lg border border-gray-200 focus:border-cb-gold outline-none text-[11px] text-gray-800 bg-gray-50/60"
                          />
                        ) : (
                          <span className="text-[11px] font-bold text-gray-800 block mt-0.5">
                            {shipmentDetails.originCountry}{' '}
                            {isOriginManual && <span className="text-[10px] font-semibold text-emerald-700">(Manual)</span>}
                          </span>
                        )}
                      </div>
                    </div>

                    {/* 3. Consignee / Buyer + Optional Manual Destination */}
                    <div className="bg-white p-4 rounded-2xl border border-gray-200 shadow-xs space-y-1.5">
                      <div className="flex items-center justify-between">
                        <span className="text-[10px] uppercase font-bold text-gray-400 flex items-center gap-1">
                          <UserCheck className="w-3 h-3 text-gray-400" />
                          Buyer / Customer
                        </span>
                        {isDestinationManual && (
                          <span className="text-[9px] font-bold px-1.5 py-0.5 rounded bg-emerald-50 text-emerald-700 border border-emerald-200">
                            Manual
                          </span>
                        )}
                      </div>
                      <span className="text-sm font-extrabold text-gray-950 block truncate">
                        {shipmentDetails.buyer || (
                          <span className="text-gray-500 font-medium italic text-xs">
                            Not in document (Optional)
                          </span>
                        )}
                      </span>
                      {lastExtractedFields?.buyerAddress && (
                        <span className="text-[11px] text-gray-500 block truncate" title={lastExtractedFields.buyerAddress}>
                          {lastExtractedFields.buyerAddress}
                        </span>
                      )}
                      <div className="pt-1 border-t border-gray-100">
                        <div className="flex items-center justify-between gap-1">
                          <span className="text-[10px] font-semibold text-gray-500">
                            Destination:
                          </span>
                          <button
                            type="button"
                            onClick={() => setEditingDest(!editingDest)}
                            className="text-[10px] font-semibold text-cb-brown hover:underline flex items-center gap-0.5"
                          >
                            <Pencil className="w-2.5 h-2.5" />
                            {editingDest ? 'Done' : (shipmentDetails.destinationCountry ? 'Edit' : 'Add (Optional)')}
                          </button>
                        </div>
                        {editingDest || !shipmentDetails.destinationCountry ? (
                          <input
                            type="text"
                            value={shipmentDetails.destinationCountry}
                            onChange={(e) => setManualDestinationCountry(e.target.value)}
                            placeholder="Optional — enter destination if known"
                            className="mt-1 w-full px-2.5 py-1.5 rounded-lg border border-gray-200 focus:border-cb-gold outline-none text-[11px] text-gray-800 bg-gray-50/60"
                          />
                        ) : (
                          <span className="text-[11px] font-bold text-gray-800 block mt-0.5">
                            {shipmentDetails.destinationCountry}{' '}
                            {isDestinationManual && <span className="text-[10px] font-semibold text-emerald-700">(Manual)</span>}
                          </span>
                        )}
                      </div>
                    </div>

                    {/* 4. Product Summary */}
                    <div className="bg-white p-4 rounded-2xl border border-gray-200 shadow-xs space-y-1">
                      <span className="text-[10px] uppercase font-bold text-gray-400 flex items-center gap-1">
                        <Layers className="w-3 h-3 text-gray-400" />
                        Extracted Products
                      </span>
                      <span className="text-sm font-extrabold text-gray-950 block truncate" title={shipmentDetails.productDescription}>
                        {shipmentDetails.productDescription || (
                          <span className="text-gray-500 font-medium italic text-xs">No line items detected</span>
                        )}
                      </span>
                      <span className="text-[11px] text-gray-500 block">
                        Items count: <strong className="text-gray-800">{lastExtractedFields?.items?.length || shipmentDetails.quantity || 0}</strong>
                      </span>
                    </div>

                    {/* 5. Declared Value (Exact Currency) */}
                    <div className="bg-white p-4 rounded-2xl border border-gray-200 shadow-xs space-y-1">
                      <span className="text-[10px] uppercase font-bold text-gray-400 flex items-center gap-1">
                        <DollarSign className="w-3 h-3 text-gray-400" />
                        Declared Total & Currency
                      </span>
                      <span className="text-sm font-extrabold text-gray-950 block">
                        {shipmentDetails.declaredValue
                          ? formatMoney(shipmentDetails.declaredValue, shipmentDetails.currency)
                          : 'Not detected'}
                      </span>
                      <span className="text-[11px] text-gray-500 block">
                        Currency: <strong className="text-gray-800">{shipmentDetails.currency || 'Unspecified'}</strong>
                      </span>
                    </div>

                    {/* 6. Cargo Weight */}
                    <div className="bg-white p-4 rounded-2xl border border-gray-200 shadow-xs space-y-1">
                      <span className="text-[10px] uppercase font-bold text-gray-400 flex items-center gap-1">
                        <Scale className="w-3 h-3 text-gray-400" />
                        Total Gross Weight
                      </span>
                      <span className="text-sm font-extrabold text-gray-950 block">
                        {shipmentDetails.totalWeight ? `${shipmentDetails.totalWeight} kg` : 'Not in document'}
                      </span>
                      <span className="text-[11px] text-gray-500 block">
                        {lastExtractedFields?.hsCode ? `HS Code: ${lastExtractedFields.hsCode}` : 'Optional weight / HS'}
                      </span>
                    </div>
                  </div>

                  {/* Multi-Product Breakdown (Product 1, Product 2, Product 3...) */}
                  {lastExtractedFields?.items && lastExtractedFields.items.length > 0 && (
                    <div className="bg-white rounded-2xl p-4 border border-gray-200 shadow-xs space-y-2.5">
                      <div className="flex items-center justify-between">
                        <span className="text-xs font-bold text-gray-900 flex items-center gap-1.5">
                          <Layers className="w-3.5 h-3.5 text-cb-gold-dark" />
                          Extracted Products Breakdown ({lastExtractedFields.items.length})
                        </span>
                        <span className="text-[11px] text-gray-500">
                          Currency: <strong>{shipmentDetails.currency || 'Document native'}</strong>
                        </span>
                      </div>
                      <div className="divide-y divide-gray-100 border-t border-gray-100">
                        {lastExtractedFields.items.map((item: any, idx: number) => (
                          <div key={idx} className="py-2 flex flex-wrap items-center justify-between gap-2 text-xs">
                            <div className="flex items-center gap-2">
                              <span className="px-2 py-0.5 rounded-md bg-amber-50 text-cb-brown font-bold text-[10px] border border-amber-200">
                                Product {item.productIndex ?? idx + 1}
                              </span>
                              <span className="font-bold text-gray-900">{item.description}</span>
                              {item.quantityText && (
                                <span className="text-gray-500 text-[11px]">· Qty: {item.quantityText}</span>
                              )}
                              {item.rate && (
                                <span className="text-gray-500 text-[11px]">· Rate: {item.rate}</span>
                              )}
                            </div>
                            <span className="font-extrabold text-gray-950">
                              {formatMoney(item.totalPrice, item.currency || shipmentDetails.currency)}
                            </span>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              )}

              {/* TAB 2: Dynamic Schema-less All Extracted Fields Explorer */}
              {activeTab === 'all_fields' && (
                <div className="space-y-4">
                  {/* Category Filter Chips & Search Bar */}
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pt-1">
                    <div className="flex flex-wrap items-center gap-1.5">
                      {categories.map((cat) => (
                        <button
                          key={cat}
                          type="button"
                          onClick={() => setCategoryFilter(cat)}
                          className={`px-2.5 py-1 rounded-lg text-[11px] font-semibold transition-colors ${
                            categoryFilter === cat
                              ? 'bg-cb-brown text-white shadow-xs'
                              : 'bg-white border border-gray-200 text-gray-600 hover:bg-gray-50'
                          }`}
                        >
                          {cat}
                        </button>
                      ))}
                    </div>

                    <div className="relative">
                      <Search className="w-3.5 h-3.5 text-gray-400 absolute left-2.5 top-2.5" />
                      <input
                        type="text"
                        placeholder="Filter extracted field or value..."
                        value={searchQuery}
                        onChange={(e) => setSearchQuery(e.target.value)}
                        className="pl-8 pr-3 py-1.5 rounded-xl border border-gray-200 bg-white text-xs outline-none focus:border-cb-gold w-full sm:w-56"
                      />
                    </div>
                  </div>

                  {/* Dynamic Field Cards Grid */}
                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
                    {filteredFields.map((f, idx) => (
                      <div
                        key={idx}
                        className="p-3.5 rounded-2xl bg-white border border-gray-200/90 shadow-2xs space-y-1.5 hover:border-amber-300 transition-colors"
                      >
                        <div className="flex items-center justify-between">
                          <span className={`text-[10px] font-bold px-2 py-0.5 rounded-md border ${getCategoryBadgeClass(f.category)}`}>
                            {f.category}
                          </span>
                          <span className="text-[10px] text-gray-400 font-mono">
                            {(f.confidence * 100).toFixed(1)}% OCR
                          </span>
                        </div>

                        <div>
                          <span className="text-[10px] font-bold text-gray-400 uppercase tracking-wider block">
                            {f.normalizedLabel}
                          </span>
                          <span className="text-xs font-extrabold text-gray-900 block truncate" title={f.value}>
                            {f.value || '—'}
                          </span>
                        </div>

                        <div className="flex items-center justify-between text-[10px] text-gray-400 pt-1 border-t border-gray-100 font-mono">
                          <span className="truncate">raw: {f.key}</span>
                          {f.isCustomsCritical && (
                            <span className="text-amber-800 bg-amber-100 font-bold px-1.5 py-0.2 rounded text-[9px]">
                              Statutory
                            </span>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>

                  {filteredFields.length === 0 && (
                    <div className="p-6 text-center text-xs text-gray-500 bg-white rounded-2xl border border-gray-200">
                      No extracted fields match the current filter.
                    </div>
                  )}
                </div>
              )}

              {/* TAB 3: Tabular Multi-Row Spreadsheet Explorer */}
              {activeTab === 'spreadsheet' && tabularRows.length > 0 && (
                <div className="space-y-3">
                  <div className="flex items-center justify-between text-xs text-gray-500">
                    <span>Showing first {tabularRows.length} rows extracted from spreadsheet table</span>
                    <span className="text-[11px] font-semibold text-gray-700 font-mono">
                      {Object.keys(tabularRows[0] || {}).length} columns detected
                    </span>
                  </div>

                  <div className="overflow-x-auto rounded-2xl border border-gray-200 bg-white max-h-72">
                    <table className="w-full text-left text-[11px]">
                      <thead className="bg-gray-50 text-gray-600 font-bold border-b border-gray-200 sticky top-0">
                        <tr>
                          {Object.keys(tabularRows[0] || {}).map((col) => (
                            <th key={col} className="p-2.5 whitespace-nowrap">
                              {col}
                            </th>
                          ))}
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-gray-100 font-mono text-gray-800">
                        {tabularRows.map((row, rIdx) => (
                          <tr key={rIdx} className="hover:bg-amber-50/40">
                            {Object.keys(tabularRows[0] || {}).map((col) => (
                              <td key={col} className="p-2.5 whitespace-nowrap truncate max-w-[200px]" title={row[col]}>
                                {row[col] || '—'}
                              </td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}
            </div>
          ) : (
            /* Guide state when waiting for document upload */
            <div className="p-6 rounded-3xl bg-gray-50/80 border border-dashed border-gray-200 text-center space-y-2">
              <Globe2 className="w-8 h-8 text-gray-400 mx-auto" />
              <h4 className="text-xs font-bold text-gray-700">
                Awaiting Document Upload
              </h4>
              <p className="text-xs text-gray-500 max-w-md mx-auto">
                Once you drop an invoice above, our AI pipeline will immediately transcribe and extract all necessary customs manifest fields without manual input.
              </p>
            </div>
          )}
        </div>

        {/* Bottom CTA Action Bar */}
        <div className="flex items-center justify-between pt-4 border-t border-gray-100">
          <span className="text-xs text-gray-400">
            {documents.length > 0
              ? '✓ Document processed. Ready to run customs validation.'
              : 'Upload an invoice above to begin.'}
          </span>

          <button
            type="button"
            onClick={() => setStep(2)}
            disabled={documents.length === 0}
            className="inline-flex items-center gap-2 px-7 py-3 rounded-xl bg-cb-gold hover:bg-cb-gold-hover text-cb-brown font-extrabold text-sm shadow-md transition-all active:scale-95 disabled:opacity-40 disabled:pointer-events-none"
          >
            <span>Run Customs AI Validation</span>
            <ArrowRight className="w-4 h-4" />
          </button>
        </div>
      </div>
    </div>
  );
};
