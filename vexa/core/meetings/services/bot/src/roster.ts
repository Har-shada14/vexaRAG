/**
 * The observed-attendee accumulator — mirrors stt-faults.ts's shape exactly (record/report,
 * `report()` typed for `OrchestratorDeps`'s terminal-merge convention).
 *
 * Root cause this exists for: a calendar-synced meeting's attendee list comes from the calendar
 * invite (meeting-api's calendar_sync), which is EMPTY for a pasted-link join and can ALSO be
 * empty for a calendar-synced one whose feed omitted attendee data (a privacy property of some
 * ICS feed types — see calendar_sync/google_calendar.py's module docstring). This is a SECOND,
 * independent source: names the bot itself observed rendered in the meeting UI (Teams' roster/
 * tile DOM, via @vexa/teams-capture's getRoster()) — present whether or not any calendar data
 * exists at all. It has NO email (the bot only sees a display name), so it rides a distinctly
 * named field (`observed_attendees`) rather than merging into calendar-sourced `attendees`.
 *
 * A roster is a set, not a log: someone seen once during the meeting attended it, whether or
 * not they were still on screen at the exact moment the meeting ended — so `record()` UNIONS
 * every snapshot rather than replacing the latest one.
 */

export interface RosterAccumulator {
  /** Merge one roster snapshot (names currently rendered in the meeting UI) into the running
   *  set. Never throws. */
  record(names: string[]): void;
  /** The lifecycle.v1 fragment to merge onto the terminal event, or undefined if nothing was
   *  ever observed (no supported platform, or the page-side watcher never got a name). Shaped
   *  for `OrchestratorDeps.observedAttendees`. */
  report(): Record<string, unknown> | undefined;
}

export function createRosterAccumulator(): RosterAccumulator {
  const seen = new Set<string>();

  return {
    record(names: string[]): void {
      try {
        for (const raw of names ?? []) {
          const name = (raw ?? '').trim();
          if (name) seen.add(name);
        }
      } catch { /* an accumulator must never break the path that reports to it */ }
    },
    report(): Record<string, unknown> | undefined {
      if (seen.size === 0) return undefined;
      return { observed_attendees: [...seen].sort().map((name) => ({ name })) };
    },
  };
}
