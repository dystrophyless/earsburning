import { execFile } from 'node:child_process';
import { promisify } from 'node:util';

const exec = promisify(execFile);

function cli(args, { json }) {
  return exec('aws', [...args, '--output', json ? 'json' : 'text'], {
    env: { ...process.env, AWS_PAGER: '', AWS_CLI_AUTO_PROMPT: 'off' },
    maxBuffer: 32 * 1024 * 1024,
    windowsHide: true,
  });
}

let runner = cli;

export function setRunner(fn = cli) {
  runner = fn ?? cli;
}

export async function aws(args, { json = true, secret = [] } = {}) {
  let result;
  try {
    result = await runner(args, { json, secret });
  } catch (error) {
    let message = String(error?.stderr || error?.message || error);
    for (const value of secret.map(String).filter(Boolean).sort((a, b) => b.length - a.length)) {
      message = message.replaceAll(value, '[redacted]');
      // AWS may echo values escaped inside a JSON argument or diagnostic.
      message = message.replaceAll(JSON.stringify(value).slice(1, -1), '[redacted]');
    }
    message = message.replace(/[\u0000-\u0020\u007f-\u009f\u2028\u2029]+/g, ' ').trim();
    throw new Error(`AWS CLI failed${message ? `: ${message}` : ''}`);
  }
  const output = result?.stdout ?? result;
  if (!json || typeof output !== 'string') return output;
  if (!output.trim()) return undefined;
  try {
    return JSON.parse(output);
  } catch {
    throw new Error('AWS CLI returned invalid JSON');
  }
}
