// Calendar parts stay local. A calendar date has no time of day or UTC offset.
export type CalendarDate = { day: number; month: number; year: number };

export function lastMonth(year: number, maxDate: CalendarDate) {
  return year === maxDate.year ? maxDate.month : 12;
}

export function lastDay(year: number, month: number, maxDate: CalendarDate) {
  if (year === maxDate.year && month === maxDate.month) return maxDate.day;
  return new Date(year, month, 0).getDate();
}

// Apply a single column edit to the latest value. This also handles a
// shortened month or a year whose available dates end at maxDate.
export function changeDatePart(
  date: CalendarDate,
  part: keyof CalendarDate,
  value: number,
  firstYear: number,
  maxDate: CalendarDate,
): CalendarDate {
  const next = { ...date, [part]: value };
  const year = Math.max(firstYear, Math.min(next.year, maxDate.year));
  const month = Math.max(1, Math.min(next.month, lastMonth(year, maxDate)));
  const day = Math.max(1, Math.min(next.day, lastDay(year, month, maxDate)));
  return { year, month, day };
}
