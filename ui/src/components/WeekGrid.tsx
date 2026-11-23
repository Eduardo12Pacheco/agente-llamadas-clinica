import clsx from "clsx";
import { useMemo } from "react";

export interface GridAppointment {
  id: string;
  start_at: string;
  end_at: string;
  title: string;
  subtitle?: string;
  status: string;
}

interface Positioned extends GridAppointment {
  top: number;
  height: number;
  lane: number;
  lanes: number;
}

const DAY_START_MIN = 8 * 60;
const DAY_END_MIN = 19 * 60;
const SLOT_MIN = 15;
const SLOT_PX = 16;
const DAY_MS = 24 * 60 * 60 * 1000;
const WEEKDAYS = 6;

const zoneFormat = new Intl.DateTimeFormat("en-CA", {
  timeZone: "America/Guayaquil",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  hour12: false,
});

export interface WallClock {
  year: number;
  month: number;
  day: number;
  minutes: number;
}

/** Convert an ISO instant to Guayaquil wall-clock components. */
export function guayaquilWallClock(iso: string): WallClock {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return { year: 0, month: 0, day: 0, minutes: 0 };
  const parts = zoneFormat.formatToParts(date);
  const read = (type: string): number => {
    const value = parts.find((part) => part.type === type)?.value;
    return value === undefined ? 0 : Number(value);
  };
  return {
    year: read("year"),
    month: read("month"),
    day: read("day"),
    minutes: (read("hour") % 24) * 60 + read("minute"),
  };
}

function dayKey(year: number, month: number, day: number): string {
  return `${year}-${String(month).padStart(2, "0")}-${String(day).padStart(2, "0")}`;
}

function weekDays(weekStart: Date): Array<{ key: string; date: Date }> {
  const days: Array<{ key: string; date: Date }> = [];
  for (let index = 0; index < WEEKDAYS; index += 1) {
    const date = new Date(weekStart.getTime() + index * DAY_MS);
    days.push({
      key: dayKey(date.getFullYear(), date.getMonth() + 1, date.getDate()),
      date,
    });
  }
  return days;
}

function position(items: GridAppointment[]): Positioned[] {
  const parsed = items
    .map((item) => {
      const start = guayaquilWallClock(item.start_at);
      const end = guayaquilWallClock(item.end_at);
      return {
        item,
        start: Math.max(DAY_START_MIN, start.minutes),
        end: Math.min(DAY_END_MIN, end.minutes),
        day: dayKey(start.year, start.month, start.day),
      };
    })
    .filter((entry) => entry.end > entry.start)
    .sort((a, b) => a.start - b.start || a.end - b.end);

  const result: Positioned[] = [];
  let cluster: typeof parsed = [];
  let clusterEnd = -1;

  const flush = () => {
    if (cluster.length === 0) return;
    const laneEnds: number[] = [];
    const lanes = cluster.map((entry) => {
      let lane = laneEnds.findIndex((end) => end <= entry.start);
      if (lane === -1) {
        lane = laneEnds.length;
        laneEnds.push(entry.end);
      } else {
        laneEnds[lane] = entry.end;
      }
      return { entry, lane };
    });
    const laneCount = Math.max(1, laneEnds.length);
    for (const { entry, lane } of lanes) {
      result.push({
        ...entry.item,
        top: ((entry.start - DAY_START_MIN) / SLOT_MIN) * SLOT_PX,
        height: Math.max(18, ((entry.end - entry.start) / SLOT_MIN) * SLOT_PX - 2),
        lane,
        lanes: laneCount,
      });
    }
    cluster = [];
    clusterEnd = -1;
  };

  for (const entry of parsed) {
    if (cluster.length > 0 && entry.start >= clusterEnd) flush();
    cluster.push(entry);
    clusterEnd = Math.max(clusterEnd, entry.end);
  }
  flush();
  return result;
}

const statusClasses: Record<string, string> = {
  scheduled: "bg-accent-soft text-accent border-accent/40",
  completed: "bg-success-soft text-success-fg border-success/40",
  cancelled: "bg-surface-2 text-muted border-border line-through",
  no_show: "bg-warning-soft text-warning-fg border-warning/40",
};

export function WeekGrid({
  weekStart,
  appointments,
  dayLabels,
  onSelect,
  openLabel,
}: {
  weekStart: Date;
  appointments: GridAppointment[];
  dayLabels: string[];
  onSelect?: (id: string) => void;
  openLabel?: (appointment: GridAppointment) => string;
}) {
  const days = useMemo(() => weekDays(weekStart), [weekStart]);
  const grouped = useMemo(() => {
    const map = new Map<string, GridAppointment[]>();
    for (const appointment of appointments) {
      const wall = guayaquilWallClock(appointment.start_at);
      const key = dayKey(wall.year, wall.month, wall.day);
      const list = map.get(key) ?? [];
      list.push(appointment);
      map.set(key, list);
    }
    return map;
  }, [appointments]);

  const rows = (DAY_END_MIN - DAY_START_MIN) / SLOT_MIN;

  return (
    <div className="min-h-0 flex-1 overflow-auto rounded-md border border-border bg-surface">
      <div className="flex min-w-[820px]">
        <div className="w-14 shrink-0 border-r border-border">
          <div className="h-9 border-b border-border" />
          <div className="relative" style={{ height: rows * SLOT_PX }}>
            {Array.from({ length: 11 }, (_, index) => (
              <span
                key={index}
                className="absolute right-2 type-caption text-subtle"
                style={{ top: index * 4 * SLOT_PX - 8 }}
              >
                {String(8 + index).padStart(2, "0")}:00
              </span>
            ))}
          </div>
        </div>
        {days.map((day, dayIndex) => {
          const items = grouped.get(day.key) ?? [];
          return (
            <div key={day.key} className="min-w-0 flex-1 border-r border-border last:border-r-0">
              <div className="flex h-9 items-center justify-center gap-1 border-b border-border type-caption">
                <span className="text-muted">{dayLabels[dayIndex]}</span>
                <span className="tabular text-subtle">{day.date.getDate()}</span>
              </div>
              <div className="relative" style={{ height: rows * SLOT_PX }}>
                {Array.from({ length: 11 }, (_, index) => (
                  <div
                    key={index}
                    className="absolute inset-x-0 border-t border-border/60"
                    style={{ top: index * 4 * SLOT_PX }}
                    aria-hidden="true"
                  />
                ))}
                {position(items).map((appointment) => (
                  <button
                    key={appointment.id}
                    type="button"
                    onClick={() => onSelect?.(appointment.id)}
                    aria-label={openLabel?.(appointment) ?? appointment.title}
                    className={clsx(
                      "absolute overflow-hidden rounded-sm border p-1 text-left type-caption",
                      "focus-visible:outline-none focus-visible:shadow-[var(--focus-ring)]",
                      statusClasses[appointment.status] ?? "bg-accent-soft text-accent",
                    )}
                    style={{
                      top: appointment.top,
                      height: appointment.height,
                      left: `${(appointment.lane * 100) / appointment.lanes}%`,
                      width: `${100 / appointment.lanes}%`,
                    }}
                    title={`${appointment.title}${appointment.subtitle ? ` · ${appointment.subtitle}` : ""}`}
                  >
                    <span className="block truncate font-medium">{appointment.title}</span>
                    {appointment.height >= 32 && appointment.subtitle ? (
                      <span className="block truncate opacity-80">{appointment.subtitle}</span>
                    ) : null}
                  </button>
                ))}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

export { DAY_START_MIN, DAY_END_MIN, SLOT_MIN, SLOT_PX, position as layoutDay };
