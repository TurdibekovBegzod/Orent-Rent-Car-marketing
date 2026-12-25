/* What the Marketing pages' server answers (agentco/apps/pages/services/marketing.py), one brand at a time. Times are
   ISO text with an offset; a day is "YYYY-MM-DD"; a Direct message's `at` is on the company's clock already. */

export type MkPeriodKey = "7d" | "30d";

export interface MkSync {
  source: string;
  last_run_at: string | null;
  last_ok_at: string | null;
  ok: boolean | null;
  error: string | null;
  counts?: { brands: number; read: number; posts: number; threads: number; rivals?: number; failed: string[];
    demo?: boolean } | null;
}

export interface Audience {
  age?: [string, number][];
  gender?: [string, number][];
  city?: [string, number][];
  unit?: string;
}

export interface Tiles {
  followers: number | null;
  account: string;
  new_followers: number | null;
  reach: number | null;
  views: number | null;
  avg_likes: number | null;
  posts: number;
  reels_watch: number | null;
  reels: number;
  video_views?: number | null;
  videos?: number;
  engagement_pct?: number | null;
}

/** A post with every number Instagram gives (the table under the lists). */
export interface AdSums {
  spend: number;
  impressions: number;
  clicks: number;
  leads: number;
  conversations: number;
  video_views: number;
  /** leads + conversations; `reach`: who only saw the ads */
  people: number;
  reach: number;
  cost_per_lead: number | null;
  cost_per_conversation: number | null;
  cost_per_person: number | null;
  ctr_pct: number | null;
  active?: number;
}

export interface CampaignRow {
  id: string;
  name: string;
  status: string;
  goal: string;
  result_type: string;
  daily_budget: number | null;
  ends: string | null;
  spend: number;
  results: number;
  cost_per_result: number | null;
  leads: number;
  conversations: number;
  cost_per_lead: number | null;
  cost_per_conversation: number | null;
  clicks: number;
  ctr_pct: number | null;
  frequency: number | null;
  video_views: number;
  warnings: string[];
  read_at: string;
}

/** The brand's ad account as the runtime keeps it (meta-ads, every hour); `brand` null = nothing kept yet. */
export interface AdsBlock {
  sync: MkSync | null;
  brand: string | null;
  own?: boolean;
  currency?: string;
  totals?: AdSums;
  previous?: AdSums | null;
  days?: { day: string; spend: number; leads: number; conversations: number; clicks: number }[];
  campaigns?: CampaignRow[];
  since?: string;
  until?: string;
}

/** The account's own numbers between two days (analytics.period). */
export interface SpanTiles {
  reach: number | null;
  views: number | null;
  posts: number;
  avg_likes: number | null;
  engagement_pct: number | null;
  /** Meta keeps the followers gained each day for 30 days only: null for older days. */
  new_followers: number | null;
  /** Over 30 days: the sum of 30-day parts, so a person seen in two parts is counted twice. */
  reach_approx: boolean;
}

/** Marketing → Analytics between the days chosen at the top, and the same number of days before them. */
export interface PeriodPage {
  brand: string | null;
  since: string;
  until: string;
  days: number;
  previous: { since: string; until: string };
  tiles: SpanTiles | null;
  before: SpanTiles | null;
  reach_days: Point[];
  ads: AdsBlock | null;
  sales?: SalesBlock | null;
  errors: string[];
}

/** The ads' sales counted one way (backend/marketing/sales.py): `revenue` in so'm, `*_money`, `net`, `cost_per_sale`
 *  and `avg_check` in the ad account's currency (null when there is no rate to turn so'm into it). */
export interface SalesWay {
  sales: number;
  revenue: number;
  revenue_money: number | null;
  romi_pct: number | null;
  net: number | null;
  cost_per_sale: number | null;
  avg_check: number | null;
  share_pct?: number | null;
  channels?: { channel: string; sales: number; revenue: number; revenue_money: number | null }[];
  previous?: SalesWay;
}

/** What the ads brought in money between the days chosen: the operations centre's rentals whose seller marked the
 *  channel «Target» (`target`), or «Target» and «Instagram» (`instagram`). */
export interface SalesBlock {
  currency: string;
  usd_rate: number | null;
  rate_source: "set" | "cbu" | "centre" | "";
  spend: number | null;
  people: number | null;
  /** Rentals written in those days, and those of them with no channel marked. */
  all: number;
  unmarked: number;
  /** Marked «Instagram» but the customer wrote by themselves (not from an ad): left out. */
  organic?: number;
  /** The first day counted (YYYY-MM-DD): the rentals before it stay out. */
  since?: string;
  /** The ads' own requests in «Murojaatlar» in those days: how many were written, by tag and by stage, what was sold
   *  and what was called off. */
  funnel?: { requests: number; kinds: Record<string, number>; stages: { key: string; count: number }[];
             sales: number; cancelled: number; cancelled_sum: number };
  ways: { target: SalesWay };
}

export interface Point {
  day: string;
  value: number;
  measured?: boolean;
}

export interface BarItem {
  date: string;
  caption: string;
  link: string | null;
  value: number;
  /** A reel's own numbers (every reel is listed): `value` is its average watch time in seconds, `measured` false
   *  when Meta gave none; null where Meta did not say. */
  measured?: boolean;
  /** False: a reel kept off the profile's grid (a trial reel, or one not shared to the feed). */
  feed?: boolean;
  views?: number | null;
  reach?: number | null;
  likes?: number | null;
  comments?: number | null;
  saved?: number | null;
  shares?: number | null;
}

export interface MonthRow {
  month: string;              // "2026-10"
  days: number;
  followers: number | null;
  reach: number;
}

export interface Competition {
  listed: boolean;
  accounts: { username: string; followers: number | null; ours: boolean }[];
  failed: { username: string; error: string }[];
}

/** One post named under a topic. */
export interface ComparedPost {
  username: string;
  link: string;
  date: string;
  views: number | null;
  likes: number | null;
  caption: string;
  watched: boolean;
}

/** A topic only one side spoke about: `idea` and `accounts` are there when it is the competitors'. */
export interface ComparedTopic { topic: string; what: string; count: number; posts: ComparedPost[]; idea?: string; accounts?: string[] }

/** "We and them" (backend/marketing/compare.py): what the agent team found by watching both sides' videos. */
export interface Comparison {
  made_at: string | null;
  /** Asked for or being made now. */
  working: boolean;
  error: string;
  periods: Record<"30" | "7", {
    topics: { topic: string; ours: number; theirs: number }[];
    they_only: ComparedTopic[];
    we_only: ComparedTopic[];
  }> | null;
  watched?: number;
  remembered?: number;
  unwatched?: number;
}

/** A channel's conversations of the last days, the leads among them and those still waiting for an answer; and its
 *  conversations ever. */
export interface ChatNumbers { chats: number; leads: number; unanswered: number; all_chats: number }

export interface AnalyticsPage {
  sync: MkSync | null;
  brands: string[];
  brand: string | null;
  today: string;
  tiles?: Tiles;
  followers_days?: Point[];
  reach_days?: Point[];
  posts?: BarItem[];
  reels?: BarItem[];
  months?: MonthRow[];
  competition?: Competition;
  comparison?: Comparison;
  /** The "compare now" button: whether a new comparison was asked for. */
  asked?: boolean;
  audience?: Audience | null;
  ads?: AdsBlock | null;
  /** The panel's own conversations (Instagram Direct, the firm's Telegram account) and how many became a lead. */
  chats?: { days: number; ig: ChatNumbers; tga: ChatNumbers; total: ChatNumbers };
  /** What the brand still lacks on Marketing → Connections → Brands, per part (field names); null: one account. */
  missing?: { instagram: string[]; ads: string[] } | null;
  /** Its Instagram is given but not read yet (just added): it shows within a minute. */
  reading?: boolean;
  /** When Meta was read last (the server's time); `refreshed`: the refresh button started a new read. */
  read_at?: string | null;
  refreshed?: boolean;
}

export interface DirectMessage {
  from: "customer" | "company";
  at: string;
  text: string;
}

export interface ThreadRow {
  brand: string;
  ref: string;
  customer: string;
  last_at: string;
  waiting: boolean;
  window_open: boolean;
  messages: DirectMessage[];
}

export interface MessagesPage {
  period: { key: MkPeriodKey; from: string; to: string };
  sync: MkSync | null;
  brands: string[];
  brand: string | null;
  waiting_only: boolean;
  totals: { threads: number; waiting: number; window_open: number };
  threads: ThreadRow[];
}

/** Marketing → Connections → Brands (GET /api/marketing/brands; marketing/brands.py). A brand has one token, an
 *  Instagram token (IGAA…) or a Facebook system user token (EAA…); its value never comes: only its type and whether it
 *  is saved. */
export type TokenType = "instagram" | "system";

export interface Brand {
  key: string;
  name: string;
  instagram: string;
  ig_user_id: string;
  page_id: string;
  ad_account_id: string;
  business_id: string;
  competitors: string[];
  seller_ai: boolean;                      // false: the AI seller does not answer this brand's customers
  token: { type: TokenType; set: boolean };
}

export interface BrandsPage {
  brands: Brand[];
  locked: number;                          // brands sealed under another FIELD_ENCRYPTION_KEY: they do not open
}

/** POST /api/marketing/brands/save | remove */
export interface BrandAnswer {
  ok: boolean;
  key: string;
  name: string;
  restarted: boolean;
}

/** POST /api/marketing/brands/check (a saved brand) and /api/marketing/brands/try (a brand as typed): what Meta said. */
export interface BrandCheckAnswer {
  brand: string;
  accounts?: import("./Readiness").ReadyAnswer;
  ads?: import("./Readiness").ReadyAnswer;
  posts?: import("./Readiness").ReadyAnswer;
  direct?: import("./Readiness").ReadyAnswer;
}
