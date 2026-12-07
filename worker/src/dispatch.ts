// Zamanlanmış GitHub işlerini (günlük tarama, KAP arşivi, haftalık öğrenme) dakikasında başlatır.
// GitHub'ın kendi zamanlayıcısı Kasım-Aralık 2026'da işleri ortalama 4-6 saat, bazen 15 saat geç başlattı; Cloudflare'in
// zamanlayıcısı dakikasında çalışıyor. Worker 15 dakikada bir bakar: saati gelmiş ve henüz başlatılmamış iş varsa
// GitHub'a "workflow_dispatch" isteği gönderir (GH_TOKEN anahtarıyla; yoksa hiçbir şey yapmaz).
// GitHub'ın kendi zamanlayıcısı yedek olarak kalır: iş akışının başındaki denetim (backend/scanner/dispatch_guard.py)
// aynı saat için daha önce başlamış (sürüyor ya da başarılı) bir çalıştırma görürse kendini atlar. Saatler UTC'dir ve
// .github/workflows/ içindeki cron satırlarıyla aynı olmalı.

export interface DispatchJob {
  id: string;
  workflow: string; // .github/workflows/ altındaki dosya
  days: number[]; // UTC haftanın günleri (0 = pazar)
  hour: number; // UTC
  minute: number;
  market?: string; // daily.yml "market" girdisi (boş = iki piyasa)
}

const WEEKDAYS = [1, 2, 3, 4, 5];

export const DISPATCH_JOBS: DispatchJob[] = [
  { id: 'scan-bist', workflow: 'daily.yml', days: WEEKDAYS, hour: 15, minute: 45, market: 'BIST' }, // 18:45 TR
  { id: 'scan-all', workflow: 'daily.yml', days: WEEKDAYS, hour: 22, minute: 15 }, // 01:15 TR, iki piyasa
  { id: 'kap', workflow: 'kap_archive.yml', days: [0, 1, 2, 3, 4, 5, 6], hour: 4, minute: 30 }, // 07:30 TR
  { id: 'learn', workflow: 'learn.yml', days: [6], hour: 5, minute: 0 }, // cumartesi 08:00 TR
];

/** Saatinden bu kadar sonrasına kadar başlatma denenir (GitHub'a ulaşılamadıysa ya da anahtar sonradan eklendiyse).
 *  8 saat: en geç tarama (22:15) ertesi sabah 06:15 UTC = 09:15 TR'ye kadar, yani BIST açılmadan. */
export const DISPATCH_WINDOW_MS = 8 * 3600_000;

export interface DispatchState {
  done: Record<string, number>; // iş -> başlatılan son zamanlanmış saat (ms)
  last?: { at: string; job: string; slot: string; ok: boolean; status?: number; error?: string };
  authAlert?: string; // anahtar hatası bildiriminin gönderildiği gün (TR)
}

/** İşin `now` anından önceki (ya da ona eşit) en son zamanlanmış saati (ms). */
export function lastSlot(job: DispatchJob, now: number): number {
  const d = new Date(now);
  for (let back = 0; back < 8; back++) {
    const day = Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate() - back);
    if (!job.days.includes(new Date(day).getUTCDay())) continue;
    const t = day + (job.hour * 60 + job.minute) * 60_000;
    if (t <= now) return t;
  }
  return Number.NEGATIVE_INFINITY;
}

/** Başlatılması gereken işler: saati son DISPATCH_WINDOW_MS içinde geçmiş ve o saat için henüz başlatılmamış (saat sırasıyla). */
export function dueJobs(state: DispatchState, now: number): { job: DispatchJob; slot: number }[] {
  return DISPATCH_JOBS
    .map((job) => ({ job, slot: lastSlot(job, now) }))
    .filter(({ job, slot }) => now - slot <= DISPATCH_WINDOW_MS && (state.done[job.id] ?? 0) < slot)
    .sort((a, b) => a.slot - b.slot);
}

/** 2026-12-07T15:45:00Z */
export function slotIso(slot: number): string {
  return new Date(slot).toISOString().replace('.000Z', 'Z');
}

/** GitHub "workflow_dispatch" isteğinin gövdesi. `slot`, iş akışındaki mükerrer çalıştırma denetimi için. */
export function dispatchBody(job: DispatchJob, slot: number): { ref: string; inputs: Record<string, string> } {
  const inputs: Record<string, string> = { slot: slotIso(slot) };
  if (job.market) inputs.market = job.market;
  return { ref: 'main', inputs };
}

/** Anahtar geçersiz, süresi dolmuş ya da yetkisi eksik (kullanıcı yeni anahtar girmeli). */
export function isAuthError(status: number | undefined): boolean {
  return status === 401 || status === 403 || status === 404;
}

export function authAlertMessage(): { title: string; body: string } {
  return {
    title: 'Trader Asistanı: tarama zamanlayıcısı çalışmıyor',
    body: 'GitHub anahtarı geçersiz ya da süresi dolmuş. Taramalar GitHub\'ın kendi zamanlayıcısıyla saatlerce geç '
      + 'çalışmaya devam ediyor. Yeni anahtarı worker klasöründe "npx wrangler secret put GH_TOKEN" ile girin.',
  };
}
