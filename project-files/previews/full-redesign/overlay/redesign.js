/* Arkan WMS — مقترح إعادة التصميم (معاينة فقط). يُلحق بعد core.js في المعاينة. */
(function () {
  const root = document.documentElement;
  root.dataset.theme = localStorage.getItem('rd_theme') || 'light';
  const MOON = '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg>';
  const SUN = '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>';
  const narrow = () => matchMedia('(max-width: 640px)').matches;

  function themeBtn() {
    const tu = document.querySelector('.top-user'); if (!tu || tu.querySelector('.rd-theme')) return;
    const b = document.createElement('button'); b.className = 'rd-theme'; b.type = 'button';
    b.setAttribute('aria-label', 'الوضع الداكن'); b.innerHTML = root.dataset.theme === 'dark' ? SUN : MOON;
    b.addEventListener('click', () => { root.dataset.theme = root.dataset.theme === 'dark' ? 'light' : 'dark'; localStorage.setItem('rd_theme', root.dataset.theme); b.innerHTML = root.dataset.theme === 'dark' ? SUN : MOON; });
    tu.insertBefore(b, tu.firstChild);
  }
  // تنبيهات النظام: سطر واحد + تفاصيل عند الطلب
  function compactWarn() {
    const w = document.getElementById('sys-warn'); if (!w || !w.children.length || w.querySelector('details')) return;
    const items = [...w.children].map(d => d.innerHTML);
    w.innerHTML = '<details><summary>' + icon('shield', 16) + '<span>' + items.length + ' تنبيهات إعداد تحتاج انتباه المدير</span><a class="go" href="#/settings">فتح الإعدادات</a></summary>' + items.map(x => '<div>' + x + '</div>').join('') + '</details>';
  }
  // الجداول → بطاقات على الهاتف
  const T1 = /^(رقم القطعة|رقم السند|الآلية|رقم الآلية|الرقم|S\/N|رقم الطلب|التاريخ)$/;
  const T2 = /^(الصنف|الاسم|الوصف|النوع|المادة)$/;
  function cardTables() {
    if (!narrow()) return;
    document.querySelectorAll('#main table.tbl').forEach(t => {
      const ths = [...t.querySelectorAll('thead th')].map(th => th.textContent.trim());
      if (!ths.length || ths.length < 3) return;
      t.classList.add('rd-cards');
      t.querySelectorAll('tbody tr').forEach(tr => {
        if (tr.dataset.rd) return; tr.dataset.rd = 1;
        [...tr.cells].forEach((td, i) => {
          if (td.colSpan > 1) { td.dataset.th = ''; return; }
          const h = ths[i] || ''; td.dataset.th = h;
          if (i === 0 && (T1.test(h) || !td.querySelector('input,select'))) td.classList.add('rd-t1');
          else if (i === 1 && T2.test(h)) td.classList.add('rd-t2');
          if (!h && !td.textContent.trim() && !td.querySelector('input,select,button,a')) td.classList.add('rd-blank');
        });
      });
    });
  }
  // شريط حفظ ثابت
  function saveBar() {
    const s = document.getElementById('v-save'); if (s) { const c = s.closest('.card'); if (c) c.classList.add('rd-savebar'); }
  }
  // تنقل سفلي للهاتف
  function bnav() {
    if (document.getElementById('rd-bnav')) return;
    const n = document.createElement('nav'); n.id = 'rd-bnav'; n.setAttribute('aria-label', 'تنقل سريع');
    n.innerHTML = '<a href="#/dashboard" data-r="/dashboard">' + icon('home', 22) + 'الرئيسية</a>' +
      '<a href="#/items" data-r="/items">' + icon('box', 22) + 'الأصناف</a>' +
      '<a class="cta" href="#/vouchers/new/OUT" data-r="/vouchers/new">' + '<span class="b">' + icon('out', 24) + '</span>صرف</a>' +
      '<a href="#/oils/entry" data-r="/oils">' + icon('drop', 22) + 'الزيوت</a>' +
      '<button type="button" id="rd-more">' + icon('menu', 22) + 'المزيد</button>';
    document.body.appendChild(n);
    n.querySelector('#rd-more').addEventListener('click', () => { const m = document.getElementById('menu-btn'); if (m) m.click(); });
  }
  function bnavActive() { const h = location.hash.slice(1); document.querySelectorAll('#rd-bnav [data-r]').forEach(a => a.classList.toggle('on', h.startsWith(a.dataset.r))); }
  function sBtn() { const g = document.querySelector('#top .gsearch'); if (!g || document.querySelector('.rd-sbtn')) return; const a = document.createElement('a'); a.className = 'rd-sbtn'; a.href = '#/search'; a.setAttribute('aria-label', 'بحث'); a.innerHTML = icon('search', 22); g.parentNode.insertBefore(a, g); }
  function shortSearch() { const g = document.getElementById('gsearch'); if (g && narrow()) g.placeholder = 'بحث: قطعة، آلية، سند…'; }

  let q = 0;
  function run() { q = 0; themeBtn(); compactWarn(); cardTables(); saveBar(); bnav(); bnavActive(); shortSearch(); sBtn(); }
  const mo = new MutationObserver(() => { if (!q) q = requestAnimationFrame(run); });
  function start() { const b = document.body; if (!b) return setTimeout(start, 50); mo.observe(b, { childList: true, subtree: true }); run(); }
  start();
})();
