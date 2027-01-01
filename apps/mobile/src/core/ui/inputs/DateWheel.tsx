import { lastDay, lastMonth, type CalendarDate } from '../../calendar';
import { WheelPicker } from './WheelPicker';

const months = [
  'Jan',
  'Feb',
  'Mar',
  'Apr',
  'May',
  'Jun',
  'Jul',
  'Aug',
  'Sep',
  'Oct',
  'Nov',
  'Dec',
];

type DateWheelProps = {
  date: CalendarDate;
  firstYear: number;
  maxDate: CalendarDate;
  onSelect: (part: keyof CalendarDate, value: number) => void;
};

export function DateWheel({
  date,
  firstYear,
  maxDate,
  onSelect,
}: DateWheelProps) {
  const days = lastDay(date.year, date.month, maxDate);
  return (
    <WheelPicker
      columns={[
        {
          id: 'day',
          label: 'Day',
          items: Array.from({ length: days }, (_, i) => String(i + 1)),
          index: date.day - 1,
          onSelect: (i) => onSelect('day', i + 1),
        },
        {
          id: 'month',
          label: 'Month',
          items: months.slice(0, lastMonth(date.year, maxDate)),
          index: date.month - 1,
          onSelect: (i) => onSelect('month', i + 1),
        },
        {
          id: 'year',
          label: 'Year',
          items: Array.from({ length: maxDate.year - firstYear + 1 }, (_, i) =>
            String(firstYear + i),
          ),
          index: date.year - firstYear,
          onSelect: (i) => onSelect('year', firstYear + i),
        },
      ]}
    />
  );
}
