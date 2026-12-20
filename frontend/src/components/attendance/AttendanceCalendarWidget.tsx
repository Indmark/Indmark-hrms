import React, { useState, useMemo } from 'react';
import {
  ChevronLeft,
  ChevronRight,
  Calendar as CalendarIcon,
  Clock,
  Sparkles,
  Palmtree,
  CheckCircle2,
  AlertTriangle,
  Info,
  User,
  Users,
  MapPin,
  CalendarDays,
  ArrowRight,
  Filter,
} from 'lucide-react';
import { AttendanceRecord } from '../../types/attendance';
import { HolidayItem, LeaveRequest } from '../../types/modules';

interface AttendanceCalendarWidgetProps {
  records: AttendanceRecord[];
  holidays: HolidayItem[];
  leaves: LeaveRequest[];
  userRole?: string;
  currentUserId?: string;
  currentEmployeeId?: string;
  onFilterByDate?: (dateStr: string) => void;
}

export const AttendanceCalendarWidget: React.FC<AttendanceCalendarWidgetProps> = ({
  records,
  holidays,
  leaves,
  userRole,
  currentEmployeeId,
  onFilterByDate,
}) => {
  // Current month displayed in calendar
  const today = useMemo(() => new Date(), []);
  const todayStr = useMemo(() => {
    const y = today.getFullYear();
    const m = String(today.getMonth() + 1).padStart(2, '0');
    const d = String(today.getDate()).padStart(2, '0');
    return `${y}-${m}-${d}`;
  }, [today]);

  const [currentYear, setCurrentYear] = useState(today.getFullYear());
  const [currentMonth, setCurrentMonth] = useState(today.getMonth()); // 0-indexed: 0 = Jan, 9 = Oct
  const [selectedDate, setSelectedDate] = useState<string>(todayStr);
  const [selectedEmployeeFilter, setSelectedEmployeeFilter] = useState<string>('ALL');

  // Month navigation
  const prevMonth = () => {
    if (currentMonth === 0) {
      setCurrentMonth(11);
      setCurrentYear((y) => y - 1);
    } else {
      setCurrentMonth((m) => m - 1);
    }
  };

  const nextMonth = () => {
    if (currentMonth === 11) {
      setCurrentMonth(0);
      setCurrentYear((y) => y + 1);
    } else {
      setCurrentMonth((m) => m + 1);
    }
  };

  const goToToday = () => {
    setCurrentYear(today.getFullYear());
    setCurrentMonth(today.getMonth());
    setSelectedDate(todayStr);
  };

  const monthName = useMemo(() => {
    return new Date(currentYear, currentMonth, 1).toLocaleDateString(undefined, {
      month: 'long',
      year: 'numeric',
    });
  }, [currentYear, currentMonth]);

  // Unique employees from attendance records and leaves for the dropdown filter (Admin/Manager)
  const employeeOptions = useMemo(() => {
    const map = new Map<string, { id: string; name: string; code: string }>();
    records.forEach((r) => {
      if (r.employeeId && r.employeeName) {
        map.set(r.employeeId, { id: r.employeeId, name: r.employeeName, code: r.employeeCode });
      }
    });
    leaves.forEach((l) => {
      if (l.employeeId && l.employeeName) {
        map.set(l.employeeId, { id: l.employeeId, name: l.employeeName, code: l.employeeCode });
      }
    });
    return Array.from(map.values()).sort((a, b) => a.name.localeCompare(b.name));
  }, [records, leaves]);

  // Filter records & leaves by selected employee if chosen
  const filteredRecords = useMemo(() => {
    if (userRole !== 'ADMIN' && currentEmployeeId) {
      return records.filter((r) => r.employeeId === currentEmployeeId);
    }
    if (selectedEmployeeFilter !== 'ALL') {
      return records.filter((r) => r.employeeId === selectedEmployeeFilter);
    }
    return records;
  }, [records, selectedEmployeeFilter, userRole, currentEmployeeId]);

  const filteredLeaves = useMemo(() => {
    if (userRole !== 'ADMIN' && currentEmployeeId) {
      return leaves.filter((l) => l.employeeId === currentEmployeeId);
    }
    if (selectedEmployeeFilter !== 'ALL') {
      return leaves.filter((l) => l.employeeId === selectedEmployeeFilter);
    }
    return leaves;
  }, [leaves, selectedEmployeeFilter, userRole, currentEmployeeId]);

  // Fast lookups by date string (YYYY-MM-DD)
  const holidayMap = useMemo(() => {
    const map = new Map<string, HolidayItem>();
    holidays.forEach((h) => {
      if (h.date) map.set(h.date, h);
    });
    return map;
  }, [holidays]);

  const attendanceByDate = useMemo(() => {
    const map = new Map<string, AttendanceRecord[]>();
    filteredRecords.forEach((r) => {
      if (!map.has(r.date)) map.set(r.date, []);
      map.get(r.date)!.push(r);
    });
    return map;
  }, [filteredRecords]);

  // Calendar matrix calculation: days of current month plus padding days
  const calendarDays = useMemo(() => {
    const formatLocalDate = (year: number, month: number, day: number) => {
      const d = new Date(year, month, day);
      const y = d.getFullYear();
      const m = String(d.getMonth() + 1).padStart(2, '0');
      const date = String(d.getDate()).padStart(2, '0');
      return `${y}-${m}-${date}`;
    };

    const firstDayOfMonth = new Date(currentYear, currentMonth, 1);
    const lastDayOfMonth = new Date(currentYear, currentMonth + 1, 0);

    // Day of week: 0 = Sun, 1 = Mon, ..., 6 = Sat
    // Convert so week starts on Monday: Mon=0, Tue=1, ..., Sun=6
    let startingDayOfWeek = firstDayOfMonth.getDay() - 1;
    if (startingDayOfWeek === -1) startingDayOfWeek = 6;

    const totalDays = lastDayOfMonth.getDate();
    const days: Array<{
      dateStr: string;
      dayNum: number;
      isCurrentMonth: boolean;
      isToday: boolean;
      isWeekend: boolean;
    }> = [];

    // Previous month padding
    const prevMonthLastDay = new Date(currentYear, currentMonth, 0).getDate();
    for (let i = startingDayOfWeek - 1; i >= 0; i--) {
      const d = prevMonthLastDay - i;
      const dateStr = formatLocalDate(currentYear, currentMonth - 1, d);
      const padDate = new Date(currentYear, currentMonth - 1, d);
      const dayOfWeek = padDate.getDay();
      days.push({
        dateStr,
        dayNum: d,
        isCurrentMonth: false,
        isToday: dateStr === todayStr,
        isWeekend: dayOfWeek === 0 || dayOfWeek === 6,
      });
    }

    // Current month days
    for (let d = 1; d <= totalDays; d++) {
      const dateStr = formatLocalDate(currentYear, currentMonth, d);
      const curDate = new Date(currentYear, currentMonth, d);
      const dayOfWeek = curDate.getDay();
      days.push({
        dateStr,
        dayNum: d,
        isCurrentMonth: true,
        isToday: dateStr === todayStr,
        isWeekend: dayOfWeek === 0 || dayOfWeek === 6,
      });
    }

    // Next month padding to fill a complete 35 or 42 grid
    const remaining = (7 - (days.length % 7)) % 7;
    for (let d = 1; d <= remaining; d++) {
      const dateStr = formatLocalDate(currentYear, currentMonth + 1, d);
      const nextDate = new Date(currentYear, currentMonth + 1, d);
      const dayOfWeek = nextDate.getDay();
      days.push({
        dateStr,
        dayNum: d,
        isCurrentMonth: false,
        isToday: dateStr === todayStr,
        isWeekend: dayOfWeek === 0 || dayOfWeek === 6,
      });
    }

    return days;
  }, [currentYear, currentMonth, todayStr]);

  // Helper to check if any employee is on leave on a given date
  const getLeavesForDate = (dateStr: string) => {
    return filteredLeaves.filter((l) => {
      return (
        l.startDate <= dateStr &&
        l.endDate >= dateStr &&
        (l.status === 'APPROVED' || l.status === 'PENDING')
      );
    });
  };

  // Helper to get late records for a given date
  const getLateForDate = (dateStr: string) => {
    const dayRecs = attendanceByDate.get(dateStr) || [];
    return dayRecs.filter(
      (r) =>
        r.status === 'LATE' ||
        (r.checkInTime && r.shiftName && r.checkInTime > '09:30')
    );
  };

  // Information for the currently selected date
  const selectedDateInfo = useMemo(() => {
    if (!selectedDate) return null;

    const [y, m, d] = selectedDate.split('-').map(Number);
    const dateObj = new Date(y, m - 1, d);
    const formattedHeader = dateObj.toLocaleDateString(undefined, {
      weekday: 'long',
      year: 'numeric',
      month: 'long',
      day: 'numeric',
    });

    const holiday = holidayMap.get(selectedDate);
    const dayLeaves = getLeavesForDate(selectedDate);
    const dayLate = getLateForDate(selectedDate);
    const dayRecords = attendanceByDate.get(selectedDate) || [];
    const isWeekend = dateObj.getDay() === 0 || dateObj.getDay() === 6;

    return {
      dateStr: selectedDate,
      formattedHeader,
      isToday: selectedDate === todayStr,
      isWeekend,
      holiday,
      leaves: dayLeaves,
      late: dayLate,
      attendance: dayRecords,
      totalPresent: dayRecords.filter(
        (r) => r.status === 'PRESENT' || r.status === 'WORK_FROM_HOME' || r.status === 'LATE'
      ).length,
    };
  }, [selectedDate, holidayMap, filteredLeaves, attendanceByDate, todayStr]);

  return (
    <div className="bg-white rounded-2xl border border-slate-200 shadow-xs overflow-hidden">
      {/* Calendar Header with navigation & controls */}
      <div className="p-5 border-b border-slate-200 bg-gradient-to-r from-slate-50 via-white to-slate-50 flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-slate-900 text-white flex items-center justify-center shadow-xs">
            <CalendarDays className="w-5 h-5" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h2 className="text-base font-bold text-slate-900">Attendance Calendar & Tracker</h2>
              <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-slate-100 text-slate-600 border border-slate-200 uppercase font-mono">
                Interactive View
              </span>
            </div>
            <p className="text-xs text-slate-500">
              Click any date to view holidays, leave taken, and late arrivals.
            </p>
          </div>
        </div>

        {/* Controls: Prev / Next, Today, and Employee filter */}
        <div className="flex items-center gap-2.5 flex-wrap">
          {userRole === 'ADMIN' && employeeOptions.length > 0 && (
            <div className="flex items-center gap-1.5 bg-white border border-slate-200 rounded-xl px-2.5 py-1.5 shadow-2xs">
              <User className="w-3.5 h-3.5 text-slate-400" />
              <select
                value={selectedEmployeeFilter}
                onChange={(e) => setSelectedEmployeeFilter(e.target.value)}
                className="text-xs font-semibold text-slate-800 bg-transparent focus:outline-none cursor-pointer pr-1"
              >
                <option value="ALL">All Employees (Company View)</option>
                {employeeOptions.map((emp) => (
                  <option key={emp.id} value={emp.id}>
                    {emp.name} ({emp.code})
                  </option>
                ))}
              </select>
            </div>
          )}

          <div className="flex items-center gap-1 bg-white border border-slate-200 rounded-xl p-1 shadow-2xs">
            <button
              onClick={prevMonth}
              title="Previous Month"
              className="p-1.5 hover:bg-slate-100 text-slate-600 rounded-lg transition cursor-pointer"
            >
              <ChevronLeft className="w-4 h-4" />
            </button>
            <span className="text-xs font-bold font-mono text-slate-800 px-2 min-w-[120px] text-center">
              {monthName}
            </span>
            <button
              onClick={nextMonth}
              title="Next Month"
              className="p-1.5 hover:bg-slate-100 text-slate-600 rounded-lg transition cursor-pointer"
            >
              <ChevronRight className="w-4 h-4" />
            </button>
          </div>

          <button
            onClick={goToToday}
            className="px-3 py-1.5 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 text-xs font-semibold shadow-2xs transition cursor-pointer"
          >
            Today
          </button>
        </div>
      </div>

      {/* Legend Bar */}
      <div className="px-5 py-2.5 bg-slate-50/80 border-b border-slate-200/80 flex items-center justify-between flex-wrap gap-3 text-[11px] text-slate-600">
        <div className="flex items-center gap-4 flex-wrap">
          <span className="font-semibold text-slate-500 uppercase tracking-wider text-[10px]">
            Indicators:
          </span>
          <div className="flex items-center gap-1.5">
            <span className="w-2.5 h-2.5 rounded-full bg-emerald-500 ring-2 ring-emerald-100" />
            <span className="font-medium text-emerald-900">Present</span>
          </div>
          <div className="flex items-center gap-1.5">
            <span className="w-2.5 h-2.5 rounded-full bg-amber-500 ring-2 ring-amber-100" />
            <span className="font-medium text-amber-900">Late Arrival</span>
          </div>
          <div className="flex items-center gap-1.5">
            <span className="w-2.5 h-2.5 rounded-full bg-purple-500 ring-2 ring-purple-100" />
            <span className="font-medium text-purple-900">On Leave</span>
          </div>
          <div className="flex items-center gap-1.5">
            <span className="w-2.5 h-2.5 rounded-full bg-teal-500 ring-2 ring-teal-100" />
            <span className="font-medium text-teal-900">Company Holiday</span>
          </div>
          <div className="flex items-center gap-1.5">
            <span className="w-2.5 h-2.5 rounded-full bg-slate-300" />
            <span className="text-slate-400">Weekend</span>
          </div>
        </div>

        <div className="text-[11px] text-slate-500 font-mono">
          Selected: <span className="font-bold text-slate-800">{selectedDate || 'None'}</span>
        </div>
      </div>

      {/* Main Grid & Inspector Split Layout */}
      <div className="grid grid-cols-1 lg:grid-cols-12 divide-y lg:divide-y-0 lg:divide-x divide-slate-200">
        {/* Left: Monthly Calendar Grid (7 columns) */}
        <div className="lg:col-span-8 p-4 sm:p-5">
          {/* Day of week headers */}
          <div className="grid grid-cols-7 gap-1 sm:gap-2 mb-2 text-center text-[11px] font-bold uppercase tracking-wider text-slate-400 font-mono">
            <div>Mon</div>
            <div>Tue</div>
            <div>Wed</div>
            <div>Thu</div>
            <div>Fri</div>
            <div className="text-slate-300">Sat</div>
            <div className="text-slate-300">Sun</div>
          </div>

          {/* Days Grid */}
          <div className="grid grid-cols-7 gap-1 sm:gap-2">
            {calendarDays.map((day, idx) => {
              const holiday = holidayMap.get(day.dateStr);
              const dayLeaves = getLeavesForDate(day.dateStr);
              const dayLate = getLateForDate(day.dateStr);
              const dayAttendance = attendanceByDate.get(day.dateStr) || [];
              const isSelected = selectedDate === day.dateStr;

              const hasHoliday = !!holiday;
              const hasLeave = dayLeaves.length > 0;
              const hasLate = dayLate.length > 0;
              const hasPresent = dayAttendance.length > 0;

              return (
                <button
                  key={`cal-cell-${day.dateStr}-${idx}`}
                  onClick={() => setSelectedDate(day.dateStr)}
                  className={`min-h-[76px] sm:min-h-[88px] p-1.5 sm:p-2 rounded-xl text-left flex flex-col justify-between transition-all relative border cursor-pointer ${
                    isSelected
                      ? 'ring-2 ring-slate-900 bg-slate-50 border-slate-900 shadow-sm z-10'
                      : day.isCurrentMonth
                      ? 'bg-white hover:bg-slate-50/80 border-slate-200/80'
                      : 'bg-slate-50/40 text-slate-400 border-slate-100 hover:bg-slate-50'
                  } ${day.isWeekend && day.isCurrentMonth && !isSelected ? 'bg-slate-50/50' : ''}`}
                >
                  {/* Top row: day number and today dot */}
                  <div className="flex items-center justify-between w-full">
                    <span
                      className={`text-xs font-mono font-bold leading-none ${
                        day.isToday
                          ? 'w-6 h-6 rounded-full bg-slate-900 text-white flex items-center justify-center text-[11px]'
                          : isSelected
                          ? 'text-slate-900 font-black'
                          : day.isCurrentMonth
                          ? 'text-slate-700'
                          : 'text-slate-400'
                      }`}
                    >
                      {day.dayNum}
                    </span>

                    {/* Tiny badges count on top right */}
                    <div className="flex items-center gap-0.5">
                      {hasHoliday && (
                        <span className="w-1.5 h-1.5 rounded-full bg-teal-500" title="Holiday" />
                      )}
                      {hasLeave && (
                        <span className="w-1.5 h-1.5 rounded-full bg-purple-500" title="Leave taken" />
                      )}
                      {hasLate && (
                        <span className="w-1.5 h-1.5 rounded-full bg-amber-500" title="Late arrival" />
                      )}
                    </div>
                  </div>

                  {/* Day cell body tags */}
                  <div className="mt-1 space-y-1 w-full overflow-hidden">
                    {/* Holiday Chip */}
                    {hasHoliday && (
                      <div className="truncate px-1.5 py-0.5 bg-teal-50 border border-teal-200 text-teal-800 rounded text-[9px] font-bold flex items-center gap-1">
                        <Sparkles className="w-2.5 h-2.5 shrink-0 text-teal-600" />
                        <span className="truncate">{holiday.name}</span>
                      </div>
                    )}

                    {/* Leave Chip */}
                    {hasLeave && (
                      <div className="truncate px-1.5 py-0.5 bg-purple-50 border border-purple-200 text-purple-800 rounded text-[9px] font-bold flex items-center gap-1">
                        <Palmtree className="w-2.5 h-2.5 shrink-0 text-purple-600" />
                        <span className="truncate">
                          {selectedEmployeeFilter === 'ALL' && userRole === 'ADMIN'
                            ? `${dayLeaves.length} on leave`
                            : `${dayLeaves[0]?.leaveType || 'Leave'}`}
                        </span>
                      </div>
                    )}

                    {/* Late Arrival Chip */}
                    {hasLate && (
                      <div className="truncate px-1.5 py-0.5 bg-amber-50 border border-amber-200 text-amber-800 rounded text-[9px] font-bold flex items-center gap-1">
                        <AlertTriangle className="w-2.5 h-2.5 shrink-0 text-amber-600" />
                        <span className="truncate">
                          {selectedEmployeeFilter === 'ALL' && userRole === 'ADMIN'
                            ? `${dayLate.length} late`
                            : `Late: ${dayLate[0]?.checkInTime || 'Past 9:30'}`}
                        </span>
                      </div>
                    )}

                    {/* Present Chip if neither late nor leave */}
                    {hasPresent && !hasLate && (
                      <div className="truncate px-1.5 py-0.5 bg-emerald-50 text-emerald-800 rounded text-[9px] font-semibold flex items-center gap-1">
                        <CheckCircle2 className="w-2.5 h-2.5 shrink-0 text-emerald-600" />
                        <span className="truncate">
                          {selectedEmployeeFilter === 'ALL' && userRole === 'ADMIN'
                            ? `${dayAttendance.length} present`
                            : `${dayAttendance[0]?.effectiveWorkingHours || 8}h worked`}
                        </span>
                      </div>
                    )}
                  </div>
                </button>
              );
            })}
          </div>
        </div>

        {/* Right: Date Details Inspection Panel (5 columns) */}
        <div className="lg:col-span-4 p-5 bg-slate-50/50 flex flex-col justify-between">
          {selectedDateInfo ? (
            <div className="space-y-4">
              {/* Selected Date Header */}
              <div className="pb-3 border-b border-slate-200">
                <div className="flex items-center justify-between">
                  <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400 font-mono">
                    Date Details & Audit
                  </span>
                  {selectedDateInfo.isToday && (
                    <span className="px-2 py-0.5 bg-emerald-100 text-emerald-800 text-[10px] font-bold rounded-full">
                      Today
                    </span>
                  )}
                  {selectedDateInfo.isWeekend && !selectedDateInfo.isToday && (
                    <span className="px-2 py-0.5 bg-slate-200 text-slate-700 text-[10px] font-medium rounded-full">
                      Weekend
                    </span>
                  )}
                </div>
                <h3 className="text-base font-bold text-slate-900 mt-1">
                  {selectedDateInfo.formattedHeader}
                </h3>
              </div>

              {/* 1. Holiday Section */}
              {selectedDateInfo.holiday ? (
                <div className="bg-teal-50/90 border border-teal-200 rounded-xl p-3.5 space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="inline-flex items-center gap-1.5 text-xs font-bold text-teal-900">
                      <Sparkles className="w-4 h-4 text-teal-600" />
                      Official Company Holiday
                    </span>
                    <span className="px-2 py-0.5 rounded text-[10px] font-bold uppercase font-mono bg-teal-200/80 text-teal-800">
                      {selectedDateInfo.holiday.type}
                    </span>
                  </div>
                  <p className="text-sm font-black text-teal-950">
                    {selectedDateInfo.holiday.name}
                  </p>
                  <p className="text-xs text-teal-800/90 leading-relaxed">
                    {selectedDateInfo.holiday.description || 'Mandatory public holiday for all offices.'}
                  </p>
                </div>
              ) : null}

              {/* 2. Leave Taken Section */}
              {selectedDateInfo.leaves.length > 0 ? (
                <div className="bg-purple-50/90 border border-purple-200 rounded-xl p-3.5 space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="inline-flex items-center gap-1.5 text-xs font-bold text-purple-900">
                      <Palmtree className="w-4 h-4 text-purple-600" />
                      Leave / Time-Off ({selectedDateInfo.leaves.length})
                    </span>
                    <span className="text-[10px] font-mono text-purple-700 bg-purple-200/60 px-2 py-0.5 rounded">
                      {selectedDateInfo.leaves.length} on leave
                    </span>
                  </div>

                  <div className="space-y-2 max-h-48 overflow-y-auto pr-1">
                    {selectedDateInfo.leaves.map((leave) => (
                      <div
                        key={leave._id}
                        className="bg-white rounded-lg p-2.5 border border-purple-100 shadow-2xs text-xs space-y-1"
                      >
                        <div className="flex items-center justify-between">
                          <span className="font-bold text-slate-900">
                            {leave.employeeName}
                          </span>
                          <span
                            className={`px-1.5 py-0.5 rounded text-[10px] font-bold uppercase font-mono ${
                              leave.status === 'APPROVED'
                                ? 'bg-emerald-100 text-emerald-800'
                                : 'bg-amber-100 text-amber-800'
                            }`}
                          >
                            {leave.status}
                          </span>
                        </div>
                        <div className="text-[11px] text-slate-500 flex items-center justify-between">
                          <span>
                            Type:{' '}
                            <strong className="text-purple-700 font-semibold">
                              {leave.leaveType} Leave
                            </strong>
                            {leave.isHalfDay ? ' (Half Day)' : ''}
                          </span>
                          <span className="font-mono text-slate-400">
                            Code: {leave.employeeCode}
                          </span>
                        </div>
                        {leave.reason && (
                          <p className="text-[11px] text-slate-600 italic bg-slate-50 p-1.5 rounded">
                            "{leave.reason}"
                          </p>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              ) : null}

              {/* 3. Late Arrivals Section */}
              {selectedDateInfo.late.length > 0 ? (
                <div className="bg-amber-50/90 border border-amber-200 rounded-xl p-3.5 space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="inline-flex items-center gap-1.5 text-xs font-bold text-amber-900">
                      <AlertTriangle className="w-4 h-4 text-amber-600" />
                      Late Arrivals ({selectedDateInfo.late.length})
                    </span>
                    <span className="text-[10px] font-mono text-amber-800 bg-amber-200/70 px-2 py-0.5 rounded font-bold">
                      Flagged Late
                    </span>
                  </div>

                  <div className="space-y-2 max-h-48 overflow-y-auto pr-1">
                    {selectedDateInfo.late.map((rec) => (
                      <div
                        key={rec._id}
                        className="bg-white rounded-lg p-2.5 border border-amber-100 shadow-2xs text-xs space-y-1"
                      >
                        <div className="flex items-center justify-between">
                          <span className="font-bold text-slate-900">
                            {rec.employeeName}
                          </span>
                          <span className="px-1.5 py-0.5 rounded text-[10px] font-bold font-mono bg-rose-100 text-rose-800">
                            Clocked: {rec.checkInTime || 'Late'}
                          </span>
                        </div>
                        <div className="text-[11px] text-slate-500 flex items-center justify-between">
                          <span>Shift: {rec.shiftName || 'Standard 09:00 - 18:00'}</span>
                          <span className="font-mono">{rec.department}</span>
                        </div>
                        {rec.isRegularized && (
                          <span className="inline-block text-[10px] font-semibold text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded">
                            ✓ Regularized: {rec.regularizationReason || 'Approved by Manager'}
                          </span>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              ) : null}

              {/* 4. Regular On-Duty Overview */}
              {selectedDateInfo.attendance.length > 0 && selectedDateInfo.late.length === 0 && (
                <div className="bg-emerald-50/80 border border-emerald-200 rounded-xl p-3.5 space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="inline-flex items-center gap-1.5 text-xs font-bold text-emerald-900">
                      <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                      Attendance On Duty
                    </span>
                    <span className="text-[10px] font-bold text-emerald-800 bg-emerald-200/60 px-2 py-0.5 rounded font-mono">
                      {selectedDateInfo.attendance.length} Logged
                    </span>
                  </div>
                  <p className="text-xs text-emerald-800">
                    All staff checked in on time without tardiness flags.
                  </p>
                  <div className="text-[11px] text-emerald-700 space-y-1 mt-1">
                    {selectedDateInfo.attendance.slice(0, 3).map((r) => (
                      <div key={r._id} className="flex justify-between border-t border-emerald-100 pt-1">
                        <span>{r.employeeName}</span>
                        <span className="font-mono font-semibold">
                          {r.checkInTime} - {r.checkOutTime || 'Active'} ({r.effectiveWorkingHours}h)
                        </span>
                      </div>
                    ))}
                    {selectedDateInfo.attendance.length > 3 && (
                      <p className="text-[10px] text-emerald-600 italic">
                        + {selectedDateInfo.attendance.length - 3} more staff present
                      </p>
                    )}
                  </div>
                </div>
              )}

              {/* 5. Clean Empty State for Normal Days */}
              {!selectedDateInfo.holiday &&
                selectedDateInfo.leaves.length === 0 &&
                selectedDateInfo.late.length === 0 &&
                selectedDateInfo.attendance.length === 0 && (
                  <div className="p-4 rounded-xl border border-dashed border-slate-200 text-center space-y-2 bg-white">
                    <Info className="w-5 h-5 text-slate-300 mx-auto" />
                    <p className="text-xs font-semibold text-slate-600">
                      {selectedDateInfo.isWeekend
                        ? 'Official Weekend (No scheduled shift)'
                        : 'No Special Events or Anomalies'}
                    </p>
                    <p className="text-[11px] text-slate-400">
                      No holidays, approved leaves, or late arrivals recorded for this date.
                    </p>
                  </div>
                )}
            </div>
          ) : (
            <div className="p-6 text-center text-xs text-slate-400">
              Select any date on the calendar to view details.
            </div>
          )}

          {/* Bottom Action: Filter timesheet for this date */}
          {selectedDate && onFilterByDate && (
            <div className="pt-4 mt-4 border-t border-slate-200">
              <button
                onClick={() => onFilterByDate(selectedDate)}
                className="w-full py-2.5 px-3 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold flex items-center justify-center gap-2 transition cursor-pointer shadow-xs"
              >
                <span>Filter Timesheet for {selectedDate}</span>
                <ArrowRight className="w-3.5 h-3.5" />
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
