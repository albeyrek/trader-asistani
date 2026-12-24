import { router, useLocalSearchParams } from 'expo-router';
import { useState } from 'react';
import { Pressable, RefreshControl, ScrollView, StyleSheet, Text, View } from 'react-native';

import { rText } from '@/components/CandidateCard';
import { EquityChart } from '@/components/EquityChart';
import { Card, Segmented, StateView } from '@/components/ui';
import { useApi } from '@/lib/api';
import * as f from '@/lib/format';
import { useTheme } from '@/lib/theme';
import type { Arena, IdleSummary, Market, PaperReport, PaperResult } from '@/lib/types';

const HOW: Record<string, string> = { stop: 'stop', target: 'hedef', time: 'süre doldu' };

/** Sanal portföy: asistanın önerileri gerçek bir hesap gibi uygulansaydı (canlı) ve 2018'den beri (test). */
export default function PaperScreen() {
  const t = useTheme();
  const params = useLocalSearchParams<{ market?: string; mode?: string }>();
  const [market, setMarket] = useState<Market>(params.market === 'US' ? 'US' : 'BIST');
  const [mode, setMode] = useState<'live' | 'backtest'>(params.mode === 'backtest' ? 'backtest' : 'live');
  const { data, error, loading, reload } = useApi<PaperReport>('/api/paper');
  const arena = useApi<Arena>('/api/arena');
  if (!data) return <StateView loading={loading} error={error} onRetry={reload} />;
  const r = mode === 'live' ? data.live[market] : data.backtest?.markets[market];
  const indexName = market === 'BIST' ? 'BIST 100' : 'S&P 500';

  return (
    <ScrollView contentContainerStyle={styles.content} refreshControl={<RefreshControl refreshing={false} onRefresh={reload} />}>
      <Segmented options={[{ value: 'live', label: 'Canlı' }, { value: 'backtest', label: "2018'den beri test" }]}
        value={mode} onChange={setMode} />
      <View style={{ height: 8 }} />
      <Segmented options={[{ value: 'BIST', label: 'BIST' }, { value: 'US', label: 'ABD' }]} value={market} onChange={setMarket} />
      <View style={{ height: 12 }} />
      {!r ? (
        <StateView empty={mode === 'live' ? 'Canlı portföy henüz başlamadı.' : 'Test portföyü haftalık öğrenmede hesaplanır.'} />
      ) : (
        <>
          <Summary r={r} indexName={indexName} mode={mode} />
          {mode === 'live' ? <ArenaCard arena={arena.data} market={market} /> : null}
          {data.backtest?.markets[market] ? <CompassCard bt={data.backtest.markets[market]} /> : null}
          <Card title="Getiri">
            <EquityChart curve={r.curve} indexName={indexName} capital={r.capital} />
          </Card>
          {r.open.length ? (
            <Card title={`Açık pozisyonlar (${r.open.length})`}>
              {r.open.map((p) => (
                <Pressable key={p.symbol} onPress={() => router.push({ pathname: '/stock/[symbol]', params: { symbol: p.symbol, market } })}
                  style={[styles.row, { borderTopColor: t.border }]}>
                  <View style={{ flex: 1 }}>
                    <Text style={[styles.sym, { color: t.text }]}>{p.symbol}</Text>
                    <Text style={[styles.small, { color: t.muted }]}>
                      {f.date(p.entry_date)} · {p.shares} adet · giriş {f.price(p.fill)} · stop {f.price(p.stop)}
                    </Text>
                  </View>
                  <View style={{ alignItems: 'flex-end' }}>
                    <Text style={[styles.val, { color: p.pnl_pct >= 0 ? t.up : t.down }]}>{f.pct(p.pnl_pct, 1)}</Text>
                    <Text style={[styles.small, { color: t.muted }]}>{f.money(p.value, market)}</Text>
                  </View>
                </Pressable>
              ))}
            </Card>
          ) : null}
          {r.closed.length ? (
            <Card title={`Kapanan işlemler (son ${r.closed.length})`}>
              {r.closed.map((p) => (
                <View key={`${p.symbol}-${p.entry_date}`} style={[styles.row, { borderTopColor: t.border }]}>
                  <View style={{ flex: 1 }}>
                    <Text style={[styles.sym, { color: t.text }]}>{p.symbol}</Text>
                    <Text style={[styles.small, { color: t.muted }]}>
                      {f.date(p.entry_date)} → {f.date(p.exit_date)} · {HOW[p.how] ?? p.how} · {p.days} gün
                    </Text>
                  </View>
                  <View style={{ alignItems: 'flex-end' }}>
                    <Text style={[styles.val, { color: p.pnl >= 0 ? t.up : t.down }]}>{f.pct(p.pnl_pct, 1)}</Text>
                    <Text style={[styles.small, { color: t.muted }]}>{rText(p.r)}</Text>
                  </View>
                </View>
              ))}
            </Card>
          ) : null}
          <Card title="Kurallar">
            <Text style={[styles.small, { color: t.text }]}>
              Başlangıç {f.money(r.capital, market)}. Asistanın listesindeki her aday, sonraki {r.settings.entry_days} gün içinde
              giriş bölgesine gelirse alınır. Lot: sermayenin %{f.num(r.settings.risk_pct, r.settings.risk_pct % 1 ? 1 : 0)}’i stopta kaybedilecek şekilde
              (zayıf piyasada küçültülür){r.settings.sector_cap ? `; aynı sektörde en fazla ${r.settings.sector_cap} pozisyon` : ''}; tek pozisyon sermayenin %{f.num(r.settings.max_pos_pct, 0)}’ini ve hissenin günlük işlem
              hacminin %{f.num(data.settings.participation_pct, 0)}’sini geçmez; en fazla {r.settings.max_positions} pozisyon. Çıkış
              asistanın çıkış kuralıyla. Her alış ve satışta %{f.num(r.settings.cost_pct, 2)} maliyet (komisyon + kayma); vergi yok.
              BIST’te tavanda açılan hisse alınmaz, tabanda kilitli hisse o gün satılamaz.
            </Text>
            {mode === 'backtest' ? (
              <Text style={[styles.small, { color: t.muted, marginTop: 6 }]}>
                Test: her hafta asistanın süzgecinden geçen ilk 5 kurulum; çıkış kuralı her yıl yalnızca önceki yıllara bakılarak
                seçildi. Önemli sınırlamalar: hisse evreni bugün işlem gören likit hisselerdir (geçmişte batan ya da sığlaşan hisseler
                yok), haber ve bilanço süzgeci geçmişte uygulanamadı. Bu yüzden test sonucu gerçekte elde edilebilecekten iyimser
                olabilir; asıl ölçüt canlı portföydür.
                {r.excluded?.length ? ` Veri hatası şüphesiyle çıkarılan hisseler: ${r.excluded.join(', ')}.` : ''}
              </Text>
            ) : (
              <Text style={[styles.small, { color: t.muted, marginTop: 6 }]}>
                Canlı: asistanın gerçekten yayınladığı listelerle {f.date(r.start)}’den beri. Henüz kısa bir dönem; sonuçlar şansa bağlı
                olabilir.
              </Text>
            )}
          </Card>
        </>
      )}
    </ScrollView>
  );
}

/** Canlı arena: denenen yaklaşımlar aynı gün, aynı sermayeyle gerçek piyasada (sanal). Geçmiş test değil. */
function ArenaCard({ arena, market }: { arena: Arena | null | undefined; market: Market }) {
  const t = useTheme();
  const m = arena?.markets[market];
  if (!arena || !m?.rows.length) return null;
  const lead = m.rows.find((r) => r.key === m.leader);
  return (
    <Card title="Canlı arena: hangi yaklaşım çalışıyor?">
      <Text style={[styles.small, { color: t.muted, marginBottom: 6 }]}>
        Yaklaşımların kuralları {f.date(arena.start)}’te donduruldu; her gün gerçek piyasada, sanal parayla yarışıyorlar.
      </Text>
      <View style={[styles.stats, { paddingBottom: 4 }]}>
        <Text style={[styles.tiny, { color: t.muted, flex: 2 }]}>Yaklaşım</Text>
        <Text style={[styles.tiny, { color: t.muted, flex: 1 }]}>{f.date(arena.start)}’ten</Text>
        <Text style={[styles.tiny, { color: t.muted, flex: 1 }]}>{f.date(arena.info_start)}’den</Text>
      </View>
      {m.rows.map((r) => (
        <View key={r.key} style={[styles.stats, { paddingVertical: 6, borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: t.border }]}>
          <View style={{ flex: 2 }}>
            <Text style={[styles.small, { color: t.text, fontWeight: r.key === 'asil' ? '700' : '400' }]}>{r.name}</Text>
            {r.official?.closed != null ? (
              <Text style={[styles.tiny, { color: t.muted }]}>
                {r.official.closed} kapandı, {r.official.open ?? 0} açık{r.official.avg_r != null ? ` · ort. ${rText(r.official.avg_r)}` : ''}
              </Text>
            ) : null}
          </View>
          {[r.official, r.info].map((x, i) => (
            <Text key={i} style={[styles.small, { flex: 1, color: !x || x.return_pct === 0 ? t.muted : x.return_pct > 0 ? t.up : t.down }]}>
              {x ? f.pct(x.return_pct, 1) : '—'}
            </Text>
          ))}
        </View>
      ))}
      <Text style={[styles.small, { color: t.text, marginTop: 6 }]}>
        {lead ? `${lead.name} öne çıkma şartını sağladı.`
          : `Henüz öne çıkan yok: en az ${arena.promote.closed} kapanan işlem, ortalama +${f.num(arena.promote.avg_r, 2)}R; ayrıca ${market === 'BIST' ? 'önerileri, endeksi ve para piyasası fonunu' : 'önerileri ve endeksi'} geçmek gerekir.`}
      </Text>
      <Text style={[styles.small, { color: t.muted, marginTop: 4 }]}>
        “ort.” yalnızca kapanan işlemleri sayar. Zarar eden işlem stopta hemen kapanır, kazanan haftalarca açık kalabilir; bu yüzden ilk aylarda olduğundan
        kötü görünür. Açık işlemleri de içeren getiri yüzdesine bakın.
      </Text>
      <Text style={[styles.small, { color: t.muted, marginTop: 4 }]}>
        İkinci sütun yalnızca bilgidir: yaklaşımlar o dönem yaşandıktan sonra seçildi. İlk haftalardaki sıralama büyük ölçüde şanstır.
      </Text>
    </Card>
  );
}

/** Pusula: strateji kaç iş günü sonra ne sıklıkla kârda, olağan aralığı ne? Yön tahmini değildir (endeks yönü testte öngörülemedi). */
function CompassCard({ bt }: { bt: PaperResult }) {
  const t = useTheme();
  const rows = (bt.young ?? []).filter((y) => [20, 60, 120, 250].includes(y.days) && y.positive_pct != null);
  if (!rows.length) return null;
  const span: Record<number, string> = { 20: '1 ay', 60: '3 ay', 120: '6 ay', 250: '1 yıl' };
  return (
    <Card title="Pusula: ne zaman ne beklemeli?">
      <Text style={[styles.small, { color: t.muted, marginBottom: 6 }]}>
        Testte strateji her ay başında sıfırdan başlatıldı; başladıktan sonraki sonuçları. Piyasanın yönünü tahmin etmez, neyin olağan olduğunu gösterir.
      </Text>
      <View style={[styles.stats, { paddingBottom: 4 }]}>
        {['Süre', 'Kârda olma', 'Ortanca', '10’da 1 kötü'].map((h) => (
          <Text key={h} style={[styles.tiny, { color: t.muted, flex: 1 }]}>{h}</Text>
        ))}
      </View>
      {rows.map((y) => (
        <View key={y.days} style={[styles.stats, { paddingVertical: 6, borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: t.border }]}>
          <Text style={[styles.small, { color: t.text, flex: 1, fontWeight: '700' }]}>{span[y.days]}</Text>
          <Text style={[styles.small, { color: t.text, flex: 1 }]}>%{f.num(y.positive_pct ?? 0, 0)}</Text>
          <Text style={[styles.small, { color: (y.quantiles['50'] ?? 0) >= 0 ? t.up : t.down, flex: 1 }]}>{f.pct(y.quantiles['50'], 1)}</Text>
          <Text style={[styles.small, { color: (y.quantiles['10'] ?? 0) >= 0 ? t.up : t.down, flex: 1 }]}>{f.pct(y.quantiles['10'], 1)}</Text>
        </View>
      ))}
      <Text style={[styles.small, { color: t.muted, marginTop: 6 }]}>
        2018’den beri {rows[0].periods} başlangıç; dönemler örtüşür ve olağanüstü yılları içerir{bt.currency === 'TRY' ? ', getiriler TL' : ''}. Gelecek için söz değildir.
      </Text>
    </Card>
  );
}

function Summary({ r, indexName, mode }: { r: PaperResult; indexName: string; mode: 'live' | 'backtest' }) {
  const t = useTheme();
  const beat = r.return_pct >= r.index_return_pct;
  return (
    <Card title={mode === 'live' ? 'Asistanı birebir takip etseydin' : "2018'den beri test"}>
      <View style={styles.stats}>
        <Stat label="Portföy" value={f.pct(r.return_pct, 1)} sub={f.money(r.equity, r.market)} color={r.return_pct >= 0 ? t.up : t.down} />
        <Stat label={indexName} value={f.pct(r.index_return_pct, 1)} sub="aynı sermayeyle" color={r.index_return_pct >= 0 ? t.up : t.down} />
        <Stat label="En büyük düşüş" value={f.pct(r.max_dd_pct, 1)} sub={`endeks ${f.pct(r.index_max_dd_pct, 1)}`} color={t.down} />
      </View>
      <Text style={[styles.small, { color: t.text, marginTop: 8 }]}>
        {beat ? 'Portföy endeksin önünde.' : 'Portföy endeksin gerisinde.'}
        {r.cagr_pct != null && r.index_cagr_pct != null ? ` Yıllık ortalama %${f.num(r.cagr_pct, 1)} (endeks %${f.num(r.index_cagr_pct, 1)}).` : ''}
        {` ${r.trades} işlem kapandı, ${r.open_count} açık`}
        {r.win_rate != null ? `; kârla kapanan %${f.num(r.win_rate, 0)}, işlem başına ortalama ${rText(r.avg_r)}` : ''}
        {`; sermayenin ortalama %${f.num(r.exposure_pct, 0)}’i yatırımda.`}
      </Text>
      {r.usd ? (
        <Text style={[styles.small, { color: t.text, marginTop: 6 }]}>
          <Text style={{ fontWeight: '700' }}>Dolar bazında: </Text>
          {r.usd.cagr_pct != null && r.usd.index_cagr_pct != null
            ? `yıllık %${f.num(r.usd.cagr_pct, 1)} (endeks %${f.num(r.usd.index_cagr_pct, 1)})`
            : `${f.pct(r.usd.return_pct, 1)} (endeks ${f.pct(r.usd.index_return_pct, 1)})`}
          {`, en büyük düşüş ${f.pct(r.usd.max_dd_pct, 1)}. TL kazancın ne kadarının kur artışını aştığını gösterir.`}
        </Text>
      ) : null}
      {r.ranking?.kind === 'champion' && r.ranking.from ? (
        <Text style={[styles.small, { color: t.muted, marginTop: 6 }]}>
          Sıralama canlıdakiyle aynı: {f.date(r.ranking.from)} sonrasında {r.ranking.name} (yalnızca o güne kadar bilinenlerle eğitilerek), öncesinde kurallar.
        </Text>
      ) : null}
      {r.brake ? (
        <Text style={[styles.small, { color: t.muted, marginTop: 6 }]}>
          Düşüş freni: portföy zirvesinden %{f.num(-(r.brake.level ?? 0) * 100, 0)} düşünce yeni pozisyonlar yarıya iner
          {r.brake_buys ? ` (${r.brake_buys} alımda devreye girdi)` : ''}.
          {r.without_brake ? ` Fren olmasaydı: yıllık %${f.num(r.without_brake.cagr_pct, 1)}, en büyük düşüş ${f.pct(r.without_brake.max_dd_pct, 1)}.` : ''}
        </Text>
      ) : null}
      {r.idle_fund ? (
        <IdleMoney r={r} s={r.idle_fund} title="Boştaki para para piyasası fonunda olsaydı"
          note={`Aynı işlemler; yalnızca hissede olmayan para, Merkez Bankası gecelik faizinin %${f.num(r.idle_fund.net_share * 100, 0)}’i kadar kazanır `
            + `(bugün net yıllık %${f.num(r.idle_fund.rate_pct, 1)}; oran ${f.date(r.idle_fund.rate_date)} tarihli). Fon ücreti ve vergi için bırakılan pay `
            + 'bir varsayımdır, gerçek fonun getirisi farklı olabilir. Faiz düşerse bu katkı da azalır.'} />
      ) : null}
      {r.idle_index ? (
        <IdleMoney r={r} s={r.idle_index} title={`Boştaki para ${indexName} fonunda olsaydı`}
          note={'Aynı işlemler; sermayenin %10’u nakitte kalır, fazlası haftada bir endeks fonuna yatırılır, yeni alımda gerekirse fon satılır '
            + '(fon alım-satımı %0,1 maliyetli). Getiri artabilir ama düşüşler de derinleşir: eklenen getiri, eklenen piyasa riskinin karşılığıdır.'} />
      ) : null}
    </Card>
  );
}

/** Boştaki para başka yerde (para piyasası ya da endeks fonu) tutulsaydı: aynı işlemlerle karşılaştırma. */
function IdleMoney({ r, s: ii, title, note }: { r: PaperResult; s: IdleSummary; title: string; note: string }) {
  const t = useTheme();
  const better = ii.return_pct > r.return_pct;
  return (
    <View style={[styles.idle, { borderTopColor: t.border }]}>
      <Text style={[styles.small, { color: t.text, fontWeight: '700' }]}>{title}</Text>
      <View style={[styles.stats, { marginTop: 6 }]}>
        <Stat label="Portföy" value={f.pct(ii.return_pct, 1)} sub={f.money(ii.equity, r.market)} color={ii.return_pct >= 0 ? t.up : t.down} />
        <Stat label="Yıllık" value={ii.cagr_pct != null ? `%${f.num(ii.cagr_pct, 1)}` : '—'}
          sub={r.cagr_pct != null ? `nakitte %${f.num(r.cagr_pct, 1)}` : undefined} color={better ? t.up : t.down} />
        <Stat label="En büyük düşüş" value={f.pct(ii.max_dd_pct, 1)} sub={`nakitte ${f.pct(r.max_dd_pct, 1)}`} color={t.down} />
      </View>
      <Text style={[styles.small, { color: t.muted, marginTop: 6 }]}>{note}</Text>
    </View>
  );
}

function Stat({ label, value, sub, color }: { label: string; value: string; sub?: string; color: string }) {
  const t = useTheme();
  return (
    <View style={{ flex: 1, gap: 2 }}>
      <Text style={[styles.tiny, { color: t.muted }]}>{label}</Text>
      <Text style={[styles.big, { color }]}>{value}</Text>
      {sub ? <Text style={[styles.tiny, { color: t.muted }]}>{sub}</Text> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  content: { padding: 16, paddingBottom: 40 },
  stats: { flexDirection: 'row', gap: 8 },
  big: { fontSize: 18, fontWeight: '800', fontVariant: ['tabular-nums'] },
  tiny: { fontSize: 11 },
  small: { fontSize: 12, lineHeight: 17 },
  idle: { marginTop: 10, paddingTop: 10, borderTopWidth: StyleSheet.hairlineWidth },
  row: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 8, borderTopWidth: StyleSheet.hairlineWidth },
  sym: { fontSize: 14, fontWeight: '700' },
  val: { fontSize: 14, fontWeight: '700', fontVariant: ['tabular-nums'] },
});
