import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import test from 'node:test'

const workflow = readFileSync(new URL('../workflows/deploy-production.yml', import.meta.url), 'utf8')
  .replaceAll('\r\n', '\n')
const begin = workflow.indexOf('          # BEGIN tf-vars-digest\n')
const end = workflow.indexOf('          # END tf-vars-digest\n')
const checkStart = workflow.indexOf('          unset TF_VARS\n')
const filter = workflow.indexOf('          jq \'del(.db_password_version)\'')
assert.ok(checkStart >= 0 && checkStart < begin && begin < end && end < filter)
// Include the surrounding object check, which runs before the delimited digest check.
const check = workflow.slice(checkStart, filter)
const canonical = '{"orderFixtureKey":1,"visibleFixtureKey":"SENTINEL_VALUE_DO_NOT_LOG"}\n'
const reformatted = '{\r\n  "visibleFixtureKey": "SENTINEL_VALUE_DO_NOT_LOG", "orderFixtureKey": 1\r\n}\r\n'
const sha256 = bytes => createHash('sha256').update(bytes).digest('hex')
const digest = sha256(canonical)
const digestError = '::error::PROD_TF_VARS digest check failed\n'
const objectError = '::error::PROD_TF_VARS must be a JSON object without db_password or app_release.\n'

function runCheck(t, input, suppliedDigest, expectedError = '', setup = '') {
  const dir = mkdtempSync(join(tmpdir(), 'deploy vars '))
  t.after(() => rmSync(dir, { recursive: true, force: true }))
  const vars = join(dir, 'prod.tfvars.json')
  writeFileSync(vars, input)
  const result = spawnSync('bash', ['-e', '-o', 'pipefail', '-c', 'RUNNER_TEMP="$PWD"\n' + setup + check], {
    cwd: dir,
    env: { ...process.env, TF_VARS_SHA256: suppliedDigest },
    encoding: 'utf8',
    timeout: 10_000,
  })
  assert.ifError(result.error)
  assert.equal(result.status, expectedError ? 1 : 0)
  // Keep diagnostics from the subprocess out of the test output on failure too.
  assert.ok(result.stdout.replaceAll('\r\n', '\n') === expectedError, 'unexpected stdout from vars checks')
  assert.ok(result.stderr === '', 'unexpected stderr from vars checks')
  assert.ok(readFileSync(vars, 'utf8') === input, 'vars file changed')
  assert.ok(!existsSync(join(dir, 'digest-injection')), 'digest input executed as shell code')
}

test('bind the digest through the step environment before filtering or credential use', () => {
  assert.match(workflow, /^ {8}env:\n {10}TF_VARS: .+\n {10}TF_VARS_SHA256: \$\{\{ inputs\.tf_vars_sha256 \}\}$/m)
  assert.equal(workflow.match(/inputs\.tf_vars_sha256\b/g)?.length, 1)
  assert.ok(!check.replaceAll('"$TF_VARS_SHA256"', '').includes('TF_VARS_SHA256'))
  assert.ok(filter < workflow.indexOf('          python3.12 -B pilot/bundle.py'))
  assert.ok(filter < workflow.indexOf('          source "$RUNNER_TEMP/prod.sh"'))
})

test('accept a matching digest across key order, whitespace and line endings', t => {
  runCheck(t, canonical, digest)
  runCheck(t, reformatted, digest)
})

test('reject a digest mismatch', t => {
  runCheck(t, canonical, sha256('{}\n'), digestError)
})

test('reject malformed digests without executing shell metacharacters', t => {
  for (const input of [digest.toUpperCase(), digest.slice(1), digest + '0', digest + '\n',
    '$(id)', '$(touch digest-injection)', '; touch digest-injection']) {
    runCheck(t, canonical, input, digestError)
  }
})

test('reject empty input files, multiple objects, non-objects and malformed JSON', t => {
  for (const input of ['', ' \n', canonical + '{}\n', '[]\n', '"SENTINEL_VALUE_DO_NOT_LOG"\n', 'null\n',
    canonical + 'SENTINEL_VALUE_DO_NOT_LOG\n', '{"visibleFixtureKey":"SENTINEL_VALUE_DO_NOT_LOG"']) {
    runCheck(t, input, sha256(input), digestError)
  }
})

test('fail closed if canonicalization fails and keep jq diagnostics private', t => {
  runCheck(t, canonical, sha256(''), digestError,
    'jq() {\n' +
    '  if [[ "$1" == -bcS ]]; then\n' +
    '    echo "visibleFixtureKey: SENTINEL_VALUE_DO_NOT_LOG" >&2\n' +
    '    return 1\n' +
    '  fi\n' +
    '  command jq "$@"\n' +
    '}\n')
})

test('leave the vars file alone with an empty digest and retain the object checks', t => {
  runCheck(t, reformatted, '')
  runCheck(t, '{"db_password":"SENTINEL_VALUE_DO_NOT_LOG"}\n', '', objectError)
  runCheck(t, '{"app_release":"SENTINEL_VALUE_DO_NOT_LOG"}\n', digest, digestError)
  runCheck(t, canonical + 'SENTINEL_VALUE_DO_NOT_LOG\n', '', objectError)
})
