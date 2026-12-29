import { useState, type FormEvent } from 'react'

import { api } from '../../api.ts'
import { Notice } from '../../Notice.tsx'
import { AeTitleCard } from './AeTitleCard.tsx'
import type { AeTitle } from './state.ts'
import { useAction } from '../../useAction.ts'

export function AeTitles({
  titles,
  profiles,
  onChanged,
}: {
  titles: AeTitle[]
  profiles: string[]
  onChanged: () => void
}) {
  const [name, setName] = useState('')
  const [chosen, setChosen] = useState('')
  const { busy, problem, run } = useAction(onChanged)
  const profile = chosen || (profiles.includes('default') ? 'default' : (profiles[0] ?? ''))

  async function add(event: FormEvent) {
    event.preventDefault()
    const body = { ae_title: name.trim(), profile }
    if (await run(() => api('aeTitleAdd', { body }))) setName('')
  }

  return (
    <div>
      <h3>AE titles</h3>
      {titles.map((entry) => (
        <AeTitleCard
          key={entry.ae_title}
          entry={entry}
          profiles={profiles}
          onChanged={onChanged}
        />
      ))}
      <form className="card adding" onSubmit={add}>
        <input
          aria-label="New AE title"
          placeholder="New AE title"
          maxLength={16}
          required
          value={name}
          onChange={(event) => setName(event.target.value)}
        />
        <select
          aria-label="Profile it serves"
          value={profile}
          onChange={(event) => setChosen(event.target.value)}
        >
          {profiles.map((each) => (
            <option key={each}>{each}</option>
          ))}
        </select>
        <button type="submit" disabled={busy || !profile}>
          Add AE title
        </button>
        {problem && <Notice kind="error">{problem}</Notice>}
      </form>
    </div>
  )
}
