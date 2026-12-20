import React, { useEffect, useState } from 'react';
import { CalendarDays } from 'lucide-react';
import { modulesService } from '../../services/modulesService';
import { WageRegister } from '../../types/modules';

const money = (n: number) => (Number(n) || 0).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

const STATUS_STYLE: Record<string, string> = {
  P: 'bg-emerald-100 text-emerald-800',
  A: 'bg-rose-100 text-rose-800',
  WO: 'bg-slate-100 text-slate-500',
  PH: 'bg-amber-100 text-amber-800',
};

/** Daily-rated workers: monthly attendance (in / out / OT) and the wage sheet worked out from it. */
export const WageRegisterPanel: React.FC = () => {
  const [registers, setRegisters] = useState<WageRegister[]>([]);
  const [months, setMonths] = useState<string[]>([]);
  const [month, setMonth] = useState('');
  const [open, setOpen] = useState<string | null>(null);

  useEffect(() => {
    modulesService
      .getWageRegister(month ? { month } : undefined)
      .then((res) => {
        setRegisters(res.registers);
        setMonths(res.months);
        if (!month && res.months.length) setMonth(res.months[0]);
      })
      .catch(() => setRegisters([]));
  }, [month]);

  if (!registers.length && !months.length) return null;

  return (
    <div className="bg-white rounded-2xl border border-slate-200 shadow-xs p-5 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <CalendarDays className="w-5 h-5 text-[#023b77]" />
          <div>
            <h2 className="text-sm font-bold text-slate-900">Daily-Wage Register</h2>
            <p className="text-[11px] text-slate-500">
              Day rate x paid days (present + paid holidays) + OT hours at day rate / 8. ESI 0.75% (employer 3.25%), PT Rs. 200.
            </p>
          </div>
        </div>
        <select
          value={month}
          onChange={(e) => setMonth(e.target.value)}
          className="text-xs p-2 bg-slate-50 border border-slate-200 rounded-xl font-mono"
        >
          {months.map((m) => (
            <option key={m} value={m}>{m}</option>
          ))}
        </select>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-xs">
          <thead>
            <tr className="text-left text-[10px] uppercase tracking-wider text-slate-400 border-b border-slate-200">
              <th className="py-2 pr-3">Employee</th>
              <th className="py-2 pr-3 text-right">Day rate</th>
              <th className="py-2 pr-3 text-right">Paid days</th>
              <th className="py-2 pr-3 text-right">OT hrs</th>
              <th className="py-2 pr-3 text-right">Earning</th>
              <th className="py-2 pr-3 text-right">PF</th>
              <th className="py-2 pr-3 text-right">ESI</th>
              <th className="py-2 pr-3 text-right">PT</th>
              <th className="py-2 pr-3 text-right">Net pay</th>
              <th className="py-2 pr-3 text-right">CTC</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {registers.map((r) => (
              <React.Fragment key={r._id}>
                <tr className="hover:bg-slate-50 cursor-pointer" onClick={() => setOpen(open === r._id ? null : r._id)}>
                  <td className="py-2 pr-3">
                    <div className="font-semibold text-slate-900">{r.employeeName}</div>
                    <div className="text-[11px] text-slate-500 font-mono">{r.employeeCode} · {r.designation}</div>
                  </td>
                  <td className="py-2 pr-3 text-right font-mono">{money(r.totals.dailyRate)}</td>
                  <td className="py-2 pr-3 text-right font-mono">{r.totals.paidDays}</td>
                  <td className="py-2 pr-3 text-right font-mono">{r.totals.otHours}</td>
                  <td className="py-2 pr-3 text-right font-mono">{money(r.totals.earning)}</td>
                  <td className="py-2 pr-3 text-right font-mono">{money(r.totals.pfEmployee)}</td>
                  <td className="py-2 pr-3 text-right font-mono">{money(r.totals.esiEmployee)}</td>
                  <td className="py-2 pr-3 text-right font-mono">{money(r.totals.professionalTax)}</td>
                  <td className="py-2 pr-3 text-right font-mono font-bold text-emerald-700">{money(r.totals.netPay)}</td>
                  <td className="py-2 pr-3 text-right font-mono">{money(r.totals.ctc)}</td>
                </tr>
                {open === r._id && (
                  <tr>
                    <td colSpan={10} className="py-3">
                      <div className="grid grid-cols-7 sm:grid-cols-10 lg:grid-cols-[repeat(16,minmax(0,1fr))] gap-1">
                        {r.days.map((d) => (
                          <div key={d.date} className={`rounded-lg p-1.5 text-center ${STATUS_STYLE[d.status] ?? 'bg-slate-50'}`}>
                            <div className="text-[10px] font-bold">{Number(d.date.slice(8))} · {d.status}</div>
                            {d.in && <div className="text-[9px] font-mono">{d.in}-{d.out}</div>}
                            {!!d.otHours && <div className="text-[9px] font-mono">OT {d.otHours}h</div>}
                          </div>
                        ))}
                      </div>
                    </td>
                  </tr>
                )}
              </React.Fragment>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};
