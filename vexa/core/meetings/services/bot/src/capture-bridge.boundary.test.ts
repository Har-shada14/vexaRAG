/**
 * L3 boundary — Teams speaker hints cross the page→Node boundary (#498 C4).
 *
 * Launches the REAL bridge wiring end-to-end, no meeting and no display:
 *   1. asserts the built browser bundle (dist/browser-utils.global.js) exposes
 *      createTeamsSpeakers (the regression that shipped seg_N: the brick missing
 *      from the bundle) AND createTeamsCaptionHints (COR-14/WEEK-30);
 *   2. headless Chromium (the same launchPersistentBrowser the bot uses) loads a
 *      static fixture page with a Teams-shaped DOM — a participant tile carrying
 *      the voice-level-stream-outline signal — plus a 1:1-layout tile WITHOUT the
 *      outline (the #481 two-party class: no signal ⇒ no hint, never a wrong one) —
 *      AND a pre-populated live-captions wrapper (COR-14/WEEK-30);
 *   3. startCaptureBridge (the real function) wires the page; the fixture toggles
 *      the vdi-frame-occlusion speaking signal (dom-outline) and mutates the
 *      captions wrapper — a text change for the first speaker, then a SECOND
 *      speaker's entry appearing — the test asserts BOTH independent hint
 *      streams arrive Node-side with real names, epoch tMs, and correct kind
 *      separation (recordHint vs. recordCaptionHint never cross-contaminate).
 *
 * Where headless Chromium cannot launch (no playwright browser in the env) the test
 * SKIPS LOUDLY with exit 0 — the same green-or-skip shape as gate:stack.
 * Run: npx tsx src/capture-bridge.boundary.test.ts
 */
import { execSync } from 'node:child_process';
import { existsSync, mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { launchPersistentBrowser, type BrowserContext } from '@vexa/remote-browser';
import { startCaptureBridge } from './capture-bridge.js';
import type { BotPipeline, HintCounters } from './pipeline.js';
import type { Invocation } from './config.js';

const HERE = dirname(fileURLToPath(import.meta.url));
const BOT_DIR = join(HERE, '..');
const BUNDLE = join(BOT_DIR, 'dist', 'browser-utils.global.js');

let failed = 0;
const check = (name: string, cond: boolean, detail = '') => {
  console.log(`  ${cond ? '✅' : '❌'} ${name}${cond ? '' : '  — ' + detail}`);
  if (!cond) failed++;
};
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

const FIXTURE = `<!doctype html><html><body>
  <div data-tid="participant-tile" id="alice-tile">
    <span title="Alice Fixture">Alice Fixture</span>
    <div data-tid="voice-level-stream-outline" id="alice-outline"></div>
  </div>
  <!-- #481 two-party (1:1) layout class: the outline indicator never renders.
       The watcher must emit NO hint for this tile (no signal ⇒ silence, not a guess). -->
  <div data-tid="participant-tile" id="bob-tile">
    <span title="Bob OneToOne">Bob OneToOne</span>
  </div>
  <!-- COR-14/WEEK-30: a pre-populated live-captions wrapper — createTeamsCaptionHints' ENABLE
       step checks for this wrapper FIRST and skips its click-through entirely when already
       present, so this fixture exercises the OBSERVE/EXTRACT logic (the externally-verified
       data-tid pattern) without needing to also fake Teams' "More" menu. -->
  <div data-tid="closed-caption-renderer-wrapper" id="captions">
    <div class="caption-entry" id="carol-entry">
      <span data-tid="author">Carol Captions</span>
      <span data-tid="closed-caption-text">hello there</span>
    </div>
  </div>
</body></html>`;

async function main(): Promise<void> {
  // ── 1) the bundle carries the Teams brick (the shipped regression) ──
  if (!existsSync(BUNDLE)) execSync('node build-browser-utils.mjs', { cwd: BOT_DIR, stdio: 'inherit' });
  const bundleHasTeams = execSync(`grep -c createTeamsSpeakers ${JSON.stringify(BUNDLE)} || true`).toString().trim() !== '0';
  check('browser bundle exposes createTeamsSpeakers', bundleHasTeams);
  const bundleHasCaptionHints = execSync(`grep -c createTeamsCaptionHints ${JSON.stringify(BUNDLE)} || true`).toString().trim() !== '0';
  check('browser bundle exposes createTeamsCaptionHints (COR-14/WEEK-30)', bundleHasCaptionHints);

  // ── 2) headless browser (green-or-skip where chromium is absent) ──
  const dataDir = mkdtempSync(join(tmpdir(), 'vexa-boundary-'));
  let context: BrowserContext;
  let page;
  try {
    ({ context, page } = await launchPersistentBrowser({ dataDir, args: ['--no-sandbox', '--mute-audio'], headless: true }));
  } catch (e) {
    console.log(`  ⚠️ SKIP — headless Chromium unavailable in this environment: ${(e as Error).message?.split('\n')[0]}`);
    process.exit(0);
  }
  try {
    await context.addInitScript({ path: BUNDLE });
    const pageLogs: string[] = [];
    await context.exposeFunction('logBot', (m: string) => pageLogs.push(String(m)));

    // The REAL bridge over a stub pipeline capturing what crosses the boundary.
    const hints: { name: string; tMs: number; isEnd?: boolean }[] = [];
    const captionHints: { name: string; tMs: number; isEnd?: boolean }[] = [];
    const hintCounters: HintCounters = { received: 0, matched: 0, missed: 0 };
    const pipeline: BotPipeline = {
      async start() { /* stub */ }, async stop() { /* stub */ },
      feedAudio() { /* stub */ }, feedMixedAudio() { /* stub */ },
      recordHint(name, tMs, isEnd) { hintCounters.received++; hints.push({ name, tMs, isEnd }); },
      // COR-14/WEEK-30: the SECOND, independent hint sink — captured separately from
      // recordHint so a test assertion can tell "which kind actually crossed" apart.
      recordCaptionHint(name, tMs, isEnd) { captionHints.push({ name, tMs, isEnd }); },
      hintCounters,
    };
    const inv: Invocation = {
      platform: 'teams', meetingUrl: 'https://teams.fixture.test/m', botName: 'Vexa',
      redisUrl: 'redis://localhost:6379', transcribeEnabled: false,
    };
    await page.setContent(FIXTURE);
    // setContent does not re-run context init scripts in this launch shape, so load the
    // SAME prebuilt bundle into the fixture document directly (identical bytes to what
    // addInitScript injects on a real navigation).
    await page.addScriptTag({ path: BUNDLE });
    // tsx transpiles this test with esbuild keepNames, whose `__name` helper leaks into
    // page.evaluate-serialized functions; shim it page-side so the REAL bridge code
    // (which ships helper-free via tsc) runs unmodified under the test runner.
    await page.evaluate('globalThis.__name = globalThis.__name || ((t, v) => t);');
    const stop = await startCaptureBridge(page, inv, pipeline);

    // Fixture drives the speaking signal: occlusion class ON (start) → OFF (end).
    await sleep(600);   // observer attach + initial silent state past the 200ms hysteresis
    await page.evaluate(`document.getElementById('alice-outline').classList.add('vdi-frame-occlusion')`);
    await sleep(900);   // 200ms hysteresis + 300ms debounce + margin
    await page.evaluate(`document.getElementById('alice-outline').classList.remove('vdi-frame-occlusion')`);
    await sleep(900);

    // COR-14/WEEK-30: drive the pre-populated captions wrapper — Carol's line changes (still
    // her turn, new text), then a SECOND speaker's entry appears (Dave). Real multi-speaker
    // turn-taking through the SAME MutationObserver the live fix uses, not a single static read.
    await page.evaluate(`document.querySelector('#carol-entry [data-tid="closed-caption-text"]').textContent = 'hello there, how is everyone'`);
    await sleep(1300); // wrapperPoll (1s) + observer margin
    await page.evaluate(`{
      const entry = document.createElement('div');
      entry.innerHTML = '<span data-tid="author">Dave Captions</span><span data-tid="closed-caption-text">quick question</span>';
      document.getElementById('captions').appendChild(entry);
    }`);
    await sleep(600);
    await stop();

    // ── 3) the assertions: hints crossed with name, epoch clock, order ──
    check('page-side watcher started (hop 1 visible in page logs)', pageLogs.some((l) => l.includes('[TeamsSpeakers]')), JSON.stringify(pageLogs.slice(0, 3)));
    const alice = hints.filter((h) => h.name === 'Alice Fixture');
    check('speaker hints crossed the boundary for the outlined tile', alice.length >= 2, JSON.stringify(hints));
    // The watcher reports the tile's initial silent state first (an END-shaped hint),
    // then the scripted transitions: START on occlusion, END on its removal — in order.
    const firstStart = alice.findIndex((h) => h.isEnd === false);
    check('a START hint (isEnd=false) crossed for the speaking transition', firstStart >= 0, JSON.stringify(alice));
    check('an END hint follows the START (transition order intact)', firstStart >= 0 && alice.slice(firstStart + 1).some((h) => h.isEnd === true), JSON.stringify(alice));
    check('hint tMs is epoch ms (same clock domain as audio)', alice.every((h) => Math.abs(h.tMs - Date.now()) < 60_000), JSON.stringify(alice.map((h) => h.tMs)));
    check('bot self-name and the signal-less 1:1 tile emit NO hints',
      !hints.some((h) => h.name.includes('Vexa') || h.name === 'Bob OneToOne'), JSON.stringify(hints));
    check('pipeline-received counter moved with the arrivals', hintCounters.received === hints.length && hintCounters.received > 0, JSON.stringify(hintCounters));

    // ── COR-14/WEEK-30: caption-hint assertions — the SAME live headless-browser run, a
    // second independent WHO signal, real DOM mutations, real multi-speaker turn-taking. ──
    check('page-side caption watcher started', pageLogs.some((l) => l.includes('[TeamsCaptions]')), JSON.stringify(pageLogs));
    const carol = captionHints.filter((h) => h.name === 'Carol Captions');
    const dave = captionHints.filter((h) => h.name === 'Dave Captions');
    check('caption hint crossed for the fixture-present speaker (Carol) on her text change', carol.length >= 1, JSON.stringify(captionHints));
    check('caption hint crossed for a SECOND speaker appearing after (Dave) — proves multi-speaker, not a one-off', dave.length >= 1, JSON.stringify(captionHints));
    check('caption hints ride the SAME real name, not a placeholder/GUID', captionHints.every((h) => /Captions$/.test(h.name)), JSON.stringify(captionHints));
    check('caption hint tMs is epoch ms (same clock domain as audio + dom-outline hints)', captionHints.every((h) => Math.abs(h.tMs - Date.now()) < 60_000), JSON.stringify(captionHints.map((h) => h.tMs)));
    check('caption hints crossed on their OWN sink (recordCaptionHint), never mixed into recordHint\'s array', !hints.some((h) => h.name.includes('Captions')), JSON.stringify(hints));
  } finally {
    await context.close().catch(() => { /* best-effort */ });
    rmSync(dataDir, { recursive: true, force: true });
  }

  console.log(failed === 0 ? '\n✅ capture-bridge boundary: all green' : `\n❌ capture-bridge boundary: ${failed} failure(s)`);
  process.exit(failed === 0 ? 0 : 1);
}

main().catch((e) => { console.error('❌ FAIL —', e?.stack || e); process.exit(1); });
