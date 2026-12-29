// The current season (#35) from the league database: everything the home
// page shows. Which season is current, and its phase, the Python build decided
// (src/lib/current.ts). Build time only. Only final games have scores; the week being played comes from
// Sleeper's pairings or, in the brackets, the league's own games, which never carry one.
import { bracketWinners, seasonFormats, seasonFranchise, seasonGames, seasonStandings, type SeasonFranchise } from './db';
import type { Db } from './database';
import { awardLeaders, awardValue, awards, awardWinners } from './awards';
import { bracketColumns, type BracketSpec, type Pairing, type PlayedGame } from './bracket-columns';
import { buildDate, current } from './current';
import { BRACKET_ORDER, type BracketKey } from './brackets';
import type { GridLine, HomeData, PathLine } from './home';
import { predictorSeason } from './predictor-db';
import { figureText, holders, recordsThisSeason } from './records/held';
import { seasonPicture, seedingInput } from './seeding-db';
import { predictorUrl } from './urls';
import {
  bracketOdds,
  clinchGrid,
  clinchOdds,
  EXACT_LIMIT,
  placeOpeningPairings,
  seedOdds,
  type UpcomingPairing,
} from './seeding';
import { pathsToFruition } from './paths';
import { firstRounds } from './predictor';

const ukDate = (ms: number) =>
  new Intl.DateTimeFormat('en-GB', { timeZone: 'Europe/London', day: 'numeric', month: 'long', year: 'numeric' }).format(
    new Date(ms),
  );

/** Every franchise of the season by id, with the team name it played under. */
function seasonNames(db: Db, season: number): Record<number, SeasonFranchise> {
  const franchise = seasonFranchise(db);
  const ids = db.all(
    `select franchise_id as id from season_lines where season = ?1
     union select home_franchise_id from upcoming_games where season = ?1
     union select away_franchise_id from upcoming_games where season = ?1`,
    [season],
  );
  return Object.fromEntries(ids.map((r) => [r.id, franchise(season, r.id)]));
}

/**
 * The bracket-week pairings still to play in a week, as the build placed them
 * (recordbook/sleeper.py), with a bracket's opening-week pairings placed by
 * seed (the seeding module, ADR 0005). Pairings that aren't games are left out.
 */
function bracketPairings(db: Db, season: number, week: number, specs: BracketSpec[]): Pairing[] {
  const picture = seasonPicture(db, season);
  if (!picture) return [];
  const rows = db
    .all(
      `select week, home_franchise_id as home, away_franchise_id as away, bracket, round
       from upcoming_bracket_pairings where season = ? and week = ? order by rowid`,
      [season, week],
    ) as unknown as UpcomingPairing[];
  return placeOpeningPairings(rows, picture.places, specs);
}

/** A season's brackets as specs, and its final bracket games. */
function bracketsOf(db: Db, season: number) {
  const format = seasonFormats(db).find((f) => f.season === season)!;
  const specs: BracketSpec[] = BRACKET_ORDER.flatMap((key) => {
    const b = format.brackets.find((x) => x.bracket === key);
    return b ? [{ bracket: key, firstWeek: b.firstWeek, lastWeek: b.lastWeek, series: b.series }] : [];
  });
  const played: PlayedGame[] = seasonGames(db, season)
    .filter((g) => g.phase === 'bracket')
    .map((g) => ({
      bracket: g.bracket!, week: g.week, round: g.round!, home: g.home.id, away: g.away.id,
      homePoints: g.homePoints, awayPoints: g.awayPoints, winner: g.winnerId,
    }));
  return { specs, played };
}

/** A pairing of a week still to come, as the season page lists it: never a score. */
export interface Matchup {
  /** Null for a regular-season game. */
  bracket: BracketKey | null;
  home: SeasonFranchise;
  away: SeasonFranchise;
}

/**
 * The current season's weeks still to come (#35), each with its matchups and
 * never a score: the regular-season pairings left and, once the brackets are
 * on, the bracket pairings of the week being played. Empty for any other season.
 */
export function inProgressWeeks(db: Db, season: number): Map<number, Matchup[]> {
  const now = current(db);
  const out = new Map<number, Matchup[]>();
  if (!now || now.season !== season || now.phase === 'off-season') return out;
  const names = seasonNames(db, season);
  const add = (week: number, m: Matchup) => out.set(week, [...(out.get(week) ?? []), m]);
  const upcoming = db
    .all('select week, home_franchise_id as h, away_franchise_id as a from upcoming_games where season = ? order by week, rowid', [season]) as { week: number; h: number; a: number }[];
  for (const r of upcoming) add(r.week, { bracket: null, home: names[r.h], away: names[r.a] });
  if (now.phase === 'brackets' && now.playing !== null) {
    const { specs } = bracketsOf(db, season);
    for (const p of bracketPairings(db, season, now.playing, specs))
      add(p.week, { bracket: p.bracket, home: names[p.home], away: names[p.away] });
  }
  return out;
}

/** The home page's content on the build date, or null if no season has started. */
export function homeData(db: Db): HomeData | null {
  const now = current(db);
  if (!now) return null;
  const { season, phase, through, playing } = now;
  const names = seasonNames(db, season);
  const { specs, played } = bracketsOf(db, season);

  let picture: HomeData['picture'] = null;
  let grid: HomeData['grid'] = null;
  let paths: HomeData['paths'] = null;
  let preview: HomeData['preview'] = null;
  if (phase === 'regular') {
    const seeds = seasonPicture(db, season);
    const lines = new Map(seasonStandings(db, season).map((s) => [s.franchise.id, s]));
    const breakdownPct = (s: NonNullable<ReturnType<typeof lines.get>>) => {
      const n = (s.breakdownWins ?? 0) + (s.breakdownLosses ?? 0) + (s.breakdownTies ?? 0);
      return s.breakdownWins === null || !n ? null : (s.breakdownWins + s.breakdownTies! / 2) / n;
    };
    const input = seedingInput(db, season);
    const seedLock = input && input.remaining.length > 0 && input.remaining.length <= EXACT_LIMIT ? seedOdds(input) : null;

    picture = (seeds?.places ?? []).flatMap((p) => {
      const s = lines.get(p.franchise);
      if (!s) return [];
      return [{
        franchise: s.franchise, bracket: p.bracket, seed: p.seed, shared: p.shared,
        wins: s.wins, losses: s.losses, ties: s.ties,
        breakdown: breakdownPct(s),
        breakdownWins: s.breakdownWins, breakdownLosses: s.breakdownLosses, breakdownTies: s.breakdownTies,
        marks: seeds!.marks[p.franchise] ?? [],
        seedLockedIn: seedLock?.[p.franchise] ?? null,
      }];
    });

    if (input) preview = firstRounds(seeds?.places ?? [], input.brackets);

    if (input && input.remaining.length > 0 && input.remaining.length <= EXACT_LIMIT) {
      const odds = clinchOdds(input)!;
      const cg = clinchGrid(input)!;
      grid = (seeds?.places ?? []).flatMap((p) => {
        const franchise = names[p.franchise];
        const s = lines.get(p.franchise);
        if (!franchise || !s) return [];
        const o = odds[p.franchise];
        const g = cg[p.franchise];
        const cell = (status: typeof g.bye, pct: number) => ({ status, odds: pct });
        return [{
          franchise,
          wins: s.wins, losses: s.losses, ties: s.ties,
          breakdown: breakdownPct(s),
          breakdownWins: s.breakdownWins, breakdownLosses: s.breakdownLosses, breakdownTies: s.breakdownTies,
          bye: cell(g.bye, o.bye),
          division: cell(g.division, o.division),
          playoffs: cell(g.playoffs, o.playoffs),
          mediocreBowl: cell(g.mediocreBowl, o.mediocreBowl),
          shitBowl: cell(g.shitBowl, o.shitBowl),
          shitBowlBye: cell(g.shitBowlBye, o.shitBowlBye),
        }];
      });

      const bracketOf = bracketOdds(input)!;
      paths = (seeds?.places ?? []).flatMap(({ franchise: id }) => {
        const franchise = names[id];
        if (!franchise) return [];
        return BRACKET_ORDER.flatMap((bracket) => {
          const o = bracketOf[id][bracket];
          if (o <= 0 || o >= 1) return [];
          const branches = pathsToFruition(input, id, bracket);
          return branches ? [{ franchise, bracket, odds: o, branches }] : [];
        });
      });
    }
  }

  const winners = bracketWinners(db, season);
  const crownOf = (key: BracketKey) => {
    const w = winners.filter((x) => x.bracket === key && x.franchise);
    return w.length === 1 ? w[0].franchise : null;
  };
  const places = phase === 'brackets' ? (seasonPicture(db, season)?.places ?? []) : [];
  // The bracket pairings of the week being played fill each bracket's next column.
  const placed = phase === 'brackets' && playing !== null ? bracketPairings(db, season, playing, specs) : [];
  const brackets: HomeData['brackets'] =
    phase === 'brackets'
      ? specs.map((spec) => ({
          key: spec.bracket,
          columns: bracketColumns(spec, places, played, placed),
          winner: crownOf(spec.bracket),
        }))
      : [];

  const list = awards(db);
  const awarded = phase === 'regular' ? awardLeaders(db, season) : awardWinners(db, { season });
  const awardLines = list
    .map((award) => ({ award, won: awarded.filter((w) => w.award === award.slug) }))
    .filter((a) => a.won.length)
    .map(({ award, won }) => ({
      award: { slug: award.slug, name: award.name, measure: award.measure },
      franchises: won.map((w) => w.franchise),
      value: awardValue(award.unit, won[0].value),
    }));

  const records = recordsThisSeason(db).map((h) => ({
    record: { slug: h.def.slug, name: h.def.name },
    rank: h.rank,
    franchises: holders(h.def, h.entry).map((f) => ({ id: f.id, name: f.name })),
    figure: figureText(h.def, h.entry.value),
  }));

  const predictor = predictorSeason(db);
  return {
    season,
    phase,
    through,
    playing,
    updated: buildDate(db).text,
    names,
    picture,
    grid,
    paths,
    preview,
    brackets,
    awards: awardLines,
    records,
    honours:
      phase === 'off-season'
        ? { playoffs: crownOf('playoffs'), shit_bowl: crownOf('shit_bowl'), mediocre_bowl: crownOf('mediocre_bowl') }
        : null,
    next: now.next ? { season: now.next.season, draft: now.next.draftStart === null ? null : ukDate(now.next.draftStart) } : null,
    predictor: predictor === season ? predictorUrl(season) : null,
  };
}
