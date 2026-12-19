import { shiftLabel } from './date-changes.mjs';
import {
  quarterlyMetrics,
  fiscalQuarterLabel,
  quarterGrowth,
  quarterSeries,
} from '../quarterly-history.mjs?v=phase1';

export function createCompanyDetails({
  byId,
  escapeHtml: e,
  sanitizeUrl,
  loadCompanyHistory,
  getHistory,
  cards,
  t,
  refresh,
}) {
  const drawer = byId('drawer'),
    pane = byId('pane');
  let peers = [],
    index = 0,
    comparison = 'yoy',
    request = 0,
    changed = false,
    trigger;
  const language = () => document.documentElement.lang;
  function spark(series, k) {
    if (
      series.some(
        (s, i) =>
          s.value == null || (i > 0 && s.ordinal !== series[i - 1].ordinal + 1),
      ) ||
      series.length < 2
    )
      return '';
    const values = series.map((s) => s.value),
      min = Math.min(...values),
      max = Math.max(...values);
    const points = values.map((x, i) => [
      6 + (188 * i) / (values.length - 1),
      54 - (43 * (x - min)) / (max - min || 1),
    ]);
    const line = 'M' + points.join(' L');
    return `<svg viewBox="0 0 200 65" aria-hidden="true"><defs><linearGradient id="fade${k}" x2="0" y2="1"><stop stop-color="currentColor" stop-opacity=".23"/><stop offset="1" stop-color="currentColor" stop-opacity="0"/></linearGradient></defs><path d="M6 11H194 M6 33H194 M6 55H194" stroke="var(--line)" stroke-dasharray="3 4"/><path d="${line} V64 H6 Z" fill="url(#fade${k})"/><path d="${line}" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linejoin="round"/>${points.map(([x, y], i) => `<circle cx="${x}" cy="${y}" r="3.4" fill="${i === points.length - 1 ? 'currentColor' : 'var(--paper)'}" stroke="currentColor" stroke-width="2"><title>${e(series[i].label + ' ' + series[i].displayValue)}</title></circle>`).join('')}</svg>`;
  }

  function render(c) {
    const { ticker } = c;
    const rows = getHistory(ticker)
        .filter(
          (r) =>
            r.verificationStatus === 'official_verified' &&
            r.periodScope === 'quarter',
        )
        .slice(0, 5),
      latest = rows[0] || {};
    const metric = (k, name) => {
      const series = quarterSeries(rows, k),
        growth =
          fiscalQuarterLabel(latest) === series.at(-1)?.label
            ? quarterGrowth(series)[comparison]
            : null;
      const value = quarterlyMetrics(latest)[k];
      return `<div class="dmetric"><small>${name}</small><strong>${e(value)}</strong>
 <span class="${growth == null ? '' : growth < 0 ? 'neg' : 'pos'}">${growth == null || value === '-' ? '—' : (growth > 0 ? '↑ ' : growth < 0 ? '↓ ' : '') + Math.abs(growth * 100).toFixed(1) + '%'} ${comparison === 'yoy' ? 'YoY' : 'QoQ'}</span>
 ${spark(series, k)}<div class="drow"><small>${series[0]?.label || ''}</small><small>${series.at(-1)?.label || ''}</small></div></div>`;
    };
    const link = (url, label) =>
      sanitizeUrl(url)
        ? `<a href="${e(sanitizeUrl(url))}" target="_blank" rel="noopener noreferrer">${e(label)} ↗</a>`
        : '—';
    pane.innerHTML = `<div class="dbrand"><h2>${e(ticker)}</h2><span>${e(t('sector.' + (c.sector || 'unknown')))}</span></div>
 <p class="dname">${e(c.name)}</p>
 <section class="devent"><div><small>${t('details.event')}</small><strong>${e(c.event.date || '—')}</strong>${c.change ? `<small class="shift">${shiftLabel(c.change.delta, t)} · ${t('changes.was', {date: e(c.change.from)})}</small>` : ''}</div><div><b>${e(t('dash.' + c.event.kind))}</b><p>${c.session === 'unknown' ? t('details.unknown') : e(t('dash.' + c.session))}</p></div></section>
 ${rows.length ? '' : '<p class="dnote">' + e(t('details.empty')) + '</p>'}
 <div class="drow dhead"><h3>${t('details.latest')} <small>${e(fiscalQuarterLabel(latest) || '')}</small></h3><div class="dselect">${['yoy', 'qoq'].map((k) => `<button data-compare="${k}" aria-pressed="${k === comparison}">${k === 'yoy' ? t('details.year') : t('details.quarter')}</button>`).join('')}</div></div>
 <div class="dpair">${metric('eps', t('details.eps'))}${metric('revenue', t('details.revenue'))}</div>
 <div class="drow dhead"><h3>${t('details.history')}</h3><small>${t('details.unit')}</small></div>
 <table><thead><tr><th>${t('details.period')}</th><th>EPS</th><th>${t('details.sales')}</th><th>SEC</th></tr></thead><tbody>
 ${rows.map((r) => `<tr><td>${e(fiscalQuarterLabel(r) || '—')}</td><td>${e(quarterlyMetrics(r).eps)}</td><td>${e(quarterlyMetrics(r).revenue)}</td><td>${link(r.secUrl, r.form || 'SEC')}</td></tr>`).join('')}</tbody></table>
 ${latest.metricNote ? `<p class="dnote">${e(latest.metricNote[language()] || latest.metricNote.en)}</p>` : ''}
 <div class="drow dfoot"><small>${t('details.date')} · ${e(latest.date || '—')}</small>${link(latest.releaseSourceUrl, t('details.release'))}</div>
 ${rows.some((row) => row.metricNote || Object.values(quarterlyMetrics(row)).includes('-')) ? '<p class="dnote">' + e(t('details.gap')) + '</p>' : ''}
 ${getHistory(ticker).length ? `<details class="evidence history-panel"><summary>${e(t('details.sources'))}</summary>${cards(ticker)}</details>` : ''}`;
  }

  function updateSaved(ticker) {
    const saved = localStorage.getItem('star_' + ticker) === 'true';
    byId('dsave').textContent = saved ? '★' : '☆';
    byId('dsave').setAttribute('aria-pressed', String(saved));
    byId('dsave').setAttribute(
      'aria-label',
      t('watchlist.toggleAria', { ticker }),
    );
  }
  async function show(i) {
    if (!peers[i]) return;
    index = i;
    const company = peers[i],
      id = ++request;
    byId('dprev').disabled = i === 0;
    byId('dnext').disabled = i === peers.length - 1;
    updateSaved(company.ticker);
    byId('dtitle').textContent = t('details.title') + ' · ' + company.ticker;
    pane.textContent = t('history.loadingPanel');
    drawer.scrollTop = 0;
    try {
      await loadCompanyHistory(company.ticker);
    } catch {
      if (request === id) pane.textContent = t('history.loadFailed');
      return;
    }
    if (request === id && drawer.open) render(company);
  }
  byId('dtitle').setAttribute('aria-live', 'polite');
  byId('dprev').onclick = () => show(index - 1);
  byId('dnext').onclick = () => show(index + 1);
  byId('dsave').onclick = () => {
    const ticker = peers[index].ticker,
      key = 'star_' + ticker;
    if (localStorage.getItem(key) === 'true') localStorage.removeItem(key);
    else localStorage.setItem(key, 'true');
    changed = true;
    updateSaved(ticker);
  };
  byId('dclose').onclick = () => drawer.close();
  drawer.onclick = (event) => {
    if (
      event.target === drawer &&
      event.clientX < drawer.getBoundingClientRect().left
    )
      drawer.close();
    const button = event.target.closest('[data-compare]');
    if (!button || button.dataset.compare === comparison) return;
    comparison = button.dataset.compare;
    render(peers[index]);
    pane
      .querySelector('[aria-pressed=true][data-compare]')
      .focus({ preventScroll: true });
  };
  drawer.onclose = () => {
    request++;
    pane.replaceChildren();
    if (changed) {
      changed = false;
      refresh();
      const replacement = Array.from(
        document.querySelectorAll('.release,.dopen'),
      ).find(
        (el) =>
          el.getClientRects().length &&
          (el.dataset.company || el.dataset.ticker) === trigger,
      );
      (replacement || byId('company-search')).focus({ preventScroll: true });
    }
    peers = [];
  };
  return (ticker, rows) => {
    const i = rows.findIndex((row) => row.ticker === ticker);
    if (i < 0) return;
    trigger = ticker;
    peers = rows;
    comparison = 'yoy';
    drawer.showModal();
    show(i);
  };
}
