export type Market = 'BIST' | 'US';
export type Level = 'Düşük' | 'Orta' | 'Yüksek';
export type Outlook = 'Güçlü Yükseliş' | 'Yükseliş' | 'Nötr' | 'Düşüş' | 'Güçlü Düşüş';

export interface StockSummary {
  date?: string | null; // fiyatın ait olduğu işlem günü
  symbol: string;
  market: Market;
  name: string;
  sector: string;
  close: number;
  change_pct: number;
  combined_score: number;
  daily_score: number;
  weekly_score: number | null;
  outlook: Outlook;
  overall_risk: Level;
  volatility: Level;
  news_score: number | null;
  news_risk: Level;
  at_new_high: boolean;
  at_new_low: boolean;
  alerts: string[];
  earnings_date?: string | null;
  earnings_status?: EarningsStatus | null;
  rs_rating?: number | null; // 1-99
  rs_3m?: number | null; // endekse göre 3 aylık fazla getiri (%)
  pe?: number | null;
  pb?: number | null;
  market_cap?: number | null; // BIST: mn TL, ABD: mn $
  free_float?: number | null;
  rsi?: number | null;
  atr_pct?: number | null;
  risk_reward?: number | null; // günlük: ilk dirence kazanç / stopa kayıp
  adx?: number | null; // trend gücü
  stop_pct?: number | null; // stopa uzaklık %
  target_pct?: number | null; // ilk dirence uzaklık % (üstte direnç yoksa boş)
  from_high_pct?: number | null; // 52 hafta zirvesine uzaklık % (≤ 0)
  choch_days?: number | null; // son dipten dönüş sinyali (CHoCH) üzerinden geçen işlem günü (30'dan eskisi boş)
  choch_dip?: number | null; // 1: son 120 günlük dibe yakın (dipten dönüş), 0: dipten değil
  choch_risk_pct?: number | null; // bugünkü kapanıştan dönüş planının stopuna uzaklık %
}

export interface Fundamentals {
  pe?: number | null;
  ev_ebitda?: number | null;
  ev_sales?: number | null;
  pb?: number | null;
  market_cap?: number | null;
  market_cap_usd?: number | null;
  cap_unit?: string;
  free_float?: number | null;
  period?: string | null;
  sector?: string | null;
  industry?: string | null;
  country?: string | null;
}

export interface SectorRow {
  sector: string;
  count: number;
  ret_1m: number;
  ret_3m: number;
  rs: number | null;
  above200: number;
  score: number;
  leaders: string[];
  rank: number;
  of?: number;
}

export type EarningsStatus = 'expected' | 'estimated' | 'reported';

export interface EarningsEvent {
  date: string;
  status: EarningsStatus;
  source: string;
  time?: string | null;
  eps_forecast?: string | null;
  period?: string | null;
  last_year?: string;
}

export interface RiskFlag {
  category: string;
  count: number;
  severe: boolean;
  latest: { title: string; url: string; date: string | null; source: string } | null;
}

export interface NewsItem {
  title: string;
  url: string;
  source: string;
  sentiment: number;
  date: string | null;
  categories: string[];
  kap_subject: string | null;
}

export interface Bar {
  d: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
  ema_fast: number | null;
  ema_mid: number | null;
  ema_slow: number | null;
}

export interface PriceLevel {
  price: number;
  touches: number;
  dist_pct: number;
  last_date: string;
  /** G: yalnız günlük, H: yalnız haftalık, G+H: iki grafikte birlikte (güçlü seviye); eski veride yok */
  tf?: 'G' | 'H' | 'G+H';
}

export interface TrendLine {
  kind: 'support' | 'resistance';
  start: { d: string; price: number };
  end: { d: string; price: number };
  slope_pct: number;
  touches: number;
  broken: boolean;
  dist_pct: number;
}

export interface LevelSet {
  supports: PriceLevel[];
  resistances: PriceLevel[];
  trendlines: TrendLine[];
}

export type PerformanceKey = '1H' | '1A' | '3A' | '6A' | '1Y';

export interface Reliability {
  level: Level;
  note: string;
}

export interface StockDetail extends StockSummary {
  date: string;
  daily_outlook: Outlook;
  weekly_outlook: Outlook | null;
  rsi: number;
  adx: number | null;
  atr_pct: number;
  support: number | null;
  resistance: number | null;
  stop: number;
  target: number | null;
  risk_reward: number | null;
  max_drawdown_1y_pct: number;
  high_52w: number;
  low_52w: number;
  weekly_support: number | null;
  weekly_resistance: number | null;
  daily_reasons: string[];
  weekly_reasons: string[];
  risk_flags: RiskFlag[];
  circuit_breakers: number | null;
  chart_daily: Bar[];
  chart_weekly: Bar[];
  event?: EarningsEvent | null;
  fundamentals?: Fundamentals | null;
  fundamental_flags?: string[];
  sector_info?: SectorRow | null;
  // Grafik asistanı (eski veride olmayabilir)
  levels_daily?: LevelSet;
  /** günlük ve haftalık seviyeler birlikte */
  levels_all?: { supports: PriceLevel[]; resistances: PriceLevel[] };
  levels_weekly?: LevelSet;
  performance?: Record<PerformanceKey, number | null>;
  insights?: string[];
  news: NewsItem[];
  reliability: Reliability | null;
}

export interface IndexSnapshot {
  symbol: string;
  name: string;
  close: number;
  date: string;
  chg_1d: number | null;
  chg_1m: number | null;
  chg_3m: number | null;
  chg_1y: number | null;
  above_ema200: boolean;
  ema50_rising: boolean;
}

export interface MarketRegime {
  score: number; // -5..+5
  label: 'Boğa' | 'Temkinli boğa' | 'Nötr' | 'Zayıf' | 'Ayı';
  summary: string;
  factors: { text: string; signal: number }[];
}

export interface MarketData {
  index_name: string;
  regime: MarketRegime;
  indices: IndexSnapshot[];
  breadth: {
    pct_above_50: number;
    pct_above_200: number;
    advancers: number;
    decliners: number;
    new_highs: number;
    new_lows: number;
    median_1m: number | null;
    stocks: number;
  };
  breadth_history: { d: string; a50: number; a200: number }[];
  outlook: Partial<Record<Outlook, number>>;
  sectors?: SectorRow[];
  sector_rotation?: SectorRotationRow[];
  chart: Bar[];
}

export type MarketOverview = Partial<Record<Market, MarketData>>;

export interface HorizonStat {
  n: number;
  avg_excess: number | null; // piyasa medyanına göre ortalama fazla getiri (%)
  hit: number | null; // isabet oranı (%): yükselişte medyanı geçen, düşüşte geride kalan
}

export interface ScorecardMarket {
  snapshots: number;
  first_date: string | null;
  last_date: string | null;
  up: Record<'h5' | 'h10' | 'h20', HorizonStat>;
  down: Record<'h5' | 'h10' | 'h20', HorizonStat>;
  recent: {
    date: string;
    days: number;
    up: { symbol: string; ret: number; excess: number }[];
    down: { symbol: string; ret: number; excess: number }[];
  }[];
}

export type Scorecard = Partial<Record<Market, ScorecardMarket>>;

export interface Meta {
  last_date: string;
  updated_at: string;
  counts: Record<Market, number>;
  reliability: Record<Market, Reliability>;
  disclaimer: string;
}

// ------------------------------------------------------------------ asistan

export type SetupKind = 'breakout' | 'pullback' | 'trend';

export interface AssistantCheck {
  label: string;
  ok: boolean;
  text: string;
}

/** Günün alım adayı ve işlem planı (backend/scanner/assistant.py). */
export interface Candidate {
  symbol: string;
  market: Market;
  name: string;
  sector: string | null;
  close: number;
  change_pct: number | null;
  combined_score: number;
  rs_rating: number;
  rsi: number;
  setup: SetupKind;
  setup_text: string;
  entry_low: number;
  entry_high: number;
  stop: number;
  target1: number;
  target2: number;
  rr: number;
  risk_pct: number;
  projected: boolean; // zirvede: hedefler stop mesafesinin katları
  quality: number;
  checks: AssistantCheck[];
  reasons: string[];
  news: { title: string; url: string; source: string; sentiment: number; date: string | null }[];
  earnings_date: string | null;
  earnings_status: EarningsStatus | null;
  commentary: string; // kural tabanlı yorum
  ai?: string; // yapay zekâ yorumu (bulut bekçisi ekler)
  model?: ModelPrediction | null;
  /** Çıkış kuralı (10 yıllık testte seçildiyse; yoksa sabit hedefli plan) */
  exit_rule?: { name: string; target: number | null; hold: number; trail?: number } | null;
  /** Süren plan: önceki günlerden listede, planı hâlâ açık ya da giriş bekliyor (yeni alım değil, yeniden alma) */
  repeat?: { since: string; status: 'open' | 'pending' } | null;
  exit_note?: string | null;
  /** 40 günlük bandın neresinde (bilgi; seçimi etkilemez). swinging: yönsüz inip çıkıyor */
  band?: { low: number; high: number; pos_pct: number; swinging: boolean } | null;
  atr?: number;
}

/** Öğrenen modelin aday için tahmini (backend/scanner/learn.py). */
export interface ModelPrediction {
  p: number; // ilk hedefe stoptan önce ulaşma olasılığı (0-1)
  exp_r: number | null; // beklenen getiri (R; 1R = stop mesafesi); getiri modeli testi geçmediyse null
  similar: { market: Market; setup: SetupKind; breadth: string; n: number; win: number; avg_r: number } | null;
  reliable: boolean; // model ileriye dönük testi geçti mi
}

export type RadarItem = Pick<Candidate,
  'symbol' | 'market' | 'name' | 'close' | 'change_pct' | 'rs_rating' | 'setup' | 'setup_text' | 'entry_low' |
  'entry_high' | 'stop' | 'target1' | 'rr' | 'risk_pct' | 'quality' | 'model'>;

export interface AssistantMarket {
  date: string;
  regime: { label: MarketRegime['label']; score: number; summary: string };
  risk_scale: number; // önerilen pozisyon çarpanı (zayıf piyasada 0,5)
  stance: string;
  screened: number;
  passed_filter: number;
  with_plan: number;
  candidates: Candidate[];
  radar: RadarItem[];
  ranking?: 'model' | 'champion' | 'rules'; // sıralamayı öğrenen model mi, model yarışının şampiyonu mu, kurallar mı yaptı
  champion?: string | null; // şampiyon modelin adı
  political_risk?: Pick<PoliticalRisk, 'score' | 'level' | 'notes'> | null; // sadece BIST
  /** 2018'den beri test portföyünün özeti; strateji endeksin belirgin gerisindeyse uyarı */
  backtest?: { cagr_pct: number; index_cagr_pct: number; max_dd_pct: number; lagging: boolean; note: string | null } | null;
  /** Strateji formu: asistanın planları son 8 haftada (geçmiş veride) ne kazandırdı; negatifse temkin modu */
  form?: { recent_r: number; recent_n: number; recent_win: number | null; long_r: number; long_n: number;
    effective?: boolean } | null;
  /** Test edilen portföy düzeni: işlem başına risk (%), en çok pozisyon, aynı sektörde en çok (yoksa sınır yok) */
  portfolio?: { risk_pct: number; max_positions: number; sector_cap: number | null } | null;
  /** Veri sorunu (ör. hisselerin çoğunda son günün fiyatı yok): o gün aday verilmez */
  data_issue?: string | null;
  /** Canlı sonuçların 10 yıllık testin beklentisine göre durumu; "alarm"da liste kısalır, pozisyon yarıya iner */
  drift?: DriftInfo | null;
}

export interface DriftInfo {
  status: 'ok' | 'watch' | 'alarm' | 'insufficient';
  n: number;
  expected: number | null;
  live: number | null;
  z?: number;
  text: string;
  /** "age": canlı portföy, aynı yaştaki test portföyleriyle karşılaştırıldı (percentile: yüzde kaçı bundan kötü) */
  method?: 'age';
  days?: number;
  live_return_pct?: number;
  median_return_pct?: number;
  percentile?: number;
}

export interface HealthCheck {
  id: string;
  name: string;
  status: 'ok' | 'warn' | 'error';
  detail: string;
  market: Market | null;
}

/** Sistem sağlığı (her taramada): veri tazeliği, kaynaklar, öğrenme yaşı, canlı sonuç sapması */
export interface Health {
  generated_at: string;
  overall: 'ok' | 'warn' | 'error';
  checks: HealthCheck[];
  drift: Partial<Record<Market, DriftInfo>>;
  blocked_markets: Market[];
}

/** Model yarışı (research.json): piyasa başına aday modellerin geleceği görmeyen test sonuçları */
export interface ResearchCandidate {
  name: string;
  weeks: number;
  top_r: number;
  rule_r: number;
  all_r: number;
  edge: number;
  edge_t: number;
  hit: number;
  rule_hit: number;
  all_hit: number;
  ic: number | null;
  years: Record<string, number>;
  years_positive: number;
  passed: boolean;
  why_not: string[];
}

export interface ResearchReport {
  generated_at: string;
  gate: { t: number; edge: number; years: number };
  top_k: number;
  markets: Partial<Record<Market, {
    rule: string; n: number; n_live: number; period: { from: string; to: string };
    candidates: Record<string, ResearchCandidate>; champion: string | null; decision: string;
  }>>;
  history: ({ at: string } & Partial<Record<Market, { champion: string | null; best_edge: number | null; best_t: number | null; n: number }>>)[];
}

export interface RoadmapItem { status: 'done' | 'active' | 'next' | 'planned' | 'dropped'; title: string; detail: string }
export interface Roadmap {
  goal: string;
  measure: string;
  phases: { id: number; title: string; when: string; items: RoadmapItem[] }[];
}

export interface ChangelogEntry {
  date: string;
  kind: 'feature' | 'rule' | 'model' | 'data';
  kind_name: string;
  title: string;
  detail: string;
  auto: boolean;
}

export interface AssistantData {
  version: string;
  generated_at: string;
  markets: Partial<Record<Market, AssistantMarket>>;
  disclaimer: string;
  ai_model?: string | null;
}

export type TradeStatus = 'pending' | 'not_filled' | 'open' | 'target' | 'stop' | 'timeout' | 'trail' | 'repeat';

export interface AssistantTrade {
  date: string;
  symbol: string;
  setup: SetupKind;
  regime: string | null;
  planned_rr: number | null;
  status: TradeStatus;
  days: number;
  r: number | null;
  fill: number | null;
  exit: number | null;
  exit_date: string | null;
}

export interface AssistantScoreMarket {
  snapshots: number;
  first_date: string | null;
  signals: number;
  repeats?: number; // süren plan varken yeniden listelenip ayrı sayılmayan öneriler
  filled: number;
  not_filled: number;
  open: number;
  closed: number;
  targets: number;
  stops: number;
  trails?: number; // iz süren stopla kârla çıkış
  timeouts: number;
  win_rate: number | null;
  avg_r: number | null;
  total_r: number | null;
  squeeze?: { flagged: number; flagged_avg_r: number | null; other: number; other_avg_r: number | null } | null;
  trades: AssistantTrade[];
}

export type AssistantScore = Partial<Record<Market, AssistantScoreMarket>>;

/** Öğrenen modelin özeti (model.json): haftalık eğitim, ileriye dönük test sonuçları, öğrenilenler. */
export interface ModelMeta {
  trained_at: string;
  trained_until: string;
  n_samples: number;
  reliable: boolean; // getiri modeli testi geçti mi (geçtiyse adayları o sıralar)
  spec_text: string;
  metrics: {
    clf: { auc: number; brier: number; logloss: number; base_rate: number };
    reg: {
      ic: number;
      ic_t: number;
      edge?: number | null; // haftalık "ilk 5" farkı: model - kurallar (R)
      edge_t?: number | null; // farkın anlamlılığı (t)
      weeks?: number;
      wk_model_r?: number;
      wk_rule_r?: number;
      wk_all_r?: number;
      model_top_r: number | null;
      rule_top_r: number | null;
      all_r: number;
      n_test: number;
      test_from: string;
      test_to: string;
    };
  };
  period: { from: string; to: string };
  by_market: Partial<Record<Market, { n: number; win: number; avg_r: number }>>;
  calibration: { from: number; to: number; n: number; predicted: number; actual: number; avg_r: number }[];
  clf_offset: Partial<Record<Market, number>>;
  insights: { feature: string; name: string; importance: number; hi: number; lo: number; text: string }[];
  form: Partial<Record<Market, {
    recent_r: number | null;
    recent_n: number;
    recent_win: number | null;
    recent_from: string;
    recent_to: string;
    long_r: number;
    long_n: number;
    weekly: { w: string; r: number; n: number }[];
  }>>;
  yearly?: YearRow[];
  form_test?: Partial<Record<Market, { weeks: number; good_weeks: number; bad_weeks: number;
    good_next_r: number | null; bad_next_r: number | null }>>;
  oos_period?: { from: string; to: string; n: number; folds: number };
  history: { trained_at: string; n: number; auc: number; ic: number; model_top_r: number | null;
    rule_top_r: number | null; all_r: number; reliable: boolean; decision: string }[];
  last_decision: string;
  /** son eğitim denemesi: yeni model devreye girmese de güncellenir (eski veride yok) */
  last_attempt?: { at: string; adopted: boolean; edge: number | null; edge_t: number | null; min_edge_t: number; weeks: number | null; decision: string };
}

// ------------------------------------------------------------------ zaman makinesi

/** Geçmişte bir haftada seçilen kurulum ve sonrasında olan (backend/scanner/learn.py timemachine). */
export interface TmPick {
  s: string; // hisse kodu
  setup: SetupKind;
  close: number;
  el: number; // giriş aralığı alt
  eh: number; // giriş aralığı üst
  stop: number;
  t1: number;
  rr: number;
  rs: number;
  p: number; // o günkü modelin hedefe ulaşma olasılığı (o tarihten önceki veriyle eğitilmiş)
  pred: number; // o günkü modelin beklenen getiri tahmini (R)
  status: TradeStatus;
  r: number;
  days: number;
  ret20: number | null; // 20 işlem günü sonraki fiyat değişimi (%)
}

export interface TmWeek {
  date: string;
  n: number; // o hafta plan çıkan kurulum sayısı
  all_r: number;
  win: number;
  rule: TmPick[]; // asistanın (kurallar) ilk 5'i
  model: TmPick[]; // modelin ilk 5'i
}

export type TmYear = Partial<Record<Market, TmWeek[]>>;

export interface YearRow {
  market: Market;
  year: number;
  n: number;
  weeks: number;
  win: number;
  all_r: number;
  rule_top_r: number | null;
  model_top_r: number | null;
  auc: number | null;
}

// ------------------------------------------------------------------ gündem (worker/src/agenda.ts)

export interface PoliticalRisk {
  score: number; // 0-100
  level: 'Düşük' | 'Orta' | 'Yüksek';
  components: { headlines6h: number; baseline6h: number; usdtry: number | null; xu100: number | null; xbank: number | null;
    /** başlık sayısının kaynağı: Google konu aramaları, yayıncı akışları (Google'a ulaşılamazken) ya da ölçülemedi */
    source?: 'google' | 'feeds' | 'none' };
  notes: string[];
  at?: string;
}

export interface AgendaHeadline {
  id: string;
  title: string;
  source: string;
  url: string;
  published: string | null;
  topic: string;
  themes: { theme: string; variant: string; tone: 1 | -1 }[];
}

export interface AgendaTheme {
  theme: string;
  name: string;
  count: number;
  tone: number; // -1..1
  variants: { label: string; count: number; why: string }[];
  headlines: { title: string; url: string; source: string; published: string | null }[];
}

export interface AgendaSectorImpact {
  sector: string;
  name: string;
  score: number;
  reasons: string[];
}

export interface AgendaAiTheme {
  title: string;
  summary: string;
  tone: 'olumlu' | 'olumsuz' | 'karışık';
  sectors: { sector: string; dir: 1 | -1; why: string }[];
}

export interface CalendarEvent {
  date: string;
  time: string;
  title: string;
  country: 'TR' | 'US';
  note: string;
}

export interface Agenda {
  updated_at: string | null;
  risk: PoliticalRisk | null;
  themes: AgendaTheme[];
  sectors: AgendaSectorImpact[];
  ai: { at: string; n: number; themes: AgendaAiTheme[] } | null;
  calendar: CalendarEvent[];
  headlines: AgendaHeadline[];
  disclaimer: string;
}

/** Gündem sektörünün fiyat performansı: üye hisselerin medyanı (backend/scanner/sectors.py rotation). */
export interface SectorRotationRow {
  sector: string;
  name: string;
  count: number;
  chg_1w: number;
  chg_1m: number;
  chg_3m: number;
  rel_1w: number; // BIST 100'e göre fark (puan)
  rel_1m: number;
  rel_3m: number;
  above_ema50: number; // 50 günlük ortalamanın üstündeki hisse oranı (%)
  leaders: string[];
}

/** Gündem sektörlerinin adları (worker/src/agenda.ts SECTORS ile aynı). */
export const SECTOR_NAMES: Record<string, string> = {
  banka: 'Bankacılık', gyo: 'Gayrimenkul (GYO)', holding: 'Holdingler', sanayi: 'Sanayi', ihracat: 'İhracatçılar',
  havacilik: 'Havacılık ve ulaştırma', turizm: 'Turizm', enerji: 'Elektrik ve enerji', petrol: 'Petrol ve rafineri',
  metal: 'Metal ve demir-çelik', gida: 'Gıda', perakende: 'Perakende', iletisim: 'İletişim', savunma: 'Savunma',
  insaat: 'İnşaat ve çimento', sigorta: 'Sigorta', otomotiv: 'Otomotiv', altin: 'Altın ve madencilik', genel: 'Borsa geneli',
};

/** Çıkış kuralları karşılaştırması (backend/scanner/exits.py; canlı süzgeçten geçen girişler). */
export interface ExitPolicyStats {
  desc: string;
  n: number;
  avg_r: number;
  median_r: number;
  win: number;
  avg_days: number;
  r_per_20d: number;
  top5_r: number;
}

export interface ExitsReport {
  generated_at: string;
  selected: Partial<Record<Market, { name: string; desc: string; avg_r: number; base_avg_r: number; oos_r: number | null;
    oos_base_r: number | null; win: number; avg_days: number; n: number }>>;
  policies: Partial<Record<Market | 'ALL', Record<string, ExitPolicyStats>>>;
  walk_forward: Partial<Record<Market | 'ALL', { years: { year: number; chosen: string; chosen_r: number; base_r: number; n: number;
    best_in_hindsight: string }[]; oos_chosen_r: number | null; oos_base_r: number | null }>>;
}

// ------------------------------------------------------------------ sanal portföy (backend/scanner/paper.py)

export interface IdleSummary {
  equity: number; return_pct: number; cagr_pct: number | null; max_dd_pct: number; exposure_pct: number;
  curve: [string, number, number][];
}

export interface PaperResult {
  market: Market;
  currency: 'TRY' | 'USD';
  capital: number;
  start: string;
  end: string;
  equity: number;
  return_pct: number;
  index_return_pct: number;
  cagr_pct: number | null;
  index_cagr_pct: number | null;
  max_dd_pct: number;
  index_max_dd_pct: number;
  trades: number;
  open_count: number;
  win_rate: number | null;
  avg_r: number | null;
  exposure_pct: number;
  /** kapanan işlemlerin dağılımı (kayan 20 işlemlik pencereler) */
  expect?: { n: number; window: number; win_rate: number; avg_win_r: number | null; avg_loss_r: number | null; streak_p50: number;
    streak_p90: number; streak_max: number; negative_windows_pct: number; window_r_p10: number; window_r_p50: number } | null;
  curve: [string, number, number][]; // tarih, portföy, aynı sermayeyle endeks
  open: { symbol: string; entry_date: string; fill: number; last: number; stop: number; shares: number; value: number;
    pnl_pct: number; r: number; days: number }[];
  closed: { symbol: string; entry_date: string; fill: number; exit_date: string; exit: number; how: 'stop' | 'target' | 'time';
    pnl: number; pnl_pct: number; r: number; days: number }[];
  settings: { risk_pct: number; max_pos_pct: number; max_positions: number; cost_pct: number; entry_days: number; sector_cap?: number | null };
  rules_by_year?: Record<string, string>;
  excluded?: string[];
  /** Aynı işlemler, boştaki para (nakitte %10 tampon kalacak şekilde) haftalık olarak endeks fonunda tutulsaydı */
  /** Düşüş freni (zirveden %25 düşünce yeni pozisyonlar yarıya) olmasaydı */
  without_brake?: { cagr_pct: number | null; max_dd_pct: number; return_pct: number } | null;
  brake?: { kind: string; level?: number; scale: number } | null;
  brake_buys?: number;
  idle_index?: IdleSummary | null;
  /** Testte her ay başında sıfırdan başlayan portföyün `days` iş günü sonraki getirisi (%): dilimler ve kârda olma sıklığı */
  young?: { days: number; periods: number; positive_pct?: number; quantiles: Record<string, number> }[] | null;
  /** TL portföyün ve endeksin dolar karşılığı (yalnızca BIST) */
  usd?: { return_pct: number; index_return_pct: number; cagr_pct: number | null; index_cagr_pct: number | null; max_dd_pct: number; index_max_dd_pct: number } | null;
  /** Testte adayları sıralayan düzen: canlıdakiyle aynı (from: model puanlarının başladığı tarih) */
  ranking?: { kind: 'champion' | 'rules' | 'rules+squeeze'; name?: string; from?: string } | null;
  /** Aynı işlemler, boştaki TL para piyasası fonunda (yalnızca BIST): TCMB gecelik faizi x net_share, net yıllık rate_pct */
  idle_fund?: (IdleSummary & { rate_pct: number; rate_date: string; net_share: number }) | null;
}

export interface PaperReport {
  live: Partial<Record<Market, PaperResult>>;
  backtest: { generated_at: string; markets: Partial<Record<Market, PaperResult>> } | null;
  settings: { capital: Record<Market, number>; risk_pct: number; max_positions: number; cost_pct: Record<Market, number>;
    participation_pct: number };
}

// ------------------------------------------------------------------ ABD strateji araştırması (backend/scanner/us_strategy.py)

export interface ReversalItem {
  symbol: string; yf: string; name: string; signal_date: string; entry_low: number; entry_high: number; stop: number; target: number;
  rr: number; last: number; risk_pct: number; status: 'bölgede' | 'bölgenin üstünde' | 'bölgenin altında';
}
export interface ReversalList { date: string; test: { avg_r: number; trades: number }; items: ReversalItem[] }
/** Canlı arena (backend/scanner/arena.py): dondurulmuş yaklaşımların gerçek piyasada sanal yarışı */
export interface ArenaResult { return_pct: number; max_dd_pct: number; closed?: number; open?: number; win_rate?: number | null; avg_r?: number | null }
export interface ArenaRow { key: string; name: string; official: ArenaResult | null; info: ArenaResult | null }
export interface Arena {
  generated_at: string; start: string; info_start: string; promote: { closed: number; avg_r: number };
  markets: Partial<Record<Market, { rows: ArenaRow[]; leader: string | null }>>;
}
export interface BistLongTerm {
  strategy: string; date: string; in_market: boolean; index_close: number; index_ma200: number;
  holdings: { symbol: string; name: string; to_high_pct: number; mom_pct: number | null }[];
  forward: { start: string; end: string; return_pct: number; index_return_pct: number; curve: [string, number, number][] } | null;
}
/** Deneysel listeler (backend/scanner/radar.py): dönüş radarı ve BIST uzun vade */
export interface Radar { generated_at: string; reversal: Partial<Record<Market, ReversalList>>; bist_longterm: BistLongTerm | null }

export interface UsStrategyStats {
  desc: string;
  cagr: number;
  index_cagr: number;
  total: number;
  index_total: number;
  max_dd: number;
  index_max_dd: number;
  sharpe: number | null;
  invested: number;
  beat_years: number;
  years: number;
  by_year: Record<string, { p: number; i: number }>;
}

export interface UsStrategy {
  recommended: string;
  experiment: string;
  current: { strategy: string; desc: string; date: string; in_market: boolean; holdings: { yf: string; symbol: string; score: number }[] };
  forward: { start: string; end: string; return_pct: number; index_return_pct: number; curve: [string, number, number][]; holdings: string[] } | null;
  report: Record<string, UsStrategyStats> | null;
  curves: Record<string, [string, number, number][]>;
}
