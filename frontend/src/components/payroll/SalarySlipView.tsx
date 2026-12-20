import React from 'react';
import { Payslip } from '../../types/modules';

const money = (n: number | undefined, decimals = 2) =>
  (Number(n) || 0).toLocaleString('en-IN', { minimumFractionDigits: decimals, maximumFractionDigits: decimals });

const ONES = ['', 'One', 'Two', 'Three', 'Four', 'Five', 'Six', 'Seven', 'Eight', 'Nine', 'Ten', 'Eleven', 'Twelve',
  'Thirteen', 'Fourteen', 'Fifteen', 'Sixteen', 'Seventeen', 'Eighteen', 'Nineteen'];
const TENS = ['', '', 'Twenty', 'Thirty', 'Forty', 'Fifty', 'Sixty', 'Seventy', 'Eighty', 'Ninety'];

const two = (n: number) => (n < 20 ? ONES[n] : TENS[Math.floor(n / 10)] + (n % 10 ? `-${ONES[n % 10]}` : ''));
const three = (n: number) =>
  [Math.floor(n / 100) ? `${ONES[Math.floor(n / 100)]} Hundred` : '', n % 100 ? two(n % 100) : ''].filter(Boolean).join(' ');

/** 28533 -> "Twenty-Eight Thousand Five Hundred Thirty-Three Rupees only" (Indian numbering). */
export function rupeesInWords(amount: number): string {
  let n = Math.round(amount || 0);
  if (n === 0) return 'Zero Rupees only';
  const parts: string[] = [];
  for (const [size, name] of [[10_000_000, 'Crore'], [100_000, 'Lakh'], [1000, 'Thousand']] as const) {
    if (n >= size) {
      parts.push(`${three(Math.floor(n / size))} ${name}`);
      n %= size;
    }
  }
  if (n) parts.push(three(n));
  return `${parts.join(' ')} Rupees only`;
}

const ddmmyyyy = (iso?: string) => (iso && iso.length >= 10 ? `${iso.slice(8, 10)}/${iso.slice(5, 7)}/${iso.slice(0, 4)}` : '');

type EarningRow = { label: string; monthly?: number; amount: number };
type DeductionRow = { label: string; amount: number };

function rowsFor(slip: Payslip): { earnings: EarningRow[]; deductions: DeductionRow[] } {
  const adjustments = slip.adjustments ?? [];
  let earnings: EarningRow[];
  if (slip.slipFormat === 'INDMARK' && slip.monthlyValues) {
    const m = slip.monthlyValues;
    earnings = [
      { label: 'Basic Salary', monthly: m.basic, amount: slip.basicSalary },
      { label: 'DA', monthly: m.da, amount: slip.da ?? 0 },
      { label: 'HRA', monthly: m.hra, amount: slip.hra },
      { label: 'Others Allowances', monthly: m.others, amount: slip.otherAllowances ?? 0 },
    ];
  } else {
    earnings = [
      { label: 'Basic Salary', amount: slip.basicSalary },
      { label: 'HRA', amount: slip.hra },
      { label: 'Special Allowance', amount: slip.specialAllowance },
      { label: 'Conveyance Allowance', amount: slip.conveyanceAllowance },
      { label: 'Education Allowance', amount: slip.educationAllowance ?? 0 },
      { label: 'LTA', amount: slip.lta ?? 0 },
      { label: 'Medical Allowance', amount: slip.medicalAllowance },
      { label: 'Performance Bonus', amount: slip.performanceBonus },
    ].filter((r) => r.amount > 0);
  }
  earnings.push(...adjustments.filter((a) => a.type === 'ADDITION').map((a) => ({ label: a.label, amount: a.amount })));

  const deductions: DeductionRow[] = [
    { label: 'PF', amount: slip.providentFund },
    { label: 'Insurance', amount: slip.insurance ?? 0 },
    { label: 'Profession Tax', amount: slip.professionalTax },
    { label: 'MLWF', amount: slip.mlwf ?? 0 },
  ];
  if (slip.tds > 0) deductions.push({ label: 'TDS', amount: slip.tds });
  if (slip.otherDeductions > 0) deductions.push({ label: 'Other Deductions', amount: slip.otherDeductions });
  deductions.push(...adjustments.filter((a) => a.type === 'DEDUCTION').map((a) => ({ label: a.label, amount: a.amount })));
  return { earnings, deductions };
}

const cell = 'border border-slate-800 px-2 py-1.5';

/** On-screen copy of the Indmark salary slip (the PDF download uses the same layout). */
export const SalarySlipView: React.FC<{ slip: Payslip }> = ({ slip }) => {
  const { earnings, deductions } = rowsFor(slip);
  const lines = Math.max(earnings.length, deductions.length);
  const working = slip.workingDays ?? (slip.workedDays ?? 0) + (slip.lopDays ?? 0);
  const paid = slip.paidDays ?? slip.workedDays;
  const monthlyTotal = slip.monthlyGross ?? earnings.reduce((a, r) => a + (r.monthly ?? 0), 0);

  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[640px] border-collapse border-2 border-slate-900 text-[13px] font-semibold text-slate-900 font-serif">
        <tbody>
          <tr>
            <td className={`${cell} text-center text-lg font-bold`} colSpan={5}>
              SALARY SLIP
              <div className="text-xs font-medium text-slate-600">{slip.location || 'Indmark Group'}</div>
            </td>
          </tr>
          <tr>
            <td className={`${cell} text-center`} colSpan={2}>SALARY SLIP</td>
            <td className={`${cell} text-center`} colSpan={3}>Month of {slip.monthName}</td>
          </tr>
          {[
            ['Employee number', slip.employeeCode, 'PF UAN', slip.pfUan || 'NA'],
            ['Employee Name', slip.employeeName, 'ESI No.', slip.esiNumber || 'NA'],
            ['Department', slip.department, 'No. Of Days', String(working)],
            ['D.O.J', ddmmyyyy(slip.joiningDate), 'Paid Days', String(paid)],
            ['Designation', slip.designation, 'LOP', String(slip.lopDays ?? 0)],
          ].map(([a, b, c, d]) => (
            <tr key={a}>
              <td className={cell}>{a}</td>
              <td className={cell} colSpan={2}>{b}</td>
              <td className={cell}>{c}</td>
              <td className={`${cell} text-right`}>{d}</td>
            </tr>
          ))}
          <tr className="bg-slate-50">
            <td className={cell}>Earnings</td>
            <td className={cell}>Monthly Value</td>
            <td className={cell}>Amount</td>
            <td className={cell}>Deductions</td>
            <td className={`${cell} text-right`}>Amount</td>
          </tr>
          {Array.from({ length: lines }).map((_, i) => {
            const e = earnings[i];
            const d = deductions[i];
            return (
              <tr key={i}>
                <td className={cell}>{e?.label ?? ''}</td>
                <td className={`${cell} text-right font-mono`}>{e?.monthly !== undefined ? money(e.monthly) : ''}</td>
                <td className={`${cell} text-right font-mono`}>{e ? money(e.amount, 0) : ''}</td>
                <td className={cell}>{d?.label ?? ''}</td>
                <td className={`${cell} text-right font-mono`}>{d ? money(d.amount) : ''}</td>
              </tr>
            );
          })}
          <tr className="bg-slate-50">
            <td className={cell}>Total Earnings</td>
            <td className={`${cell} text-right font-mono`}>{monthlyTotal ? money(monthlyTotal) : ''}</td>
            <td className={`${cell} text-right font-mono`}>{money(slip.grossSalary, 0)}</td>
            <td className={cell}>Total Deductions</td>
            <td className={`${cell} text-right font-mono`}>{money(slip.totalDeductions)}</td>
          </tr>
          <tr>
            <td className={cell}>Net Salary</td>
            <td className={`${cell} font-mono`} colSpan={4}>{money(slip.netSalary, 0)}</td>
          </tr>
          <tr>
            <td className={cell}>Net Pay in words</td>
            <td className={cell} colSpan={4}>{rupeesInWords(slip.netSalary)}</td>
          </tr>
          <tr>
            <td className={`${cell} text-center text-xs font-normal font-sans text-slate-600`} colSpan={5}>
              This is the system's generated salary slip and does not required a signature
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  );
};
