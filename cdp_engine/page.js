// List, turn and cut-in fields adapted from gbf-cdp 87d7af8.
// Called as a function. No state is stored on the game page.
(request) => {
  if (location.origin !== 'https://game.granbluefantasy.jp') return {outside: true};
  const one = (selector, root = document) => root.querySelector(selector);
  const all = (selector, root = document) => Array.from(root.querySelectorAll(selector));
  const challenge = /captcha|challenge-platform|access[-_/]?verification|challenges\.cloudflare\.com/i;
  if (challenge.test(location.href) ||
      one('[class*="captcha" i],[id*="captcha" i],[data-sitekey],#challenge-form,#cf-wrapper') ||
      all('iframe').some(f => challenge.test(f.src))) return {verification: true};
  const visible = element => {
    if (!element || element.closest('[inert],[aria-hidden="true"]')) return false;
    const box = element.getBoundingClientRect();
    if (element.checkVisibility && !element.checkVisibility({opacityProperty:true,visibilityProperty:true})) return false;
    const css = getComputedStyle(element);
    return box.width > 1 && box.height > 1 && css.display !== 'none' &&
      css.visibility !== 'hidden' && Number(css.opacity) > .1;
  };
  const center = el => {
    if (!visible(el)) return null;
    const r = el.getBoundingClientRect();
    const x = r.left + r.width/2, y = r.top + r.height/2;
    const hit = document.elementFromPoint(x,y);
    const cover = hit && hit.matches?.('.prt-button-cover') && hit.parentElement === el.parentElement &&
      el.parentElement && all('div.btn-multi-raid',el.parentElement).length === 1 && el.matches('div.btn-multi-raid');
    if (!hit || (!el.contains(hit) && !cover) || el.matches('[disabled],[aria-disabled="true"]')) return null;
    return [x,y];
  };
  const uniquePoint = (selector) => {
    const pts = all(selector).map(center).filter(Boolean);
    return pts.length === 1 ? pts[0] : null;
  };
  const control = (selector, label) => {
    let matches = all(selector).filter(visible);
    if (!matches.length) {
      matches = all('button,a,[role="button"],[class*="btn-"],[data-buton-name],[data-button-name]').filter(el =>
        (el.textContent.trim() === label || el.getAttribute('data-buton-name') === label ||
          el.getAttribute('data-button-name') === label) && visible(el)
      );
    }
    // A label nested in a button can expose its parent's exact same click target.
    const pts = matches.map(center).filter(Boolean).filter(([x,y],i,points) =>
      points.findIndex(([u,v]) => Math.abs(u-x) < 1 && Math.abs(v-y) < 1) === i
    );
    return {point: pts.length === 1 ? pts[0] : null, blocked: matches.length > 0 && pts.length !== 1};
  };
  const ok = control('.btn-usual-ok', 'OK');
  const text = document.body?.innerText || '';
  const digits = all('#js-turn-num-count > div').map(e => /num-info(\d)/.exec(e.className)?.[1] || '').join('');
  const full = all('.btn-auto').find(visible);
  const result = {
    url: location.href, epoch: performance.timeOrigin, text,
    width: innerWidth, height: innerHeight, turn: Number(digits) || null,
    done: location.hash.includes('result_multi') || /QUEST RESULT|バトルに勝利|獲得経験値/.test(text),
    full: center(full),
    active: !!full && full.matches('[aria-pressed="true"],.active,.on,.is-active,.btn-auto-on'),
    cutin: all('.txt-cutin-party,.prt-cutin').filter(e =>
      visible(e) && !one('.txt-cutin-party',e)
    ).map(e => e.innerText.trim()).join(' ').slice(0,300),
    ok: ok.point,
    dialog: all('.pop-show,.prt-popup,.pop-usual,[role="dialog"]').some(visible),
    refresh: uniquePoint('.btn-search-refresh'),
  };
  if (/^#quest\/supporter(?:_raid)?\//.test(location.hash)) {
    const cancel = control('.btn-usual-cancel', 'Cancel');
    result.cancel = cancel.point;
    result.controlsBlocked = ok.blocked || cancel.blocked;
  }
  const cards = all('div.btn-multi-raid');
  const field = (el, sel) => (one(sel,el)?.textContent || '').trim();
  let box = cards[0]?.parentElement;
  while (box && box !== document.documentElement &&
      (!/scroll|auto/.test(getComputedStyle(box).overflowY) || box.scrollHeight <= box.clientHeight+5)) box = box.parentElement;
  if (!box || box === document.documentElement) box = document.scrollingElement;
  const region = box && box !== document.scrollingElement ? box.getBoundingClientRect() : {top:0,bottom:innerHeight};
  result.cards = [];
  if (request === 'list') {
    result.targets = [];
    cards.forEach((c,index) => {
      const name = field(c,'.txt-raid-name').normalize('NFKC').replace(/\s+/g,' ').replace(/^Lv\.?\s*[0-9]+\s+/i,'');
      if (!['シエテHL','Seofon (Impossible)','Wings of Terror (Impossible)'].includes(name) || !visible(c)) return;
      result.targets.push(name);
      const count = /(?:^|[^0-9])([0-9]{1,2})\s*\/\s*(6|30)(?![0-9])/.exec(field(c,'.prt-flees-in').normalize('NFKC'));
      const capacity = name === 'Wings of Terror (Impossible)' ? 30 : 6;
      const n = count && Number(count[2])===capacity && Number(count[1])<=capacity ? Number(count[1]) : null;
      const hp = /^(\d+(?:\.\d+)?)%$/.exec(one('.prt-raid-gauge-inner', c)?.style.width || '');
      const rect = c.getBoundingClientRect();
      const point = center(c);
      if (!point || rect.height < 30 || point[1] < region.top || point[1] > region.bottom) return;
      result.cards.push({i:index, name, count:n, capacity, time:field(c,'.prt-remaining-time'), hp:hp ? Number(hp[1]) : null,
        key: c.dataset.raidId || c.dataset.battleId || field(c,'.txt-request'), point});
    });
    result.scroll = box ? Math.round(box.scrollTop) : 0;
    result.more = !!box && box.scrollHeight - box.clientHeight > box.scrollTop+2;
  }
  if (location.hash === '#quest/assist/unclaimed') {
    result.pending = all('.btn-multi-raid.lis-raid').map(center).filter(Boolean)[0] || null;
  }
  if ((request === 'top' || request === 'next') && box && location.hash === '#quest/assist' &&
      ((/救援依頼一覧/.test(text) && /救援検索/.test(text)) ||
       (/Backup Requests/i.test(text) && /Finder/i.test(text))) && !result.ok &&
      !/認証|captcha|verification|最大[3３]つ|only provide backup|ログイン/i.test(text)) {
    box.scrollTop = request === 'top' ? 0 : box.scrollTop + Math.round(.85*box.clientHeight);
  }
  return result;
}
