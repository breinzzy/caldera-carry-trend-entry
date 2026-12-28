// Caldera Carry Trend sandbox entrypoint (predicted-crypto-week-02).
// The live race trades through bot.py on the entrant machine; the sandbox
// runs offline with no secrets and only hands the grader the bind
// receipt, so this copies PREDICTED.json from the bot directory into
// the output directory, byte for byte, and fails loudly if it is absent.
import { copyFileSync, existsSync, mkdirSync } from 'node:fs';
import { resolve } from 'node:path';

const sourceDir = process.env.MAKEFUN_BOT_DIR ?? '/bot';
const targetDir = process.env.MAKEFUN_OUTPUT_DIR ?? '/output';
const receiptIn = resolve(sourceDir, 'PREDICTED.json');
const receiptOut = resolve(targetDir, 'PREDICTED.json');

if (!existsSync(receiptIn)) {
  console.error(`bind receipt not found at ${receiptIn}`);
  process.exit(1);
}
mkdirSync(targetDir, { recursive: true });
copyFileSync(receiptIn, receiptOut);
console.log(`bind receipt copied to ${receiptOut}`);
