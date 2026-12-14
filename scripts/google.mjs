// Source GRATUITE : Google Flights lu directement via scripts/google_flights.py (Python).
import { spawn } from 'node:child_process';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const SCRIPT = path.join(path.dirname(fileURLToPath(import.meta.url)), 'google_flights.py');
const PYTHON = process.env.PYTHON || 'python3';

export async function rechercher(combo) {
  const sortie = await new Promise((ok, ko) => {
    const p = spawn(PYTHON, [SCRIPT, JSON.stringify(combo)], { stdio: ['ignore', 'pipe', 'pipe'] });
    let out = '';
    p.stdout.on('data', (d) => (out += d));
    p.stderr.on('data', (d) => process.stderr.write(d));
    const minuterie = setTimeout(() => p.kill('SIGKILL'), 8 * 60_000);
    p.on('error', ko);
    p.on('close', () => { clearTimeout(minuterie); ok(out); });
  });
  let r;
  try {
    r = JSON.parse(sortie.trim().split('\n').at(-1));
  } catch {
    throw new Error('Google Flights : réponse illisible');
  }
  if (r.erreur) throw new Error(`Google Flights : ${r.erreur}`);
  return r;
}
