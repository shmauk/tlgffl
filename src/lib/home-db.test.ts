// The home page's data (#35) in each of its phases, from the scenario
// databases the real Python build makes (tests/scenarios.py, which describes
// the season). Every expected value is worked by hand from that description:
// the lower id always wins, roster r scores 130 - 10r + week, and the
// regular season is weeks 1-5. site-tests/home.test.mjs checks the real site.
import { describe, expect, inject, test } from 'vitest';
import { open } from './database';
import { homeData } from './home-db';

const team = (id: number) => ({ id, name: `Team ${id}`, teamName: `Team ${id}` });
const ALL = [1, 2, 3, 4, 5, 6].map(team);
const highestScore = (figure: string) => ({
  record: { slug: 'highest-score', name: 'Highest score' }, rank: 1, franchises: [{ id: 1, name: 'Team 1' }], figure,
});
// After week 5 (the whole regular season): 1 and 6 average a 30-point margin, 2 and 5 22, 3 and 4
// 18; every franchise's scores are 1-5 above its own base (standard deviation 1.58); 4 averaged
// 92.67 in its three losses (weeks 1, 3, 4), and 3 averaged 103 in its three wins (weeks 1, 3, 5).
// Nobody made a move.
const SEASON_AWARDS = [
  { award: { slug: 'nail-biter', name: 'Nail Biter', measure: 'Average margin (points)' }, franchises: [team(3), team(4)], value: '18.00' },
  { award: { slug: 'standard-deviation', name: 'Standard Deviation', measure: 'Spread of scores (points)' }, franchises: ALL, value: '1.58' },
  { award: { slug: 'heartbreaker', name: 'Heartbreaker', measure: 'Average score in losses (points)' }, franchises: [team(4)], value: '92.67' },
  { award: { slug: 'lucky-duck', name: 'Lucky Duck', measure: 'Average score in wins (points)' }, franchises: [team(3)], value: '103.00' },
  { award: { slug: 'pick-a-lane', name: 'Pick a Lane', measure: 'Adds plus trades' }, franchises: ALL, value: '0' },
];

describe('the regular season, week 3 final and week 4 being played', () => {
  const data = homeData(open(inject('scenarios').regular))!;

  test('is 2025’s regular season, through week 3', () => {
    expect(data).toMatchObject({ season: 2025, phase: 'regular', through: 3, playing: 4, updated: 'Updated 24 September 2025' });
  });

  test('has neither this week’s games nor last week’s results: Sleeper shows those (#53)', () => {
    expect(data).not.toHaveProperty('thisWeek');
    expect(data).not.toHaveProperty('lastWeek');
  });

  test('the playoff picture seeds the table and marks who is sure of a bracket', () => {
    // 3-0, 3-0, 2-1, 1-2, 0-3, 0-3. Division winners 1 (Group A) and 2 (Group B), split on
    // Breakdown; 5 and 6 likewise. Each division's loser is in the Shit Bowl and everyone else
    // in the Playoffs. With two weeks left, Group A's loser can only be 5: 3 can do no worse
    // than 2-3, 5 no better, and 3 beat 5. In Group B, 4 or 6 could still finish last.
    // Breakdown compares each week's score against all 5 rivals: 3 weeks * 5 rivals = 15 games.
    const line = (id: number, bracket: string, seed: number, wins: number, breakdown: number, marks: string[], seedLockedIn: number) =>
      ({
        franchise: team(id), bracket, seed, shared: false, wins, losses: 3 - wins, ties: 0, breakdown, marks, seedLockedIn,
        breakdownWins: Math.round(breakdown * 15), breakdownLosses: 15 - Math.round(breakdown * 15), breakdownTies: 0,
      });
    expect(data.picture).toEqual([
      line(1, 'playoffs', 1, 3, 1, ['PLAYOFFS'], 0.5),
      line(2, 'playoffs', 2, 3, 0.8, ['PLAYOFFS'], 0.25),
      line(3, 'playoffs', 3, 2, 0.6, ['PLAYOFFS'], 0.5625),
      line(4, 'playoffs', 4, 1, 0.4, [], 0.5625),
      line(5, 'shit_bowl', 2, 0, 0.2, ['SHIT BOWL'], 0.375),
      line(6, 'shit_bowl', 1, 0, 0, [], 0.625),
    ]);
  });

  test('award lines are the leaders so far', () => {
    // After week 3: 3 has the smallest average margin (10, 10, 20); everyone's scores are 1, 2 and 3
    // above their base; 5 and 6 are the only ones with three losses, and 1 and 2 with three wins.
    expect(data.awards).toEqual([
      { award: { slug: 'nail-biter', name: 'Nail Biter', measure: 'Average margin (points)' }, franchises: [team(3)], value: '13.33' },
      { award: { slug: 'standard-deviation', name: 'Standard Deviation', measure: 'Spread of scores (points)' }, franchises: ALL, value: '1.00' },
      { award: { slug: 'heartbreaker', name: 'Heartbreaker', measure: 'Average score in losses (points)' }, franchises: [team(5)], value: '82.00' },
      { award: { slug: 'lucky-duck', name: 'Lucky Duck', measure: 'Average score in wins (points)' }, franchises: [team(2)], value: '112.00' },
      { award: { slug: 'pick-a-lane', name: 'Pick a Lane', measure: 'Adds plus trades' }, franchises: ALL, value: '0' },
    ]);
  });

  test('records set this season include the highest score', () => {
    expect(data.records).toContainEqual(highestScore('123.00'));
  });

  test('has no brackets or honours yet, and links the predictor', () => {
    expect(data).toMatchObject({ brackets: [], honours: null, next: null, predictor: '/seasons/2025/predictor/' });
  });

  // Two weeks (6 games) remain, well under EXACT_LIMIT, so the clinch grid and
  // paths are the brute-force exact answer. Nobody can have a 1st-round bye or
  // reach the Mediocre Bowl: this format has neither. Group A's loser is settled
  // (5, as the picture already shows); Group B's is still between 4 and 6, whose
  // remaining games (4 v 2, 4 v 5, 6 v 5, 6 v 3) don't overlap, so "4 finishes
  // last" and "6 finishes last" are exactly the complementary event.
  test('the clinch grid: crisp where the picture is, split between the bubble teams', () => {
    const line = (id: number) => data.grid!.find((g) => g.franchise.id === id)!;
    const no = { status: 'no', odds: 0 };
    for (const id of [1, 2, 3, 4, 5, 6]) {
      expect(line(id)).toMatchObject({ bye: no, mediocreBowl: no, shitBowlBye: no });
    }
    expect(line(1)).toMatchObject({ playoffs: { status: 'yes', odds: 1 }, shitBowl: no });
    expect(line(2)).toMatchObject({ playoffs: { status: 'yes', odds: 1 }, shitBowl: no });
    expect(line(3)).toMatchObject({ playoffs: { status: 'yes', odds: 1 }, shitBowl: no });
    expect(line(5)).toMatchObject({ division: no, playoffs: no, shitBowl: { status: 'yes', odds: 1 } });
    for (const id of [1, 2, 3, 4]) expect(line(id).division.odds).toBeGreaterThan(0);
    for (const id of [1, 2, 3, 4]) expect(line(id).division.odds).toBeLessThan(1);
    expect(line(6).division).toEqual(no);
    expect(line(4).playoffs.status).toBe('maybe');
    expect(line(6).shitBowl.status).toBe('maybe');
    expect(line(4).playoffs.odds).toBeCloseTo(line(6).shitBowl.odds, 9);
    expect(line(4).shitBowl.odds).toBeCloseTo(line(6).playoffs.odds, 9);
    expect(line(4).playoffs.odds + line(4).shitBowl.odds).toBeCloseTo(1, 9);
  });

  test('the clinch grid carries each franchise’s current record and Breakdown %, same as the picture', () => {
    for (const p of data.picture!) {
      const g = data.grid!.find((x) => x.franchise.id === p.franchise.id)!;
      expect(g).toMatchObject({
        wins: p.wins, losses: p.losses, ties: p.ties, breakdown: p.breakdown,
        breakdownWins: p.breakdownWins, breakdownLosses: p.breakdownLosses, breakdownTies: p.breakdownTies,
      });
    }
  });

  test('path to fruition: only the two bubble teams, each still live for both brackets', () => {
    expect(data.paths!.map((p) => [p.franchise.id, p.bracket])).toEqual([
      [4, 'playoffs'],
      [4, 'shit_bowl'],
      [6, 'playoffs'],
      [6, 'shit_bowl'],
    ]);
  });

  test('path to fruition: every branch is one of the team’s own remaining games, exhaustively', () => {
    const p4 = data.paths!.find((p) => p.franchise.id === 4 && p.bracket === 'shit_bowl')!;
    expect(p4.branches).toHaveLength(4); // 2 own games left (v2, v5): 2**2 combinations
    for (const b of p4.branches) expect(b.own).toEqual([{ home: 2, away: 4, winner: expect.any(Number) }, { home: 4, away: 5, winner: expect.any(Number) }]);
    const wins = (b: (typeof p4.branches)[number]) => b.own.filter((g) => g.winner === 4).length;
    // Winning either own game keeps 4 out of the Shit Bowl outright: settled with nothing further to play.
    for (const b of p4.branches) if (wins(b) > 0) expect(b.leaves).toEqual([{ then: [], settled: 'out' }]);
    // Losing both is the only branch where the Shit Bowl is still (partly) alive, and only if 6 goes
    // on to beat both 5 and 3: every other way those two games could go must still show up, ruling it out.
    const loseBoth = p4.branches.find((b) => wins(b) === 0)!;
    expect(loseBoth.leaves.length).toBeGreaterThan(1);
    expect(loseBoth.leaves.some((l) => l.settled === 'in')).toBe(true);
    expect(loseBoth.leaves.some((l) => l.settled === 'out')).toBe(true);
  });
});

describe('the brackets, week 6 final and week 7 being played', () => {
  const data = homeData(open(inject('scenarios').brackets))!;
  const side = (id: number, seed: number) => ({ id, seed });

  test('is 2025’s brackets, through week 6', () => {
    expect(data).toMatchObject({ season: 2025, phase: 'brackets', through: 6, playing: 7, updated: 'Updated 15 October 2025' });
  });

  test('has neither this week’s games nor last week’s results', () => {
    expect(data).not.toHaveProperty('thisWeek');
    expect(data).not.toHaveProperty('lastWeek');
  });

  // The Playoffs final, week 7, is being played; Sleeper's other pairings are left out.
  test('each bracket’s columns name its rounds from the format, not the rounds played so far', () => {
    expect(data.brackets).toEqual([
      {
        key: 'playoffs',
        columns: [
          {
            week: 6, title: 'Semi-finals', byes: [],
            games: [
              { home: side(1, 1), away: side(4, 4), homePoints: 126, awayPoints: 96, winner: 1 },
              { home: side(2, 2), away: side(3, 3), homePoints: 116, awayPoints: 106, winner: 2 },
            ],
          },
          {
            week: 7, title: 'Final', byes: [],
            games: [{ home: side(1, 1), away: side(2, 2), homePoints: null, awayPoints: null, winner: null }],
          },
        ],
        winner: null,
      },
      {
        key: 'shit_bowl',
        columns: [
          {
            week: 6, title: 'Final', byes: [],
            games: [{ home: side(5, 2), away: side(6, 1), homePoints: 86, awayPoints: 76, winner: 5 }],
          },
        ],
        // The Shit Bowl's loser is crowned.
        winner: team(6),
      },
    ]);
  });

  test('award lines are the season’s winners', () => {
    expect(data.awards).toEqual(SEASON_AWARDS);
  });

  test('records set this season include the highest score', () => {
    expect(data.records).toContainEqual(highestScore('126.00'));
  });

  test('has no playoff picture, honours or predictor', () => {
    expect(data).toMatchObject({ picture: null, grid: null, paths: null, honours: null, next: null, predictor: null });
  });
});

describe('the off-season, before 2026’s week 1', () => {
  const data = homeData(open(inject('scenarios')['off-season']))!;

  test('is still 2025, through its last week, with nothing being played', () => {
    expect(data).toMatchObject({ season: 2025, phase: 'off-season', through: 7, playing: null, updated: 'Updated 1 August 2026' });
  });

  test('has neither this week’s games nor last week’s results', () => {
    expect(data).not.toHaveProperty('thisWeek');
    expect(data).not.toHaveProperty('lastWeek');
  });

  test('honours who each bracket crowned', () => {
    expect(data.honours).toEqual({ playoffs: team(1), shit_bowl: team(6), mediocre_bowl: null });
  });

  test('names next season and its draft', () => {
    expect(data.next).toEqual({ season: 2026, draft: '1 September 2026' });
  });

  test('award lines are the season’s winners', () => {
    expect(data.awards).toEqual(SEASON_AWARDS);
  });

  test('records set this season include the highest score', () => {
    expect(data.records).toContainEqual(highestScore('127.00'));
  });

  test('has no playoff picture, brackets or predictor', () => {
    expect(data).toMatchObject({ picture: null, grid: null, paths: null, brackets: [], predictor: null });
  });
});
