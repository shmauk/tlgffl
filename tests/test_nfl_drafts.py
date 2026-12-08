"""The NFL.com-era drafts (#38): data/nfl_drafts.csv, converted from the
league's draft boards. Each pick is checked against the seasons played and the
snake order, and joins the Sleeper drafts in the build."""
import sqlite3

from recordbook.build import build
from recordbook.validate import validate
from tests.archive import write_keepers, write_nfl_drafts

# 2013 was franchises 1 (slot 1) and 3 (slot 2). In round 2 franchise 3 also
# picks in franchise 1's slot: a traded pick.
DRAFT = [(2013, 1, 1, 1, 1, 1, "a1", "Ann Able", "QB"),
         (2013, 2, 1, 2, 3, 3, "b1", "Bo Baker", "RB"),
         (2013, 3, 2, 2, 3, 3, "b2", "Cy Cole", "WR"),
         (2013, 4, 2, 1, 1, 3, "KC", "Kansas City Chiefs", "DEF")]


def query(db, sql):
    con = sqlite3.connect(db)
    try:
        return con.execute(sql).fetchall()
    finally:
        con.close()


def test_a_snake_draft_by_the_seasons_franchises_is_valid(archive):
    write_nfl_drafts(archive, DRAFT)
    assert validate(archive) == []


def test_each_pick_must_fit_the_season_its_franchises_and_the_snake(archive):
    write_nfl_drafts(archive, [
        (2025, 1, 1, 1, 3, 3, "x", "X", "QB"),          # a Sleeper season
        (2013, 1, 1, 1, 1, 2, "a1", "Ann Able", "QB"),  # franchise 2 left after 2012
        (2013, 2, 1, 1, 3, 3, "b1", "Bo Baker", "RB"),  # pick 2 is slot 2
        (2013, 2, 1, 2, 3, 3, "b2", "Cy Cole", "WR"),   # pick 2 again
        (2013, 3, 1, 2, 3, 3, "c", "Cal", "TE"),        # pick 3 is round 2
        (2013, 4, 2, 1, 3, 3, "d", "Di", "K"),          # slot 1 is franchise 1's
        (2013, 5, 3, 1, 1, 1, "a1", "Ann Able", "QB"),  # drafted twice
    ])
    assert validate(archive) == [
        "data/nfl_drafts.csv line 2: 2025 is not an NFL.com season (Sleeper drafts come from the snapshots)",
        "data/nfl_drafts.csv line 3: franchise_id 2 didn't play in 2013",
        "data/nfl_drafts.csv line 4: pick 2 (round 1) is slot 2 in a snake draft, not 1",
        "data/nfl_drafts.csv line 4: 2013 slot 1 is franchise 1's on line 3, not 3's",
        "data/nfl_drafts.csv line 5: 2013 pick 2 is already listed",
        "data/nfl_drafts.csv line 6: pick 3 in a 2-team draft is round 2, and its slot runs 1 to 2",
        "data/nfl_drafts.csv line 7: 2013 slot 1 is franchise 1's on line 3, not 3's",
        "data/nfl_drafts.csv line 8: NFL player a1 was already drafted in 2013 (line 3)",
    ]
    write_nfl_drafts(archive, [DRAFT[0][:7] + ("", "QB")])
    assert validate(archive) == ["data/nfl_drafts.csv line 2: name is blank"]


def test_an_nfl_com_keeper_is_the_franchises_pick_at_the_round_it_cost(archive):
    write_nfl_drafts(archive, DRAFT)
    write_keepers(archive, [(2013, 3, "KC", 2)])
    assert validate(archive) == []
    write_keepers(archive, [(2013, 1, "KC", 2), (2013, 3, "b1", 2)])
    assert validate(archive) == [
        "data/keepers.csv line 2: franchise 1 made no pick of NFL player KC in the 2013 draft "
        "(a keeper takes the pick of the round it cost)",
        "data/keepers.csv line 3: franchise 3 took NFL player b1 in round 1 of the 2013 draft, not round 2",
    ]


def test_the_build_adds_the_nfl_com_picks_and_players_to_the_sleeper_drafts(archive, tmp_path):
    write_nfl_drafts(archive, DRAFT)
    write_keepers(archive, [(2013, 3, "KC", 2)])
    db = tmp_path / "league.sqlite"
    build(archive, db)
    assert query(db, "select pick_no, round, draft_slot, slot_franchise_id, franchise_id, nfl_player_id, kept "
                     "from draft_picks where season = 2013 order by pick_no") == [
        (1, 1, 1, 1, 1, "a1", 0), (2, 1, 2, 3, 3, "b1", 0), (3, 2, 2, 3, 3, "b2", 0), (4, 2, 1, 1, 3, "KC", 1)]
    # Players no Sleeper snapshot knows take the drafts' name and position.
    assert query(db, "select id, name, position, nfl_team from nfl_players where id in ('a1', 'KC') order by id") == [
        ("KC", "Kansas City Chiefs", "DEF", None), ("a1", "Ann Able", "QB", None)]
