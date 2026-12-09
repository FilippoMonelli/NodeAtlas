// Breadcrumbs: the chain of boards above this one, root first. Each level is a link back up.

import { h } from '../dom.js';
import { t } from '../i18n.js';

/**
 * `ancestors` comes from the server: [{ id, name, node }], with null id/name for a level the user
 * cannot open (shown as "…", the name is not revealed).
 */
export function renderCrumbs(el, ancestors, hrefOf) {
  if (!el) return;
  el.hidden = !ancestors.length;
  el.replaceChildren(
    ...ancestors.flatMap((a) => [
      a.id
        ? h('a', { href: hrefOf(a.id, a.node), title: t('Torna a {name}', { name: a.name }) }, a.name)
        : h('span', { class: 'crumb-locked', title: t('Accesso non consentito') }, '…'),
      h('span', { class: 'crumb-sep', 'aria-hidden': 'true' }, '›'),
    ]),
  );
}
