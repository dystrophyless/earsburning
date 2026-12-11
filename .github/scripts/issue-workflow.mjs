import assert from 'node:assert/strict'

const branchPattern = /^issue-([1-9]\d*)\/[\w.-]+$/
const closingKeyword = /\b(?:close[sd]?|fix(?:es|ed)?|resolve[sd]?)\s*:?\s*(?:[\w.-]+\/[\w.-]+)?#\d+/i

export function linkedIssue(pr) {
  assert.equal(pr.base.ref, 'main', 'Target main')
  const number = pr.head.ref.match(branchPattern)?.[1]
  assert(number, 'Name the branch issue-<number>/<short-description>')

  const lines = (pr.body ?? '').replace(/<!--[\s\S]*?-->/g, '').split(/\r?\n/).map(line => line.trim())
  const refs = lines.filter(line => /^(?:Closes|Refs) #\d+$/.test(line))
  assert(refs.length === 1 && refs[0].endsWith('#' + number),
    'Include one standalone Closes #' + number + ' or Refs #' + number)
  assert(!lines.some(line => line !== refs[0] && (closingKeyword.test(line) || /\bRefs\s+#\d+/i.test(line))),
    'Do not link additional issues with closing keywords or Refs')
  return number
}

export function checkIssue(issue) {
  assert(!issue.pull_request && issue.state === 'open', 'Link an open Issue, not a PR')
  assert(issue.labels.length, 'Apply relevant labels to the Issue')
  const parts = (issue.body ?? '').split(/^#{1,6}[ \t]+(.+?)\s*$/gm)
  for (const name of ['Description', 'Acceptance criteria']) {
    const index = parts.findIndex((part, i) => i % 2 && part.trim().toLowerCase() === name.toLowerCase())
    const content = index < 0 ? '' : parts[index + 1].replace(/<!--[\s\S]*?-->/g, '').trim()
    assert(content && content !== '_No response_', 'Fill in the Issue section ' + name)
  }
}

export function checkCommits(number, messages) {
  assert(messages.length, 'No commits found')
  const reference = new RegExp('(?:^|[^\\w/])#' + number + '\\b')
  for (const [i, message] of messages.entries()) {
    assert(reference.test(message), 'Commit ' + (i + 1) + ' must reference #' + number)
    assert(!closingKeyword.test(message), 'Use closing keywords only in the PR body')
  }
}

export function checkPrevious(number, current, pulls) {
  const previous = pulls.find(other => other.number !== current.number &&
    other.head.ref.startsWith('issue-' + number + '/') &&
    (other.head.repo?.id === current.head.repo?.id || other.merged_at ||
      (other.state === 'open' && other.number < current.number)))
  assert(!previous, 'Continue work in PR #' + previous?.number)
}
