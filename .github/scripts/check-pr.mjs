import { execFileSync } from 'node:child_process'
import { readFileSync } from 'node:fs'
import { checkCommits, checkIssue, checkPrevious, linkedIssue } from './issue-workflow.mjs'

const { GITHUB_EVENT_PATH, GITHUB_API_URL, GITHUB_REPOSITORY, GH_TOKEN } = process.env
const { pull_request: pr } = JSON.parse(readFileSync(GITHUB_EVENT_PATH, 'utf8'))
const number = linkedIssue(pr)

async function get(path) {
  const response = await fetch(GITHUB_API_URL + '/repos/' + GITHUB_REPOSITORY + path, {
    headers: { Authorization: 'Bearer ' + GH_TOKEN }
  })
  if (!response.ok) throw new Error(path + ' returned HTTP ' + response.status)
  return response.json()
}

const log = execFileSync('git', ['log', '--reverse', '-z', '--format=%B',
  pr.base.sha + '..' + pr.head.sha, '--'], { encoding: 'utf8' })
checkCommits(number, log.split('\0').slice(0, -1))
checkIssue(await get('/issues/' + number))

for (let page = 1; ; page++) {
  const pulls = await get('/pulls?state=all&per_page=100&page=' + page)
  checkPrevious(number, pr, pulls)
  if (pulls.length < 100) break
}
console.log('Verified PR #' + pr.number + ' for Issue #' + number)
