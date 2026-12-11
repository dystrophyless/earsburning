// Windows gstack setup copies three reference files into its runtime.
// Codex scans those copies as extra skills. Point each reference directory
// at its matching installed skill so both paths resolve to one skill.
import { existsSync, lstatSync, readFileSync, realpathSync, renameSync, symlinkSync, unlinkSync } from 'node:fs'
import { resolve } from 'node:path'

if (process.platform !== 'win32') process.exit(0)

for (const name of ['office-hours', 'plan-design-review', 'gstack-upgrade']) {
  const ref = resolve('.agents/skills/gstack', name)
  const skill = resolve('.agents/skills', 'gstack-' + name.replace(/^gstack-/, ''))
  if (!existsSync(ref) || !existsSync(skill)) continue

  // Disconnect our junctions before upstream setup replaces the runtime.
  if (lstatSync(ref).isSymbolicLink()) {
    if (process.argv[2] === 'before' && realpathSync(ref) === realpathSync(skill)) unlinkSync(ref)
    continue
  }
  if (process.argv[2] !== 'after') continue
  const file = resolve(ref, 'SKILL.md')
  if (!existsSync(file) || lstatSync(file).isSymbolicLink()) continue
  if (!readFileSync(file).equals(readFileSync(resolve(skill, 'SKILL.md')))) {
    throw new Error('Unexpected gstack reference content in ' + ref)
  }
  const backup = resolve(ref, '..', '.copy-' + name)
  renameSync(ref, backup)
  try {
    symlinkSync(skill, ref, 'junction')
  } catch (error) {
    renameSync(backup, ref)
    throw error
  }
}
