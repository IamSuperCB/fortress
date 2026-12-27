import assert from 'node:assert/strict'
import test from 'node:test'

import { FakeStorage } from '../fakes.ts'
import { mermaidConfig, pictureSvg, svgAddress } from './diagram.ts'
import { clearDrafts, hasDrafts, readDraft, userDrafts, writeDraft } from './drafts.ts'
import { boxText, withEndings } from './endings.ts'
import { resolvePath, target } from './links.ts'
import { noteActions, notePath, type Note } from './state.ts'
import { noteEndpoint, scopeId } from './urls.ts'

const place = { user: 'os:ann', scope: 'core', visibility: 'private', path: 'a.md' }
const draft = { content: 'typed', revision: 'r1' }

test('a draft belongs to its user, place and note', () => {
  const storage = new FakeStorage()
  assert.equal(writeDraft(storage, place, draft), true)
  writeDraft(storage, { ...place, user: 'msal:1' }, { content: 'theirs', revision: 'r' })
  storage.setItem('iamsupercb.session', '{}')

  assert.deepEqual(readDraft(storage, place), draft)
  assert.equal(readDraft(storage, { ...place, visibility: 'shared' }), null)
  assert.equal(readDraft(storage, { ...place, scope: 'profile:default' }), null)
  assert.deepEqual(userDrafts(storage, 'os:ann'), [place])

  clearDrafts(storage, 'os:ann')
  assert.deepEqual(userDrafts(storage, 'os:ann'), [])
  assert.equal(userDrafts(storage, 'msal:1').length, 1)
})

test('a tab holds unsaved text whoever typed it', () => {
  const storage = new FakeStorage()
  storage.setItem('iamsupercb.session', '{}')
  assert.equal(hasDrafts(storage), false)
  writeDraft(storage, { ...place, user: 'msal:1' }, draft)
  assert.equal(hasDrafts(storage), true)
  clearDrafts(storage, 'msal:1')
  assert.equal(hasDrafts(storage), false)
})

test('a draft that can’t be kept leaves no older one behind', () => {
  const storage = new FakeStorage()
  writeDraft(storage, place, draft)
  storage.full = true
  assert.equal(writeDraft(storage, place, { content: 'more', revision: 'r1' }), false)
  assert.equal(readDraft(storage, place), null)
})

test('what may be done with a note follows its check-out', () => {
  const note: Note = {
    path: 'a.md',
    visibility: null,
    content: '',
    revision: 'r',
    modified: 0,
    lock: null,
  }
  assert.deepEqual(noteActions(note, true), {
    canCheckOut: true,
    canEdit: false,
    lockedBy: null,
  })
  const mine = { ...note, lock: { user: 'ann', expires: 1, mine: true } }
  assert.equal(noteActions(mine, true).canEdit, true)
  assert.equal(noteActions(mine, false).canEdit, false)
  const theirs = { ...note, lock: { user: 'bo', expires: 1, mine: false } }
  assert.deepEqual(noteActions(theirs, true), {
    canCheckOut: false,
    canEdit: false,
    lockedBy: 'bo',
  })
})

test('a new note is a .md file unless it says otherwise', () => {
  assert.equal(notePath(' /ideas/one '), 'ideas/one.md')
  assert.equal(notePath('a.TXT'), 'a.TXT')
  assert.equal(notePath('folder/'), '')
  assert.equal(notePath('  '), '')
})

test('the note routes are the same for a location and a profile', () => {
  assert.deepEqual(noteEndpoint({ kind: 'core', location: 'core' }, 'Save'), {
    name: 'noteSave',
    params: { location: 'core' },
  })
  assert.deepEqual(noteEndpoint({ kind: 'profile', profile: 'lab' }, 'ImageAdd'), {
    name: 'profileNoteImageAdd',
    params: { profile: 'lab' },
  })
  assert.equal(scopeId({ kind: 'profile', profile: 'lab' }), 'profile:lab')
})

test('a relative link leads from the note’s folder, and not out of the location', () => {
  assert.equal(resolvePath('a/b/c.md', 'd.md'), 'a/b/d.md')
  assert.equal(resolvePath('a/b/c.md', './../x.md#top'), 'a/x.md')
  assert.equal(resolvePath('a.md', 'a.md.assets/p%20q%23.png'), 'a.md.assets/p q#.png')
  assert.equal(resolvePath('a.md', '../x.md'), null)
  assert.equal(resolvePath('a.md', '/etc/passwd'), null)
  assert.equal(resolvePath('a.md', 'x%2F..%2Fy.md'), null)
  assert.equal(resolvePath('a.md', 'bad%zz.md'), null)
})

test('a link is to a note, a file, elsewhere or nowhere', () => {
  assert.deepEqual(target('a.md', 'b.md'), { kind: 'note', path: 'b.md' })
  assert.deepEqual(target('a.md', 'p.png'), { kind: 'file', path: 'p.png' })
  assert.deepEqual(target('a.md', 'https://x.test/p.png'), {
    kind: 'external',
    address: 'https://x.test/p.png',
  })
  assert.equal(target('a.md', '//x.test/p.png').kind, 'external')
  assert.equal(target('a.md', 'javascript:alert(1)').kind, 'none')
  assert.equal(target('a.md', 'data:text/html,x').kind, 'none')
  assert.equal(target('a.md', '').kind, 'none')
})

test('a diagram is drawn strictly, and its directives can’t loosen that', () => {
  const config = mermaidConfig('dark')
  assert.equal(config.securityLevel, 'strict')
  for (const key of ['securityLevel', 'secure', 'themeCSS', 'startOnLoad']) {
    assert.ok(config.secure.includes(key), key)
  }
  assert.equal(mermaidConfig('light').theme, 'default')
})

test('a diagram with a link is still well-formed', () => {
  const svg = '<svg xmlns="x"><a xlink:href="y"/></svg>'
  assert.match(pictureSvg(svg), /^<svg xmlns:xlink="http:\/\/www.w3.org\/1999\/xlink" xmlns="x">/)
  const declared = '<svg xmlns:xlink="z"><a xlink:href="y"/></svg>'
  assert.equal(pictureSvg(declared), declared)
})

test('a diagram’s picture takes its size from its view box', () => {
  const svg =
    '<svg width="100%" style="max-width: 120.5px; color: red" viewBox="-8 -8 120.5 80">' +
    '<rect width="5" height="5"/></svg>'
  assert.equal(
    pictureSvg(svg),
    '<svg width="120.5" height="80" style=" color: red" viewBox="-8 -8 120.5 80">' +
      '<rect width="5" height="5"/></svg>',
  )
  assert.equal(pictureSvg('<svg></svg>'), '<svg></svg>')
  assert.match(svgAddress(svg), /^data:image\/svg\+xml;charset=utf-8,%3Csvg/)
})

test('a note keeps its line endings through a text box', () => {
  const windows = 'one\r\ntwo\r\n'
  assert.equal(boxText(windows), 'one\ntwo\n')
  assert.equal(withEndings(windows, boxText(windows)), windows)
  assert.equal(withEndings(windows, 'one\ntwo\nx'), 'one\r\ntwo\r\nx')
  assert.equal(withEndings(windows, 'one\nnew\ntwo\n'), 'one\r\nnew\r\ntwo\r\n')
  assert.equal(withEndings(windows, 'one\n'), 'one\r\n')
  assert.equal(withEndings('a\rb', 'a\nb\nc'), 'a\rb\rc')
  assert.equal(withEndings('one\ntwo\n', 'one\n2\n'), 'one\n2\n')
})

test('lines that were not touched keep their own ending', () => {
  const mixed = 'a\r\nb\nc\r\n'
  assert.equal(withEndings(mixed, 'A\nb\nc\n'), 'A\r\nb\nc\r\n')
  assert.equal(withEndings(mixed, 'a\nb\nC\n'), 'a\r\nb\nC\r\n')
})
