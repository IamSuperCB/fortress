/** The note endpoints, which are the same for a location of the core and for a profile. */
import type { EndpointName, Params } from '../contract.ts'

export type NoteScope =
  | { kind: 'core'; location: string }
  | { kind: 'profile'; profile: string }

export type NoteAction =
  | 'Files'
  | 'Read'
  | 'Create'
  | 'Save'
  | 'Delete'
  | 'Visibility'
  | 'Checkout'
  | 'Checkin'
  | 'Image'
  | 'ImageAdd'

export function noteEndpoint(
  scope: NoteScope,
  action: NoteAction,
): { name: EndpointName; params: Params } {
  return scope.kind === 'core'
    ? { name: `note${action}`, params: { location: scope.location } }
    : { name: `profileNote${action}`, params: { profile: scope.profile } }
}

/** A name for one place notes are kept, the same as the command line's. */
export function scopeId(scope: NoteScope): string {
  return scope.kind === 'core' ? scope.location : `profile:${scope.profile}`
}
