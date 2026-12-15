// Franchise badges (#52): each franchise's emoji from data/emoji.csv, shown
// before every franchise link on the site. Every franchise name links to its
// profile as <a class="fr" href="/franchises/<id>/">, whether a page or
// Statsguru and the predictor in the browser wrote it, so one stylesheet in
// the site shell badges them all. A franchise without one gets the faded
// placeholder in swiss.css.
import type { Db } from './database';
import { franchiseUrl } from './urls';

export interface FranchiseBadge {
  id: number;
  emoji: string;
}

/** Every franchise that has a badge, by id. */
export function badges(db: Db): FranchiseBadge[] {
  return db.all('select id, emoji from franchises where emoji is not null order by id') as FranchiseBadge[];
}

const cssString = (s: string) => `"${s.replace(/[\\"]/g, (c) => `\\${c}`).replace(/[\n\r<>]/g, '')}"`;

/**
 * The stylesheet that puts each franchise's badge before its links. The
 * badge is decoration, so screen readers skip it where the browser supports
 * alt text for generated content.
 */
export function badgeCss(list: FranchiseBadge[]): string {
  return list
    .map(({ id, emoji }) => {
      const content = cssString(emoji);
      return `a.fr[href="${franchiseUrl(id)}"]::before{content:${content};content:${content} / "";opacity:1}`;
    })
    .join('\n');
}
