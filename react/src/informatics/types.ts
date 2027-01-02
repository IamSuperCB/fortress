/** What the server's Informatics routes answer with and take. */

/** The archive a profile searches for studies. */
export interface Connection {
  host: string
  port: number
  ae_title: string
  remote_ae: string
  timeout: number
  move_destination: string
  issuer_of_patient_id: string
}

export interface Study {
  id: string
  patient_id: string | null
  mrn_integration_id: string | null
  accession_number: string | null
  acc_no_integration_id: string | null
  user_id: string | null
}

export interface Worklist {
  id: string
  name: string
  studies: Study[]
}

export interface CaseFields {
  title: string
  diagnosis: string | null
  modality: string | null
  body_region: string | null
  subspecialty: string | null
  difficulty: string | null
  tags: string[]
  clinical_history: string | null
  findings: string | null
  differential: string | null
  teaching_points: string | null
  confirmed_by: string | null
  references: string | null
  patient_id: string | null
  mrn_integration_id: string | null
  accession_number: string | null
  acc_no_integration_id: string | null
}

export interface Case extends CaseFields {
  id: string
  created: string
  updated: string
}

export type CaseBody = Partial<CaseFields> & { title: string; tags: string[] }

export interface TeachingFile {
  id: string
  name: string
  author: string
  /** Only the author may change it. */
  mine: boolean
  /** Whether the caller may delete it: the author, or the server's account. */
  deletable: boolean
  created: string
  cases: Case[]
}

export interface TeachingLibrary {
  files: TeachingFile[]
  unreadable: number
}

/** What the pick-list fields of a case may hold. */
export type TeachingOptions = Record<
  'modality' | 'body_region' | 'subspecialty' | 'difficulty' | 'confirmed_by',
  string[]
>

/** A study as the archive told of it, which is patient data. */
export interface FoundStudy {
  study_uid: string
  patient_id: string
  issuer_of_patient_id: string
  patient_name: string
  accession_number: string
  study_date: string
  study_time: string
  description: string
  modalities: string[]
  instances: number | null
}

export interface Found {
  studies: FoundStudy[]
  /** There were more, and the rest are left out. */
  more: boolean
  unreadable: boolean
}

export interface Retrieved {
  /** The AE title of this server that the archive sent to. */
  destination: string
  sent: number
  failed: number
  warning: number
  /** Why it was not all sent, or empty if it was. */
  problem: string
}
