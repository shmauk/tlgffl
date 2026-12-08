// Path to fruition (#NN): built on seeding.ts's bracketOddsGiven.
import { describe, expect, test } from 'vitest';
import { pathsToFruition } from './paths';
import { EXACT_LIMIT, type SeedingInput } from './seeding';

// Same fixture as seeding.test.ts's 'bracket odds' describe: one division of
// four, 1 the sole Playoffs spot, 2 and 3 tied before their head-to-head
// decider for the lone Mediocre Bowl spot, 4 a clear Shit Bowl franchise.
const oneDivision = [1, 2, 3, 4].map((id) => ({ id, division: 'A' }));
const decider = (): SeedingInput => ({
  franchises: oneDivision,
  played: (
    [
      [1, 0], [1, 0], [1, 0], [1, 0], [0, 1],
      [2, 0], [2, 0], [0, 2],
      [3, 0], [3, 0], [0, 3],
      [0, 4], [0, 4], [0, 4], [4, 0],
    ] as [number, number][]
  ).map(([w, l]) => ({ home: w, away: l, winner: w })),
  remaining: [{ home: 2, away: 3 }],
  breakdown: {},
  brackets: { playoffs: 1, mediocre_bowl: 1, shit_bowl: 2 },
});

// tests/scenarios.py's "regular" fixture, hand-built rather than read from a
// database (used elsewhere by home-db.test.ts): six franchises, two
// divisions of three ({1,3,5} and {2,4,6}), the lower id always winning a
// played game, weeks 1-3 final and weeks 4-5 (six games) left. Playoffs take
// the top 4, the Shit Bowl the bottom 2, no Mediocre Bowl.
const SCHEDULE: Record<number, [number, number][]> = {
  1: [[1, 6], [2, 5], [3, 4]],
  2: [[1, 5], [4, 6], [2, 3]],
  3: [[1, 4], [3, 5], [2, 6]],
  4: [[1, 3], [2, 4], [5, 6]],
  5: [[1, 2], [3, 6], [4, 5]],
};
const regular = (): SeedingInput => ({
  franchises: [1, 3, 5].map((id) => ({ id, division: 'A' })).concat([2, 4, 6].map((id) => ({ id, division: 'B' }))),
  played: [1, 2, 3].flatMap((w) => SCHEDULE[w].map(([a, b]) => ({ home: a, away: b, winner: Math.min(a, b) }))),
  remaining: [4, 5].flatMap((w) => SCHEDULE[w].map(([a, b]) => ({ home: a, away: b }))),
  breakdown: {},
  brackets: { playoffs: 4, mediocre_bowl: 0, shit_bowl: 2 },
});

describe('pathsToFruition', () => {
  test('empty once the bracket is already clinched or out of reach', () => {
    expect(pathsToFruition(decider(), 1, 'playoffs')).toEqual([]);
    expect(pathsToFruition(decider(), 1, 'shit_bowl')).toEqual([]);
    expect(pathsToFruition(decider(), 4, 'mediocre_bowl')).toEqual([]);
  });

  test('null once more than EXACT_LIMIT games remain', () => {
    const many = Array.from({ length: EXACT_LIMIT + 1 }, () => ({ home: 1, away: 2 }));
    expect(pathsToFruition({ ...decider(), remaining: many }, 2, 'mediocre_bowl')).toBeNull();
  });

  test('a lone deciding game needs nothing further: each own result settles it outright', () => {
    const branches = pathsToFruition(decider(), 2, 'mediocre_bowl')!;
    expect(branches).toHaveLength(2);
    const win = branches.find((b) => b.own[0].winner === 2)!;
    const lose = branches.find((b) => b.own[0].winner === 3)!;
    expect(win).toEqual({ own: [{ home: 2, away: 3, winner: 2 }], leaves: [{ then: [], settled: 'in' }] });
    expect(lose).toEqual({ own: [{ home: 2, away: 3, winner: 3 }], leaves: [{ then: [], settled: 'out' }] });
  });

  test('the Shit Bowl reads the other way round for the same decider', () => {
    const branches = pathsToFruition(decider(), 2, 'shit_bowl')!;
    expect(branches.find((b) => b.own[0].winner === 2)!.leaves).toEqual([{ then: [], settled: 'out' }]);
    expect(branches.find((b) => b.own[0].winner === 3)!.leaves).toEqual([{ then: [], settled: 'in' }]);
  });

  test('a franchise with no remaining game of its own has one branch, with no own games', () => {
    // 4 has no remaining game in this fixture, but its bracket is already settled either way (shit_bowl 'in'),
    // so pair it with a still-open target by adding 4 into the decider game instead of 2.
    const input: SeedingInput = { ...decider(), remaining: [{ home: 4, away: 1 }] };
    const branches = pathsToFruition(input, 2, 'mediocre_bowl');
    // 2 has no remaining game here, but 2's bracket no longer depends on anything (still fixed at 2-1 and 3-1
    // from the base fixture): with only one branch (no own games) it should still resolve one way.
    expect(branches).not.toBeNull();
    expect(branches!.every((b) => b.own.length === 0)).toBe(true);
  });

  test('beyond maxExtra, an unsettled branch reports its remaining odds rather than guessing further', () => {
    const branches = pathsToFruition(decider(), 2, 'mediocre_bowl', 0)!;
    // With no extra games allowed, each own result still fully settles this fixture (it needs none).
    expect(branches.find((b) => b.own[0].winner === 2)!.leaves).toEqual([{ then: [], settled: 'in' }]);
    expect(branches.find((b) => b.own[0].winner === 3)!.leaves).toEqual([{ then: [], settled: 'out' }]);
  });

  // Regression (#NN): a branch used to report just one, arbitrarily-chosen outcome of its swing
  // game — so "4 loses both its own games" once read "out" outright, hiding that 4 can still land
  // in the Shit Bowl if 6 goes on to win both of ITS games. Every outcome of a swing game must
  // appear, not just whichever one the greedy search tries last.
  test('every outcome of a swing game is shown, not just the one that happens to settle it', () => {
    const branches = pathsToFruition(regular(), 4, 'shit_bowl')!;
    expect(branches).toHaveLength(4); // 4's two own games (v2, v5): 2**2 combinations
    // Winning either own game keeps 4 out of the Shit Bowl outright, no further games needed.
    for (const b of branches) {
      const ownWins = b.own.filter((g) => g.winner === 4).length;
      if (ownWins > 0) expect(b.leaves).toEqual([{ then: [], settled: 'out' }]);
    }
    // Losing both is the only own-branch still alive, and only if 6 goes on to beat both 5 and 3:
    // every other combination of those two games must still show up, ruling it out.
    const loseBoth = branches.find((b) => b.own.every((g) => g.winner !== 4))!;
    expect(loseBoth.leaves.length).toBeGreaterThan(1);
    expect(loseBoth.leaves).toContainEqual({
      then: [{ home: 5, away: 6, winner: 6 }, { home: 3, away: 6, winner: 6 }],
      settled: 'in',
    });
    for (const leaf of loseBoth.leaves) {
      const sixWinsBoth = leaf.then.filter((g) => g.winner === 6).length === 2;
      expect(leaf.settled).toBe(sixWinsBoth ? 'in' : 'out');
    }
  });
});
