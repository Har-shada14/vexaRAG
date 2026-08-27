/**
 * MS Teams speaker attribution ("blue squares") — THE shared implementation.
 *
 * Pure browser code (no Node, no Playwright, no cross-file imports — the bot
 * bundles this file standalone). Consumed by BOTH:
 *  - the bot: bundled into browser-utils.global.js; msteams/recording.ts's
 *    page.evaluate instantiates it instead of inlining the detector.
 *  - the extension: imported by inpage.ts on Teams hosts; hints label the
 *    mixed tabCapture track.
 *
 * TWO independent hint sources live here (COR-14/WEEK-30):
 *  - createTeamsSpeakers: `[data-tid="voice-level-stream-outline"]` presence (the
 *    tile emits a voice-level signal) + `vdi-frame-occlusion` class on it or an
 *    ancestor (= actively speaking). NO caption dependency — captions may be
 *    disabled. Debounced start/stop per participant → 'dom-outline' hints.
 *  - createTeamsCaptionHints: Teams' live-captions DOM (author + text per line)
 *    → 'caption' hints. A real name bound to real utterance text, independent of
 *    whether a participant's own tile/roster-row ever renders — see its own
 *    docstring below for why this is what lets attribution scale regardless of
 *    meeting size and hold up under fast turn-taking.
 * Both feed the SAME ChunkedTranscriber name binder (@vexa/mixed-pipeline's
 * ClusterNameBinder already supports both kinds; only the caption PRODUCER was
 * missing before COR-14/WEEK-30).
 *
 * This module OWNS the Teams speaker-detection selectors (single source —
 * platforms/msteams/selectors.ts re-exports from here).
 */

export const teamsParticipantSelectors: string[] = [
  '[data-tid*="participant"]',
  '[aria-label*="participant"]',
  '[data-tid*="roster"]',
  '[data-tid*="roster-item"]',
  '[data-tid*="video-tile"]',
  '[data-tid*="videoTile"]',
  '[data-tid*="participant-tile"]',
  '[data-tid*="participantTile"]',
  '[role="listitem"]',
  '.participant-tile',
  '.video-tile',
  '.roster-item',
];

export const teamsNameSelectors: string[] = [
  // Stable attributes FIRST (COR-14/WEEK-30 fix) — `data-tid`/`aria-label` are Teams' own
  // semantic hooks and survive UI releases; they used to be tried AFTER a webpack/CSS-Modules
  // hashed classname (`___2u340f0` — the `___<hash>` pattern rotates every Teams build), which
  // silently stopped matching and left every name resolving to '' → every speaker collapsed
  // into the generic 'Speaker' fallback (pipeline.ts's chunkToBotSegment).
  '[data-tid*="display-name"]',
  '[data-tid*="participant-name"]',
  '[data-tid*="user-name"]',
  '[aria-label*="name"]',
  '.participant-name',
  '.display-name',
  '.user-name',
  '.roster-item-name',
  '.video-tile-name',
  'span[title]',
  // Last-resort legacy heuristic — kept ONLY because it costs nothing to try after every
  // stable selector above has failed; never rely on it as a primary source (see comment above).
  'div[class*="___2u340f0"]',
];

export const teamsParticipantIdSelectors: string[] = [
  '[data-tid]',
  '[data-participant-id]',
  '[data-user-id]',
];

export const teamsMeetingContainerSelectors: string[] = [
  '[role="main"]',
  'body',
];

const VOICE_LEVEL_SELECTOR = '[data-tid="voice-level-stream-outline"]';

export interface TeamsSpeakerIdentity {
  id: string;
  name: string;
}

export interface TeamsSpeakersOptions {
  /** Local participant / bot display name — its tiles are never reported. */
  selfName?: string;
  /** Debounced speaking state change: isEnd=false → started speaking,
   *  isEnd=true → stopped. tMs = wall-clock at emit. */
  onSpeaking: (name: string, id: string, isEnd: boolean, tMs: number) => void;
  log?: (msg: string) => void;
  /** Debounce for state-change emission (ms). Default 300 — matches the bot. */
  debounceMs?: number;
}

export interface TeamsSpeakers {
  /** Names currently in 'speaking' state. */
  getSpeaking(): string[];
  /** A full-roster snapshot — every currently-rendered participant's name, NOT gated on
   *  `hasRequiredSignal` (unlike the speaking-detection path above, which only observes a tile
   *  once it carries a voice-level signal). Reuses the SAME `teamsParticipantSelectors` +
   *  `extractName()` this module already proves work in production; this is a second, independent
   *  READ of the same DOM, not a new detection mechanism. A silent attendee who never speaks is
   *  invisible to `getSpeaking()`'s state machine but IS visible here, because a roster/tile
   *  element renders for every participant Teams shows, whether or not they ever speak. */
  getRoster(): string[];
  destroy(): void;
}

type SpeakingState = 'speaking' | 'silent' | 'unknown';

export function createTeamsSpeakers(opts: TeamsSpeakersOptions): TeamsSpeakers {
  const log = opts.log || (() => { /* silent */ });
  const selfLower = (opts.selfName || '').toLowerCase();
  const debounceMs = opts.debounceMs ?? 300;

  interface Identity { id: string; name: string; element: HTMLElement }

  // ── Participant identity cache ──
  const cache = new Map<HTMLElement, Identity>();

  function extractId(element: HTMLElement): string {
    let id = element.getAttribute('data-acc-element-id') ||
      element.getAttribute('data-tid') ||
      element.getAttribute('data-participant-id') ||
      element.getAttribute('data-user-id') ||
      element.getAttribute('data-object-id') ||
      element.getAttribute('id');
    if (!id) {
      const stableChild = element.querySelector(teamsParticipantIdSelectors.join(', '));
      if (stableChild) {
        id = stableChild.getAttribute('data-tid') ||
          stableChild.getAttribute('data-participant-id') ||
          stableChild.getAttribute('data-user-id');
      }
    }
    if (!id) {
      if (!(element as any).dataset.vexaGeneratedId) {
        (element as any).dataset.vexaGeneratedId = 'teams-id-' + Math.random().toString(36).substr(2, 9);
      }
      id = (element as any).dataset.vexaGeneratedId as string;
    }
    return id!;
  }

  const NAME_FORBIDDEN_WORDS = [
    'more_vert', 'mic_off', 'mic', 'videocam', 'videocam_off',
    'present_to_all', 'devices', 'speaker', 'speakers', 'microphone',
    'camera', 'camera_off', 'share', 'chat', 'participant', 'user',
  ];
  function isPlausibleName(nameText: string): boolean {
    if (!nameText) return false;
    if (NAME_FORBIDDEN_WORDS.some(sub => nameText.toLowerCase().includes(sub.toLowerCase()))) return false;
    return nameText.length > 1 && nameText.length < 50;
  }

  /** Descendant-selector search ONLY — the original strategy, unchanged in behavior.
   *  Reliable when Teams nests a dedicated name element inside the tile, but this is
   *  exactly the part that has gone stale across Teams releases before (see the
   *  COR-14/WEEK-30 note on teamsNameSelectors above: a prior hashed-classname rotation
   *  silently broke this same search once already, collapsing every speaker into the
   *  generic fallback) — extractName() no longer relies on this alone; see below. */
  function extractNameFromDescendants(element: HTMLElement): string {
    for (const selector of teamsNameSelectors) {
      const nameElement = element.querySelector(selector) as HTMLElement | null;
      if (!nameElement) continue;
      let nameText = nameElement.textContent ||
        (nameElement as any).innerText ||
        nameElement.getAttribute('title') ||
        nameElement.getAttribute('aria-label');
      if (!nameText || !nameText.trim()) continue;
      nameText = nameText.trim();
      if (isPlausibleName(nameText)) return nameText;
    }
    return '';
  }

  /** The element's OWN aria-label/title — some Teams tile types (e.g. a video frame) carry
   *  the participant's display name directly as their own attribute rather than nesting a
   *  separate name element, which extractNameFromDescendants cannot see (it only looks at
   *  DESCENDANTS). Handles both a bare name ("John Doe") and a compound label ("Video, name:
   *  John Doe, muted") by preferring the "name: ..." portion when present. */
  function ownAttributeName(element: HTMLElement): string {
    for (const raw of [element.getAttribute('aria-label'), element.getAttribute('title')]) {
      if (!raw) continue;
      const m = raw.match(/name[:\s]+([^,]+)/i);
      const candidate = (m && m[1] ? m[1] : raw).trim();
      if (isPlausibleName(candidate)) return candidate;
    }
    return '';
  }

  /** Teams sometimes renders TWO separate DOM nodes sharing the SAME `data-acc-element-id`
   *  for one participant: an invisible/a11y "arrow-navigator" `menuitem` proxy (used for
   *  keyboard navigation across the video gallery) that carries the voice-level signal, and a
   *  separate visible tile/roster-row that carries the actual name. Real demo evidence
   *  (2026-08-17 meeting 457080427132050, captured by logUnresolvedNameProbe below): the
   *  signal-bearing element was EXACTLY this proxy shape — `role="menuitem"
   *  data-acc-id="arrow-navigator-…" data-acc-element-id="<guid>"` — with no name anywhere in
   *  itself, its descendants, or its near ancestors, because there genuinely is none there to
   *  find; the name lives only on the OTHER node sharing the same `data-acc-element-id`.
   *  Cross-referencing by that shared id — instead of DOM proximity — finds it. */
  function nameFromAccElementIdPeer(element: HTMLElement): string {
    const accId = element.getAttribute('data-acc-element-id');
    if (!accId) return '';
    const candidates = document.querySelectorAll('[data-acc-element-id]');
    for (const node of Array.from(candidates)) {
      if (!(node instanceof HTMLElement) || node === element) continue;
      if (node.getAttribute('data-acc-element-id') !== accId) continue;
      const name = extractNameFromDescendants(node) || ownAttributeName(node);
      if (name) return name;
    }
    return '';
  }

  /** Real demo evidence (2026-08-17 Teams meeting): tiles carrying the voice-level signal
   *  (`hasRequiredSignal` true) resolved to an EMPTY name for the entire meeting — every
   *  segment therefore published under pipeline.ts's generic 'Speaker' fallback instead of
   *  a real name. This means teamsNameSelectors' descendant search found nothing in these
   *  specific tiles' subtrees on this Teams build — the same selector-rot failure mode the
   *  COR-14/WEEK-30 fix above already hit once. extractName widens the search several ways —
   *  own attributes, a shallow ancestor walk (the name-bearing row is sometimes a close
   *  ANCESTOR of the signal-bearing tile), and finally a cross-reference by shared
   *  `data-acc-element-id` (the diagnostic log this fix added caught the tile as an
   *  a11y arrow-navigator proxy with the real name on a separate peer node) — and logs a
   *  one-time diagnostic dump when all of it still fails, so the next real meeting's logs
   *  show the exact markup instead of another blind guess. */
  function extractName(element: HTMLElement): string {
    let name = extractNameFromDescendants(element);
    if (name) return name;
    name = ownAttributeName(element);
    if (name) return name;
    let ancestor = element.parentElement;
    for (let hops = 0; ancestor && hops < 2; hops++, ancestor = ancestor.parentElement) {
      name = extractNameFromDescendants(ancestor) || ownAttributeName(ancestor);
      if (name) return name;
    }
    name = nameFromAccElementIdPeer(element);
    if (name) return name;
    return '';   // name not resolvable yet — emit NO hint rather than a meaningless GUID
  }

  /** One-time-per-element diagnostic when a signal-bearing tile's name still won't resolve
   *  after all of extractName's strategies — ground truth for the ACTUAL markup instead of
   *  another guess, should the widening above still not be enough on some Teams build.
   *
   *  2026-08-17 follow-up: the data-acc-element-id cross-reference (nameFromAccElementIdPeer)
   *  shipped but STILL didn't resolve names in the very next real meeting — this diagnostic
   *  only ever dumped the unresolved tile itself, never showing WHY the peer search came up
   *  empty (no peer element at all vs. a peer that itself has no name). Rather than guess a
   *  third fix blind, this now also dumps that peer-search outcome, so the next meeting's
   *  logs answer the actual open question instead of leaving it a guess again. */
  const nameProbeLogged = new WeakSet<HTMLElement>();
  function logUnresolvedNameProbe(element: HTMLElement, id: string): void {
    if (nameProbeLogged.has(element)) return;
    nameProbeLogged.add(element);
    const cls = typeof element.className === 'string' ? element.className : String(element.className || '');
    const html = typeof element.outerHTML === 'string' ? element.outerHTML : '';
    log(`🩺 [TeamsSpeakers] name still unresolved for signal-bearing tile (${id}) — ` +
      `tag=${element.tagName} class="${cls.slice(0, 120)}" html=${html.slice(0, 300)}`);

    const accId = element.getAttribute('data-acc-element-id');
    if (!accId) {
      log(`🩺 [TeamsSpeakers] (${id}) has no data-acc-element-id at all — the peer cross-reference never had an id to search on.`);
      return;
    }
    const peers = Array.from(document.querySelectorAll('[data-acc-element-id]'))
      .filter((n): n is HTMLElement => n instanceof HTMLElement && n !== element && n.getAttribute('data-acc-element-id') === accId);
    if (peers.length === 0) {
      log(`🩺 [TeamsSpeakers] (${id}) data-acc-element-id="${accId}" has NO other element sharing it anywhere in the document — the named tile for this participant may not be rendered at all (virtualized gallery?), not just differently shaped.`);
      return;
    }
    for (const peer of peers.slice(0, 3)) {
      const peerCls = typeof peer.className === 'string' ? peer.className : String(peer.className || '');
      const peerHtml = typeof peer.outerHTML === 'string' ? peer.outerHTML : '';
      log(`🩺 [TeamsSpeakers] (${id}) peer sharing data-acc-element-id — tag=${peer.tagName} class="${peerCls.slice(0, 120)}" html=${peerHtml.slice(0, 300)}`);
    }
  }

  function getIdentity(element: HTMLElement): Identity {
    let identity = cache.get(element);
    if (!identity) {
      identity = { id: extractId(element), name: extractName(element), element };
      cache.set(element, identity);
    } else if (!identity.name) {
      identity.name = extractName(element);   // the name div often renders after the tile
    }
    return identity;
  }

  // ── State machine (200ms hysteresis, signal-required) ──
  const states = new Map<string, { state: SpeakingState; hasSignal: boolean; lastChangeTime: number }>();
  const MIN_STATE_CHANGE_MS = 200;

  function updateState(id: string, r: { isSpeaking: boolean; hasSignal: boolean }): boolean {
    const current = states.get(id);
    const now = Date.now();
    if (!r.hasSignal) {
      if (current?.hasSignal) states.set(id, { state: 'unknown', hasSignal: false, lastChangeTime: now });
      return false;
    }
    const newState: SpeakingState = r.isSpeaking ? 'speaking' : 'silent';
    if (current?.state === newState && current?.hasSignal) return false;
    if (current && (now - current.lastChangeTime) < MIN_STATE_CHANGE_MS) return false;
    states.set(id, { state: newState, hasSignal: true, lastChangeTime: now });
    return true;
  }

  // ── Detection: voice-level outline + vdi-frame-occlusion ──
  function detectSpeakingState(element: HTMLElement): { isSpeaking: boolean; hasSignal: boolean } {
    const voiceOutline = element.querySelector(VOICE_LEVEL_SELECTOR) as HTMLElement | null;
    if (!voiceOutline) return { isSpeaking: false, hasSignal: false };
    let current: HTMLElement | null = voiceOutline;
    while (current) {
      if (current.classList.contains('vdi-frame-occlusion')) return { isSpeaking: true, hasSignal: true };
      current = current.parentElement;
    }
    return { isSpeaking: false, hasSignal: true };
  }

  function hasRequiredSignal(element: HTMLElement): boolean {
    return element.querySelector(VOICE_LEVEL_SELECTOR) !== null;
  }

  // ── Debouncer ──
  const debounceTimers = new Map<string, number>();
  function debounce(key: string, fn: () => void): void {
    const t = debounceTimers.get(key);
    if (t !== undefined) clearTimeout(t);
    debounceTimers.set(key, setTimeout(() => { fn(); debounceTimers.delete(key); }, debounceMs) as unknown as number);
  }

  // ── Observer system ──
  const observers = new Map<HTMLElement, MutationObserver[]>();
  const rafHandles = new Map<string, number>();
  const speakingStates = new Map<string, SpeakingState>();
  let destroyed = false;

  function emit(state: SpeakingState, identity: Identity): void {
    if (state === 'unknown' || destroyed) return;
    if (!identity.name) return;   // unresolved name → don't emit a nameless/GUID hint
    if (selfLower && identity.name.toLowerCase().includes(selfLower)) return;
    log(`${state === 'speaking' ? '🎤' : '🔇'} [TeamsSpeakers] ${state === 'speaking' ? 'SPEAKER_START' : 'SPEAKER_END'}: ${identity.name} (${identity.id})`);
    opts.onSpeaking(identity.name, identity.id, state !== 'speaking', Date.now());
  }

  function checkAndEmit(identity: Identity): void {
    if (destroyed) return;
    if (!identity.element.isConnected) { removeParticipant(identity); return; }
    const r = detectSpeakingState(identity.element);
    if (updateState(identity.id, r) && r.hasSignal) {
      const newState: SpeakingState = r.isSpeaking ? 'speaking' : 'silent';
      speakingStates.set(identity.id, newState);
      debounce(identity.id, () => emit(newState, identity));
    }
  }

  function scheduleRAFCheck(identity: Identity): void {
    const check = () => {
      if (destroyed) return;
      if (!identity.element.isConnected) { removeParticipant(identity); return; }
      checkAndEmit(identity);
      rafHandles.set(identity.id, requestAnimationFrame(check));
    };
    rafHandles.set(identity.id, requestAnimationFrame(check));
  }

  function removeParticipant(identity: Identity): void {
    const t = debounceTimers.get(identity.id);
    if (t !== undefined) { clearTimeout(t); debounceTimers.delete(identity.id); }
    if (states.get(identity.id)?.state === 'speaking') emit('silent', identity);
    const obs = observers.get(identity.element);
    if (obs) { obs.forEach(o => o.disconnect()); observers.delete(identity.element); }
    const raf = rafHandles.get(identity.id);
    if (raf !== undefined) { cancelAnimationFrame(raf); rafHandles.delete(identity.id); }
    states.delete(identity.id);
    speakingStates.delete(identity.id);
    cache.delete(identity.element);
    delete (identity.element as any).dataset.vexaObserverAttached;
    log(`🗑️ [TeamsSpeakers] Removed: ${identity.name} (${identity.id})`);
  }

  function observeParticipant(element: HTMLElement): void {
    if ((element as any).dataset.vexaObserverAttached) return;
    if (!hasRequiredSignal(element)) return; // signal-only approach, no fallbacks
    const identity = getIdentity(element);
    (element as any).dataset.vexaObserverAttached = 'true';
    log(`👁️ [TeamsSpeakers] Observing: ${identity.name} (${identity.id})`);
    if (!identity.name) logUnresolvedNameProbe(element, identity.id);
    const voiceOutline = element.querySelector(VOICE_LEVEL_SELECTOR) as HTMLElement | null;
    if (!voiceOutline) return;
    const voiceObserver = new MutationObserver(() => checkAndEmit(identity));
    voiceObserver.observe(voiceOutline, { attributes: true, attributeFilter: ['style', 'class', 'aria-hidden'] });
    const containerObserver = new MutationObserver(() => {
      if (!hasRequiredSignal(element)) { removeParticipant(identity); return; }
      checkAndEmit(identity);
    });
    containerObserver.observe(element, { childList: true, subtree: true });
    observers.set(element, [voiceObserver, containerObserver]);
    scheduleRAFCheck(identity);
    checkAndEmit(identity);
  }

  function scanAndObserveAll(): void {
    const allSelectors = [...teamsParticipantSelectors, '[role="menuitem"]'];
    const seen = new WeakSet<HTMLElement>();
    let found = 0; let observed = 0;
    for (const selector of allSelectors) {
      document.querySelectorAll(selector).forEach(el => {
        if (el instanceof HTMLElement && !seen.has(el)) {
          seen.add(el);
          found++;
          if (hasRequiredSignal(el)) { observeParticipant(el); observed++; }
        }
      });
    }
    log(`🔍 [TeamsSpeakers] Scanned ${found} participants, observing ${observed} with signal`);
  }

  scanAndObserveAll();

  // Monitor for new/removed participants.
  const bodyObserver = new MutationObserver((mutationsList) => {
    if (destroyed) return;
    const allSelectors = [...teamsParticipantSelectors, '[role="menuitem"]'];
    for (const mutation of mutationsList) {
      if (mutation.type !== 'childList') continue;
      mutation.addedNodes.forEach(node => {
        if (node.nodeType !== Node.ELEMENT_NODE) return;
        const el = node as HTMLElement;
        for (const selector of allSelectors) {
          if (el.matches(selector)) observeParticipant(el);
          el.querySelectorAll(selector).forEach(child => {
            if (child instanceof HTMLElement) observeParticipant(child);
          });
        }
      });
      mutation.removedNodes.forEach(node => {
        if (node.nodeType !== Node.ELEMENT_NODE) return;
        const el = node as HTMLElement;
        for (const selector of teamsParticipantSelectors) {
          if (!el.matches(selector)) continue;
          const identity = cache.get(el);
          if (identity) removeParticipant(identity);
        }
      });
    }
  });
  const container = document.querySelector(teamsMeetingContainerSelectors[0]) || document.body;
  bodyObserver.observe(container, { childList: true, subtree: true });

  // Periodic rescan: tiles re-render without childList mutations sometimes.
  const rescanInterval = setInterval(() => { if (!destroyed) scanAndObserveAll(); }, 5000) as unknown as number;

  // Heartbeat: re-assert who is currently speaking every ~2s even without a state
  // change, so a consumer that started mid-turn (a reconnected WS / a restarted
  // pipeline with an empty name-binder) learns the active speaker WITHOUT waiting
  // for the next blue-square transition. Mirrors the Zoom active-speaker heartbeat;
  // repeated same-speaker hints are idempotent at the binder.
  const heartbeat = setInterval(() => {
    if (destroyed) return;
    for (const [id, st] of speakingStates) {
      if (st !== 'speaking') continue;
      for (const ident of cache.values()) {
        if (ident.id !== id) continue;
        if (!ident.name) ident.name = extractName(ident.element);   // name may have rendered since
        if (ident.name) opts.onSpeaking(ident.name, ident.id, false, Date.now());
        else logUnresolvedNameProbe(ident.element, ident.id);
        break;
      }
    }
  }, 2000) as unknown as number;

  function getRoster(): string[] {
    const names = new Set<string>();
    const allSelectors = [...teamsParticipantSelectors, '[role="menuitem"]'];
    const seenEls = new WeakSet<HTMLElement>();
    for (const selector of allSelectors) {
      document.querySelectorAll(selector).forEach((el) => {
        if (!(el instanceof HTMLElement) || seenEls.has(el)) return;
        seenEls.add(el);
        // The SAME extractName() the speaking-detection path uses — no hasRequiredSignal gate
        // here, so a participant who never speaks is still read.
        const name = extractName(el);
        if (!name) return;
        if (selfLower && name.toLowerCase().includes(selfLower)) return; // never report the bot itself
        names.add(name);
      });
    }
    return Array.from(names);
  }

  return {
    getSpeaking(): string[] {
      const names: string[] = [];
      for (const [id, st] of speakingStates) {
        if (st !== 'speaking') continue;
        for (const ident of cache.values()) if (ident.id === id) { names.push(ident.name); break; }
      }
      return names;
    },
    getRoster,
    destroy(): void {
      destroyed = true;
      clearInterval(rescanInterval);
      clearInterval(heartbeat);
      bodyObserver.disconnect();
      for (const obs of observers.values()) obs.forEach(o => o.disconnect());
      observers.clear();
      for (const raf of rafHandles.values()) cancelAnimationFrame(raf);
      rafHandles.clear();
      for (const t of debounceTimers.values()) clearTimeout(t);
      debounceTimers.clear();
      states.clear();
      speakingStates.clear();
      cache.clear();
    },
  };
}

// ── Live-captions speaker hints (COR-14/WEEK-30) ──────────────────────────────────────────
//
// A SECOND, independent hint source alongside createTeamsSpeakers' voice-level-outline signal.
// A caption line carries a REAL name bound to REAL utterance text at the moment Teams renders
// it — unlike a "which tile is glowing" proxy, this doesn't depend on Teams rendering every
// participant's own tile/roster-row: a caption entry appears only for whoever is CURRENTLY
// speaking, regardless of total attendee count. Nothing here iterates or caps a participant
// list, so it scales to a 100+ person webinar the same way it works in a 3-person call.
//
// ENABLING captions is a best-effort UI click (Teams has no supported API for a guest to toggle
// this) — the exact "More button" / "Turn on live captions" menu-item selectors below are
// Teams' documented/commonly-observed data-tid patterns, NOT verified against a live Teams
// session (this repo has no live-Teams access at authoring time, matching how the existing
// AV-confirmation modal selectors in modals.ts were themselves iterated from real meetings,
// vexa#467). Every step is wrapped so a wrong/renamed selector degrades to "no caption hints"
// (dom-outline alone, today's behavior) — it can never throw into the caller or block the join.
//
// Turning on live captions is a PRIVATE, per-user, client-side-only Teams feature: no banner, no
// audit-log event, no other-participant visibility (confirmed against Microsoft's own docs —
// https://learn.microsoft.com/en-us/microsoftteams/call-recording-transcription-captions). It
// cannot trigger the tenant's "explicit consent for recording/transcription" policy or any
// other-attendee-visible notice — that policy fires only on an official Teams recording/
// transcription START, which this never touches.

const CAPTIONS_WRAPPER_SELECTOR = '[data-tid="closed-caption-renderer-wrapper"]';
const CAPTIONS_AUTHOR_SELECTOR = '[data-tid="author"]';
const CAPTIONS_TEXT_SELECTOR = '[data-tid="closed-caption-text"]';
const MORE_BUTTON_SELECTORS = '[data-tid="more-button"], #callingButtons-showMoreBtn, button[aria-label*="More" i]';

export interface TeamsCaptionHintsOptions {
  /** Local participant / bot display name — its own captions are never reported. */
  selfName?: string;
  /** One hint per NEW/CHANGED caption line for a speaker. isEnd is always false here — the
   *  binder's own OPEN_TURN_GRACE_MS (4s) closes a speaker's turn once their captions stop
   *  updating, the same "re-assert while active, decay when silent" model the dom-outline
   *  heartbeat uses (kept in the callback signature for shape-parity with onSpeaking). */
  onCaption: (name: string, tMs: number, isEnd: boolean) => void;
  log?: (msg: string) => void;
}

export interface TeamsCaptionHints {
  destroy(): void;
}

export function createTeamsCaptionHints(opts: TeamsCaptionHintsOptions): TeamsCaptionHints {
  const log = opts.log || (() => { /* silent */ });
  const selfLower = (opts.selfName || '').toLowerCase();
  let destroyed = false;
  let wrapperObserver: MutationObserver | null = null;
  const lastTextByAuthor = new Map<string, string>();

  function extractEntries(): Array<{ name: string; text: string }> {
    const wrapper = document.querySelector(CAPTIONS_WRAPPER_SELECTOR);
    if (!wrapper) return [];
    const out: Array<{ name: string; text: string }> = [];
    wrapper.querySelectorAll(CAPTIONS_AUTHOR_SELECTOR).forEach((authorEl) => {
      const name = (authorEl.textContent || '').trim();
      if (!name) return;
      // The text line lives in the SAME rendered caption entry as its author — walk up to the
      // nearest ancestor that also contains a closed-caption-text descendant, rather than
      // assume a specific entry-wrapper class (Teams' per-entry markup isn't documented).
      let entry: HTMLElement | null = authorEl.parentElement as HTMLElement | null;
      let textEl: Element | null = null;
      for (let hops = 0; hops < 4 && entry; hops++) {
        textEl = entry.querySelector(CAPTIONS_TEXT_SELECTOR);
        if (textEl) break;
        entry = entry.parentElement;
      }
      const text = (textEl?.textContent || '').trim();
      if (text) out.push({ name, text });
    });
    return out;
  }

  function checkAndEmit(): void {
    if (destroyed) return;
    for (const { name, text } of extractEntries()) {
      if (selfLower && name.toLowerCase().includes(selfLower)) continue;
      if (lastTextByAuthor.get(name) === text) continue; // unchanged line — already emitted
      lastTextByAuthor.set(name, text);
      log(`💬 [TeamsCaptions] ${name}: ${text.slice(0, 60)}`);
      opts.onCaption(name, Date.now(), false);
    }
  }

  function observeWrapper(wrapper: Element): void {
    if (wrapperObserver) return;
    wrapperObserver = new MutationObserver(checkAndEmit);
    wrapperObserver.observe(wrapper, { childList: true, subtree: true, characterData: true });
    checkAndEmit();
  }

  // Captions wrapper may not exist yet (still enabling, or not yet painted) — poll for it
  // instead of assuming a fixed delay; stop once found or once destroyed.
  const wrapperPoll = setInterval(() => {
    if (destroyed) { clearInterval(wrapperPoll); return; }
    const wrapper = document.querySelector(CAPTIONS_WRAPPER_SELECTOR);
    if (wrapper) { clearInterval(wrapperPoll); observeWrapper(wrapper); }
  }, 1000) as unknown as number;

  // ENABLE: best-effort click-through, never throws into the caller. Skipped entirely if
  // captions already appear to be on (never risk TOGGLING THEM OFF via a blind second click).
  void (async () => {
    try {
      if (document.querySelector(CAPTIONS_WRAPPER_SELECTOR)) return;
      const moreButton = document.querySelector<HTMLElement>(MORE_BUTTON_SELECTORS);
      if (!moreButton) { log('⚠️ [TeamsCaptions] "More" button not found — dom-outline hints only'); return; }
      moreButton.click();
      await new Promise((r) => setTimeout(r, 600));
      // Real 2026-08-17 meeting evidence: the "More" menu's actual item is a bare top-level
      // "Captions" entry — not "Turn on live captions" (that text does not appear anywhere in
      // this Teams build's menu). /live caption/i therefore NEVER matched, so captions never
      // got enabled. Match the real label instead — anchored (^...$) so it can't accidentally
      // match an unrelated item that merely contains the word (e.g. a future "Caption settings").
      const menuItems = Array.from(document.querySelectorAll<HTMLElement>('[role="menuitem"]'));
      const captionsItem = menuItems.find((el) => /^captions?$/i.test((el.textContent || '').trim()))
        || menuItems.find((el) => /live caption/i.test(el.textContent || ''));
      if (!captionsItem) {
        // Real evidence over another guess: dump what the "More" menu ACTUALLY contains right
        // now, so a rename/relocation of the captions item can be fixed precisely instead of
        // guessed at blind (2026-08-17: this menu-item search also failed in a real meeting).
        const labels = menuItems.map((el) => (el.textContent || '').trim()).filter(Boolean).slice(0, 20);
        log(`⚠️ [TeamsCaptions] no "Captions" menu item found — dom-outline hints only. ` +
          `More-menu items seen (${menuItems.length} total): ${JSON.stringify(labels)}`);
        return;
      }
      captionsItem.click();
      log(`✅ [TeamsCaptions] Clicked "${(captionsItem.textContent || '').trim()}"`);

      // Some Teams builds toggle captions directly on that one click; others open a SECOND-level
      // flyout (e.g. a "Turn on live captions" item, or a language picker) that must be clicked
      // too. Poll briefly for the wrapper to appear; if it hasn't after ~2s, look for a NEW
      // menuitem (one that wasn't in the first menu) mentioning "caption" and click that too.
      for (let attempt = 0; attempt < 4; attempt++) {
        await new Promise((r) => setTimeout(r, 500));
        if (document.querySelector(CAPTIONS_WRAPPER_SELECTOR)) {
          log('✅ [TeamsCaptions] Captions wrapper appeared — live captions are on');
          return;
        }
      }
      const submenuItems = Array.from(document.querySelectorAll<HTMLElement>('[role="menuitem"]'))
        .filter((el) => !menuItems.includes(el));
      const subCaptionsItem = submenuItems.find((el) => /caption/i.test(el.textContent || ''));
      if (subCaptionsItem) {
        subCaptionsItem.click();
        log(`✅ [TeamsCaptions] Clicked second-level "${(subCaptionsItem.textContent || '').trim()}"`);
      } else if (!document.querySelector(CAPTIONS_WRAPPER_SELECTOR)) {
        const subLabels = submenuItems.map((el) => (el.textContent || '').trim()).filter(Boolean).slice(0, 20);
        log(`⚠️ [TeamsCaptions] clicked "Captions" but no wrapper appeared and no second-level caption item found. ` +
          `New items seen after click (${submenuItems.length} total): ${JSON.stringify(subLabels)}`);
      }
    } catch (e) {
      log(`⚠️ [TeamsCaptions] enable attempt failed (non-fatal, dom-outline hints only): ${e instanceof Error ? e.message : String(e)}`);
    }
  })();

  return {
    destroy(): void {
      destroyed = true;
      clearInterval(wrapperPoll);
      wrapperObserver?.disconnect();
      wrapperObserver = null;
      lastTextByAuthor.clear();
    },
  };
}
