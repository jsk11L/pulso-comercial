'use strict';
const data = JSON.parse(document.getElementById('dataset').textContent);
const $ = id => document.getElementById(id);
const months = ['Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun', 'Jul', 'Ago', 'Sep', 'Oct', 'Nov', 'Dic'];
const fmt = value => new Intl.NumberFormat('es-CL', { maximumFractionDigits: 0 }).format(value);
const money = value => '$' + fmt(value);
const millions = value => '$' + new Intl.NumberFormat('es-CL', { maximumFractionDigits: 1 }).format(value / 1e6) + ' MM';
const percent = value => value === null ? '—' : new Intl.NumberFormat('es-CL', { style: 'percent', maximumFractionDigits: 1 }).format(value);
const ids = ['start', 'end', 'branch', 'category', 'channel'];
function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}
function svgNode(tag, attrs, text) {
  const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
  if (text !== undefined) node.textContent = text;
  return node;
}
function options(id, rows, allLabel) {
  if (allLabel) $(id).append(new Option(allLabel, 'all'));
  for (const [value, label] of rows) $(id).append(new Option(label, value));
}
options('start', months.map((m, i) => [i + 1, m + ' 2026']));
options('end', months.map((m, i) => [i + 1, m + ' 2026']));
options('branch', data.branches, 'Todas las sucursales');
options('category', data.categories.map(c => [c, c]), 'Todas las categorías');
options('channel', data.channels, 'Todos los canales');
function filters() {
  return { start: Number($('start').value), end: Number($('end').value),
    branch: $('branch').value, category: $('category').value, channel: $('channel').value };
}
function metric(id, text, value) { $(id).textContent = text; $(id).dataset.value = value; }
function cells(row, values) { for (const value of values) row.append(element('td', value)); }
function trend(result) {
  const target = $('trend'); target.replaceChildren();
  $('monthly-table').replaceChildren();
  for (const month of result.monthly) {
    const row = element('tr'); cells(row, [months[month.month - 1], money(month.net), money(month.cost), money(month.margin)]);
    $('monthly-table').append(row);
  }
  if (!result.lines) { target.append(element('p', 'Sin ventas para esta selección. Cambia los filtros o restablécelos.', 'empty')); return; }
  const width = 650, height = 225, left = 46, right = 15, top = 27, bottom = 33;
  const max = Math.max(1, ...result.monthly.flatMap(m => [m.net, m.cost]));
  const x = i => result.monthly.length === 1 ? (width + left - right) / 2 : left + i * (width - left - right) / (result.monthly.length - 1);
  const y = value => height - bottom - value / max * (height - bottom - top);
  const svg = svgNode('svg', { viewBox: `0 0 ${width} ${height}`, role: 'img', class: 'trend-svg', 'aria-labelledby': 'trend-title trend-desc' });
  svg.append(svgNode('title', { id: 'trend-title' }, 'Venta neta y costo por mes'));
  svg.append(svgNode('desc', { id: 'trend-desc' }, 'Ambas series usan la misma escala en millones de CLP. Las cifras exactas están en la tabla mensual.'));
  svg.append(svgNode('text', { x: left, y: 12 }, 'CLP millones'));
  for (let tick = 0; tick <= 3; tick++) {
    const value = max * tick / 3;
    svg.append(svgNode('line', { x1: left, x2: width - right, y1: y(value), y2: y(value), class: 'grid-line' }));
    svg.append(svgNode('text', { x: left - 8, y: y(value) + 4, 'text-anchor': 'end' }, new Intl.NumberFormat('es-CL', { maximumFractionDigits: 0 }).format(value / 1e6)));
  }
  const line = field => result.monthly.map((m, i) => `${i ? 'L' : 'M'} ${x(i)} ${y(m[field])}`).join(' ');
  const area = line('net') + ` L ${x(result.monthly.length - 1)} ${y(0)} L ${x(0)} ${y(0)} Z`;
  svg.append(svgNode('path', { d: area, class: 'sales-area' }));
  svg.append(svgNode('path', { d: line('cost'), class: 'cost-line' }));
  svg.append(svgNode('path', { d: line('net'), class: 'sales-line' }));
  result.monthly.forEach((month, i) => {
    const point = svgNode('circle', { cx: x(i), cy: y(month.net), r: 4 });
    point.append(svgNode('title', {}, `${months[month.month - 1]}: venta ${money(month.net)}, costo ${money(month.cost)}`));
    svg.append(point, svgNode('text', { x: x(i), y: height - 9, 'text-anchor': 'middle' }, months[month.month - 1]));
  });
  target.append(svg);
}
function categories(result) {
  $('categories').replaceChildren();
  for (const category of result.categories) {
    const row = element('div', undefined, 'category-row');
    const top = element('div', undefined, 'category-top');
    top.append(element('strong', category.name), element('span', percent(result.net ? category.net / result.net : null)));
    const track = element('div', undefined, 'category-track'); track.setAttribute('aria-hidden', 'true');
    const fill = element('i'); fill.style.width = (result.net ? category.net / result.net * 100 : 0) + '%';
    track.append(fill); row.append(top, track); row.title = money(category.net); $('categories').append(row);
  }
}
function branches(result) {
  $('branch-table').replaceChildren();
  for (const branch of result.branches) {
    const row = element('tr'), label = element('td'), button = element('button', branch.name);
    button.type = 'button'; button.setAttribute('aria-label', 'Filtrar por ' + branch.name);
    button.addEventListener('click', () => { $('branch').value = branch.id; update(); });
    label.append(button); row.append(label); cells(row, [money(branch.net)]);
    const share = element('td'), bar = element('span', undefined, 'share'), fill = element('i');
    bar.setAttribute('aria-hidden', 'true'); fill.style.width = (result.net ? branch.net / result.net * 100 : 0) + '%';
    bar.append(fill); share.append(bar, document.createTextNode(percent(result.net ? branch.net / result.net : null))); row.append(share);
    cells(row, [money(branch.margin), percent(branch.rate), fmt(branch.units)]); $('branch-table').append(row);
  }
  const top = result.branches[0];
  $('insight').textContent = result.net && top ? `${top.name} aporta ${percent(top.net / result.net)} de la venta seleccionada. El margen conjunto es ${percent(result.rate)}; revisa el detalle antes de proponer una acción.` : 'Sin ventas en esta selección. Restablece los filtros para volver a la vista general.';
}
function update(changed) {
  let adjusted = '';
  if (Number($('start').value) > Number($('end').value)) {
    if (changed === 'end') $('start').value = $('end').value;
    else $('end').value = $('start').value;
    adjusted = 'Se ajustó el intervalo para mantener el orden de los meses. ';
  }
  const f = filters(), result = PulsoModel.select(data, f);
  metric('sales', millions(result.net), result.net); $('sales-exact').textContent = money(result.net) + ' CLP';
  metric('margin', millions(result.margin), result.margin); $('margin-exact').textContent = money(result.margin) + ' CLP';
  metric('rate', percent(result.rate), result.rate === null ? '' : result.rate);
  metric('units', fmt(result.units), result.units); $('lines').textContent = fmt(result.lines) + ' líneas de venta';
  const interval = `${months[f.start - 1]} – ${months[f.end - 1]} ${data.year}`;
  $('period').textContent = interval;
  $('filter-status').textContent = adjusted + interval + ' · ' + $('branch').selectedOptions[0].text + ' · ' + $('category').selectedOptions[0].text + ' · ' + $('channel').selectedOptions[0].text;
  trend(result); categories(result); branches(result);
}
function reset() { for (const [id, value] of Object.entries(PulsoModel.defaults())) $(id).value = value; update(); }
$('filters').addEventListener('submit', event => event.preventDefault());
for (const id of ids) $(id).addEventListener('change', () => update(id));
$('reset').addEventListener('click', reset);
$('source-hash').textContent = data.sha256;
$('quality-note').textContent = `${fmt(data.checks.line_formulas)} líneas validadas · ${fmt(data.checks.reference_groups)} grupos conciliados · Claves únicas y relaciones válidas.`;
reset();

// This opt-in DOM check is used only by the headless verification entry point.
if (location.hash === '#test') {
  const outcomes = [];
  const check = (name, ok) => { outcomes.push({ name, pass: Boolean(ok) }); };
  const change = (id, value) => { $(id).value = value; $(id).dispatchEvent(new Event('change')); };
  const baseline = PulsoModel.select(data, PulsoModel.defaults());
  check('initial totals', Number($('sales').dataset.value) === baseline.net && Number($('margin').dataset.value) === baseline.margin);
  check('monthly table', $('monthly-table').rows.length === 12);
  $('branch-table').querySelector('button').click();
  check('branch drilldown', $('branch').value !== 'all' && Number($('sales').dataset.value) === PulsoModel.select(data, filters()).net);
  $('reset').click(); change('category', data.categories[0]); change('channel', data.channels[0][0]);
  check('combined filters', Number($('sales').dataset.value) === PulsoModel.select(data, filters()).net);
  change('start', 12); change('end', 1);
  check('month ordering', $('start').value === '1' && $('end').value === '1' && $('monthly-table').rows.length === 1);
  const saved = data.sales; data.sales = []; update();
  check('empty view', $('sales').dataset.value === '0' && $('rate').textContent === '—' && Boolean($('trend').querySelector('.empty')));
  data.sales = saved; $('reset').click();
  check('reset', Number($('sales').dataset.value) === baseline.net && $('branch').value === 'all');
  check('no page overflow', document.documentElement.scrollWidth <= innerWidth);
  outcomes[outcomes.length - 1].viewport = innerWidth;
  outcomes[outcomes.length - 1].pageWidth = document.documentElement.scrollWidth;
  const output = element('pre', JSON.stringify(outcomes)); output.id = 'browser-test'; output.hidden = true;
  output.dataset.status = outcomes.every(o => o.pass) ? 'PASS' : 'FAIL'; document.body.append(output);
}
