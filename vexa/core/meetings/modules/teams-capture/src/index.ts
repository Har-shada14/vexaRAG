/**
 * @vexa/teams-capture — MS Teams' contribution to the mixed lane.
 *
 * Like Zoom, Teams delivers one mixed audio stream (captured by
 * @vexa/mixed-capture-core); this module provides the WHO signal:
 *   - createTeamsSpeakers: watches Teams' voice-level "blue-square" outline to
 *     detect the active speaker → a mixed-capture.v1 `hint` (kind 'dom-outline').
 *   - createTeamsCaptionHints (COR-14/WEEK-30): reads Teams' live-captions DOM
 *     (author + text) → a mixed-capture.v1 `hint` (kind 'caption').
 *   - createTeamsChat: reads the chat panel (content tier).
 */
export {
  createTeamsSpeakers,
  teamsParticipantSelectors,
  teamsNameSelectors,
  teamsParticipantIdSelectors,
  teamsMeetingContainerSelectors,
  createTeamsCaptionHints,
} from './msteams-speakers.js';
export type { TeamsSpeakers, TeamsSpeakersOptions, TeamsSpeakerIdentity, TeamsCaptionHints, TeamsCaptionHintsOptions } from './msteams-speakers.js';
export { createTeamsChat } from './teams-chat.js';
export type { TeamsChat, TeamsChatMessage } from './teams-chat.js';
