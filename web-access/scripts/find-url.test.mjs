import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';

const SCRIPT = path.join(path.dirname(fileURLToPath(import.meta.url)), 'find-url.mjs');

test('find-url 使用内置 node:sqlite（含 WAL）和书签检索，无需外部 sqlite3 命令', async t => {
  const { DatabaseSync } = await import('node:sqlite');
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'web-access-find-url-'));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));

  let dataDir;
  if (process.platform === 'darwin') {
    dataDir = path.join(root, 'Library', 'Application Support', 'Google', 'Chrome');
  } else if (process.platform === 'linux') {
    dataDir = path.join(root, '.config', 'google-chrome');
  } else {
    dataDir = path.join(root, 'AppData', 'Local', 'Google', 'Chrome', 'User Data');
  }
  const profileDir = path.join(dataDir, 'Default');
  fs.mkdirSync(profileDir, { recursive: true });
  fs.writeFileSync(path.join(dataDir, 'Local State'), JSON.stringify({
    profile: { info_cache: { Default: { name: 'MainSpace' } } },
  }));
  fs.writeFileSync(path.join(profileDir, 'Bookmarks'), JSON.stringify({
    roots: {
      bookmark_bar: {
        name: 'Bookmarks Bar',
        children: [
          { type: 'url', name: 'Antigravity Docs', url: 'https://antigravity.google/docs' },
        ],
      },
    },
  }));

  // 创建 WAL 模式的 SQLite History 库并保持未 checkpoint 连接，验证连同 -wal 拷贝可读取最新记录
  const histPath = path.join(profileDir, 'History');
  const db = new DatabaseSync(histPath);
  db.exec('PRAGMA journal_mode = WAL;');
  db.exec('CREATE TABLE urls (id INTEGER PRIMARY KEY, url TEXT, title TEXT, visit_count INTEGER, last_visit_time INTEGER);');
  const nowWebkitUs = BigInt(Date.now()) * 1000n + 11644473600000000n;
  db.prepare("INSERT INTO urls (url, title, visit_count, last_visit_time) VALUES (?, ?, ?, ?)")
    .run('https://github.com/danlxc/web-access-antigravity', "User's Antigravity Skill", 5, nowWebkitUs);

  try {
    // 刻意清空 PATH，证明无需外部 sqlite3 可执行文件也能完成历史查询
    const out = execFileSync(process.execPath, ['--no-warnings', SCRIPT, 'antigravity', '--since', '1d'], {
      env: {
        HOME: root,
        USERPROFILE: root,
        LOCALAPPDATA: path.join(root, 'AppData', 'Local'),
        PATH: '',
      },
      encoding: 'utf-8',
    });
    assert.match(out, /\[书签\] 1 条/);
    assert.match(out, /https:\/\/antigravity\.google\/docs/);
    assert.match(out, /\[历史\] 1 条/);
    assert.match(out, /web-access-antigravity/);
    assert.match(out, /visits=5/);
  } finally {
    db.close();
  }
});
