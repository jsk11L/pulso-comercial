(function (root) {
  'use strict';
  const defaults = () => ({ start: 1, end: 12, branch: 'all', category: 'all', channel: 'all' });
  function totals(rows) {
    const total = rows.reduce((a, r) => {
      a.net += r[4]; a.cost += r[5]; a.units += r[6]; a.discounts += r[7]; a.lines += r[8];
      return a;
    }, { net: 0, cost: 0, units: 0, discounts: 0, lines: 0 });
    total.margin = total.net - total.cost;
    total.rate = total.net ? total.margin / total.net : null;
    return total;
  }
  function select(data, filters) {
    const f = { ...defaults(), ...filters };
    const rows = data.sales.filter(r => r[0] >= f.start && r[0] <= f.end &&
      (f.branch === 'all' || r[1] === Number(f.branch)) &&
      (f.category === 'all' || r[2] === f.category) &&
      (f.channel === 'all' || r[3] === Number(f.channel)));
    return {
      ...totals(rows),
      monthly: Array.from({ length: f.end - f.start + 1 }, (_, i) => ({ month: f.start + i,
        ...totals(rows.filter(r => r[0] === f.start + i)) })),
      branches: data.branches.filter(([id]) => f.branch === 'all' || id === Number(f.branch))
        .map(([id, name]) => ({ id, name, ...totals(rows.filter(r => r[1] === id)) }))
        .sort((a, b) => b.net - a.net || a.id - b.id),
      categories: data.categories.filter(c => f.category === 'all' || c === f.category)
        .map(name => ({ name, ...totals(rows.filter(r => r[2] === name)) })).sort((a, b) => b.net - a.net)
    };
  }
  const api = { defaults, totals, select };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.PulsoModel = api;
})(globalThis);
