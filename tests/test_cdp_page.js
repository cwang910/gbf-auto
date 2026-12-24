// Offline checks only. No browser, account or network.
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const assert = require('node:assert/strict');
const source = fs.readFileSync(path.join(__dirname, '../cdp_engine/page.js'), 'utf8');
const origin = 'https://game.granbluefantasy.jp';
const objects = new Map();
const hits = new Map();
const box = {scrollHeight: 2400, clientHeight: 900, scrollTop: 0};
const document = {
  body: {innerText: '救援依頼一覧 新着マルチ 救援検索 シエテＨＬ'},
  scrollingElement: box,
  querySelector: selector => objects.get(selector)?.[0] || null,
  querySelectorAll: selector => objects.get(selector) || [],
  elementFromPoint: (x,y) => hits.get(x+','+y),
};
const location = {origin, hash:'#quest/assist', href:origin+'/#quest/assist'};
const probe = vm.runInNewContext('('+source+')', {
  document, location, performance:{timeOrigin:100}, innerWidth:590, innerHeight:900,
  getComputedStyle:e=>({display:'block',visibility:'visible',opacity:e.hidden?'0':'1'})
});
function element(x,y, text) {
  const el = {
    dataset:{}, textContent:text, innerText:text,
    closest:()=>null, contains:hit=>hit===el, matches:()=>false, querySelector:()=>null, getAttribute:()=>null,
    getBoundingClientRect:()=>({left:x-40,top:y-25,width:80,height:50}),
  };
  hits.set(x+','+y,el);
  return el;
}
const card = element(230,445,'');
const fields = {
  '.txt-raid-name':{textContent:'シエテＨＬ'},
  '.txt-request':{textContent:'room'},
  '.prt-flees-in':{textContent:'参戦者 １ / ６人'},
  '.prt-raid-gauge-inner':{style:{width:'92.5%'}},
};
card.querySelector = s=>fields[s];
objects.set('div.btn-multi-raid',[card]);
const visible = probe('list');
assert.equal(visible.cards.length,1);
assert.equal(visible.cards[0].count,1);
assert.equal(visible.cards[0].hp,92.5);
assert.equal(visible.cards[0].key,'room');
assert.equal(visible.cards[0].name,'シエテHL');
assert.equal(box.scrollTop,0);
fields['.prt-flees-in'].textContent='11/6';
assert.equal(probe('list').cards[0].count,null);
fields['.txt-raid-name'].textContent='Wings of Terror (Impossible)';
fields['.prt-flees-in'].textContent='12/30';
document.body.innerText='Backup Requests Finder Wings of Terror (Impossible)';
assert.equal(probe('list').cards[0].count,12);
assert.equal(probe('list').cards[0].capacity,30);
fields['.prt-flees-in'].textContent='1/6';
assert.equal(probe('list').cards[0].count,null);
fields['.txt-raid-name'].textContent='Seofon (Impossible)';
assert.equal(probe('list').cards[0].count,1);
assert.equal(probe('list').cards[0].capacity,6);
fields['.txt-raid-name'].textContent='Wings of Terror';
assert.equal(probe('list').cards.length,0);
fields['.txt-raid-name'].textContent='シエテＨＬ';
element(230,445,'overlay');
assert.equal(probe('list').cards.length,0);
probe('next');
assert.equal(box.scrollTop,765);
probe('top');
assert.equal(box.scrollTop,0);
document.body.innerText='Backup Requests Finder You can only provide backup in up to three raid battles at once.';
probe('next');
assert.equal(box.scrollTop,0);
document.body.innerText='救援依頼一覧 新着マルチ 救援検索 シエテＨＬ';
probe('next');
assert.equal(box.scrollTop,765);
probe('top');
objects.set('iframe',[{src:'https://example.invalid/captcha'}]);
assert.equal(probe('next').verification,true);
assert.equal(box.scrollTop,0);
objects.clear();
location.hash='#quest/supporter_raid/50/305411/1/2/0/7';
location.href=origin+'/'+location.hash;
document.body.innerText='EP: 2 >> 0\nDrop Items';
const cancel=element(182,755,'Cancel');
const ok=element(416,755,'OK');
objects.set('.btn-usual-cancel',[cancel]);
objects.set('.btn-usual-ok',[ok]);
assert.deepEqual([...probe('state').cancel],[182,755]);
assert.deepEqual([...probe('state').ok],[416,755]);
assert.equal(probe('state').controlsBlocked,false);
objects.set('.btn-usual-ok',[ok,element(400,420,'OK')]);
assert.equal(probe('state').controlsBlocked,true);
objects.clear();
cancel.textContent='';
cancel.getAttribute=key=>key==='data-buton-name'?'Cancel':null;
objects.set('button,a,[role="button"],[class*="btn-"],[data-buton-name],[data-button-name]',[cancel,ok]);
assert.deepEqual([...probe('state').cancel],[182,755]);
assert.deepEqual([...probe('state').ok],[416,755]);
element(416,755,'cover');
assert.equal(probe('state').controlsBlocked,true);
assert.equal(probe('state').ok,null);
objects.clear();
location.hash='#raid_multi/42';
location.href=origin+'/'+location.hash;
document.body.innerText='Koenig Dekret';
objects.set('#js-turn-num-count > div',[{className:'num-info1'},{className:'num-info2'}]);
const full=element(120,420,'FULL');
full.matches=s=>s.includes('aria-pressed');
objects.set('.btn-auto',[full]);
assert.equal(probe('state').turn,12);
assert.equal(probe('state').active,true);
assert.equal(probe('state').cutin,'');
const skill=element(290,250,'ケーニヒ・ベシュテレン');
const container=element(281,245,skill.textContent);
container.querySelector=()=>skill;
objects.set('.txt-cutin-party,.prt-cutin',[container,skill]);
assert.equal(probe('state').cutin,skill.textContent);
skill.hidden=true;
assert.equal(probe('state').cutin,'');
location.origin='https://example.invalid';
assert.equal(probe('state').outside,true);
console.log('CDP list, scroll, challenge stop, FULL, turn and visible cut-in checks passed.');
