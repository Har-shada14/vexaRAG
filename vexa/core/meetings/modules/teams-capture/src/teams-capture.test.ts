/**
 * teams-capture L2 — the PURE parsing logic, no browser. Drives the real
 * createTeamsChat (sender/body extraction, group-header climb, aria fallback
 * "Name, 10:42 AM, …", trailing-timestamp strip) against an in-memory DOM shim,
 * and pins the exported selector arrays (the module's public WHO-signal surface).
 * The blue-square speaker detector is MutationObserver/RAF-driven → live-validated.
 * Run: npm test  or  npx tsx src/teams-capture.test.ts
 */
import {
  createTeamsChat,
  createTeamsSpeakers,
  teamsParticipantSelectors,
  teamsNameSelectors,
  teamsParticipantIdSelectors,
  teamsMeetingContainerSelectors,
} from './index.js';

let failed = 0;
const check = (name: string, cond: boolean) => { console.log(`  ${cond ? '✅' : '❌'} ${name}`); if (!cond) failed++; };

// ── Minimal in-memory DOM shim (tag, .class, #id, [attr], [attr="v"],
//    [attr*="v"], [attr^="v"], comma lists) — no jsdom dependency ──────────────
type Cond = (el: FakeEl) => boolean;
function simple(sel: string): Cond {
  sel = sel.trim();
  const attr = sel.match(/^\[([a-zA-Z0-9_-]+)(?:([*^]?=)"?([^"\]]*)"?)?\]$/);
  if (attr) {
    const [, name, op, val] = attr;
    return (el) => { const v = el.getAttribute(name); if (v == null) return false; if (!op) return true;
      if (op === '=') return v === val; if (op === '*=') return v.includes(val); if (op === '^=') return v.startsWith(val); return false; };
  }
  if (sel.startsWith('.')) { const c = sel.slice(1); return (el) => el.classList.contains(c); }
  if (sel.startsWith('#')) { const id = sel.slice(1); return (el) => el.getAttribute('id') === id; }
  if (sel === '*') return () => true;
  const tag = sel.toLowerCase();
  return (el) => el.tag === tag;
}
function compound(sel: string): Cond { const parts = sel.match(/(\[[^\]]*\]|[.#]?[a-zA-Z0-9_*-]+)/g) || [sel]; const cs = parts.map(simple); return (el) => cs.every((c) => c(el)); }
function compile(selector: string): Cond { const gs = selector.split(',').map((s) => compound(s.trim())); return (el) => gs.some((g) => g(el)); }

class FakeEl {
  tag: string; attrs: Record<string, string>; ownText: string; kids: FakeEl[]; parentElement: FakeEl | null = null;
  dataset: Record<string, any> = {}; // observeParticipant()'s vexaObserverAttached/vexaGeneratedId writes land here
  isConnected = true;
  constructor(tag: string, attrs: Record<string, string> = {}, kids: FakeEl[] = [], text = '') {
    this.tag = tag.toLowerCase(); this.attrs = attrs; this.kids = kids; this.ownText = text;
    for (const k of kids) k.parentElement = this;
  }
  get tagName(): string { return this.tag.toUpperCase(); }
  get childElementCount(): number { return this.kids.length; }
  get textContent(): string { let s = this.ownText; for (const k of this.kids) s += k.textContent; return s; }
  getAttribute(n: string): string | null { return n in this.attrs ? this.attrs[n] : null; }
  get classList() { const s = new Set((this.attrs['class'] || '').split(/\s+/).filter(Boolean)); return { contains: (c: string) => s.has(c) }; }
  matches(sel: string): boolean { return compile(sel)(this); }
  private desc(): FakeEl[] { const out: FakeEl[] = []; const w = (e: FakeEl) => { for (const k of e.kids) { out.push(k); w(k); } }; w(this); return out; }
  querySelector(sel: string): FakeEl | null { const c = compile(sel); for (const d of this.desc()) if (c(d)) return d; return null; }
  querySelectorAll(sel: string): FakeEl[] { const c = compile(sel); return this.desc().filter(c); }
  closest(sel: string): FakeEl | null { const c = compile(sel); let cur: FakeEl | null = this; while (cur) { if (c(cur)) return cur; cur = cur.parentElement; } return null; }
}
const e = (tag: string, attrs: Record<string, string> = {}, kids: FakeEl[] = []) => new FakeEl(tag, attrs, kids);
const t = (tag: string, text: string, attrs: Record<string, string> = {}) => new FakeEl(tag, attrs, [], text);
function makeDocument(root: FakeEl) {
  const all = () => { const out: FakeEl[] = [root]; const w = (el: FakeEl) => { for (const k of el.kids) { out.push(k); w(k); } }; w(root); return out; };
  return { body: root, querySelector: (s: string) => all().find(compile(s)) || null, querySelectorAll: (s: string) => all().filter(compile(s)) };
}

const g = globalThis as any;
g.MutationObserver = class { observe() {} disconnect() {} };
g.window = { setInterval: () => 1 as any, clearInterval: () => {} };
g.setInterval = g.window.setInterval; g.clearInterval = g.window.clearInterval;
g.requestAnimationFrame = () => 1 as any; g.cancelAnimationFrame = () => {};
g.HTMLElement = FakeEl; // scanAndObserveAll()/getRoster() gate on `el instanceof HTMLElement`
const setDoc = (root: FakeEl) => { g.document = makeDocument(root); };

function firstChatMessage(root: FakeEl): { sender: string; text: string } | undefined {
  setDoc(root);
  const out: { sender: string; text: string }[] = [];
  const chat = createTeamsChat({ onMessage: (m) => out.push(m) });
  chat.destroy();
  return out[0];
}

// ── Exported selector surface (the bot re-exports these — keep them sane) ──────
check('participant selectors are a non-empty string[]', teamsParticipantSelectors.length > 0 && teamsParticipantSelectors.every((s) => typeof s === 'string'));
check('name selectors non-empty', teamsNameSelectors.length > 0);
check('participant-id selectors include [data-tid]', teamsParticipantIdSelectors.includes('[data-tid]'));
check('container selectors fall back to body', teamsMeetingContainerSelectors.includes('body'));

// ── createTeamsChat extraction ────────────────────────────────────────────────
{
  // Explicit author + body via data-tid selectors.
  const msg = e('div', { 'data-tid': 'chat-pane-message' }, [
    t('div', 'Priya Nair', { 'data-tid': 'message-author-name' }),
    t('div', 'See the deck I shared', { 'data-tid': 'messageBodyContent' }),
  ]);
  const got = firstChatMessage(e('body', {}, [ e('div', { 'data-tid': 'chat-pane-list' }, [ msg ]) ]));
  check('chat: author from [data-tid=message-author-name]', got?.sender === 'Priya Nair');
  check('chat: body from [data-tid=messageBodyContent]', got?.text === 'See the deck I shared');
}
{
  // No author node → aria-label "Name, 10:42 AM, …" fallback + largest-leaf body.
  const msg = e('div', { 'data-mid': 'm1', 'aria-label': 'Sven Olsen, 10:42 AM, hello there' }, [ t('span', 'a much longer body line here') ]);
  const got = firstChatMessage(e('body', {}, [ e('div', { role: 'log' }, [ msg ]) ]));
  check('chat: sender from aria-label "Name, 10:42 AM"', got?.sender === 'Sven Olsen');
  check('chat: body via largest-leaf fallback', got?.text === 'a much longer body line here');
}
{
  // Sender grouped on an ancestor wrapper; trailing timestamp stripped.
  const msg = e('div', { 'data-tid': 'chat-pane-message' }, [ t('div', 'the actual message text', { 'data-tid': 'messageBodyContent' }) ]);
  const wrapper = e('div', {}, [ t('div', 'Tariq B 10:42 AM', { class: 'author-name' }), msg ]);
  const got = firstChatMessage(e('body', {}, [ e('div', { 'data-tid': 'chat-pane-list' }, [ wrapper ]) ]));
  check('chat: sender climbed from the group wrapper', got?.sender === 'Tariq B');
  check('chat: text intact', got?.text === 'the actual message text');
}

// ── getRoster(): full-roster capture is NOT gated by hasRequiredSignal (voice-level outline) ──
{
  // A speaking participant: carries the voice-level-outline signal — observeParticipant()
  // (the speaking-detection path) WOULD pick this one up too.
  const speakingTile = e('div', { 'data-tid': 'video-tile' }, [
    t('span', 'Alex Speaking', { 'data-tid': 'display-name' }),
    e('div', { 'data-tid': 'voice-level-stream-outline' }),
  ]);
  // A silent participant: NO voice-level-outline element anywhere in the tile — this is exactly
  // the shape hasRequiredSignal() rejects, so the speaking-detection path never observes it.
  const silentTile = e('div', { 'data-tid': 'video-tile' }, [
    t('span', 'Dipali Silent', { 'data-tid': 'display-name' }),
  ]);
  setDoc(e('body', {}, [speakingTile, silentTile]));

  const speakers = createTeamsSpeakers({ onSpeaking: () => {} });
  const roster = speakers.getRoster();
  speakers.destroy();

  check('getRoster: includes the speaking (signal-carrying) participant', roster.includes('Alex Speaking'));
  check('getRoster: includes the SILENT (no voice-level-outline) participant — the gate this fixes', roster.includes('Dipali Silent'));
  check('getRoster: exactly the two real participants, no phantom entries', roster.length === 2);
}
{
  // The bot's own tile must never be reported as an attendee.
  const selfTile = e('div', { 'data-tid': 'video-tile' }, [t('span', 'VexaBot-abc123', { 'data-tid': 'display-name' })]);
  const otherTile = e('div', { 'data-tid': 'video-tile' }, [t('span', 'Real Person', { 'data-tid': 'display-name' })]);
  setDoc(e('body', {}, [selfTile, otherTile]));
  const speakers = createTeamsSpeakers({ onSpeaking: () => {}, selfName: 'VexaBot-abc123' });
  const roster = speakers.getRoster();
  speakers.destroy();
  check('getRoster: excludes the bot\'s own name (selfName)', !roster.includes('VexaBot-abc123'));
  check('getRoster: still includes the real participant', roster.includes('Real Person'));
}

// ── extractName() widened fallbacks — reproduces the real 2026-08-17 demo-meeting bug: a
// signal-bearing tile (hasRequiredSignal true, so observeParticipant() DOES track it) whose
// subtree contains none of teamsNameSelectors — extractNameFromDescendants alone resolves to
// '', which used to mean emit() drops every hint and the whole transcript collapses onto
// pipeline.ts's generic 'Speaker' fallback. Verified via getSpeaking(), which reads the SAME
// identity.name extractName() resolves — no debounce/timer involved, so this is synchronous. ──
{
  // Own-attribute case: the tile itself carries the name as its own aria-label — nothing
  // nested inside it matches any teamsNameSelectors entry at all.
  const tile = e('div', { 'data-tid': 'video-tile', 'aria-label': 'Jordan Speaking' }, [
    e('div', { 'data-tid': 'voice-level-stream-outline', class: 'vdi-frame-occlusion' }),
  ]);
  setDoc(e('body', {}, [tile]));
  const speakers = createTeamsSpeakers({ onSpeaking: () => {} });
  const speaking = speakers.getSpeaking();
  speakers.destroy();
  check('extractName: resolves a name from the tile\'s OWN aria-label when no descendant matches', speaking.includes('Jordan Speaking'));
}
{
  // Ancestor case: neither the tile nor its own attributes carry a name — the name-bearing
  // row is a close ANCESTOR wrapping the tile instead (a shallow nesting shape reported live).
  const tile = e('div', { 'data-tid': 'video-tile' }, [
    e('div', { 'data-tid': 'voice-level-stream-outline', class: 'vdi-frame-occlusion' }),
  ]);
  const row = e('div', { 'data-tid': 'roster-item' }, [
    t('span', 'Morgan Lee', { 'data-tid': 'display-name' }),
    tile,
  ]);
  setDoc(e('body', {}, [row]));
  const speakers = createTeamsSpeakers({ onSpeaking: () => {} });
  const speaking = speakers.getSpeaking();
  speakers.destroy();
  check('extractName: resolves a name from a shallow ANCESTOR when the tile itself has none', speaking.includes('Morgan Lee'));
}
{
  // Negative control: still unresolvable after every fallback → no hint, not a fabricated name.
  const tile = e('div', { 'data-tid': 'video-tile' }, [
    e('div', { 'data-tid': 'voice-level-stream-outline', class: 'vdi-frame-occlusion' }),
  ]);
  setDoc(e('body', {}, [e('div', {}, [tile])]));
  const speakers = createTeamsSpeakers({ onSpeaking: () => {} });
  const speaking = speakers.getSpeaking();
  speakers.destroy();
  // getSpeaking() reports a blank placeholder for a "speaking" id whose name never resolved
  // (pre-existing, orthogonal behavior) — what THIS guards is that extractName never fabricates
  // a non-empty name out of nothing.
  check('extractName: stays empty (no fabricated name) when truly unresolvable', speaking.filter(Boolean).length === 0);
}

// ── extractName() data-acc-element-id cross-reference — reproduces the real 2026-08-17 demo
// (meeting 457080427132050) captured by logUnresolvedNameProbe: the signal-bearing element was
// an a11y "arrow-navigator" `menuitem` PROXY node (no name in itself, descendants, or ancestors —
// there is none there), sharing a `data-acc-element-id` with a completely separate SIBLING node
// (not an ancestor/descendant) that carries the real name. ──────────────────────────────────
{
  // Positive case: proxy tile + peer name node, linked ONLY by the shared data-acc-element-id,
  // sitting as plain siblings — the ancestor walk alone could never find this.
  const proxyTile = e('div', {
    'data-tid': 'video-tile', role: 'menuitem',
    'data-acc-id': 'arrow-navigator-cdf9f8fa-a7a9-45a2-b5a0-4480851f5584',
    'data-acc-element-id': 'guid-shared-123',
  }, [
    e('div', { 'data-tid': 'voice-level-stream-outline', class: 'vdi-frame-occlusion' }),
  ]);
  const peerNameNode = e('div', { 'data-acc-element-id': 'guid-shared-123' }, [
    t('span', 'Casey Park', { 'data-tid': 'display-name' }),
  ]);
  setDoc(e('body', {}, [proxyTile, peerNameNode]));
  const speakers = createTeamsSpeakers({ onSpeaking: () => {} });
  const speaking = speakers.getSpeaking();
  speakers.destroy();
  check('extractName: resolves a name via a data-acc-element-id PEER when the signal tile itself is a nameless a11y proxy', speaking.includes('Casey Park'));
}
{
  // Negative control: the tile carries a data-acc-element-id but NO other node shares it (no
  // peer exists at all) — must stay empty, never fabricate a name from the id itself.
  const proxyTile = e('div', { 'data-tid': 'video-tile', 'data-acc-element-id': 'guid-lonely-456' }, [
    e('div', { 'data-tid': 'voice-level-stream-outline', class: 'vdi-frame-occlusion' }),
  ]);
  setDoc(e('body', {}, [e('div', {}, [proxyTile])]));
  const speakers = createTeamsSpeakers({ onSpeaking: () => {} });
  const speaking = speakers.getSpeaking();
  speakers.destroy();
  check('extractName: stays empty (no fabricated name) when data-acc-element-id has no resolvable peer', speaking.filter(Boolean).length === 0);
}

if (failed) { console.error(`\n❌ teams-capture: ${failed} checks FAILED.`); process.exit(1); }
console.log(`\n✅ teams-capture: chat extraction + the exported selector surface pass. (blue-square speaker detection is live-validated.)`);
