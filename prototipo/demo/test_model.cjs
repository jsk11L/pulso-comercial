const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const model = require('./model.js');
const base = path.resolve(__dirname, '..');
const data = JSON.parse(fs.readFileSync(path.join(base, 'generated/demo/data.json'), 'utf8'));
const expected = JSON.parse(fs.readFileSync(path.join(base, 'expected.json'), 'utf8'));
test('baseline and all branches match the pinned Python reconciliation', () => {
  const result = model.select(data, model.defaults());
  assert.equal(data.sha256, expected.input_sha256);
  for (const [actual, key] of [['net','net_sales_clp'], ['cost','cost_clp'], ['margin','gross_margin_clp'], ['units','units'], ['lines','line_count']]) {
    assert.equal(result[actual], expected.totals[key]);
    for (const branch of result.branches) assert.equal(branch[actual], expected.branches.find(b => b.branch_id === branch.id)[key]);
  }
});
test('all 862 filtered groups reconcile and roll up exactly', () => {
  for (const row of data.sales) {
    const result = model.select(data, { start: row[0], end: row[0], branch: String(row[1]), category: row[2], channel: String(row[3]) });
    assert.deepEqual([result.net, result.cost, result.units, result.discounts, result.lines], row.slice(4));
    assert.equal(result.branches.reduce((sum, b) => sum + b.net, 0), result.net);
    assert.equal(result.monthly.reduce((sum, m) => sum + m.net, 0), result.net);
  }
});
test('zero, negative margin and ratio of totals', () => {
  const fixture = { ...data, branches: [[1, 'With sales'], [2, 'Without sales']], categories: ['Fixture'],
    sales: [[1,1,'Fixture',1,0,50,1,100,1], [1,1,'Fixture',2,200,80,2,0,1]] };
  const result = model.select(fixture, model.defaults());
  assert.equal(result.margin, 70); assert.equal(result.rate, .35);
  assert.equal(result.branches.find(b => b.id === 2).rate, null);
  const discounted = model.select(fixture, { channel: '1' });
  assert.equal(discounted.margin, -50); assert.equal(discounted.rate, null);
  const empty = model.select(fixture, { branch: '99' });
  assert.equal(empty.net, 0); assert.equal(empty.rate, null); assert.equal(empty.lines, 0);
});
test('selection preserves source data and has all months in the selected interval', () => {
  const before = JSON.stringify(data);
  const result = model.select(data, { start: 2, end: 4 });
  assert.deepEqual(result.monthly.map(m => m.month), [2,3,4]);
  assert.equal(JSON.stringify(data), before);
});
