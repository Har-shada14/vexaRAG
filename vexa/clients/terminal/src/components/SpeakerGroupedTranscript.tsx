"use client";
/**
 * Speaker-Grouped Transcript View
 * Groups transcription segments by speaker for clear, person-by-person visibility
 * Shows each attendee's statements grouped together with real names when available
 */
import { useState, useMemo } from "react";
import { Icon } from "../ui-kit";

interface TranscriptSegment {
  id: string;
  speaker: string;
  text: string;
  start_time?: number;
  end_time?: number;
}

interface SpeakerGroup {
  name: string;
  segments: TranscriptSegment[];
  color: string;
}

const SPEAKER_COLORS = [
  "var(--blue)",
  "var(--green)",
  "var(--violet)",
  "var(--accent)",
  "var(--orange)",
  "var(--red)",
];

export function SpeakerGroupedTranscript({ segments }: { segments: TranscriptSegment[] }) {
  const [expandedSpeaker, setExpandedSpeaker] = useState<string | null>(null);

  // Group segments by speaker
  const speakerGroups = useMemo(() => {
    const groups: Map<string, TranscriptSegment[]> = new Map();

    segments.forEach((segment) => {
      const speaker = segment.speaker || "Unknown Speaker";
      if (!groups.has(speaker)) {
        groups.set(speaker, []);
      }
      groups.get(speaker)?.push(segment);
    });

    // Convert to array and add colors
    return Array.from(groups.entries()).map((entry, index) => ({
      name: entry[0],
      segments: entry[1],
      color: SPEAKER_COLORS[index % SPEAKER_COLORS.length],
    }));
  }, [segments]);

  // Sort by speaker name for consistency
  const sortedGroups = [...speakerGroups].sort((a, b) => a.name.localeCompare(b.name));

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      {/* Header */}
      <div style={{ fontSize: 14, color: "var(--t2)", fontWeight: 600 }}>
        Speaker Breakdown • {sortedGroups.length} attendee{sortedGroups.length !== 1 ? "s" : ""}
      </div>

      {/* Speaker Groups */}
      {sortedGroups.map((group) => (
        <div key={group.name} style={{
          border: `1px solid var(--line2)`,
          borderRadius: 12,
          overflow: "hidden",
          background: "var(--panel)"
        }}>
          {/* Speaker Header */}
          <button
            onClick={() => setExpandedSpeaker(expandedSpeaker === group.name ? null : group.name)}
            style={{
              width: "100%",
              padding: "12px 14px",
              background: "var(--panel2)",
              border: "none",
              cursor: "pointer",
              display: "flex",
              alignItems: "center",
              gap: 10,
              color: "var(--t1)",
              fontSize: 14,
              fontWeight: 600,
              transition: "background 0.15s"
            }}
            onMouseEnter={(e) => (e.currentTarget.style.background = "var(--line)")}
            onMouseLeave={(e) => (e.currentTarget.style.background = "var(--panel2)")}
          >
            {/* Color indicator */}
            <div style={{
              width: 12,
              height: 12,
              borderRadius: "50%",
              background: group.color,
              flex: "none"
            }} />

            {/* Speaker name */}
            <span style={{ flex: 1, textAlign: "left" }}>
              👤 {group.name}
            </span>

            {/* Statement count */}
            <span style={{
              fontSize: 12,
              color: "var(--t3)",
              background: "var(--bg)",
              padding: "2px 8px",
              borderRadius: 6,
              flex: "none"
            }}>
              {group.segments.length} statement{group.segments.length !== 1 ? "s" : ""}
            </span>

            {/* Expand icon */}
            <Icon
              name="chevR"
              size={14}
              style={{
                color: "var(--t3)",
                transition: "transform 0.15s",
                transform: expandedSpeaker === group.name ? "rotate(90deg)" : "rotate(0deg)",
                flex: "none"
              }}
            />
          </button>

          {/* Expanded Content */}
          {expandedSpeaker === group.name && (
            <div style={{ padding: "12px 14px", display: "flex", flexDirection: "column", gap: 12 }}>
              {group.segments.map((segment, idx) => (
                <div key={segment.id || idx} style={{
                  paddingLeft: 12,
                  borderLeft: `2px solid ${group.color}`,
                  display: "flex",
                  flexDirection: "column",
                  gap: 4
                }}>
                  {/* Timestamp (if available) */}
                  {segment.start_time !== undefined && (
                    <div style={{
                      fontSize: 11,
                      color: "var(--t3)",
                      fontFamily: "var(--mono)"
                    }}>
                      {formatTimestamp(segment.start_time)}
                    </div>
                  )}

                  {/* Statement */}
                  <div style={{
                    fontSize: 13,
                    color: "var(--t1)",
                    lineHeight: 1.5,
                    whiteSpace: "pre-wrap"
                  }}>
                    {segment.text}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      ))}

      {/* Empty state */}
      {sortedGroups.length === 0 && (
        <div style={{
          padding: 24,
          textAlign: "center",
          color: "var(--t3)",
          fontSize: 13
        }}>
          No transcription available yet
        </div>
      )}
    </div>
  );
}

function formatTimestamp(seconds: number): string {
  const mins = Math.floor(seconds / 60);
  const secs = Math.floor(seconds % 60);
  return `${mins.toString().padStart(2, "0")}:${secs.toString().padStart(2, "0")}`;
}
