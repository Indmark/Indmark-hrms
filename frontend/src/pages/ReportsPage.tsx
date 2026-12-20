import React, { useEffect, useMemo, useState } from 'react';
import { useAuth } from '../context/AuthContext';
import { employeeService } from '../services/employeeService';
import { attendanceService } from '../services/attendanceService';
import { modulesService } from '../services/modulesService';
import { AttendanceRecord } from '../types/attendance';
import { LeaveRequest, Payslip } from '../types/modules';
import { Banknote, CheckCircle2, Lock, Shield } from 'lucide-react';

const ConfidentialBadge: React.FC = () => (
  <span className="inline-flex items-center gap-1 text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded-full bg-rose-50 text-rose-700 border border-rose-200">
    <Lock className="w-3 h-3" />
    Confidential · Admin only
  </span>
);

const LEAVE_LABELS: Record<string, string> = {
  CASUAL: 'Casual Leave (CL)',
  SICK: 'Sick Leave (SL)',
  EARNED: 'Earned Leave (EL)',
  MATERNITY: 'Maternity Leave',
  PATERNITY: 'Paternity Leave',
  UNPAID: 'Unpaid Leave (LOP)',
};
const BAR_COLOURS = ['bg-indigo-600', 'bg-[#ea580c]', 'bg-emerald-600', 'bg-amber-500', 'bg-purple-600', 'bg-rose-500', 'bg-sky-600'];

const inr = (n: number) => `₹${Math.round(n).toLocaleString('en-IN')}`;

interface Employee {
  _id: string;
  status: string;
  department?: string;
  joiningDate?: string;
}

/** Workforce reports, all computed from live records. */
export const ReportsPage: React.FC = () => {
  const { user } = useAuth();
  const isAdmin = user?.role === 'ADMIN';

  const todayKey = new Date().toISOString().split('T')[0];
  const monthKey = todayKey.slice(0, 7);
  const yearKey = todayKey.slice(0, 4);

  const [loading, setLoading] = useState(true);
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [monthAttendance, setMonthAttendance] = useState<AttendanceRecord[]>([]);
  const [approvedLeaves, setApprovedLeaves] = useState<LeaveRequest[]>([]);
  const [payslips, setPayslips] = useState<Payslip[]>([]);
  const [policyCount, setPolicyCount] = useState<number | null>(null);

  useEffect(() => {
    if (!isAdmin) {
      setLoading(false);
      return;
    }
    let cancelled = false;
    Promise.allSettled([
      employeeService.getEmployees(),
      attendanceService.getAttendance({ month: monthKey }),
      modulesService.getLeaveRequests({ status: 'APPROVED' }),
      modulesService.getPayslips(),
      modulesService.getPolicies(),
    ]).then(([emp, att, leave, pay, pol]) => {
      if (cancelled) return;
      if (emp.status === 'fulfilled') setEmployees((emp.value.employees || []) as Employee[]);
      if (att.status === 'fulfilled') setMonthAttendance(att.value.records || []);
      if (leave.status === 'fulfilled') setApprovedLeaves(leave.value.requests || []);
      if (pay.status === 'fulfilled') setPayslips(pay.value.payslips || []);
      if (pol.status === 'fulfilled') setPolicyCount(pol.value.policies.length);
      setLoading(false);
    });
    return () => {
      cancelled = true;
    };
  }, [isAdmin, monthKey]);

  const stats = useMemo(() => {
    const current = employees.filter((e) => e.status !== 'TERMINATED');
    const active = current.filter((e) => e.status === 'ACTIVE').length;
    const probation = current.filter((e) => e.status === 'PROBATION').length;

    const now = Date.now();
    const tenures = current
      .map((e) => (e.joiningDate ? (now - new Date(e.joiningDate).getTime()) / (365.25 * 86400000) : NaN))
      .filter((y) => Number.isFinite(y) && y >= 0);
    const avgTenure = tenures.length ? tenures.reduce((a, b) => a + b, 0) / tenures.length : null;

    const today = monthAttendance.filter((r) => r.date === todayKey && r.checkInTime);
    const presentToday = new Set(today.map((r) => r.employeeId)).size;
    const onLeaveToday = approvedLeaves.filter((l) => l.startDate <= todayKey && l.endDate >= todayKey).length;

    const punched = monthAttendance.filter((r) => r.checkInTime && (r.status === 'PRESENT' || r.status === 'LATE'));
    const onTimeRate = punched.length ? (punched.filter((r) => r.status === 'PRESENT').length / punched.length) * 100 : null;

    const byDept = new Map<string, number>();
    current.forEach((e) => byDept.set(e.department || 'Unassigned', (byDept.get(e.department || 'Unassigned') || 0) + 1));
    const departments = [...byDept.entries()]
      .sort((a, b) => b[1] - a[1])
      .map(([dept, count]) => ({ dept, count, pct: current.length ? Math.round((count / current.length) * 100) : 0 }));

    const leaveDays = new Map<string, number>();
    approvedLeaves
      .filter((l) => (l.startDate || '').startsWith(yearKey))
      .forEach((l) => leaveDays.set(l.leaveType, (leaveDays.get(l.leaveType) || 0) + (Number(l.daysCount) || 0)));
    const maxLeave = Math.max(0, ...leaveDays.values());
    const leaves = [...leaveDays.entries()]
      .sort((a, b) => b[1] - a[1])
      .map(([type, days]) => ({ type, days, pct: maxLeave ? (days / maxLeave) * 100 : 0 }));

    const latestMonth = payslips.reduce((m, p) => (p.month > m ? p.month : m), '');
    const latestSlips = payslips.filter((p) => p.month === latestMonth);
    const payroll = latestMonth
      ? {
          monthName: latestSlips[0]?.monthName || latestMonth,
          net: latestSlips.reduce((a, p) => a + (Number(p.netSalary) || 0), 0),
          gross: latestSlips.reduce((a, p) => a + (Number(p.grossSalary) || 0), 0),
          slips: latestSlips.length,
        }
      : null;

    return { headcount: current.length, active, probation, avgTenure, presentToday, onLeaveToday, onTimeRate, departments, leaves, payroll };
  }, [employees, monthAttendance, approvedLeaves, payslips, todayKey, yearKey]);

  if (!isAdmin) {
    return (
      <div className="flex items-start gap-2.5 p-4 rounded-xl bg-slate-50 border border-slate-200 text-xs text-slate-600">
        <Lock className="w-4 h-4 text-slate-400 shrink-0 mt-0.5" />
        <p>Workforce, payroll and compliance reports are available to administrators only.</p>
      </div>
    );
  }

  const dash = loading ? '…' : '—';
  const attendancePct =
    stats.active + stats.probation > 0 ? `${((stats.presentToday / (stats.active + stats.probation)) * 100).toFixed(1)}%` : dash;

  return (
    <div className="space-y-6">
      <div className="bg-[#001c5d] text-white p-6 rounded-2xl border border-[#f75f00]/30 shadow-xs">
        <h1 className="text-xl sm:text-2xl font-bold tracking-tight text-white">Executive Reports & Workforce Analytics</h1>
        <p className="text-xs text-slate-300 mt-1">Calculated from live employee, attendance, leave and payroll records.</p>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
        <div className="bg-white p-4 sm:p-5 rounded-2xl border border-slate-200 shadow-xs">
          <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider">Active Headcount</p>
          <p className="text-2xl sm:text-3xl font-black text-slate-900 font-mono mt-1">{loading ? dash : stats.headcount}</p>
          <p className="text-[11px] text-slate-500 mt-1">
            {stats.active} Active · {stats.probation} Probation
          </p>
        </div>

        <div className="bg-white p-4 sm:p-5 rounded-2xl border border-slate-200 shadow-xs">
          <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider">Average Tenure</p>
          <p className="text-2xl sm:text-3xl font-black text-slate-900 font-mono mt-1">
            {stats.avgTenure === null ? dash : stats.avgTenure.toFixed(1)}
            {stats.avgTenure !== null && <span className="text-xs font-bold text-slate-500 font-sans ml-1.5">Years</span>}
          </p>
          <p className="text-[11px] text-slate-500 mt-1">From joining dates on file</p>
        </div>

        <div className="bg-white p-4 sm:p-5 rounded-2xl border border-slate-200 shadow-xs">
          <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider">Today's Attendance</p>
          <p className="text-2xl sm:text-3xl font-black text-slate-900 font-mono mt-1">{loading ? dash : attendancePct}</p>
          <p className="text-[11px] text-slate-500 mt-1">
            {stats.presentToday} Present · {stats.onLeaveToday} On Leave
          </p>
        </div>

        <div className="bg-white p-4 sm:p-5 rounded-2xl border border-slate-200 shadow-xs">
          <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider">On-Time Rate</p>
          <p className="text-2xl sm:text-3xl font-black text-emerald-600 font-mono mt-1">
            {stats.onTimeRate === null ? dash : `${stats.onTimeRate.toFixed(1)}%`}
          </p>
          <p className="text-[11px] text-slate-500 mt-1">Check-ins this month without a late mark</p>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <div className="bg-white p-5 sm:p-6 rounded-2xl border border-slate-200 shadow-xs space-y-4">
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-sm font-bold text-slate-900 uppercase tracking-wider">Leave Taken</h3>
            <span className="text-xs font-mono text-slate-400">Approved · {yearKey}</span>
          </div>
          {stats.leaves.length === 0 ? (
            <p className="text-xs text-slate-500 py-6 text-center">{loading ? 'Loading…' : 'No approved leave this year yet.'}</p>
          ) : (
            <div className="space-y-3 pt-1">
              {stats.leaves.map((l, i) => (
                <div key={l.type} className="space-y-1">
                  <div className="flex justify-between text-xs gap-2">
                    <span className="font-semibold text-slate-800">{LEAVE_LABELS[l.type] || l.type}</span>
                    <span className="font-mono text-slate-500 shrink-0">
                      {l.days} day{l.days === 1 ? '' : 's'}
                    </span>
                  </div>
                  <div className="w-full h-2 rounded-full bg-slate-100 overflow-hidden">
                    <div className={`h-full rounded-full ${BAR_COLOURS[i % BAR_COLOURS.length]}`} style={{ width: `${l.pct}%` }} />
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="bg-white p-5 sm:p-6 rounded-2xl border border-slate-200 shadow-xs space-y-4">
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-sm font-bold text-slate-900 uppercase tracking-wider">Department Headcount</h3>
            <span className="text-xs font-mono text-slate-400">{stats.headcount} People</span>
          </div>
          {stats.departments.length === 0 ? (
            <p className="text-xs text-slate-500 py-6 text-center">{loading ? 'Loading…' : 'No employees yet.'}</p>
          ) : (
            <div className="space-y-3 pt-1 max-h-96 overflow-y-auto pr-1">
              {stats.departments.map((d, i) => (
                <div key={d.dept} className="space-y-1">
                  <div className="flex justify-between text-xs gap-2">
                    <span className="font-semibold text-slate-800 truncate">{d.dept}</span>
                    <span className="font-mono text-slate-500 shrink-0">
                      {d.count} ({d.pct}%)
                    </span>
                  </div>
                  <div className="w-full h-2 rounded-full bg-slate-100 overflow-hidden">
                    <div className={`h-full rounded-full ${BAR_COLOURS[i % BAR_COLOURS.length]}`} style={{ width: `${d.pct}%` }} />
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      <section className="space-y-4">
        <div className="flex flex-wrap items-center gap-3">
          <h2 className="text-base font-bold text-slate-900">Confidential Dashboards</h2>
          <ConfidentialBadge />
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="bg-white p-5 sm:p-6 rounded-2xl border border-rose-200/70 shadow-xs space-y-2">
            <div className="flex items-center justify-between text-slate-500">
              <span className="text-xs font-semibold uppercase tracking-wider">
                {stats.payroll ? `Payroll · ${stats.payroll.monthName}` : 'Payroll'}
              </span>
              <Banknote className="w-4 h-4 text-slate-400" />
            </div>
            {stats.payroll ? (
              <>
                <p className="text-2xl sm:text-3xl font-black text-slate-900 font-mono tabular-nums">{inr(stats.payroll.net)}</p>
                <p className="text-[11px] text-slate-500">
                  Net pay across {stats.payroll.slips} slip{stats.payroll.slips === 1 ? '' : 's'} · Gross {inr(stats.payroll.gross)}
                </p>
              </>
            ) : (
              <p className="text-xs text-slate-500 py-2">{loading ? 'Loading…' : 'No payroll has been run yet.'}</p>
            )}
          </div>

          <div className="lg:col-span-2 bg-white p-5 sm:p-6 rounded-2xl border border-rose-200/70 shadow-xs space-y-4">
            <h3 className="text-sm font-bold text-slate-900 uppercase tracking-wider">Compliance & Access</h3>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              <div className="p-3 bg-purple-50/50 rounded-lg border border-purple-100 flex items-start gap-2.5">
                <Shield className="w-4 h-4 text-purple-700 shrink-0 mt-0.5" />
                <div>
                  <p className="text-xs font-bold text-purple-900">Company Policies</p>
                  <p className="text-[11px] text-purple-700 mt-0.5">
                    {policyCount === null ? dash : `${policyCount} policies published, including POSH.`}
                  </p>
                </div>
              </div>
              <div className="p-3 bg-emerald-50/50 rounded-lg border border-emerald-100 flex items-start gap-2.5">
                <CheckCircle2 className="w-4 h-4 text-emerald-700 shrink-0 mt-0.5" />
                <div>
                  <p className="text-xs font-bold text-emerald-900">Role-Based Access</p>
                  <p className="text-[11px] text-emerald-700 mt-0.5">
                    Administrators manage the organisation; employees see only their own records.
                  </p>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>
    </div>
  );
};
