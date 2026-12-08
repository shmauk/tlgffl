"""The NFL.com-era drafts (#38, ADR 0003): data/nfl_drafts.csv, converted once
from the league's draft boards and kept by hand since.

Each row is one pick: the same columns as a Sleeper draft's draft_picks rows,
plus the NFL player's name and position, which no Sleeper-era snapshot knows
for players who retired before 2025.
"""

FILE = "nfl_drafts.csv"


def picks(rows):
    """draft_picks rows (season, pick, round, draft slot, slot franchise,
    franchise, NFL player), by season and pick."""
    return sorted((int(r["season"]), int(r["pick_no"]), int(r["round"]), int(r["draft_slot"]),
                   int(r["slot_franchise_id"]), int(r["franchise_id"]), r["nfl_player_id"].strip())
                  for r in rows)


def players(rows):
    """{NFL player: {name, pos}} as the drafts name them."""
    return {r["nfl_player_id"].strip(): {"name": r["name"].strip(), "pos": r["position"].strip() or None}
            for r in rows}


def check(numbered, played, team_counts, sleeper_seasons):
    """Problems with the drafts: each pick must fall in an NFL.com season, by
    franchises that played it, in a round and slot its league size allows; a
    slot belongs to one franchise all draft; and nobody is drafted twice in a
    season. numbered is [(line, row)]."""
    problems, slots, seen, picks_seen = [], {}, {}, set()
    for line, r in numbered:
        where = f"data/{FILE} line {line}"
        season, pick, rnd, slot = (int(r[k]) for k in ("season", "pick_no", "round", "draft_slot"))
        sfid, fid, pid = int(r["slot_franchise_id"]), int(r["franchise_id"]), r["nfl_player_id"].strip()
        teams = team_counts.get(season)
        if season in sleeper_seasons or teams is None:
            problems.append(f"{where}: {season} is not an NFL.com season (Sleeper drafts come from the snapshots)")
            continue
        for col, f in (("slot_franchise_id", sfid), ("franchise_id", fid)):
            if season not in played.get(f, ()):
                problems.append(f"{where}: {col} {f} didn't play in {season}")
        if rnd != (pick - 1) // teams + 1 or not 1 <= slot <= teams:
            problems.append(f"{where}: pick {pick} in a {teams}-team draft is round {(pick - 1) // teams + 1}, "
                            f"and its slot runs 1 to {teams}")
        else:
            in_round = (pick - 1) % teams + 1
            expected = in_round if rnd % 2 else teams + 1 - in_round
            if slot != expected:
                problems.append(f"{where}: pick {pick} (round {rnd}) is slot {expected} in a snake draft, not {slot}")
        if (season, pick) in picks_seen:
            problems.append(f"{where}: {season} pick {pick} is already listed")
        picks_seen.add((season, pick))
        owner = slots.setdefault((season, slot), (sfid, line))
        if owner[0] != sfid:
            problems.append(f"{where}: {season} slot {slot} is franchise {owner[0]}'s on line {owner[1]}, not {sfid}'s")
        first = seen.setdefault((season, pid), line)
        if first != line:
            problems.append(f"{where}: NFL player {pid} was already drafted in {season} (line {first})")
    return problems
