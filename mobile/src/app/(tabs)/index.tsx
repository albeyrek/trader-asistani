import Ionicons from '@expo/vector-icons/Ionicons';
import { router, useLocalSearchParams } from 'expo-router';
import { useState } from 'react';
import { Pressable, RefreshControl, ScrollView, StyleSheet, Text, View } from 'react-native';

import { AgendaCard } from '@/components/AgendaCard';
import { CandidateCard, rText, zoneStatus } from '@/components/CandidateCard';
import { ExitsCard } from '@/components/ExitsCard';
import { HealthBanner } from '@/components/HealthBanner';
import { ModelCard } from '@/components/ModelCard';
import { PaperCard } from '@/components/PaperCard';
import { LongTermCard, ReversalCard } from '@/components/ExperimentCards';
import { UsStrategyCard } from '@/components/UsStrategyCard';
import { Card, Chip, Segmented, StateView } from '@/components/ui';
import { useApi } from '@/lib/api';
import * as f from '@/lib/format';
import { usePortfolio } from '@/lib/portfolio';
import { quoteKey, useQuotes } from '@/lib/quotes';
import { useSettings } from '@/lib/settings';
import { regimeColors, useTheme } from '@/lib/theme';
import type {
  Agenda, AssistantData, AssistantMarket, AssistantScore, AssistantScoreMarket, ExitsReport, Health, Market, ModelMeta, PaperReport, PaperResult,
  Radar, StockSummary,
  TradeStatus,
  UsStrategy,
} from '@/lib/types';

/** "PİYASA:KOD" -> [yahoo kodu, son kapanış, destek, direnç, stop] */
type Levels = Record<string, [string, number | null, number | null, number | null, number | null]>;

export default function AssistantScreen() {
  const t = useTheme();
  const params = useLocalSearchParams<{ market?: string }>();
  const [picked, setPicked] = useState<Market | null>(null);
  const market: Market = picked ?? (params.market === 'US' ? 'US' : 'BIST');
  const { data, error, loading, reload } = useApi<AssistantData>('/api/assistant');
  const score = useApi<AssistantScore>('/api/assistant/score');
  const model = useApi<ModelMeta>('/api/model');
  const agenda = useApi<Agenda>('/api/agenda');
  const exitsRep = useApi<ExitsReport>('/api/exits');
  const paperRep = useApi<PaperReport>('/api/paper');
  const health = useApi<Health>('/api/health');
  const usStrat = useApi<UsStrategy>(market === 'US' ? '/api/us_strategy' : null);
  const radar = useApi<Radar>('/api/radar');
  const mk = data?.markets[market];
  const quotes = useQuotes(mk?.candidates ?? []);

  return (
    <ScrollView
      contentContainerStyle={styles.content}
      refreshControl={<RefreshControl refreshing={false} onRefresh={() => { reload(); score.reload(); model.reload(); agenda.reload(); paperRep.reload(); health.reload(); }} />}>
      <Segmented
        options={[{ value: 'BIST', label: 'BIST' }, { value: 'US', label: 'ABD' }]}
        value={market}
        onChange={setPicked}
      />
      <View style={{ height: 12 }} />
      <HealthBanner health={health.data} market={market} />
      <PlansLink />
      <Pressable onPress={() => router.push({ pathname: '/chat', params: { market } })}
        style={[styles.ask, { backgroundColor: t.card, borderColor: t.accent }]} accessibilityRole="button">
        <Ionicons name="chatbubbles-outline" size={20} color={t.accent} />
        <Text style={{ color: t.muted, fontSize: 14, flex: 1 }}>Asistana sor: “Bugün ne alayım?”, “THYAO alayım mı?”…</Text>
        <Ionicons name="chevron-forward" size={16} color={t.muted} />
      </Pressable>
      <AgendaCard agenda={agenda.data} />
      {!data ? (
        <StateView loading={loading} error={error} empty="Asistan verisi henüz yok." onRetry={reload} />
      ) : !mk ? (
        <StateView empty={`${f.marketLabel(market)} için bugün liste yok.`} />
      ) : (
        <>
          <StanceCard mk={mk} market={market} />
          <PaperCard rep={paperRep.data} market={market} />
          {market === 'US' ? <UsStrategyCard data={usStrat.data} /> : null}
          {mk.candidates.map((c) => (
            <CandidateCard key={c.symbol} c={c} quote={quotes[quoteKey(c.symbol, c.market)]} riskScale={mk.risk_scale} />
          ))}
          <ReversalCard data={radar.data?.reversal?.[market]} market={market} />
          {market === 'BIST' ? <LongTermCard data={radar.data?.bist_longterm} /> : null}
          <RadarCard mk={mk} />
          <Pressable
            onPress={() => router.push('/timemachine')}
            style={[styles.tmLink, { backgroundColor: t.card, borderColor: t.border }]}
            accessibilityRole="button">
            <Ionicons name="time-outline" size={22} color={t.accent} />
            <View style={{ flex: 1 }}>
              <Text style={[styles.rowTitle, { color: t.text }]}>Zaman makinesi</Text>
              <Text style={[styles.small, { color: t.muted }]}>
                Geçmişte bir hafta seç: asistan o gün ne derdi, sonra ne oldu? Yıl yıl test sonuçları.
              </Text>
            </View>
            <Ionicons name="chevron-forward" size={18} color={t.muted} />
          </Pressable>
          <PortfolioCheck market={market} mk={mk} />
          <ScoreCard sc={score.data?.[market]} exp={paperRep.data?.backtest?.markets?.[market]?.expect ?? null} />
          <ModelCard meta={model.data} market={market} ranking={mk.ranking} champion={mk.champion} />
          <ExitsCard rep={exitsRep.data} market={market} />
          <Text style={[styles.disclaimer, { color: t.muted }]}>
            {data.disclaimer}
            {data.ai_model ? ` Yorumlar yapay zekâ ile (${data.ai_model.split('/').pop()}) yazılır ve hata içerebilir; sayılar plandan gelir.` : ''}
          </Text>
        </>
      )}
    </ScrollView>
  );
}

/** Takipteki planlar (varsa): "bu planla aldım" denen hisselerin çıkış takibi */
function PlansLink() {
  const t = useTheme();
  const { plans } = useSettings();
  if (!plans.length) return null;
  return (
    <Pressable onPress={() => router.push('/plans')} style={[styles.ask, { backgroundColor: t.card, borderColor: t.up }]}
      accessibilityRole="button">
      <Ionicons name="shield-checkmark-outline" size={20} color={t.up} />
      <Text style={{ color: t.text, fontSize: 14, flex: 1 }}>
        Takipteki planlar ({plans.length}): {plans.slice(0, 4).map((p) => p.symbol).join(', ')}{plans.length > 4 ? '…' : ''}
      </Text>
      <Ionicons name="chevron-forward" size={16} color={t.muted} />
    </Pressable>
  );
}

function StanceCard({ mk, market }: { mk: AssistantMarket; market: Market }) {
  const t = useTheme();
  const rc = regimeColors(t, mk.regime.score);
  const n = mk.candidates.length;
  return (
    <Card
      title={n ? `Günün alım adayları (${n})` : 'Bugün aday yok'}
      right={<Chip label={`Piyasa: ${mk.regime.label}`} fg={rc.fg} bg={rc.bg} />}>
      {mk.backtest?.lagging ? (
        // Test portföyü endeksin belirgin gerisindeyse (assistant.py: backtest.lagging) öneriler sistem değil fikir listesidir
        <View style={{ backgroundColor: t.warnBg, borderRadius: 10, padding: 10, marginBottom: 8 }}>
          <Text style={[styles.text, { color: t.warn, fontWeight: '700' }]}>Deneysel öneriler</Text>
          <Text style={[styles.small, { color: t.text, marginTop: 2 }]}>
            2018’den beri testte {market === 'BIST' ? 'BIST 100' : 'S&P 500'} endeks fonunun belirgin gerisinde kaldı. Fikir listesi olarak
            kullanın, birikiminizi buna göre yönetmeyin.
          </Text>
        </View>
      ) : null}
      {mk.form ? (
        <View style={{ marginBottom: 8 }}>
          <Chip
            label={`Strateji formu (8 hafta): ${rText(mk.form.recent_r)}${mk.form.recent_r <= 0 && mk.form.effective !== false ? ' · temkin modu' : ''}`}
            fg={mk.form.recent_r > 0 ? t.up : t.down}
            bg={mk.form.recent_r > 0 ? t.upBg : t.downBg}
          />
        </View>
      ) : null}
      <Text style={[styles.text, { color: t.text }]}>{mk.stance}</Text>
      <Text style={[styles.small, { color: t.muted, marginTop: 8 }]}>
        {f.date(mk.date)} kapanışına göre {mk.screened} hisse tarandı; {mk.passed_filter} hisse süzgeçten geçti (yükseliş
        trendi, göreli güç ≥70, olumsuz haber ve uyarı yok, yakında bilanço yok), {mk.with_plan} tanesi için uygun ödül/risk
        planı çıktı.{mk.risk_scale < 1 ? ` Piyasa ortamı nedeniyle önerilen pozisyon büyüklüğü ×${f.num(mk.risk_scale, 2)}.` : ''}
        {mk.ranking === 'champion' ? ` Sıralamayı model yarışının şampiyonu yaptı (${mk.champion}).` : ''}
        {market === 'BIST' ? ' Liste her iş günü ~18:45’te, ABD listesi sabah yenilenir.' : ' Liste her sabah (ABD kapanışından sonra) yenilenir.'}
      </Text>
      {mk.portfolio ? (
        <Text style={[styles.small, { color: t.text, marginTop: 6 }]}>
          Test edilen portföy düzeni: işlem başına sermayenin %{f.num(mk.portfolio.risk_pct, mk.portfolio.risk_pct % 1 ? 1 : 0)}’i
          riskte, en fazla {mk.portfolio.max_positions} pozisyon
          {mk.portfolio.sector_cap ? `, aynı sektörde en fazla ${mk.portfolio.sector_cap}` : ''}
          {mk.portfolio.sector_cap ? ' (çok sayıda küçük pozisyonla çeşitlendirme 2018’den beri testte düşüşü azalttı).' : '.'}
        </Text>
      ) : null}
    </Card>
  );
}

function RadarCard({ mk }: { mk: AssistantMarket }) {
  const t = useTheme();
  if (!mk.radar.length) return null;
  return (
    <Card title="Yakın takip">
      <Text style={[styles.small, { color: t.muted, marginBottom: 6 }]}>
        Planı olan ama bugün listeye girmeyen hisseler (sıralamada geride kaldı ya da zayıf piyasa için göreli gücü yetmedi).
      </Text>
      {mk.radar.map((r) => (
        <Pressable
          key={r.symbol}
          onPress={() => router.push({ pathname: '/stock/[symbol]', params: { symbol: r.symbol, market: r.market } })}
          style={[styles.row, { borderTopColor: t.border }]}>
          <View style={{ flex: 1 }}>
            <Text style={[styles.rowTitle, { color: t.text }]}>{r.symbol} <Text style={[styles.small, { color: t.muted }]}>{r.setup_text}</Text></Text>
            <Text style={[styles.small, { color: t.muted }]} numberOfLines={1}>{r.name}</Text>
          </View>
          <View style={{ alignItems: 'flex-end' }}>
            <Text style={[styles.small, { color: t.text }]}>Giriş {f.price(r.entry_low)}–{f.price(r.entry_high)}</Text>
            <Text style={[styles.small, { color: t.muted }]}>
              stop {f.price(r.stop)} · Ö/R {f.num(r.rr, 1)}{r.model ? ` · hedefe ulaşma %${Math.round(r.model.p * 100)}${r.model.exp_r != null ? ` (${rText(r.model.exp_r)})` : ''}` : ` · göreli güç ${r.rs_rating}`}
            </Text>
          </View>
        </Pressable>
      ))}
    </Card>
  );
}

/** Portföydeki pozisyonlar için asistan notu: teknik görünüm bozuldu mu, stop altında mı, listede mi? */
function PortfolioCheck({ market, mk }: { market: Market; mk: AssistantMarket }) {
  const t = useTheme();
  const { positions } = usePortfolio();
  const mine = positions.filter((p) => p.market === market);
  const symbols = mine.map((p) => p.symbol).join(',');
  const stocks = useApi<{ items: StockSummary[] }>(symbols ? `/api/stocks?symbols=${encodeURIComponent(symbols)}` : null);
  const levels = useApi<Levels>(symbols ? '/api/levels' : null);
  const quotes = useQuotes(mine);
  if (!mine.length) return null;

  return (
    <Card title="Portföyün">
      {mine.map((p) => {
        const key = quoteKey(p.symbol, p.market);
        const s = stocks.data?.items.find((x) => x.symbol === p.symbol && x.market === p.market);
        const price = quotes[key]?.price ?? levels.data?.[key]?.[1] ?? null;
        const stop = levels.data?.[key]?.[4] ?? null;
        const cand = mk.candidates.find((c) => c.symbol === p.symbol);
        let note: { text: string; color: string };
        if (price != null && cand && zoneStatus(cand, price) === 'stopped') {
          note = { text: `Asistan planının stopu (${f.price(cand.stop)}) kırıldı: planı gözden geçir.`, color: t.down };
        } else if (price != null && stop != null && price < stop) {
          note = { text: `Fiyat günlük analizin stop seviyesinin (${f.price(stop)}) altında: çıkışı değerlendir.`, color: t.down };
        } else if (s && (s.outlook === 'Düşüş' || s.outlook === 'Güçlü Düşüş')) {
          note = { text: `Teknik görünüm “${s.outlook}”a döndü: stopu sıkılaştırmak ya da kâr almak düşünülebilir.`, color: t.warn };
        } else if (cand) {
          note = { text: 'Bugünkü aday listesinde: görünüm olumlu, plandaki stopu kullanabilirsin.', color: t.up };
        } else if (s) {
          note = { text: `Görünüm: ${s.outlook}${stop != null ? ` · stop ${f.price(stop)}` : ''}`, color: t.muted };
        } else {
          note = { text: 'Veri bekleniyor…', color: t.muted };
        }
        const pnl = price != null ? (price / p.cost - 1) * 100 : null;
        return (
          <Pressable
            key={key}
            onPress={() => router.push({ pathname: '/stock/[symbol]', params: { symbol: p.symbol, market: p.market } })}
            style={[styles.row, { borderTopColor: t.border }]}>
            <View style={{ flex: 1, gap: 2 }}>
              <Text style={[styles.rowTitle, { color: t.text }]}>
                {p.symbol}{' '}
                <Text style={[styles.small, { color: pnl == null ? t.muted : pnl >= 0 ? t.up : t.down }]}>{f.pct(pnl, 1)}</Text>
              </Text>
              <Text style={[styles.small, { color: note.color }]}>{note.text}</Text>
            </View>
          </Pressable>
        );
      })}
    </Card>
  );
}

const TRADE_TEXT: Record<TradeStatus, string> = {
  pending: 'bekliyor', not_filled: 'girilmedi', open: 'açık', target: 'hedef', stop: 'stop', timeout: 'süre doldu',
  trail: 'iz süren stop (kâr)', repeat: 'süren plan (sayılmadı)',
};

function ScoreCard({ sc, exp }: { sc: AssistantScoreMarket | undefined; exp: PaperResult['expect'] }) {
  const t = useTheme();
  const r = (v: number | null) => (v == null ? '—' : `${v > 0 ? '+' : ''}${f.num(v, 2)}R`);
  return (
    <Card title="Asistan karnesi">
      <Text style={[styles.small, { color: t.muted }]}>
        Geçmiş adaylar plana uyulsaydı ne olurdu? 5 gün içinde giriş bölgesine gelen aday alınmış sayılır; önce stop gelirse
        zarar, önce ilk hedef gelirse kâr, 20 günde ikisi de olmazsa son fiyattan kapanır. 1R = giriş ile stop arası mesafe.
      </Text>
      {!sc || !sc.signals ? (
        <Text style={[styles.text, { color: t.text, marginTop: 10 }]}>
          Kayıt yeni başladı; ilk sonuçlar adaylar stopa ya da hedefe ulaştıkça görünecek.
        </Text>
      ) : (
        <>
          <View style={styles.stats}>
            <Stat label="Sonuçlanan" value={`${sc.closed}`}
              sub={`${sc.targets + (sc.trails ?? 0)} kârla · ${sc.stops} stop`} />
            <Stat label="Kazanma oranı" value={sc.win_rate == null ? '—' : `%${f.num(sc.win_rate, 0)}`} />
            <Stat label="Ortalama" value={r(sc.avg_r)} color={sc.avg_r == null ? t.muted : sc.avg_r >= 0 ? t.up : t.down} />
            <Stat label="Toplam" value={r(sc.total_r)} color={sc.total_r == null ? t.muted : sc.total_r >= 0 ? t.up : t.down} />
          </View>
          <Text style={[styles.small, { color: t.muted, marginTop: 6 }]}>
            {sc.signals} aday ({f.date(sc.first_date)} itibarıyla) · {sc.open} açık · {sc.not_filled} girilmedi
            {sc.repeats ? ` · ${sc.repeats} tekrar (aynı plan yeniden listelendi, ayrı işlem sayılmadı)` : ''}. Az sayıda
            işlemle sonuçlar şansa bağlıdır.
          </Text>
          {exp ? (
            <View style={[styles.expect, { backgroundColor: t.neutralBg }]}>
              <Text style={[styles.small, { color: t.text, fontWeight: '700' }]}>Ne beklemeli?</Text>
              <Text style={[styles.small, { color: t.text }]}>
                2018’den beri testte işlemlerin %{f.num(exp.win_rate, 0)}’i kârla kapandı; kâr ortalama {r(exp.avg_win_r)}, zarar ortalama{' '}
                {r(exp.avg_loss_r)}. Her {exp.window} işlemde en uzun kayıp serisi tipik olarak {exp.streak_p50}, on pencerenin
                dokuzunda en çok {exp.streak_p90} idi (en uzunu {exp.streak_max}). {exp.window} işlemlik pencerelerin %
                {f.num(exp.negative_windows_pct, 0)}’i toplamda zararla bitti. Üst üste birkaç stop bu stratejide olağandır;
                tek başına strateji bozuldu demek değildir.
                {sc.closed < exp.window ? ` Canlıda henüz ${sc.closed} işlem sonuçlandı (bir pencere için en az ${exp.window} gerekir).` : ''}
              </Text>
            </View>
          ) : null}
          {sc.squeeze ? (
            <Text style={[styles.small, { color: t.muted, marginTop: 6 }]}>
              Sıkışma kuralı izleniyor (ABD): işaretli {sc.squeeze.flagged} işlem {r(sc.squeeze.flagged_avg_r)}, işaretsiz {sc.squeeze.other}{' '}
              işlem {r(sc.squeeze.other_avg_r)}. Test beklentisi işaretli adayların biraz daha iyi çıkması; birkaç hafta sonra anlamlıdır.
            </Text>
          ) : null}
          {sc.trades.slice(0, 10).map((x) => (
            <View key={`${x.date}-${x.symbol}`} style={[styles.trade, { borderTopColor: t.border }]}>
              <Text style={[styles.small, { color: t.text, flex: 1 }]}>{f.date(x.date)} · {x.symbol}</Text>
              <Text style={[styles.small, { color: t.muted }]}>{TRADE_TEXT[x.status]}</Text>
              <Text style={[styles.small, styles.tradeR, { color: x.r == null ? t.muted : x.r >= 0 ? t.up : t.down }]}>{r(x.r)}</Text>
            </View>
          ))}
        </>
      )}
    </Card>
  );
}

function Stat({ label, value, sub, color }: { label: string; value: string; sub?: string; color?: string }) {
  const t = useTheme();
  return (
    <View style={{ flex: 1, gap: 2 }}>
      <Text style={[styles.tiny, { color: t.muted }]}>{label}</Text>
      <Text style={[styles.statValue, { color: color ?? t.text }]}>{value}</Text>
      {sub ? <Text style={[styles.tiny, { color: t.muted }]}>{sub}</Text> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  content: { padding: 16, paddingBottom: 40 },
  text: { fontSize: 13, lineHeight: 19 },
  small: { fontSize: 12, lineHeight: 17 },
  tiny: { fontSize: 10 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 8, borderTopWidth: StyleSheet.hairlineWidth },
  rowTitle: { fontSize: 14, fontWeight: '700' },
  stats: { flexDirection: 'row', marginTop: 10 },
  statValue: { fontSize: 16, fontWeight: '700', fontVariant: ['tabular-nums'] },
  trade: { flexDirection: 'row', gap: 10, paddingVertical: 5, borderTopWidth: StyleSheet.hairlineWidth },
  expect: { borderRadius: 10, padding: 10, gap: 4, marginTop: 10 },
  tradeR: { width: 56, textAlign: 'right', fontVariant: ['tabular-nums'] },
  disclaimer: { fontSize: 11, textAlign: 'center', lineHeight: 16, marginTop: 4 },
  ask: {
    flexDirection: 'row', alignItems: 'center', gap: 10, borderRadius: 14, borderWidth: 1, paddingHorizontal: 14,
    paddingVertical: 12, marginBottom: 12,
  },
  tmLink: {
    flexDirection: 'row', alignItems: 'center', gap: 12, borderRadius: 14, borderWidth: StyleSheet.hairlineWidth,
    padding: 14, marginBottom: 12,
  },
});
