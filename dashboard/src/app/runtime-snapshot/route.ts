// قراءة فقط: حالة المدير + ميتاداتا ملفات DuckDB. لا DDL، لا اتصال قاعدة، لا كتابة، لا POST.
import { NextResponse } from 'next/server';
import { readFile, stat } from 'node:fs/promises';
import path from 'node:path';

export const dynamic = 'force-dynamic';
export const runtime = 'nodejs';

const ROOT = path.resolve(process.cwd(), '..');

const DB_FILES = [
  'data/nexus.duckdb',
  'data/training.duckdb',
  'data/nexus_ext.duckdb',
  'data/train_copy.duckdb',
];

export async function GET() {
  const at = new Date().toISOString();
  let state: Record<string, unknown> | null = null;
  let stateError: string | null = null;
  try {
    const raw = await readFile(path.join(ROOT, '.nexus-runtime', 'state.json'), 'utf8');
    state = JSON.parse(raw) as Record<string, unknown>;
  } catch (e) {
    stateError = e instanceof Error ? e.name : 'READ_ERROR';
  }

  const db = await Promise.all(DB_FILES.map(async (rel) => {
    try {
      const s = await stat(path.join(ROOT, rel));
      return { name: path.basename(rel), path: rel, exists: true, bytes: s.size, mtime: s.mtime.toISOString() };
    } catch {
      return { name: path.basename(rel), path: rel, exists: false, bytes: 0, mtime: null };
    }
  }));

  return NextResponse.json({
    ok: state !== null,
    at,
    state,
    stateError,
    db,
    note: 'state.json قراءة مُختمة بزمنها؛ ليست تحققاً حياً من العملية. ملفات DuckDB تُقرأ كميتاداتا فقط.',
  });
}
