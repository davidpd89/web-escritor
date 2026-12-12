import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { readPublished } from './lib/cover-store-view.mjs';

const root = fs.mkdtempSync(path.join(os.tmpdir(), 'published-fingerprint-'));
const empty = { base: '', stored: new Set() };
const store = { base: 'https://covers.example', stored: new Set(['book.webp']) };
const hash = text => crypto.createHash('sha256').update(text).digest('hex').slice(0, 10);
try {
  fs.mkdirSync(path.join(root, 'assets'));
  fs.mkdirSync(path.join(root, 'nested'));
  const css = 'body{background:url(/assets/reading-covers/book.webp)}\r\n';
  const js = 'load("./site.css?v=1")';
  const html = '<script src="../assets/app.js?v=2"></script><link href="https://other.example/assets/site.css?v=3"><link href="/missing.css?v=1">';
  fs.writeFileSync(path.join(root, 'assets/site.css'), css);
  fs.writeFileSync(path.join(root, 'assets/app.js'), js);
  fs.writeFileSync(path.join(root, 'nested/index.html'), html);
  fs.writeFileSync(path.join(root, 'data.json'), '{"url":"/assets/site.css?v=1"}');
  for (const current of [empty, store]) {
    const publishedCss = current === empty ? css : css.replace('/assets/reading-covers/book.webp', 'https://covers.example/book.webp').replace(/\r\n?/g, '\n');
    const publishedJs = js.replace('?v=1', `?v=${hash(publishedCss)}`);
    const actual = readPublished(path.join(root, 'nested/index.html'), { root, store: current });
    assert.equal(actual, html.replace('?v=2', `?v=${hash(publishedJs)}`));
    assert.equal(readPublished(path.join(root, 'assets/app.js'), { root, store: current }), publishedJs);
    assert.equal(readPublished(path.join(root, 'data.json'), { root, store: current }), '{"url":"/assets/site.css?v=1"}');
  }
  // Compare with the real deploy transformer, including transitive hashes and CRLF bytes.
  const expected = readPublished(path.join(root, 'nested/index.html'), { root, store: empty });
  execFileSync(process.env.PYTHON || 'python', ['scripts/huella_assets.py', '--dist', root]);
  assert.equal(fs.readFileSync(path.join(root, 'nested/index.html'), 'utf8'), expected);
  assert.equal(readPublished(path.join(root, 'nested/index.html'), { root, store: empty }), expected);
  fs.mkdirSync(path.join(root, 'data'));
  fs.writeFileSync(path.join(root, 'assets/site.css'), css);
  fs.writeFileSync(path.join(root, 'assets/app.js'), js);
  fs.writeFileSync(path.join(root, 'nested/index.html'), html);
  fs.writeFileSync(path.join(root, 'data/reading-covers-store.json'), JSON.stringify({
    base_url: store.base, archivos: ['book.webp'], sha256: { 'book.webp': '0'.repeat(64) },
  }));
  const withStore = readPublished(path.join(root, 'nested/index.html'), { root, store });
  execFileSync(process.env.PYTHON || 'python', ['-c',
    'import sys;from pathlib import Path;sys.path.insert(0,"scripts");import reading_cover_store as c;import huella_assets as h;r=Path(sys.argv[1]);c.apply_to_dist(r,r);h.aplicar(r)', root]);
  assert.equal(fs.readFileSync(path.join(root, 'nested/index.html'), 'utf8'), withStore);
} finally {
  fs.rmSync(root, { recursive: true, force: true });
}
console.log('PASS: published fingerprints match deployment, including transitive assets and cover rewriting');
