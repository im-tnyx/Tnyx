import { changeDatePart, type CalendarDate } from '../../core/calendar';

export type BirthDate = CalendarDate;
export const firstYear = 1940;
export const sampleDate: BirthDate = { day: 15, month: 6, year: 2000 };

export function localToday(now = new Date()): BirthDate {
  return {
    day: now.getDate(),
    month: now.getMonth() + 1,
    year: now.getFullYear(),
  };
}

export function changeBirthDate(
  date: BirthDate,
  part: keyof BirthDate,
  value: number,
  today: BirthDate,
): BirthDate {
  return changeDatePart(date, part, value, firstYear, today);
}

export function ageInYears(date: BirthDate, today: BirthDate) {
  const beforeBirthday =
    today.month < date.month ||
    (today.month === date.month && today.day < date.day);
  return today.year - date.year - (beforeBirthday ? 1 : 0);
}
