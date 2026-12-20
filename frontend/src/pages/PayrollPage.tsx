import React, { useState, useEffect } from 'react';
import { useAuth } from '../context/AuthContext';
import { modulesService } from '../services/modulesService';
import { Payslip } from '../types/modules';
import { SalarySlipView } from '../components/payroll/SalarySlipView';
import { WageRegisterPanel } from '../components/payroll/WageRegisterPanel';
import {
  Banknote,
  Calendar,
  Download,
  Printer,
  CheckCircle2,
  Clock,
  ArrowUpRight,
  TrendingDown,
  Building,
  CreditCard,
  User,
  Shield,
  FileCheck,
  Search,
  Play,
  X,
} from 'lucide-react';


/** Indian-format rupee amount, always 2 decimals (payslip amounts are no longer whole rupees). */
const fmt = (n: number) =>
  (Number(n) || 0).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

export const PayrollPage: React.FC = () => {
  const { user } = useAuth();
  const [payslips, setPayslips] = useState<Payslip[]>([]);
  const [summary, setSummary] = useState({
    totalSlips: 0,
    totalDisbursed: 0,
    totalDeductions: 0,
    netPayout: 0,
  });
  const [loading, setLoading] = useState(true);
  const [selectedMonth, setSelectedMonth] = useState('');
  const [search, setSearch] = useState('');
  const [selectedSlip, setSelectedSlip] = useState<Payslip | null>(null);

  // Run Payroll Modal (Admin/HR)
  const [isRunOpen, setIsRunOpen] = useState(false);
  const [runMonth, setRunMonth] = useState(new Date().toISOString().slice(0, 7));
  const [runMonthName, setRunMonthName] = useState(new Date().toLocaleString('en-IN', { month: 'long', year: 'numeric' }));
  const [isRunning, setIsRunning] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);

  const fetchPayroll = async () => {
    setLoading(true);
    try {
      const res = await modulesService.getPayslips({
        month: selectedMonth || undefined,
      });
      setPayslips(res.payslips);
      setSummary(res.summary);
      if (res.payslips.length > 0 && !selectedSlip) {
        setSelectedSlip(res.payslips[0]);
      }
    } catch (err) {
      console.error('Failed to load payslips', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchPayroll();
  }, [selectedMonth]);

  const handleRunPayroll = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsRunning(true);
    try {
      const res = await modulesService.runPayroll(runMonth, runMonthName);
      if (res.success) {
        setFeedback(res.message);
        setIsRunOpen(false);
        fetchPayroll();
      }
    } catch (err: any) {
      setFeedback(`Failed: ${err.message || 'Error executing payroll run'}`);
    } finally {
      setIsRunning(false);
    }
  };

  const [downloading, setDownloading] = useState(false);
  const handleDownload = async () => {
    if (!selectedSlip) return;
    setDownloading(true);
    try {
      await modulesService.downloadPayslipPdf(selectedSlip);
    } catch (err: any) {
      setFeedback(err.message || 'Could not download the salary slip');
    } finally {
      setDownloading(false);
    }
  };

  const filteredSlips = payslips.filter((p) => {
    const s = search.toLowerCase();
    return (
      p.employeeName.toLowerCase().includes(s) ||
      p.employeeCode.toLowerCase().includes(s) ||
      p.department.toLowerCase().includes(s) ||
      p.monthName.toLowerCase().includes(s)
    );
  });

  return (
    <div className="space-y-6">
      {/* Header Banner */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 bg-[#023b77] text-white p-6 rounded-2xl border border-[#039583]/30 shadow-xs">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white">
            {user?.role === 'EMPLOYEE' ? 'My Salary Slips & Compensation' : 'Enterprise Payroll Management'}
          </h1>
        </div>

        {(user?.role === 'ADMIN') && (
          <button
            onClick={() => setIsRunOpen(true)}
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-[#039583] hover:bg-[#023b77] text-white font-semibold text-xs shadow-sm transition-all shrink-0 border border-[#039583]"
          >
            <Play className="w-4 h-4 fill-white" />
            Execute Monthly Payroll Run
          </button>
        )}
      </div>

      {feedback && (
        <div className="p-4 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-sm font-medium flex items-center justify-between">
          <span>{feedback}</span>
          <button onClick={() => setFeedback(null)} className="text-emerald-600 hover:text-emerald-900">
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {/* Summary Metrics */}
      <div className="grid grid-cols-1 sm:grid-cols-4 gap-4">
        <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
          <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider">Gross Payroll</p>
          <div className="flex items-baseline gap-1 mt-1">
            <span className="text-2xl font-bold text-slate-900 font-mono">
              ₹{fmt(summary.totalDisbursed)}
            </span>
          </div>
          <p className="text-[11px] text-slate-500 mt-0.5">Total across active statements</p>
        </div>

        <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
          <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider">Statutory Deductions</p>
          <div className="flex items-baseline gap-1 mt-1">
            <span className="text-2xl font-bold text-slate-900 font-mono">
              ₹{fmt(summary.totalDeductions)}
            </span>
          </div>
          <p className="text-[11px] text-slate-500 mt-0.5">PF, Insurance, Profession Tax & MLWF</p>
        </div>

        <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
          <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider">Net Disbursed Payout</p>
          <div className="flex items-baseline gap-1 mt-1">
            <span className="text-2xl font-bold text-emerald-600 font-mono">
              ₹{fmt(summary.netPayout)}
            </span>
          </div>
          <p className="text-[11px] text-slate-500 mt-0.5">Direct ACH bank deposit</p>
        </div>

        <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs">
          <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider">Generated Payslips</p>
          <div className="flex items-baseline gap-1 mt-1">
            <span className="text-2xl font-bold text-slate-900 font-mono">
              {summary.totalSlips}
            </span>
          </div>
          <p className="text-[11px] text-slate-500 mt-0.5">100% statutory compliant</p>
        </div>
      </div>

      {/* Main Content Layout: Statements List + Interactive Payslip Viewer */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left Side: Statement Archive (4 cols) */}
        <div className="lg:col-span-4 space-y-4">
          <div className="bg-white p-4 rounded-2xl border border-slate-200 shadow-xs space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-bold text-slate-900">Payslip Archive</h2>
              <span className="text-xs text-slate-400 font-mono">{filteredSlips.length} Statements</span>
            </div>

            <div className="relative">
              <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                placeholder="Search statements..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                className="w-full pl-9 pr-3 py-1.5 text-xs bg-slate-50 border border-slate-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-slate-900"
              />
            </div>
          </div>

          <div className="space-y-2.5 max-h-[600px] overflow-y-auto pr-1">
            {loading ? (
              <div className="p-8 text-center text-xs text-slate-400 bg-white rounded-2xl border border-slate-200">
                Loading payroll data...
              </div>
            ) : filteredSlips.length === 0 ? (
              <div className="p-8 text-center text-xs text-slate-400 bg-white rounded-2xl border border-slate-200">
                No payslips found for selected filters.
              </div>
            ) : (
              filteredSlips.map((slip) => {
                const isSelected = selectedSlip?._id === slip._id;
                return (
                  <div
                    key={slip._id}
                    onClick={() => setSelectedSlip(slip)}
                    className={`p-4 rounded-2xl border transition-all cursor-pointer ${
                      isSelected
                        ? 'bg-slate-900 text-white border-slate-900 shadow-md'
                        : 'bg-white text-slate-800 border-slate-200 hover:border-slate-300 shadow-xs'
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className={`text-[10px] font-bold uppercase tracking-wider font-mono ${isSelected ? 'text-slate-300' : 'text-slate-400'}`}>
                        {slip.monthName}
                      </span>
                      <span className={`inline-flex items-center gap-1 text-[10px] font-bold px-2 py-0.5 rounded-full uppercase ${
                        isSelected ? 'bg-emerald-500/20 text-emerald-300' : 'bg-emerald-100 text-emerald-800'
                      }`}>
                        <CheckCircle2 className="w-2.5 h-2.5" />
                        {slip.status}
                      </span>
                    </div>

                    <div className="mt-2 flex items-baseline justify-between">
                      <div>
                        <p className={`font-semibold text-sm ${isSelected ? 'text-white' : 'text-slate-900'}`}>
                          {slip.employeeName}
                        </p>
                        <p className={`text-xs ${isSelected ? 'text-slate-300' : 'text-slate-500'}`}>
                          {slip.designation}
                        </p>
                      </div>
                      <div className="text-right">
                        <span className={`text-base font-bold font-mono ${isSelected ? 'text-white' : 'text-slate-900'}`}>
                          ₹{fmt(slip.netSalary)}
                        </span>
                        <div className={`text-[10px] font-mono ${isSelected ? 'text-slate-400' : 'text-slate-400'}`}>
                          Net Pay
                        </div>
                      </div>
                    </div>
                  </div>
                );
              })
            )}
          </div>
        </div>

        {/* Right Side: Detailed Payslip Statement Preview (8 cols) */}
        <div className="lg:col-span-8">
          {selectedSlip ? (
            <div className="bg-white rounded-2xl border border-slate-200 shadow-xs p-6 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <p className="text-[10px] font-bold uppercase tracking-widest text-slate-400">Salary Slip</p>
                  <p className="text-lg font-bold text-slate-900">{selectedSlip.monthName}</p>
                  <p className="text-[11px] text-slate-500 font-mono">
                    {selectedSlip.paymentMode.replace('_', ' ')} · Ref {selectedSlip.transactionId}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={handleDownload}
                  disabled={downloading}
                  className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-[#023b77] hover:bg-[#039583] text-white font-semibold text-xs shadow-xs transition-all disabled:opacity-50"
                >
                  <Download className="w-4 h-4" />
                  {downloading ? 'Preparing PDF...' : 'Download PDF'}
                </button>
              </div>
              <SalarySlipView slip={selectedSlip} />
            </div>
          ) : (
            <div className="h-full bg-white rounded-2xl border border-slate-200 p-12 flex flex-col items-center justify-center text-center">
              <Banknote className="w-12 h-12 text-slate-300 mb-3" />
              <p className="text-sm font-semibold text-slate-600">Select a payslip from the left archive to preview details.</p>
            </div>
          )}
        </div>
      </div>

      <WageRegisterPanel />

      {/* Execute Payroll Run Modal */}
      {isRunOpen && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl max-w-md w-full p-6 shadow-2xl border border-slate-100 space-y-4">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <h3 className="text-lg font-bold text-slate-900">Execute Monthly Payroll Run</h3>
              <button onClick={() => setIsRunOpen(false)} className="text-slate-400 hover:text-slate-600">
                <X className="w-5 h-5" />
              </button>
            </div>

            <p className="text-xs text-slate-500">
              Generates a salary slip for every active employee with an annual salary on file. Daily-rated workers are paid from the daily-wage register below.
            </p>

            <form onSubmit={handleRunPayroll} className="space-y-3">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Payroll Period Month (YYYY-MM)</label>
                <input
                  type="text"
                  required
                  placeholder="2025-03"
                  value={runMonth}
                  onChange={(e) => setRunMonth(e.target.value)}
                  className="w-full text-xs p-2.5 bg-slate-50 border border-slate-200 rounded-xl font-mono focus:outline-none focus:ring-2 focus:ring-slate-900"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Display Label</label>
                <input
                  type="text"
                  required
                  placeholder="March 2025"
                  value={runMonthName}
                  onChange={(e) => setRunMonthName(e.target.value)}
                  className="w-full text-xs p-2.5 bg-slate-50 border border-slate-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-slate-900"
                />
              </div>

              <div className="p-3 rounded-xl bg-amber-50 border border-amber-200 text-amber-800 text-[11px] space-y-1">
                <div className="font-bold">Salary slip calculation (monthly gross = annual salary / 12):</div>
                <div>• Basic 31.58% · DA 10.53% · HRA 4.21% · Others 53.68% of the monthly gross</div>
                <div>• Each paid for paid days / working days (month less weekly offs); LOP = absences, unpaid leave, days before joining</div>
                <div>• PF: 12% of Basic + DA, capped at Rs. 15,000 (max Rs. 1,800)</div>
                <div>• Insurance Rs. 500 (or the employee's GMC deduction) · Profession Tax Rs. 200 (Rs. 300 in Feb) · MLWF Rs. 25 in Jun &amp; Dec</div>
              </div>

              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setIsRunOpen(false)}
                  className="px-4 py-2 text-xs font-medium text-slate-600 hover:bg-slate-100 rounded-xl"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={isRunning}
                  className="px-4 py-2 text-xs font-semibold text-white bg-slate-900 hover:bg-slate-800 rounded-xl shadow-xs disabled:opacity-50"
                >
                  {isRunning ? 'Processing Payroll...' : 'Execute Payroll'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};