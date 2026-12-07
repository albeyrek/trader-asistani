// GitHub işlerini dakikasında başlatma testi: npx tsx test/dispatch.ts
import { DISPATCH_JOBS, dispatchBody, dueJobs, isAuthError, lastSlot, slotIso, type DispatchState } from '../src/dispatch';

let fail = 0;
function check(name: string, ok: boolean, detail = '') {
  if (!ok) fail++;
  console.log(`${ok ? 'OK ' : 'XX '} ${name}${detail ? `: ${detail}` : ''}`);
}

const job = (id: string) => DISPATCH_JOBS.find((j) => j.id === id)!;
const at = (s: string) => Date.parse(s);
const due = (st: DispatchState, now: string) => dueJobs(st, at(now)).map((d) => `${d.job.id}@${slotIso(d.slot)}`).join(' ');

// Saatler (7 Aralık 2026 pazartesi)
check('BIST saati: aynı gün', slotIso(lastSlot(job('scan-bist'), at('2026-12-07T18:00:00Z'))) === '2026-12-07T15:45:00Z');
check('BIST saati: tam dakikasında', slotIso(lastSlot(job('scan-bist'), at('2026-12-07T15:45:00Z'))) === '2026-12-07T15:45:00Z');
check('pazartesi sabahı: cuma akşamı', slotIso(lastSlot(job('scan-all'), at('2026-12-07T06:00:00Z'))) === '2026-12-04T22:15:00Z');
check('öğrenme: cumartesi', slotIso(lastSlot(job('learn'), at('2026-12-07T06:00:00Z'))) === '2026-12-05T05:00:00Z');
check('KAP: her gün', slotIso(lastSlot(job('kap'), at('2026-12-06T04:30:00Z'))) === '2026-12-06T04:30:00Z');

// Başlatılacak işler
const empty: DispatchState = { done: {} };
check('saati gelen iş başlatılır', due(empty, '2026-12-07T15:45:00Z') === 'scan-bist@2026-12-07T15:45:00Z', due(empty, '2026-12-07T15:45:00Z'));
check('saatinden önce başlatılmaz', due(empty, '2026-12-07T15:44:00Z') === '', due(empty, '2026-12-07T15:44:00Z'));
const bistDone: DispatchState = { done: { 'scan-bist': at('2026-12-07T15:45:00Z') } };
check('başlatılan iş tekrar başlatılmaz', due(bistDone, '2026-12-07T16:00:00Z') === '');
check('ertesi gün yeniden başlatılır', due(bistDone, '2026-12-08T15:45:00Z') === 'scan-bist@2026-12-08T15:45:00Z');
check('başarısız istek 8 saat içinde yeniden denenir', due(empty, '2026-12-07T23:45:00Z').includes('scan-bist@2026-12-07T15:45:00Z'),
  due(empty, '2026-12-07T23:45:00Z'));
check('8 saatten eskisi başlatılmaz (yedek çalışır)', !due(empty, '2026-12-07T23:46:00Z').includes('scan-bist'), due(empty, '2026-12-07T23:46:00Z'));
check('hafta sonu tarama yok', due(empty, '2026-12-06T16:00:00Z') === '', due(empty, '2026-12-06T16:00:00Z'));
// Anahtar sonradan girildi: kaçan iki tarama saat sırasıyla
check('kaçan iki iş saat sırasıyla', due(empty, '2026-12-07T23:00:00Z') === 'scan-bist@2026-12-07T15:45:00Z scan-all@2026-12-07T22:15:00Z',
  due(empty, '2026-12-07T23:00:00Z'));

// İstek gövdesi
const b1 = dispatchBody(job('scan-bist'), at('2026-12-07T15:45:00Z'));
check('BIST girdileri', b1.ref === 'main' && b1.inputs.market === 'BIST' && b1.inputs.slot === '2026-12-07T15:45:00Z', JSON.stringify(b1));
const b2 = dispatchBody(job('scan-all'), at('2026-12-07T22:15:00Z'));
check('iki piyasa: market girdisi yok', !('market' in b2.inputs) && b2.inputs.slot === '2026-12-07T22:15:00Z', JSON.stringify(b2));
check('anahtar hataları', isAuthError(401) && isAuthError(403) && isAuthError(404) && !isAuthError(422) && !isAuthError(undefined));

if (fail) {
  console.log(`\n${fail} test başarısız`);
  process.exit(1);
}
console.log('\nTüm testler geçti');
