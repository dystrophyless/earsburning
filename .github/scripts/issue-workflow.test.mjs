import assert from 'node:assert/strict'
import test from 'node:test'
import { checkCommits, checkIssue, checkPrevious, linkedIssue } from './issue-workflow.mjs'

const head = { ref: 'issue-12/example', repo: { id: 1 } }
const pr = { number: 17, base: { ref: 'main' }, head, body: 'Closes #12' }
const issue = { state: 'open', labels: ['documentation'],
  body: '### Description\r\n\r\nAdd examples\r\n\r\n### Acceptance criteria\r\n\r\n- [ ] Examples run' }

test('complete and partial PRs link the same Issue', () => {
  assert.equal(linkedIssue(pr), '12')
  assert.equal(linkedIssue({ ...pr, body: 'Refs #12\r\n\r\nIn progress' }), '12')
  checkIssue(issue)
  checkCommits('12', ['Add examples (#12)', 'Update tests\n\nRefs #12'])
  checkPrevious('12', pr, [pr, { number: 18, head: { ref: 'issue-123/example' } }])
})

test('reject missing, mismatched and additional references', () => {
  for (const body of ['', '<!--\nCloses #12\n-->', 'Closes #123', 'Refs #12\nCloses #12', 'Refs #12\nFixes #13']) {
    assert.throws(() => linkedIssue({ ...pr, body }))
  }
  assert.throws(() => linkedIssue({ ...pr, head: { ref: 'main' } }))
  assert.throws(() => linkedIssue({ ...pr, base: { ref: 'other' } }))
})

test('require an open, labeled Issue with both sections filled', () => {
  for (const change of [{ state: 'closed' }, { pull_request: {} }, { labels: [] },
    { body: '## Description\n## Acceptance criteria\nTest' },
    { body: '## Description\nTest\n## Acceptance criteria\n<!-- TODO -->' }]) {
    assert.throws(() => checkIssue({ ...issue, ...change }))
  }
})

test('every commit must reference the exact Issue without closing it', () => {
  for (const bad of ['', 'missing', 'wrong #123', 'Closes #12', 'other/project#12']) {
    assert.throws(() => checkCommits('12', ['Good #12', bad, 'Good #12']))
  }
})

test('reject a second PR or branch for the same Issue', () => {
  const fork = { number: 10, state: 'open', head: { ...head, repo: { id: 2 } } }
  assert.throws(() => checkPrevious('12', pr, [fork]))
  for (const ref of [head.ref, 'issue-12/other']) {
    assert.throws(() => checkPrevious('12', pr, [{ number: 16, head: { ...head, ref } }]))
  }
})
