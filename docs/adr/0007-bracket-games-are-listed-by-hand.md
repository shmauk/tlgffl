# Bracket games are listed by hand, and Sleeper only supplies the scores

In the regular season a game is a pairing Sleeper made. In a bracket week it isn't: Sleeper has two brackets where the league has three, it doesn't re-seed, and it has no Mediocre Bowl. In week 16 of 2026 it never paired the Mediocre Bowl's second game at all. So the league's bracket games are listed in `data/sleeper_brackets.csv`, and each is scored from its two rosters' own Sleeper points that week, whoever Sleeper paired them with. Sleeper scores every roster, paired or not. Its own bracket-week pairings are ignored, except to guess at games still to play that nobody has listed yet.

Nothing in Sleeper can confirm a listed game, so other checks catch mistakes. A scored week must have exactly the games its format gives each bracket, no roster can have two games in a week, and the seeding module (ADR 0005) checks every round against the seeds and the results before it. A week can be listed before it is played, so the site shows the real games to come.

## Considered Options

- **Classify Sleeper's pairings** (what we did for 2025): every pairing was marked as a league bracket or as filler. It can't record a game Sleeper didn't pair, and someone has to label Sleeper's invented pairings every week.
- **Rely on the commissioner to correct Sleeper's brackets**: it worked for week 15 of 2026, but not for week 16.
- **Work the games out from the seeds and results**: nothing to enter, but the record book would then be deciding the league's games instead of recording them.
