const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const model = require('./model.js');
const data = JSON.parse(fs.readFileSync(path.join(__dirname, '../generated/demo/data.json'), 'utf8'));
test('synthetic sample reconciles to documented totals', () => {
  const result = model.select(data, model.defaults());
  assert.deepEqual([result.net, result.cost, result.margin, result.units, result.lines], [660, 600, 60, 7, 4]);
  assert.equal(result.branches.reduce((sum, branch) => sum + branch.net, 0), result.net);
});
test('all sample filter groups reconcile', () => {
  for (const row of data.sales) {
    const result = model.select(data, {start: row[0], end: row[0], branch: String(row[1]), category: row[2], channel: String(row[3])});
    assert.deepEqual([result.net, result.cost, result.units, result.discounts, result.lines], row.slice(4));
  }
});