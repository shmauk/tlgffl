"""The Sleeper era in the build (#25): games, brackets, the roster-total
cross-check, lineups and transactions, from synthetic snapshots."""
import json
import sqlite3

import pytest

from recordbook.build import build, BuildError
from recordbook.formats import Bracket
from tests.archive import (write_division_lineages, write_sleeper_league, write_sleeper_brackets, write_sleeper_adjustments,
                           write_franchise_keys, write_sleeper_aliases, write_formats, fmt)

# Six rosters in two divisions; roster r is franchise 10 + r.
DIVISIONS = {1: 1, 2: 1, 3: 1, 4: 2, 5: 2, 6: 2}
WEEKS = {
    1: [(1, 100.0, 2, 90.0), (3, 80.0, 4, 85.0), (5, 70.0, 6, 70.5)],
    2: [(1, 110.0, 3, 95.0), (2, 99.0, 5, 101.0), (4, 60.0, 6, 65.0)],
    # Week 3: the Playoffs final, the Shit Bowl final, and a pairing of Sleeper's that isn't a game.
    3: [(1, 120.0, 6, 100.0), (2, 50.0, 3, 60.0), (4, 75.0, 5, 74.0)],
}
TOTALS = {1: (2, 0, 0, 210.0), 2: (0, 2, 0, 189.0), 3: (0, 2, 0, 175.0),
          4: (1, 1, 0, 145.0), 5: (1, 1, 0, 171.0), 6: (2, 0, 0, 135.5)}
BRACKETS = [(2025, 3, 1, 6, "playoffs", 1), (2025, 3, 2, 3, "shit_bowl", 1)]


@pytest.fixture
def sleeper(tmp_path):
    data = tmp_path / "data"
    write_sleeper_league(data, 2025, WEEKS, DIVISIONS, totals=TOTALS)
    write_franchise_keys(data, [(10 + r, "sleeper", r, "") for r in DIVISIONS])
    write_sleeper_aliases(data, [(r, f"Sleeper {r}", f"Team {r}") for r in DIVISIONS])
    write_sleeper_brackets(data, BRACKETS)
    write_formats(data, {2025: fmt(6, 2, (2, [3]), shit_bowl=(2, [3]), divisions=2, realignment=2025)})
    write_division_lineages(data, [(2025, "Group A", "A25"), (2025, "Group B", "B25")])
    return data


def built(data, tmp_path):
    db = tmp_path / "league.sqlite"
    build(data, db)
    return db


def query(db, sql, *args):
    con = sqlite3.connect(db)
    try:
        return con.execute(sql, args).fetchall()
    finally:
        con.close()


def test_regular_season_games_come_from_sleeper_matchups(sleeper, tmp_path):
    db = built(sleeper, tmp_path)
    assert query(db, "select week, home_franchise_id, home_points, away_franchise_id, away_points, "
                     "winner_franchise_id, status from games where phase = 'regular' and week = 1 "
                     "order by home_franchise_id") == [
        (1, 11, 100.0, 12, 90.0, 11, "final"),
        (1, 13, 80.0, 14, 85.0, 14, "final"),
        (1, 15, 70.0, 16, 70.5, 16, "final")]


def test_season_lines_are_always_derived_from_sleeper_games(sleeper, tmp_path):
    db = built(sleeper, tmp_path)
    assert query(db, "select franchise_id, source, wins, losses, ties, points_for, points_against, "
                     "division from season_lines where season = 2025 order by franchise_id") == [
        (11, "derived", 2, 0, 0, 210.0, 185.0, "Group A"),
        (12, "derived", 0, 2, 0, 189.0, 201.0, "Group A"),
        (13, "derived", 0, 2, 0, 175.0, 195.0, "Group A"),
        (14, "derived", 1, 1, 0, 145.0, 145.0, "Group B"),
        (15, "derived", 1, 1, 0, 171.0, 169.5, "Group B"),
        (16, "derived", 2, 0, 0, 135.5, 130.0, "Group B")]
    # Breakdown: week 1 scores 100, 90, 80, 85, 70, 70.5; week 2 110, 95, 99, 101, 60, 65.
    assert query(db, "select breakdown_wins, breakdown_losses, breakdown_ties, round(luck, 4) "
                     "from season_lines where season = 2025 and franchise_id in (11, 16) "
                     "order by franchise_id") == [(10, 0, 0, 0.0), (2, 8, 0, 0.8)]


def test_bracket_games_are_the_hand_kept_ones_and_sleepers_other_pairings_are_not_games(sleeper, tmp_path):
    db = built(sleeper, tmp_path)
    assert query(db, "select week, bracket, round, home_franchise_id, home_points, away_franchise_id, "
                     "away_points, winner_franchise_id from games where phase = 'bracket' "
                     "order by bracket") == [
        (3, "playoffs", 1, 11, 120.0, 16, 100.0, 11),
        (3, "shit_bowl", 1, 12, 50.0, 13, 60.0, 13)]
    assert query(db, "select count(*) from games where 14 in (home_franchise_id, away_franchise_id) "
                     "and week = 3") == [(0,)]


def test_a_game_sleeper_did_not_pair_is_scored_from_each_rosters_own_points(sleeper, tmp_path):
    # Sleeper paired 1 v 6, 2 v 3 and 4 v 5. The league's Shit Bowl game was 3 v 5.
    write_sleeper_brackets(sleeper, [BRACKETS[0], (2025, 3, 5, 3, "shit_bowl", 1)])
    db = built(sleeper, tmp_path)
    assert query(db, "select home_franchise_id, home_points, away_franchise_id, away_points, winner_franchise_id "
                     "from games where bracket = 'shit_bowl'") == [(13, 60.0, 15, 74.0, 15)]


def test_a_game_of_a_roster_sleeper_left_unpaired_is_still_scored(sleeper, tmp_path):
    # Sleeper gives an unpaired roster points but no matchup.
    path = sleeper / "sleeper" / "2025-matchups-03.json"
    rows = json.loads(path.read_text())
    for r in rows:
        if r["roster_id"] in (2, 3):
            r["matchup_id"] = None
    path.write_text(json.dumps(rows))
    db = built(sleeper, tmp_path)
    assert query(db, "select home_points, away_points from games where bracket = 'shit_bowl'") == [(50.0, 60.0)]


def test_a_final_bracket_week_missing_a_game_fails_the_build(sleeper, tmp_path):
    write_sleeper_brackets(sleeper, BRACKETS[:1])
    with pytest.raises(BuildError, match="2025 week 3: the Shit Bowl has 1 game.*data/sleeper_brackets.csv lists 0"):
        build(sleeper, tmp_path / "league.sqlite")


def test_a_final_bracket_week_with_a_game_too_many_fails_the_build(sleeper, tmp_path):
    write_sleeper_brackets(sleeper, [*BRACKETS, (2025, 3, 4, 5, "playoffs", 1)])
    with pytest.raises(BuildError, match="2025 week 3: the Playoffs has 1 game.*lists 2"):
        build(sleeper, tmp_path / "league.sqlite")


def test_a_roster_with_two_bracket_games_in_a_week_fails_the_build(sleeper, tmp_path):
    write_sleeper_brackets(sleeper, [*BRACKETS, (2025, 3, 1, 2, "playoffs", 1)])
    with pytest.raises(BuildError, match="2025 week 3.*roster 1 two games"):
        build(sleeper, tmp_path / "league.sqlite")


def test_a_bracket_game_of_a_roster_sleeper_does_not_have_fails_the_build(sleeper, tmp_path):
    write_sleeper_brackets(sleeper, [BRACKETS[0], (2025, 3, 2, 9, "shit_bowl", 1)])
    with pytest.raises(BuildError, match="2025 week 3.*roster 9.*no score"):
        build(sleeper, tmp_path / "league.sqlite")


def test_a_bracket_game_in_the_wrong_round_fails_the_build(sleeper, tmp_path):
    write_sleeper_brackets(sleeper, [BRACKETS[0], (2025, 3, 2, 3, "shit_bowl", 2)])
    with pytest.raises(BuildError, match="2025 week 3.*Shit Bowl round 2, but that week is its round 1"):
        build(sleeper, tmp_path / "league.sqlite")


@pytest.mark.parametrize("size, weeks, series, games", [
    (2, (15,), None, [1]), (4, (16, 17), None, [2, 1]), (6, (15, 16, 17), None, [2, 2, 1]),
    (7, (15, 16, 17), None, [3, 2, 1]), (8, (15, 16, 17), None, [4, 2, 1]),
    (2, (15, 16, 17), "best of three", [1, 1, 1])])
def test_a_format_gives_each_bracket_week_its_number_of_games(size, weeks, series, games):
    assert [Bracket("playoffs", size, weeks, series).games_in(w) for w in weeks] == games


def test_a_bracket_game_outside_its_brackets_weeks_fails_the_build(sleeper, tmp_path):
    write_formats(sleeper, {2025: fmt(6, 2, (2, [3]), shit_bowl=(2, [4]), divisions=2, realignment=2025)})
    with pytest.raises(BuildError, match="2025 week 3.*Shit Bowl.*weeks 4"):
        build(sleeper, tmp_path / "league.sqlite")


def test_a_commissioners_custom_points_override_the_matchup_points(sleeper, tmp_path):
    # The commissioner gave roster 2 a week-1 score of 101, turning the loss into a win.
    write_sleeper_league(sleeper, 2025, WEEKS, DIVISIONS, custom={(1, 2): 101.0},
                         totals={**TOTALS, 1: (1, 1, 0, 210.0), 2: (1, 1, 0, 200.0)})
    db = built(sleeper, tmp_path)
    assert query(db, "select home_points, away_points, winner_franchise_id from games "
                     "where season = 2025 and week = 1 and home_franchise_id = 11") == [(100.0, 101.0, 12)]
    assert query(db, "select wins, losses, points_for from season_lines where franchise_id = 12"
                 ) == [(1, 1, 200.0)]


def test_a_sleeper_season_with_no_final_week_has_no_season_lines_yet(sleeper, tmp_path):
    write_sleeper_league(sleeper, 2025, WEEKS, DIVISIONS, status="in_season", last_scored_leg=0)
    db = built(sleeper, tmp_path)
    assert query(db, "select count(*) from season_lines where season = 2025") == [(0,)]


def test_every_final_sleeper_week_is_fully_covered(sleeper, tmp_path):
    db = built(sleeper, tmp_path)
    assert query(db, "select week, phase, bracket, games_expected, games_final, complete from coverage "
                     "where season = 2025 order by week, bracket") == [
        (1, "regular", None, 3, 3, 1), (2, "regular", None, 3, 3, 1),
        (3, "bracket", "playoffs", 1, 1, 1), (3, "bracket", "shit_bowl", 1, 1, 1)]


def test_weeks_sleeper_has_not_finished_scoring_are_not_games(sleeper, tmp_path):
    # Mid-season: Sleeper has scored week 1 only; week 2 is live and week 3 to come.
    write_sleeper_league(sleeper, 2025, WEEKS, DIVISIONS, status="in_season", last_scored_leg=1,
                         totals={1: (1, 0, 0, 100.0), 2: (0, 1, 0, 90.0), 3: (0, 1, 0, 80.0),
                                 4: (1, 0, 0, 85.0), 5: (0, 1, 0, 70.0), 6: (1, 0, 0, 70.5)})
    db = built(sleeper, tmp_path)
    assert query(db, "select distinct week from games where season = 2025") == [(1,)]
    assert query(db, "select wins, losses, points_for from season_lines where franchise_id = 11"
                 ) == [(1, 0, 100.0)]
    assert query(db, "select count(*) from bracket_winners where season = 2025") == [(0,)]


def crowned(db, season=2025):
    return query(db, "select bracket, franchise_id, source from bracket_winners where season = ? "
                     "order by bracket", season)


def test_each_bracket_crowns_from_its_final(sleeper, tmp_path):
    # The Shit Bowl crowns the final's loser: roster 2 scored 50 to roster 3's 60.
    db = built(sleeper, tmp_path)
    assert crowned(db) == [("playoffs", 11, "derived"), ("shit_bowl", 12, "derived")]


def test_a_mediocre_bowl_series_is_won_on_games_then_total_points(sleeper, tmp_path):
    # Rosters 4 and 5 play a best-of-three in weeks 3-5: 4 wins 91-74, 5 wins
    # 90-80, then a 90-90 tie. Level on 1.5 games, so total points decide it:
    # 4 has 261, 5 has 254.
    weeks = {**WEEKS, 3: [*WEEKS[3][:2], (4, 91.0, 5, 74.0)], 4: [(4, 80.0, 5, 90.0)],
             5: [(4, 90.0, 5, 90.0)]}
    write_sleeper_league(sleeper, 2025, weeks, DIVISIONS, totals=TOTALS)
    write_sleeper_brackets(sleeper, [*BRACKETS, *[(2025, w, 4, 5, "mediocre_bowl", 1) for w in (3, 4, 5)]])
    f = fmt(6, 2, (2, [3]), shit_bowl=(2, [3]), divisions=2, realignment=2025)
    f["brackets"]["mediocre_bowl"] = {"size": 2, "weeks": [3, 4, 5], "series": "best of three"}
    write_formats(sleeper, {2025: f})
    db = built(sleeper, tmp_path)
    assert crowned(db)[0] == ("mediocre_bowl", 14, "derived")


def test_no_bracket_crowns_anyone_before_its_last_week_is_final(sleeper, tmp_path):
    weeks = {**WEEKS, 4: [(1, 0.0, 6, 0.0), (2, 0.0, 3, 0.0)]}
    write_sleeper_league(sleeper, 2025, weeks, DIVISIONS, status="in_season", last_scored_leg=3,
                         totals=TOTALS)
    write_sleeper_brackets(sleeper, [*BRACKETS, (2025, 4, 1, 6, "playoffs", 2),
                                     (2025, 4, 2, 3, "shit_bowl", 2)])
    write_formats(sleeper, {2025: fmt(6, 2, (2, [3, 4]), shit_bowl=(2, [3, 4]), divisions=2,
                                      realignment=2025)})
    db = built(sleeper, tmp_path)
    assert crowned(db) == []


def test_a_season_line_names_the_bracket_the_franchise_played_in(sleeper, tmp_path):
    db = built(sleeper, tmp_path)
    assert query(db, "select franchise_id, bracket from season_lines order by franchise_id") == [
        (11, "playoffs"), (12, "shit_bowl"), (13, "shit_bowl"), (14, None), (15, None), (16, "playoffs")]


def test_roster_totals_must_agree_with_the_games_on_wins_losses_and_ties(sleeper, tmp_path):
    write_sleeper_league(sleeper, 2025, WEEKS, DIVISIONS, totals={**TOTALS, 6: (1, 1, 0, 135.5)})
    with pytest.raises(BuildError, match="2025 roster 6: Sleeper's roster totals give W-L-T 1-1-0, "
                                         "the games 2-0-0"):
        build(sleeper, tmp_path / "league.sqlite")


def test_an_unexplained_points_gap_fails_the_build(sleeper, tmp_path):
    write_sleeper_league(sleeper, 2025, WEEKS, DIVISIONS, totals={**TOTALS, 6: (2, 0, 0, 141.5)})
    with pytest.raises(BuildError, match="2025 roster 6: .*141.5.*135.5.*6.0.*data/sleeper_adjustments.csv"):
        build(sleeper, tmp_path / "league.sqlite")


def test_a_points_gap_explained_to_the_point_passes(sleeper, tmp_path):
    write_sleeper_league(sleeper, 2025, WEEKS, DIVISIONS, totals={**TOTALS, 6: (2, 0, 0, 141.5)})
    write_sleeper_adjustments(sleeper, [(2025, 6, 2, 6.0, "a return TD the league doesn't score")])
    db = built(sleeper, tmp_path)
    assert query(db, "select points_for from season_lines where franchise_id = 16") == [(135.5,)]


def test_an_explanation_of_the_wrong_amount_fails_the_build(sleeper, tmp_path):
    write_sleeper_league(sleeper, 2025, WEEKS, DIVISIONS, totals={**TOTALS, 6: (2, 0, 0, 141.5)})
    write_sleeper_adjustments(sleeper, [(2025, 6, 2, 5.0, "a return TD the league doesn't score")])
    with pytest.raises(BuildError, match="2025 roster 6"):
        build(sleeper, tmp_path / "league.sqlite")


def test_a_stale_explanation_fails_the_build(sleeper, tmp_path):
    # Sleeper fixed its total, so the entry no longer explains anything.
    write_sleeper_adjustments(sleeper, [(2025, 6, 2, 6.0, "a return TD the league doesn't score")])
    with pytest.raises(BuildError, match="data/sleeper_adjustments.csv.*2025 roster 6.*stale"):
        build(sleeper, tmp_path / "league.sqlite")


def test_a_season_sleeper_has_scored_further_than_its_final_weeks_is_not_cross_checked(sleeper, tmp_path):
    # Mid-season, Sleeper's totals already count week 2, which isn't final yet.
    write_sleeper_league(sleeper, 2025, WEEKS, DIVISIONS, status="in_season", last_scored_leg=1,
                         totals=TOTALS)
    db = built(sleeper, tmp_path)
    assert query(db, "select wins from season_lines where franchise_id = 11") == [(1,)]


def test_a_franchise_with_a_game_but_no_team_name_for_its_season_fails_the_build(sleeper, tmp_path):
    # Roster 6 plays its games but has dropped out of the rosters snapshot, so
    # nothing gives it a 2025 team name (ADR 0004: the build guarantees one).
    # It has no other season, so the franchise registry already finds it.
    rosters = sleeper / "sleeper" / "2025-rosters.json"
    rosters.write_text(json.dumps([r for r in json.loads(rosters.read_text()) if r["roster_id"] != 6]))
    with pytest.raises(BuildError, match=r"franchise 16 in data/franchises.csv never played a season"):
        build(sleeper, tmp_path / "league.sqlite")


def write_team_names(data, year, week, names):
    (data / "sleeper" / f"{year}-team_names-{week:02d}.json").write_text(
        json.dumps([{"roster_id": r, "team_name": n} for r, n in names.items()]))


def test_a_sleeper_seasons_team_names_come_from_its_latest_weekly_snapshot(sleeper, tmp_path):
    write_team_names(sleeper, 2025, 1, {r: f"Week 1 {r}" for r in DIVISIONS})
    # By week 2 roster 1 has renamed and roster 2 has cleared its name: an
    # empty name keeps the last real one, never the manager's display name.
    write_team_names(sleeper, 2025, 2, {**{r: f"Week 1 {r}" for r in DIVISIONS}, 1: "Renamed", 2: ""})
    db = built(sleeper, tmp_path)
    assert query(db, "select franchise_id, team_name from team_names where franchise_id in (11, 12, 13) "
                     "order by franchise_id") == [(11, "Renamed"), (12, "Week 1 2"), (13, "Week 1 3")]


def test_a_lineup_holds_starters_by_slot_and_the_bench_with_each_nfl_players_points(sleeper, tmp_path):
    # Roster positions QB, RB, FLEX, BN, BN; the RB slot was left empty ("0").
    lineups = {(1, 1): (["100", "0", "300"], {"100": 10.0, "300": 5.5, "400": 2.0}),
               # Week 3's unlisted pairing isn't a game, so it has no lineup.
               (3, 4): (["100"], {"100": 7.0})}
    write_sleeper_league(sleeper, 2025, WEEKS, DIVISIONS, totals=TOTALS, lineups=lineups)
    db = built(sleeper, tmp_path)
    assert query(db, "select week, slot, slot_index, starter, nfl_player_id, points from lineups "
                     "where franchise_id = 11 order by week, starter desc, slot_index, nfl_player_id") == [
        (1, "QB", 1, 1, "100", 10.0), (1, "RB", 2, 1, None, None), (1, "FLEX", 3, 1, "300", 5.5),
        (1, "BN", None, 0, "400", 2.0)]
    assert query(db, "select count(*) from lineups where franchise_id = 14 and week = 3") == [(0,)]


def tx(tid, type_, status, rosters, adds=None, drops=None, bid=None, picks=(), budget=()):
    return {"transaction_id": tid, "type": type_, "status": status, "roster_ids": rosters,
            "adds": adds, "drops": drops, "settings": {"waiver_bid": bid} if bid is not None else None,
            "draft_picks": list(picks), "waiver_budget": list(budget), "created": 1757487369709,
            "creator": "123", "consenter_ids": rosters, "leg": 2, "metadata": None}


@pytest.fixture
def moves(sleeper):
    (sleeper / "sleeper" / "2025-transactions-02.json").write_text(json.dumps([
        tx("t1", "trade", "complete", [1, 2], adds={"100": 2, "200": 1}, drops={"100": 1, "200": 2},
           picks=[{"season": "2026", "round": 3, "roster_id": 1, "previous_owner_id": 1, "owner_id": 2}],
           budget=[{"sender": 2, "receiver": 1, "amount": 10}]),
        tx("t2", "waiver", "complete", [3], adds={"300": 3}, drops={"301": 3}, bid=12),
        tx("t3", "waiver", "failed", [4], adds={"300": 4}, bid=10),
        tx("t4", "free_agent", "complete", [5], adds={"500": 5}),
        tx("t5", "commissioner", "complete", [6], adds={"600": 6}),
        tx("t6", "trade", "failed", [1, 6], adds={"600": 1}, drops={"600": 6}),
    ]))
    return sleeper


def test_transactions_are_completed_trades_waiver_claims_and_free_agent_pickups(moves, tmp_path):
    db = built(moves, tmp_path)
    assert query(db, "select id, season, week, type from transactions order by id") == [
        ("t1", 2025, 2, "trade"), ("t2", 2025, 2, "waiver"), ("t4", 2025, 2, "free_agent")]
    assert query(db, "select transaction_id, franchise_id, nfl_player_id, move from transaction_moves "
                     "order by transaction_id, move, franchise_id") == [
        ("t1", 11, "200", "add"), ("t1", 12, "100", "add"), ("t1", 11, "100", "drop"),
        ("t1", 12, "200", "drop"), ("t2", 13, "300", "add"), ("t2", 13, "301", "drop"),
        ("t4", 15, "500", "add")]
    assert query(db, "select * from transaction_picks") == [("t1", 2026, 3, 11, 11, 12)]
    assert query(db, "select * from transaction_budget") == [("t1", 12, 11, 10)]


def test_waiver_claims_are_kept_won_and_lost_with_their_bids(moves, tmp_path):
    db = built(moves, tmp_path)
    assert query(db, "select transaction_id, season, week, franchise_id, nfl_player_id, "
                     "dropped_nfl_player_id, bid, won from waiver_claims order by transaction_id") == [
        ("t2", 2025, 2, 13, "300", "301", 12, 1), ("t3", 2025, 2, 14, "300", None, 10, 0)]


def write_players(data, name, players):
    (data / "sleeper" / name).write_text(json.dumps(players))


def test_nfl_players_come_from_the_players_dump_and_the_latest_weekly_snapshot(sleeper, tmp_path):
    lineups = {(1, 1): (["100", "300"], {"100": 10.0, "300": 5.5, "400": 2.0})}
    write_sleeper_league(sleeper, 2025, WEEKS, DIVISIONS, totals=TOTALS, lineups=lineups)
    write_players(sleeper, "players.json", {"100": {"name": "Ann QB", "pos": "QB", "team": "KC"},
                                            "300": {"name": "Bo Back", "pos": "RB", "team": "NYJ"},
                                            "900": {"name": "Never Rostered", "pos": "K", "team": "SF"}})
    write_players(sleeper, "2025-players-02.json", {"300": {"name": "Bo Back", "pos": "RB", "team": "BUF"}})
    write_players(sleeper, "2025-players-03.json", {"300": {"name": "Bo Back", "pos": "RB", "team": "LV"}})
    db = built(sleeper, tmp_path)
    # One in a lineup but in no snapshot is kept, with nothing known about them.
    assert query(db, "select id, name, position, nfl_team from nfl_players order by id") == [
        ("100", "Ann QB", "QB", "KC"), ("300", "Bo Back", "RB", "LV"), ("400", None, None, None),
        ("900", "Never Rostered", "K", "SF")]
