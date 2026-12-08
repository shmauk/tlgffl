// "Path to fruition" (#NN): for a franchise still on the bubble for a bracket
// (bracketOdds strictly between 0 and 1), every combination of its own
// remaining games, each followed by every result of whichever other game
// swings it most, recursed a few games deep. Pure, built entirely on
// seeding.ts's bracketOddsGiven (ADR 0005): no new seeding logic of its own.
import { bracketOddsGiven, type FranchiseId, type SeedingInput } from './seeding';
import type { BracketKey } from './brackets';

export interface PathGame {
  home: FranchiseId;
  away: FranchiseId;
  winner: FranchiseId;
}

/** One way the games beyond a branch's own could go, and what it comes to. */
export interface PathLeaf {
  /** Further results, beyond its own, assumed to reach this leaf. */
  then: PathGame[];
  /** 'in': this leaf's games guarantee the bracket. 'out': they rule it out. A number: still open, at these odds (0 < odds < 1), after maxExtra more games or no single game left that swings it further. */
  settled: 'in' | 'out' | number;
}

export interface PathBranch {
  /** This branch's assumed results for the franchise's own remaining games. */
  own: PathGame[];
  /** Every way the other games left could go from here: exhaustive, not just the likeliest. */
  leaves: PathLeaf[];
}

/**
 * Every combination of the franchise's own remaining games, each followed by
 * every result of the other game that swings its odds most (tried both ways,
 * never just the one that happens to settle it), recursed up to maxExtra
 * games deep. Empty once the bracket is already clinched or out of reach;
 * null if bracketOdds itself is (beyond EXACT_LIMIT remaining games,
 * seeding.ts).
 */
export function pathsToFruition(
  input: SeedingInput,
  franchise: FranchiseId,
  bracket: BracketKey,
  maxExtra = 3,
): PathBranch[] | null {
  const odds = bracketOddsGiven(input, new Map());
  if (!odds) return null;
  const o = odds[franchise][bracket];
  if (o <= 0 || o >= 1) return [];
  const ownIdx = input.remaining
    .map((g, i) => (g.home === franchise || g.away === franchise ? i : -1))
    .filter((i) => i >= 0);
  const branches: PathBranch[] = [];
  for (let c = 0; c < 2 ** ownIdx.length; c++) {
    const own = ownIdx.map((i, k) => {
      const g = input.remaining[i];
      const winner = (c >> k) & 1 ? g.home : g.away;
      return { home: g.home, away: g.away, winner };
    });
    const fixed = new Map(ownIdx.map((i, k) => [i, own[k].winner]));
    branches.push({ own, leaves: leavesFrom(input, franchise, bracket, fixed, [], maxExtra) });
  }
  return branches;
}

function leavesFrom(
  input: SeedingInput,
  franchise: FranchiseId,
  bracket: BracketKey,
  fixed: Map<number, FranchiseId>,
  then: PathGame[],
  left: number,
): PathLeaf[] {
  const odds = bracketOddsGiven(input, fixed)![franchise][bracket];
  if (odds >= 1) return [{ then, settled: 'in' }];
  if (odds <= 0) return [{ then, settled: 'out' }];
  if (left <= 0) return [{ then, settled: odds }];
  // Whichever other remaining game swings these odds furthest between its two outcomes.
  let best: { i: number; spread: number } | null = null;
  for (let i = 0; i < input.remaining.length; i++) {
    if (fixed.has(i)) continue;
    const g = input.remaining[i];
    const oHome = bracketOddsGiven(input, new Map([...fixed, [i, g.home]]))![franchise][bracket];
    const oAway = bracketOddsGiven(input, new Map([...fixed, [i, g.away]]))![franchise][bracket];
    const spread = Math.abs(oHome - oAway);
    if (!best || spread > best.spread) best = { i, spread };
  }
  if (!best || best.spread <= 0) return [{ then, settled: odds }];
  const g = input.remaining[best.i];
  const branch = (winner: FranchiseId) =>
    leavesFrom(input, franchise, bracket, new Map(fixed).set(best!.i, winner), [...then, { home: g.home, away: g.away, winner }], left - 1);
  return [...branch(g.home), ...branch(g.away)];
}
