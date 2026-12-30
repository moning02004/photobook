export type Category = "wine" | "whisky" | "beer" | "soju" | "traditional" | "sake" | "spirits" | "liqueur" | "cocktail" | "other"
export type Rating = 1 | 0 | -1

export type User = {id: number; username: string; name: string; is_staff: boolean; has_password: boolean}
export type Me = User & {version: string; released_at: string}

export type Group = {
    id: number; name: string; role: "owner" | "member"; last_used_at: string | null
    member_count: number; invite_code?: string
}
export type Member = {user_id: number; username: string; name: string; role: "owner" | "member"; joined_at: string}

export type Photo = {id: number; url: string; thumb_url: string; width: number; height: number}

/** 술장에 그릴 병: 모양(bottle.py 의 SHAPES)과 #RRGGBB 색. 비면 종류대로 그린다 */
export type BottleLook = {shape?: string; glass?: string; cap?: string; liquid?: string | null; label?: string | null; src?: "ai" | "web" | "user"}

export type DrinkBrief = {
    id: number; name: string; name_original: string; category: Category; category_label: string
    subtype: string; vintage: number | null; age_years: number | null; thumb_url: string | null
    /** 캐비넷 이름표에 쓰는 짧은 이름 (AI) */
    short_name?: string
    /** 찍어서 바로 기록한 뒤 AI 가 알아보는 중 */
    pending?: boolean
    bottle?: BottleLook
}

export type DrinkFields = {
    name: string; name_original: string; short_name?: string; category: Category; subtype: string; producer: string
    country: string; region: string; vintage: number | null; age_years: number | null; abv: number | null
    volume_ml: number | null; ingredients: string[]; description: string; tasting_notes: string[]
    food_pairing: string[]; serving: string; market_price_low: number | null; market_price_high: number | null
    sources: {title: string; url: string}[]
    bottle?: BottleLook
}

export type DrinkListItem = DrinkBrief & {
    record_count: number; avg_rating: number | null; last_drank_on: string | null; good: number; bad: number
    producer: string; country: string; market_price_low: number | null; market_price_high: number | null
}

export type PriceVerdict = {
    level: "cheap" | "fair" | "pricey"; diff_pct: number; basis: "market" | "history"; reference: string; message: string
}

export type RecordNote = {id: number; noted_on: string; text: string; user: {id: number | null; name: string}; created_at: string}

export type DrinkRecord = {
    id: number; drank_on: string
    /** 다 마신 날. 없으면 아직 마시는 중 */
    finished_on: string | null
    notes: RecordNote[]
    rating: Rating; memo: string; purchase_price: number | null
    purchase_place: string; price_verdict: PriceVerdict | null; user: {id: number | null; name: string}
    drink: DrinkBrief; photos: Photo[]; created_at: string
}

export type DrinkDetail = DrinkBrief & DrinkFields & {
    photo_url: string | null; record_count: number; avg_rating: number | null; last_drank_on: string | null
    good: number; bad: number; records: DrinkRecord[]
    price_history: {min: number; max: number; count: number} | null
}

export type AnalysisResult = Omit<DrinkFields, never> & {is_drink: boolean; confidence: "high" | "medium" | "low"}

export type Analysis = {
    id: number; status: "pending" | "running" | "done" | "failed"; error: string | null
    result: AnalysisResult | null; provider: string; model: string; matched_drink: DrinkBrief | null; photo: Photo
}

export type Home = {
    group: {id: number; name: string}; month: string; ai_enabled: boolean
    summary: {count: number; distinct_drinks: number; drinking_days: number; top_category: string | null}
    recent: DrinkRecord[]
}

type DrinkRow = DrinkBrief & {count: number; avg_rating: number; good: number; bad: number}
export type Focus = {
    count: number; by_subtype: {label: string; count: number}[]; by_country: {label: string; count: number}[]
    loved: DrinkRow[]; disappointed: DrinkRow[]; headline: string | null
}
type Deal = {record_id: number; drank_on: string; price: number; drink: DrinkBrief; verdict: PriceVerdict} | null
export type Stats = {
    month: string; user_id: number | null; total: number; distinct_drinks: number; drinking_days: number
    good_count: number; avg_rating: number | null
    by_category: {category: Category; label: string; count: number; share: number}[]
    days: {day: number; count: number}[]
    trend: {month: string; count: number}[]
    focus: {wine: Focus | null; whisky: Focus | null}
    most_drunk: DrinkRow[]; best: DrinkRow[]; worst: DrinkRow[]
    members: {user_id: number; name: string; count: number}[]
    deals: {cheap: number; fair: number; pricey: number; best: Deal; worst: Deal}
}

export type RecommendPick = {
    name: string; name_original: string; category: Category; subtype: string; country: string; region: string
    why: string; because_of: string[]; tasting_notes: string[]; price_low: number | null; price_high: number | null
}
export type Recommendation = {
    id: number; status: "pending" | "running" | "done" | "failed"; error: string | null
    picked: {id: number; name: string; category: Category; subtype: string}[]
    mode: "similar" | "explore"; note: string; taste: Taste | null; taste_summary: string; provider: string; model: string; created_at: string; requested_by: string | null
    result: {summary: string; picks: RecommendPick[]; sources: {title: string; url: string}[]} | null
}
export type Taste = {category: Category; axes: Record<string, string>; flavors: string[]}
export type TasteFilter = {
    category: Category; label: string; flavors: string[]
    axes: {key: string; label: string; options: string[]}[]
}
export type RecommendationList = {
    enabled: boolean; provider: string; items: Recommendation[]; filters: TasteFilter[]; max_flavors: number
}

/** 찍어서 캐비넷에 넣기 하나 (GET /groups/:id/captures) */
export type Capture = {
    id: number; stage: "analyzing" | "bottle" | "done" | "failed"; record_id: number
    drink: DrinkBrief | null; thumb_url: string | null; created_at: string
}
