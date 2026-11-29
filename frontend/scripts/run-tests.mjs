import fs from 'node:fs';
import path from 'node:path';
import { spawnSync } from 'node:child_process';

function collectTests(dir, out = []) {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) collectTests(full, out);
    else if (entry.name.endsWith('.test.ts')) out.push(full);
  }
  return out;
}

const files = collectTests(path.resolve(process.cwd(), 'src')).sort();
if (files.length === 0) {
  console.error('No *.test.ts files found under src/');
  process.exit(1);
}

const tsxCli = path.resolve(process.cwd(), 'node_modules/tsx/dist/cli.mjs');
const result = spawnSync(process.execPath, [tsxCli, '--test', ...files], {
  stdio: 'inherit',
});
process.exit(result.status ?? 1);
