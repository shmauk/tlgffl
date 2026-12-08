// What the home page (#16, #35) shows: the current season's hub, in one of
// three phases. src/lib/home-db.ts fills it from the database and the build
// date; src/components/Home.astro renders it.
import type { SeasonFranchise } from './db';
import type { Column } from './bracket-columns';
import type { Phase } from './current';
import type { BracketKey } from './brackets';
import type { ClinchStatus, Mark } from './seeding';
import type { PathBranch } from './paths';
import type { FirstRound } from './predictor';

/** One line of the compact playoff picture, in seed order. */
export interface PictureLine {
  franchise: SeasonFranchise;
  bracket: BracketKey;
  seed: number;
  /** Level after every tiebreak but scissors-paper-rock. */
  shared: boolean;
  wins: number;
  losses: number;
  ties: number;
  /** Breakdown %, as a fraction. */
  breakdown: number | null;
  /** Breakdown's own win-loss-tie record, behind the percentage. */
  breakdownWins: number | null;
  breakdownLosses: number | null;
  breakdownTies: number | null;
  marks: Mark[];
  /** Odds, as a fraction, that this exact seed is where the franchise ends up. Null while more than EXACT_LIMIT games remain. */
  seedLockedIn: number | null;
}

/** One of the clinch grid's six columns for one franchise: Yes/Maybe/No, with Maybe's odds (a fraction). */
export interface GridCell {
  status: ClinchStatus;
  odds: number;
}

/** One row of the clinch grid (#NN): every bracket outcome at once, not just the most telling mark. */
export interface GridLine {
  franchise: SeasonFranchise;
  wins: number;
  losses: number;
  ties: number;
  /** Breakdown %, as a fraction, or null while it isn't known yet. */
  breakdown: number | null;
  /** Breakdown's own win-loss-tie record, behind the percentage. */
  breakdownWins: number | null;
  breakdownLosses: number | null;
  breakdownTies: number | null;
  bye: GridCell;
  division: GridCell;
  playoffs: GridCell;
  mediocreBowl: GridCell;
  shitBowl: GridCell;
  shitBowlBye: GridCell;
}

/** One bubble franchise's simplest paths to, or away from, a bracket still in doubt for it (#NN). */
export interface PathLine {
  franchise: SeasonFranchise;
  bracket: BracketKey;
  /** Its current odds of that bracket, a fraction strictly between 0 and 1. */
  odds: number;
  branches: PathBranch[];
}

export interface AwardLine {
  /** measure says what the value is: "Average margin (points)". */
  award: { slug: string; name: string; measure: string };
  franchises: SeasonFranchise[];
  /** The value as it reads: 12.34, $22, 24.0%. */
  value: string;
}

/** An entry a franchise set this season in a record's top ten. */
export interface RecordLine {
  record: { slug: string; name: string };
  rank: number;
  franchises: { id: number; name: string }[];
  /** The figure as the record shows it. */
  figure: string;
}

export interface BracketView {
  key: BracketKey;
  columns: Column[];
  /** Once crowned. */
  winner: SeasonFranchise | null;
}

export interface HomeData {
  season: number;
  phase: Phase;
  through: number | null;
  playing: number | null;
  /** "Updated 14 October 2026". */
  updated: string;
  /** Every franchise of the season, by id (the bracket columns name them by id). */
  names: Record<number, SeasonFranchise>;
  /** While the regular season is on. */
  picture: PictureLine[] | null;
  /**
   * The clinch grid (#NN): every franchise's odds of each bracket outcome, not
   * just the picture's most-telling mark. In picture's order; null while the
   * regular season isn't on, or once more than EXACT_LIMIT games remain
   * (seeding.ts) — too far out for exact odds.
   */
  grid: GridLine[] | null;
  /**
   * Path to fruition (#NN): for every franchise still on the bubble (grid
   * shows Maybe) for a bracket, its simplest remaining games either way. Null
   * under the same conditions as grid; empty once nobody is on the bubble.
   */
  paths: PathLine[] | null;
  /**
   * Today's projected first round per bracket (#NN): the byes and pairs the
   * seeds give right now, if the season ended today. Null while the regular
   * season isn't on.
   */
  preview: FirstRound[] | null;
  /** From the end of the regular season. */
  brackets: BracketView[];
  /** Leaders during the regular season, winners afterwards. */
  awards: AwardLine[];
  records: RecordLine[];
  /** In the off-season: who each bracket crowned (null if unknown). */
  honours: Record<BracketKey, SeasonFranchise | null> | null;
  /** In the off-season, once Sleeper has next season. draft is "1 September 2026" or null. */
  next: { season: number; draft: string | null } | null;
  /** The playoff predictor's URL (#36), while it exists for this season. */
  predictor: string | null;
}
