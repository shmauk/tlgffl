// Franchise badges (#52): which franchises have one, and the stylesheet that
// puts each before the franchise's links.
import { DatabaseSync } from 'node:sqlite';
import { describe, expect, test } from 'vitest';
import type { Db } from './database';
import { badgeCss, badges } from './badges';

const sqlite = new DatabaseSync(':memory:');
sqlite.exec(`
  create table franchises (id integer primary key, name text, emoji text);
  insert into franchises values (3, 'The Puffins', '🐧🪬'), (1, 'London Tanqs', null), (2, 'The Fishies', '🐟');
`);
const db: Db = { all: (sql, params = []) => sqlite.prepare(sql).all(...params) as Record<string, any>[] };

describe('franchise badges', () => {
  test('are read for the franchises that have one, by id', () => {
    expect(badges(db)).toEqual([{ id: 2, emoji: '🐟' }, { id: 3, emoji: '🐧🪬' }]);
  });

  test("go before each franchise's links, hidden from screen readers where the browser allows", () => {
    expect(badgeCss(badges(db)).split('\n')).toEqual([
      'a.fr[href="/franchises/2/"]::before{content:"🐟";content:"🐟" / "";opacity:1}',
      'a.fr[href="/franchises/3/"]::before{content:"🐧🪬";content:"🐧🪬" / "";opacity:1}',
    ]);
  });

  test("can't break out of the stylesheet", () => {
    expect(badgeCss([{ id: 1, emoji: '"\\</style><b>' }])).toBe(
      'a.fr[href="/franchises/1/"]::before{content:"\\"\\\\/styleb";content:"\\"\\\\/styleb" / "";opacity:1}',
    );
  });

  test('none means no stylesheet: every link keeps the placeholder', () => {
    expect(badgeCss([])).toBe('');
  });
});
