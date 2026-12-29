"""Sleeper-era games (ADR 0001, Sleeper era) from the snapshots in data/sleeper/.

A game's score is Sleeper's matchup `points`, or `custom_points` when the
commissioner overrode it; nothing is re-scored. Matchups carry no "final"
flag: a week is final once the league is complete or Sleeper has scored it
(`last_scored_leg`). Only final weeks become games.

In the regular season the games are Sleeper's pairings. In a bracket week
they are the league's own, listed by hand in data/sleeper_brackets.csv, and
Sleeper only supplies each roster's points (ADR 0007).
"""
import json
from collections import defaultdict
from typing import NamedTuple

from recordbook.brackets import went_on
from recordbook.formats import BRACKET_NAMES
from recordbook.games import Game, breakdown, regular_season_results, win_pct


class SleeperError(Exception):
    """The Sleeper snapshots and the hand-kept tables don't fit together."""


def read_weeks(sleeper_dir, year):
    """{week: matchup rows} for the season's snapshots."""
    out = {}
    for f in sorted(sleeper_dir.glob(f"{year}-matchups-*.json")):
        out[int(f.stem.rsplit("-", 1)[1])] = json.loads(f.read_text(encoding="utf-8"))
    return out


def team_names(sleeper_dir, year):
    """{roster: team name} from the season's weekly team-name snapshots
    ({year}-team_names-{week}.json, written by the fetch): each roster's
    latest non-empty name. Sleeper's team names are only current-state, so
    an empty one keeps the name the roster had before."""
    out = {}
    for f in sorted(sleeper_dir.glob(f"{year}-team_names-*.json")):
        for r in json.loads(f.read_text(encoding="utf-8")):
            if (r.get("team_name") or "").strip():
                out[r["roster_id"]] = r["team_name"].strip()
    return out


def final_weeks(league, weeks):
    """The weeks whose scores are final."""
    if league.get("status") == "complete":
        return set(weeks)
    scored = (league.get("settings") or {}).get("last_scored_leg") or 0
    return {w for w in weeks if w <= scored}


def score(row):
    """A roster's points for the week: the commissioner's override if any."""
    return row["custom_points"] if row.get("custom_points") is not None else row["points"]


def pairings(rows):
    """[(roster, points, roster, points)] for the week's pairings, lower roster first."""
    by_matchup = defaultdict(list)
    for r in rows:
        if r.get("matchup_id") is not None:
            by_matchup[r["matchup_id"]].append(r)
    out = []
    for m, pair in sorted(by_matchup.items()):
        if len(pair) != 2:
            raise SleeperError(f"matchup {m} has {len(pair)} rosters, not 2")
        a, b = sorted(pair, key=lambda r: r["roster_id"])
        out.append((a["roster_id"], round(score(a), 2), b["roster_id"], round(score(b), 2)))
    return out


TITLES = {key: f"the {name}" for key, name in BRACKET_NAMES.items()}
BRACKET_GAMES = "data/sleeper_brackets.csv"


class BracketGame(NamedTuple):
    """One of the league's bracket games, a row of the hand-kept table."""
    a: int                     # the two rosters, lower first
    b: int
    bracket: str
    round: int
    advanced: int | None = None  # the roster that went on from a tie


def read_bracket_games(rows):
    """{season: {week: [BracketGame]}} from the hand-kept table's rows."""
    out = defaultdict(lambda: defaultdict(list))
    for r in rows:
        season, week = int(r["season"]), int(r["week"])
        a, b = sorted((int(r["roster_a"]), int(r["roster_b"])))
        bracket = r["bracket"].strip()
        if bracket not in TITLES:
            raise SleeperError(f"{season} week {week}: {BRACKET_GAMES} names bracket {bracket!r} "
                               f"(expected one of {', '.join(TITLES)})")
        rnd = (r.get("round") or "").strip()
        if not rnd:
            raise SleeperError(f"{season} week {week}: {BRACKET_GAMES} gives rosters {a} and {b} no round")
        for g in out[season][week]:
            if twice := {a, b} & {g.a, g.b}:
                raise SleeperError(f"{season} week {week}: {BRACKET_GAMES} gives roster {min(twice)} two games")
        advanced = (r.get("advanced") or "").strip()
        out[season][week].append(BracketGame(a, b, bracket, int(rnd), int(advanced) if advanced else None))
    return out


def season_games(year, league, weeks, fmt, franchise_of, bracket_games):
    """The season's final games. franchise_of(roster id) gives the franchise;
    bracket_games is the season's hand-kept bracket games (read_bracket_games).

    A regular-season week's games are Sleeper's pairings. A bracket week's are
    the hand-kept ones, each scored from its two rosters' own points, whoever
    Sleeper paired them with: Sleeper scores every roster, paired or not. A
    final week must have exactly the games the season's format gives it.
    """
    first, last = fmt.regular_season
    bracket_weeks = {w for b in fmt.brackets.values() for w in b.weeks}
    for week, listed in sorted(bracket_games.items()):
        for g in listed:
            check_bracket_game(year, week, g, fmt)
    games = []
    for week in sorted(final_weeks(league, weeks)):
        if first <= week <= last:
            for a, pa, b, pb in pairings(weeks[week]):
                home, away = franchise_of(a), franchise_of(b)
                games.append(Game(year, week, "regular", None, None, "final", home, pa, away, pb,
                                  _winner(home, pa, away, pb)))
        elif week in bracket_weeks:
            listed = bracket_games.get(week, [])
            check_bracket_week(year, week, listed, fmt)
            points = {r["roster_id"]: round(score(r), 2) for r in weeks[week]}
            games += [_bracket_game(year, week, g, fmt, franchise_of, points) for g in listed]
    return games


def _winner(home, home_points, away, away_points):
    return home if home_points > away_points else away if away_points > home_points else None


def _bracket_game(year, week, g, fmt, franchise_of, points):
    for r in (g.a, g.b):
        if r not in points:
            raise SleeperError(f"{year} week {week}: {BRACKET_GAMES} names roster {r}, which Sleeper has no score for")
    home, away = franchise_of(g.a), franchise_of(g.b)
    winner = _winner(home, points[g.a], away, points[g.b])
    advanced = None
    if winner is None and not fmt.brackets[g.bracket].series:
        if g.advanced not in (g.a, g.b):
            raise SleeperError(f"{year} week {week}: rosters {g.a} and {g.b} tied in {TITLES[g.bracket]}, so "
                               f"the higher seed went on: name its roster under advanced in {BRACKET_GAMES}")
        advanced = franchise_of(g.advanced)
    elif g.advanced is not None:
        raise SleeperError(f"{year} week {week}: {BRACKET_GAMES} names who advanced from rosters {g.a} and "
                           f"{g.b}, but their game wasn't a tied knockout game")
    return Game(year, week, "bracket", g.bracket, g.round, "final", home, points[g.a], away, points[g.b],
                winner, advanced)


def check_bracket_game(year, week, g, fmt):
    """Fails a hand-kept game its bracket doesn't play that week, or in another round."""
    bracket = fmt.brackets.get(g.bracket)
    played = bracket.weeks if bracket else ()
    where = f"{year} week {week}: {BRACKET_GAMES} puts rosters {g.a} and {g.b} in {TITLES[g.bracket]}"
    if week not in played:
        raise SleeperError(f"{where}, which data/formats.yaml plays in weeks {', '.join(map(str, played)) or 'none'}")
    if g.round != bracket.round_in(week):
        raise SleeperError(f"{where} round {g.round}, but that week is its round {bracket.round_in(week)}")


def check_bracket_week(year, week, listed, fmt):
    """Fails a final bracket week without exactly the games the format gives it."""
    for name, bracket in fmt.brackets.items():
        if week not in bracket.weeks:
            continue
        n, expected = sum(g.bracket == name for g in listed), bracket.games_in(week)
        if n != expected:
            raise SleeperError(f"{year} week {week}: {TITLES[name]} has {expected} game(s) that week "
                               f"(data/formats.yaml), but {BRACKET_GAMES} lists {n}")


def upcoming(year, league, weeks, fmt, franchise_of):
    """upcoming_games rows (season, week, home, away): the regular-season
    pairings Sleeper has scheduled but not yet finished scoring. The seeding
    module needs them for clinch marks (ADR 0005); they are never games."""
    first, last = fmt.regular_season
    final = final_weeks(league, weeks)
    return [(year, week, franchise_of(a), franchise_of(b))
            for week in sorted(weeks) if first <= week <= last and week not in final
            for a, _pa, b, _pb in pairings(weeks[week])]


def still_in(games, fmt):
    """{franchise: bracket} for every franchise that has played in one of the
    season's brackets and not gone out of it. A loser goes out, but in the Shit
    Bowl, where losing advances you, a winner does; a tie puts nobody out, and
    a series ("best of three") keeps both franchises to the end."""
    out, member = set(), {}
    for g in sorted(games, key=lambda g: g.week):
        if g.phase != "bracket" or g.bracket not in fmt.brackets:
            continue
        member.setdefault(g.home, g.bracket)
        member.setdefault(g.away, g.bracket)
        if fmt.brackets[g.bracket].series or g.winner is None:
            continue
        loser = g.away if g.winner == g.home else g.home
        out.add(g.winner if g.bracket == "shit_bowl" else loser)
    return {f: b for f, b in member.items() if f not in out}


def upcoming_brackets(year, league, weeks, fmt, franchise_of, bracket_games, games):
    """upcoming_bracket_pairings rows (season, week, home, away, bracket,
    round): the bracket games still to play, never games yet, and their scores
    never kept. They are the hand-kept ones, once a bracket has its rows for
    the week. Until then they are read off Sleeper's own pairings, the best
    guess there is: a pairing with a franchise still in a bracket (games: the
    season's final games) is that bracket's game, if it plays that week. The
    rest, before either franchise has played a bracket game, stay None: only
    the seeds can place them, and the seeding module owns those (ADR 0005)."""
    final = final_weeks(league, weeks)
    alive = still_in([g for g in games if g.season == year], fmt)
    rows = []
    for week in sorted(weeks):
        playing = {name for name, b in fmt.brackets.items() if week in b.weeks}
        if not playing or week in final:
            continue
        listed = bracket_games.get(week, [])
        rows += [(year, week, franchise_of(g.a), franchise_of(g.b), g.bracket, g.round) for g in listed]
        unlisted = playing - {g.bracket for g in listed}
        if not unlisted:
            continue
        placed = {r for g in listed for r in (g.a, g.b)}
        for a, _pa, b, _pb in pairings(weeks[week]):
            if a in placed or b in placed:
                continue
            home, away = franchise_of(a), franchise_of(b)
            found = {alive[f] for f in (home, away) if f in alive}
            found = found.pop() if len(found) == 1 else None
            if found in playing - unlisted:
                continue
            bracket = found if found in unlisted else None
            rows.append((year, week, home, away, bracket, fmt.brackets[bracket].round_in(week) if bracket else None))
    return rows


def calendar(sleeper_dir, year):
    """The season_calendar row (season, draft start, week 1 date): the draft's
    start time in ms (the earliest of drafts[].start_time, None until set) and
    the NFL season's start date from the {year}-state.json snapshot (None if
    the fetch never saw that season in Sleeper's state)."""
    drafts = _read(sleeper_dir / f"{year}-drafts.json") or []
    times = [d["start_time"] for d in drafts if d.get("start_time")]
    state = _read(sleeper_dir / f"{year}-state.json") or {}
    return (year, min(times) if times else None, state.get("season_start_date") or None)


def coverage(year, games, team_count):
    """coverage rows for the season's final weeks. Sleeper keeps every game,
    so each is complete: a regular-season week has a game for every pair of
    franchises, a bracket week exactly the games its format gives it
    (season_games checks)."""
    counts = defaultdict(int)
    for g in games:
        if g.season == year:
            counts[(g.week, g.phase, g.bracket)] += 1
    rows = []
    for (week, phase, bracket), n in sorted(counts.items(), key=lambda kv: (kv[0][0], kv[0][2] or "")):
        expected = team_count // 2 if phase == "regular" else n
        rows.append((year, week, phase, bracket, expected, n, int(n == expected)))
    return rows


def season_lines(year, games, league, rosters, franchise_of):
    """Season-line rows (franchise, season, 'derived', W, L, T, PF, PA,
    division, seed, bracket, placing, Breakdown W, L, T, luck), always derived
    from the season's games (ADR 0001, Sleeper era). bracket is the league
    bracket the franchise played in; seed and final placing are left to the
    seeding module (ADR 0005). Until a regular-season week is final the
    season has no lines."""
    if not any(g.season == year and g.phase == "regular" for g in games):
        return []
    results = regular_season_results(games, {year})
    breakdowns = breakdown(games, {year})
    names = league.get("metadata") or {}
    brackets = {}
    for g in sorted((g for g in games if g.season == year and g.bracket), key=lambda g: g.week):
        brackets.setdefault(g.home, g.bracket)
        brackets.setdefault(g.away, g.bracket)
    rows = []
    for r in rosters:
        fid = franchise_of(r["roster_id"])
        w, l, t, pf, pa = results.get((fid, year), (0, 0, 0, 0.0, 0.0))
        bd = breakdowns.get((fid, year), (None, None, None))
        luck = win_pct(w, l, t) - win_pct(*bd) if w + l + t and bd[0] is not None else None
        division = names.get(f"division_{(r.get('settings') or {}).get('division')}")
        rows.append((fid, year, "derived", w, l, t, pf, pa, division, None, brackets.get(fid), None, *bd, luck))
    return rows


def crowns(year, games, fmt):
    """bracket_winners rows (season, bracket, franchise, 'derived') for each
    of the season's brackets whose last week has been played.

    A bracket's last round decides it. A knockout final crowns the franchise
    that went on from it (brackets.went_on). A series is won on games (a tie
    counting half) and then total points; the Shit Bowl, where losing
    advances you, crowns the one at the bottom.
    """
    rows = []
    for name, b in fmt.brackets.items():
        played = [g for g in games if g.season == year and g.bracket == name]
        if not any(g.week == b.last_week for g in played):
            continue
        last = max(g.round for g in played)
        if not b.series:
            # One final game: whoever went on from it is crowned, the higher seed from a tie.
            final = next(g for g in played if g.round == last)
            rows.append((year, name, next(f for f in (final.home, final.away) if went_on(final, f)), "derived"))
            continue
        standing = defaultdict(lambda: [0.0, 0.0])
        for g in played:
            if g.round != last:
                continue
            for me, pts in ((g.home, g.home_points), (g.away, g.away_points)):
                standing[me][0] += 1 if g.winner == me else 0.5 if g.winner is None else 0
                standing[me][1] += pts
        pick = min if name == "shit_bowl" else max
        rows.append((year, name, pick(standing, key=lambda f: tuple(standing[f])), "derived"))
    return sorted(rows)


def lineups(year, league, weeks, games, franchise_of):
    """lineups rows (season, week, franchise, slot, slot index, starter,
    NFL player id, points) for every week a franchise played a game.

    Starters follow the league's roster positions (slot index from 1); an
    empty starting slot ("0") has no NFL player. Bench NFL players are
    those rostered but not started, in slot BN.
    """
    played = {(g.week, f) for g in games if g.season == year for f in (g.home, g.away)}
    positions = [p for p in league.get("roster_positions") or [] if p != "BN"]
    rows = []
    for week, matchups in sorted(weeks.items()):
        for m in matchups:
            fid = franchise_of(m["roster_id"])
            if (week, fid) not in played:
                continue
            points = m.get("players_points") or {}
            starters = m.get("starters") or []
            for i, pid in enumerate(starters):
                slot = positions[i] if i < len(positions) else None
                if pid == "0":
                    rows.append((year, week, fid, slot, i + 1, 1, None, None))
                else:
                    rows.append((year, week, fid, slot, i + 1, 1, pid, points.get(pid)))
            for pid in sorted(set(m.get("players") or []) - set(starters)):
                rows.append((year, week, fid, "BN", None, 0, pid, points.get(pid)))
    return rows


def nfl_players(sleeper_dir, lineup_rows):
    """nfl_players rows (id, name, position, NFL team): every NFL player in
    the players dump (players.json) or a weekly players snapshot, the latest
    snapshot winning, and every NFL player in a lineup or a draft (a draft
    snapshot only fills in who no players snapshot knows). Sleeper only keeps
    the current state, so a position or NFL team is the latest one known.
    An NFL player in no snapshot is kept with nothing known about them."""
    known = drafted_players(sleeper_dir)
    files = [sleeper_dir / "players.json"] + sorted(sleeper_dir.glob("*-players-*.json"))
    for f in files:
        if f.exists():
            known.update(json.loads(f.read_text(encoding="utf-8")))
    ids = set(known) | {r[6] for r in lineup_rows if r[6] is not None}
    rows = []
    for pid in sorted(ids):
        p = known.get(pid) or {}
        rows.append((pid, (p.get("name") or "").strip() or None, p.get("pos") or None, p.get("team") or None))
    return rows


TRANSACTION_TYPES = ("trade", "waiver", "free_agent")


def read_transactions(sleeper_dir, year):
    """{week: transactions} for the season's snapshots."""
    out = {}
    for f in sorted(sleeper_dir.glob(f"{year}-transactions-*.json")):
        out[int(f.stem.rsplit("-", 1)[1])] = json.loads(f.read_text(encoding="utf-8"))
    return out


def _read(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def draft_picks(sleeper_dir, year, franchise_of):
    """draft_picks rows (season, overall pick, round, draft slot, franchise
    whose slot it was, franchise that made the pick, NFL player) for the
    season's draft, if it has been snapshotted.

    A pick's roster_id is the roster that made it, traded-for picks included
    (in 2025 and 2026 it always matches picked_by, a user id that is never
    read). Whose slot it was comes from the draft's slot_to_roster_id, since
    draft_order is keyed by user id too. Every pick is checked against the
    league's traded picks: a pick made by a roster that didn't own it fails.
    """
    picks = _read(sleeper_dir / f"{year}-draft_picks.json")
    if not picks:
        return []
    draft = _read(sleeper_dir / f"{year}-draft.json")
    if not draft or not draft.get("slot_to_roster_id"):
        raise SleeperError(f"data/sleeper/{year}-draft.json (the draft's slot_to_roster_id) is missing: "
                           "run python -m recordbook.fetch_sleeper")
    slots = {int(s): r for s, r in draft["slot_to_roster_id"].items()}
    owner = {(int(t["round"]), t["roster_id"]): t["owner_id"]
             for t in _read(sleeper_dir / f"{year}-traded_picks.json") or [] if str(t["season"]) == str(year)}
    rows = []
    for p in sorted(picks, key=lambda p: p["pick_no"]):
        if not p.get("player_id"):
            continue
        slot_roster = slots[p["draft_slot"]]
        expected = owner.get((p["round"], slot_roster), slot_roster)
        if p["roster_id"] != expected:
            raise SleeperError(f"{year} pick {p['pick_no']} (round {p['round']}) was roster {expected}'s, "
                               f"but roster {p['roster_id']} made it: check {year}-traded_picks.json")
        rows.append((year, p["pick_no"], p["round"], p["draft_slot"], franchise_of(slot_roster),
                     franchise_of(p["roster_id"]), p["player_id"]))
    return rows


def drafted_players(sleeper_dir):
    """{NFL player: {name, pos, team}} as every draft snapshot knew them."""
    out = {}
    for f in sorted(sleeper_dir.glob("*-draft_picks.json")):
        for p in _read(f) or []:
            m = p.get("metadata") or {}
            if p.get("player_id"):
                name = " ".join(x for x in (m.get("first_name"), m.get("last_name")) if x)
                out[p["player_id"]] = {"name": name, "pos": m.get("position"), "team": m.get("team")}
    return out


def transactions(year, by_week, franchise_of):
    """Rows for the transactions, transaction_moves, transaction_picks,
    transaction_budget and waiver_claims tables, as a dict of lists.

    A transaction (GLOSSARY.md) is a completed trade, waiver claim or
    free-agent pickup; commissioner moves and failed trades aren't. Every
    waiver claim is kept, won (complete) or lost (failed), with its bid and
    its waiver run (when Sleeper processed it: the run's claims share it).
    """
    out = {k: [] for k in ("transactions", "transaction_moves", "transaction_picks",
                           "transaction_budget", "waiver_claims")}
    for week, txs in sorted(by_week.items()):
        for t in txs:
            tid, kind, status = t["transaction_id"], t.get("type"), t.get("status")
            adds, drops = t.get("adds") or {}, t.get("drops") or {}
            if kind == "waiver" and status in ("complete", "failed"):
                bid = (t.get("settings") or {}).get("waiver_bid")
                for pid, rid in adds.items():
                    dropped = [p for p, r in drops.items() if r == rid]
                    out["waiver_claims"].append((tid, year, week, franchise_of(rid), pid,
                                                 dropped[0] if dropped else None, bid,
                                                 int(status == "complete"), t.get("status_updated")))
            if kind not in TRANSACTION_TYPES or status != "complete":
                continue
            out["transactions"].append((tid, year, week, kind, t.get("created")))
            for move, players in (("add", adds), ("drop", drops)):
                for pid, rid in players.items():
                    out["transaction_moves"].append((tid, franchise_of(rid), pid, move))
            for p in t.get("draft_picks") or []:
                out["transaction_picks"].append((tid, int(p["season"]), p["round"], franchise_of(p["roster_id"]),
                                                 franchise_of(p["previous_owner_id"]),
                                                 franchise_of(p["owner_id"])))
            for b in t.get("waiver_budget") or []:
                out["transaction_budget"].append((tid, franchise_of(b["sender"]), franchise_of(b["receiver"]),
                                                  b["amount"]))
    return out


ADJUSTMENTS = "data/sleeper_adjustments.csv"


def roster_total(r):
    """Sleeper's season points-for total for a roster."""
    s = r.get("settings") or {}
    return round((s.get("fpts") or 0) + (s.get("fpts_decimal") or 0) / 100, 2)


def read_explanations(rows):
    """{season: {roster: points}} from the hand-kept roster-total explanations."""
    out = defaultdict(lambda: defaultdict(float))
    for r in rows:
        out[int(r["season"])][int(r["roster_id"])] += float(r["points"])
    return out


def cross_check(year, league, rosters, lines, franchise_of, explained):
    """Problems with Sleeper's roster season totals against the season lines
    derived from games (ADR 0001, Sleeper era), each a sentence.

    W-L-T must agree. Points for must agree, or differ by exactly the amount
    explained ({roster: points}, from the hand-kept explanations); an
    explanation where there is no gap is stale. Mid-season, Sleeper's totals
    can count a week that isn't final yet; such a season isn't checked.
    """
    derived = {fid: (w, l, t, pf) for fid, season, _src, w, l, t, pf, *_ in lines if season == year}
    if not derived:
        return []
    settings = {r["roster_id"]: r.get("settings") or {} for r in rosters}
    played = {rid: s.get("wins", 0) + s.get("losses", 0) + s.get("ties", 0) for rid, s in settings.items()}
    if league.get("status") != "complete" and any(
            n != sum(derived[franchise_of(rid)][:3]) for rid, n in played.items()):
        return []
    problems = []
    for r in rosters:
        rid, s = r["roster_id"], settings[r["roster_id"]]
        w, l, t, pf = derived[franchise_of(rid)]
        theirs = f"{s.get('wins', 0)}-{s.get('losses', 0)}-{s.get('ties', 0)}"
        if theirs != f"{w}-{l}-{t}":
            problems.append(f"{year} roster {rid}: Sleeper's roster totals give W-L-T {theirs}, "
                            f"the games {w}-{l}-{t}")
        gap, excuse = round(roster_total(r) - pf, 2), round(explained.get(rid, 0.0), 2)
        if gap == excuse:
            continue
        if not gap:
            problems.append(f"{ADJUSTMENTS} explains {excuse} points for {year} roster {rid}, but its "
                            "roster total agrees with the games: the entry is stale")
        else:
            problems.append(f"{year} roster {rid}: Sleeper's roster total is {roster_total(r)} points and "
                            f"the games give {pf}, a gap of {gap} that {ADJUSTMENTS} "
                            + (f"puts at {excuse}" if excuse else "doesn't explain"))
    return problems
