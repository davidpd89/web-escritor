import test from 'node:test';
import assert from 'node:assert/strict';
import { parseCssColor, sameCssColor } from './css-color.mjs';

test('color(srgb …) y rgba() del mismo color son iguales (run 51520905332)', () => {
  assert.ok(sameCssColor('color(srgb 0.113725 0.309804 0.588235 / 0.5)', 'rgba(29, 79, 150, 0.5)'));
  assert.ok(sameCssColor('rgba(29, 79, 150, 0.5)', 'rgba(29, 79, 150, 0.5)'));
  assert.ok(sameCssColor('rgb(29 79 150 / 50%)', 'rgba(29, 79, 150, 0.5)'));
});

test('distingue colores distintos y alfas distintos', () => {
  assert.ok(!sameCssColor('rgba(29, 79, 150, 0.5)', 'rgb(29, 79, 150)'));
  assert.ok(!sameCssColor('color(srgb 0.113725 0.309804 0.588235 / 0.5)', 'rgba(29, 79, 152, 0.5)'));
  assert.ok(!sameCssColor('rgba(0, 0, 0, 0)', 'rgb(0, 0, 0)'));
});

test('tolerancia de 1/255 y transparent', () => {
  assert.ok(sameCssColor('rgb(30, 79, 150)', 'rgb(29, 79, 150)'));
  assert.ok(sameCssColor('transparent', 'rgba(0, 0, 0, 0)'));
  assert.deepEqual(parseCssColor('color(srgb 1 0 0)'), { r: 255, g: 0, b: 0, a: 1 });
  assert.equal(parseCssColor('oklch(50% 0.1 200)'), null);
});
