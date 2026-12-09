// Analysis of a backup board: copies (3-2-1), declared RPO against the calendar,
// overlapping jobs and repository space. Pure functions, no DOM.

import { buildGraph } from './graph.js';
import { eventsOn } from './schedule.js';
import { parseDurationMinutes, parseSizeGb } from './units.js';

const DAY = 1440;

// ---- graph ----------------------------------------------------------------
// Every function that walks the graph takes an optional `graph` (buildGraph(board)): the checks build it
// once and pass it around instead of rebuilding it for every node.

/** Nodes reachable from `startId` following the arrows (without the start itself). */
export function reachable(board, startId, graph = buildGraph(board)) {
  return [...graph.reach(startId)].map((id) => graph.byId.get(id)).filter(Boolean);
}

/** Jobs a source feeds directly. */
export function jobsOfSource(board, sourceId) {
  const jobIds = new Set(board.edges.filter((e) => e.from === sourceId).map((e) => e.to));
  return board.nodes.filter((n) => n.type === 'job' && jobIds.has(n.id));
}

// ---- 3-2-1 ----------------------------------------------------------------

/**
 * The 3-2-1 rule for one source: at least 3 copies of the data (the original plus two backups),
 * on 2 different kinds of media, with 1 copy off site.
 * Each repository or offsite copy reached from the source counts as one copy; its "tech" field
 * says the medium. A copy without a medium makes the media check unknown (not failed).
 */
export function evaluate321(board, sourceId, graph = buildGraph(board)) {
  const copies = reachable(board, sourceId, graph).filter((n) => n.type === 'repo' || n.type === 'offsite');
  const media = new Set();
  let unknownMedia = false;
  for (const copy of copies) {
    const tech = String((copy.fields || {}).tech || '')
      .trim()
      .toLowerCase();
    if (tech) media.add(tech);
    else unknownMedia = true;
  }
  const offsite = copies.some((n) => n.type === 'offsite');
  return {
    copies: copies.length + 1, // + the original
    media: media.size,
    unknownMedia,
    offsite,
    enoughCopies: copies.length + 1 >= 3,
    enoughMedia: media.size >= 2,
    ok: copies.length + 1 >= 3 && media.size >= 2 && !unknownMedia && offsite,
    destinations: copies,
  };
}

// ---- schedule timeline -------------------------------------------------------

/**
 * Every run of the given jobs in the `days` days from `from`, as absolute minutes
 * (0 = midnight of `from`), sorted by start.
 */
export function runTimeline(nodes, jobIds, days = 62, from = new Date()) {
  const jobs = nodes.filter((n) => n.type === 'job' && jobIds.has(n.id));
  const first = new Date(from.getFullYear(), from.getMonth(), from.getDate());
  const runs = [];
  for (let d = 0; d < days; d += 1) {
    const date = new Date(first.getFullYear(), first.getMonth(), first.getDate() + d);
    for (const ev of eventsOn(jobs, date)) {
      const start = d * DAY + ev.start;
      runs.push({ job: ev.job, label: ev.s.label, start, end: start + ev.dur, date });
    }
  }
  return runs.sort((a, b) => a.start - b.start);
}

/** Longest time between two consecutive run starts, or null with fewer than two runs. */
export function maxGapMinutes(runs) {
  if (runs.length < 2) return null;
  let max = 0;
  for (let i = 1; i < runs.length; i += 1) max = Math.max(max, runs[i].start - runs[i - 1].start);
  return max;
}

// ---- RPO ---------------------------------------------------------------------

export function customValue(node, key) {
  const wanted = key.toLowerCase();
  const entry = (node.custom || []).find(
    (c) =>
      String(c.k || '')
        .trim()
        .toLowerCase() === wanted,
  );
  return entry ? String(entry.v || '').trim() : '';
}

/**
 * Declared RPO of a source (custom field "RPO") against how often its jobs really run.
 * Returns null when there is nothing to compare (no RPO declared, not understood, or no schedule).
 * The gap is measured between consecutive job starts, over the next two months.
 */
export function evaluateRpo(board, sourceId, from = new Date()) {
  const source = board.nodes.find((n) => n.id === sourceId);
  if (!source) return null;
  const declaredText = customValue(source, 'RPO');
  const declared = parseDurationMinutes(declaredText);
  if (!declared) return null;
  const jobs = jobsOfSource(board, sourceId);
  const runs = runTimeline(board.nodes, new Set(jobs.map((j) => j.id)), 62, from);
  if (runs.length < 2) return null;
  const gap = maxGapMinutes(runs);
  return { declared, declaredText, gap, ok: gap <= declared };
}

// ---- overlapping jobs --------------------------------------------------------

/** Pairs of jobs writing to the same repository whose runs overlap in time (first example for each pair). */
export function overlapsOnRepo(board, repoId, from = new Date()) {
  const jobIds = new Set(board.edges.filter((e) => e.to === repoId).map((e) => e.from));
  const runs = runTimeline(board.nodes, jobIds, 62, from);
  const found = new Map();
  for (let i = 0; i < runs.length; i += 1) {
    for (let j = i + 1; j < runs.length && runs[j].start < runs[i].end; j += 1) {
      if (runs[i].job.id === runs[j].job.id) continue;
      const key = [runs[i].job.id, runs[j].job.id].sort().join('|');
      if (!found.has(key))
        found.set(key, { a: runs[i].job, b: runs[j].job, date: runs[j].date, start: runs[j].start % DAY });
    }
  }
  return [...found.values()];
}

// ---- space -------------------------------------------------------------------

/**
 * Data to protect that ends up in a repository or offsite copy (the sizes of the sources that reach it)
 * against its capacity. It does not model retention or change rate: it only tells whether one full
 * copy of everything fits, and how much room is left.
 */
export function evaluateSpace(board, nodeId, graph = buildGraph(board)) {
  const node = graph.byId.get(nodeId);
  if (!node || (node.type !== 'repo' && node.type !== 'offsite')) return null;
  const capacityGb = parseSizeGb((node.fields || {}).cap);
  const sources = board.nodes.filter((n) => n.type === 'source' && graph.reach(n.id).has(nodeId));
  let dataGb = 0;
  const unknown = [];
  for (const s of sources) {
    const size = parseSizeGb((s.fields || {}).size);
    if (size === null) unknown.push(s);
    else dataGb += size;
  }
  return {
    capacityGb,
    dataGb,
    sources,
    unknown,
    ratio: capacityGb ? dataGb / capacityGb : null,
  };
}
