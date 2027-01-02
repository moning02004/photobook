export type User = {id: number; username: string; name: string; is_staff: boolean; has_password: boolean}
export type Me = User & {version: string; released_at: string}

export type Group = {
    id: number; name: string; role: "owner" | "member"; last_used_at: string | null
    member_count: number; invite_code?: string
}
export type Member = {user_id: number; username: string; name: string; role: "owner" | "member"; joined_at: string}

export type Status = "pending" | "running" | "done" | "failed"

/** 보정 값 (lib/edit.ts) */
export type EditParams = {
    exposure: number; contrast: number; highlights: number; shadows: number; saturation: number
    warmth: number; tint: number; vignette: number; fade: number
    rotate: 0 | 90 | 180 | 270; flip: boolean; ratio: string; zoom: number; panX: number; panY: number; preset: string
}

export type Photo = {
    id: number; filename: string; taken_at: string; width: number; height: number; url: string; thumb_url: string
    edited: boolean; source_id: number; ai_score: number | null; ai_caption: string; people: string[]
    reason?: string; is_cover?: boolean; edit?: EditParams | null; deletable?: boolean; note_id?: number
}

export type SourceKind = "share" | "album" | "library" | "upload" | "kidsnote"
export type Source = {
    id: number; kind: SourceKind; kind_label: string; name: string; album_id: number | null; host?: string
    synced_at: string | null; sync_status: "idle" | "running" | "failed"; sync_error: string; weekly_best: boolean
    photo_count?: number; remote_count?: number; video_count?: number
}

export type Per = {unit: "month" | "week" | "day"; n: number}
export type Criteria = {
    start: string | null; end: string | null; count: number; theme: string; title: string
    per?: Per; sharp?: boolean
    notes?: {text: boolean; photo_days?: boolean}  // 키즈노트 알림장 PDF 로 볼 포토북
    ai?: {start?: string | null; end?: string | null; count?: number | null; per?: Per | null; theme?: string; title?: string}
}

export type Book = {
    id: number; title: string; prompt: string; criteria: Criteria | Record<string, never>; status: Status
    progress: string; error: string; summary: string; model: string; auto: boolean; created_at: string
    finished_at: string | null; created_by: string | null; cover: Photo | null; item_count: number | null
    nas_album_id: number | null; nas_folder: string; exported_at: string | null
}

export type ExportKind = "album" | "folder" | "nas_zip" | "zip"
export type Export = {
    id: number; kind: ExportKind; kind_label: string; status: Status; progress: string; error: string
    result: {count?: number; folder?: string; filename?: string; album_id?: number; in_album?: number; uploaded?: number}
    created_at: string; download_url: string | null
}

// 키즈노트 알림장·앨범 한 편 (그날 선생님이 쓴 글)
export type Note = {id: number; kind: "report" | "album"; date: string; title: string; content: string; author: string}
/** 알림장 한 편 (글 + 그 사진 + 있으면 생활 기록·공감·댓글 수) */
export type NoteRecord = {label: string; value: string}
export type DayNote = Note & {
    source_id: number; child: string; class_name: string; photos: Photo[]
    records: NoteRecord[]; likes: number | null; comments: number | null
    newer?: number | null; older?: number | null
}
export type NotePage = {items: DayNote[]; next: string | null; more: boolean; stats?: NoteStats}
export type NoteStats = {notes: number; reports: number; albums: number; photos: number; first: string | null; last: string | null}
export type BookDetail = Book & {items: Photo[]; notes?: Note[]; exports: Export[]; source_ids: number[]}

export type Home = {
    group: {id: number; name: string}; ai_enabled: boolean; ai_model: string; nas_connected: boolean
    new_count: number; new_photos: Photo[]; total_photos: number; books: Book[]; sources: Source[]; syncing: boolean
}

export type Nas = {base_url: string; account: string; verify_ssl: boolean; upload_folder: string; last_ok_at: string | null; last_error: string}

export type KidsnoteNasSave = "off" | "albums" | "all"
export type Kidsnote = {username: string; nas_save: KidsnoteNasSave; nas_album_name: string; last_ok_at: string | null; last_error: string}
export type CollectionStatus = "pending" | "running" | "done" | "stopped" | "failed"
export type Collection = {
    id: number; source_id: number; child: string; start: string | null; end: string | null; status: CollectionStatus
    stop_requested: boolean; notes: number; photos: number; current_date: string | null; error: string
    created_at: string; finished_at: string | null; created_by?: string | null
}
export type KidsnoteChild = {id: number; name: string; center: string; class_name: string; enrollment: number | null; added: boolean}

export type PhotoPage = {items: Photo[]; next: string | null}
