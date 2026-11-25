import { readdirSync, readFileSync } from 'node:fs'
import { extname, join, resolve } from 'node:path'
import { cwd } from 'node:process'
import { describe, expect, it } from 'vitest'

const workspaceRoot = resolve(cwd(), '..')
const sourceRoots = [
  join(workspaceRoot, 'frontend', 'src'),
  join(workspaceRoot, 'backend', 'app'),
  join(workspaceRoot, 'docs'),
  join(workspaceRoot, 'data'),
]
const textExtensions = new Set([
  '.css', '.csv', '.html', '.js', '.jsx', '.json', '.md', '.py', '.sql',
  '.toml', '.ts', '.tsx', '.txt', '.yaml', '.yml',
])
const suspiciousSequences = [
  String.fromCharCode(0x00c2),
  String.fromCharCode(0x00c3),
  String.fromCharCode(0x00e2, 0x20ac),
  String.fromCharCode(0xfffd),
]

function sourceFiles(directory) {
  return readdirSync(directory, { withFileTypes: true }).flatMap((entry) => {
    const filePath = join(directory, entry.name)
    if (entry.isDirectory()) return sourceFiles(filePath)
    return textExtensions.has(extname(entry.name).toLowerCase()) ? [filePath] : []
  })
}

describe('source text encoding', () => {
  it('keeps checked-in source and data free of common mojibake and replacement characters', () => {
    const files = sourceRoots.flatMap(sourceFiles)
    expect(files.length).toBeGreaterThan(0)
    for (const filePath of files) {
      const contents = readFileSync(filePath, 'utf8')
      for (const sequence of suspiciousSequences) {
        expect(contents, filePath).not.toContain(sequence)
      }
    }
  })
})
