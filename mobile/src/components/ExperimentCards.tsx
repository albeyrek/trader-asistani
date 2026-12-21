import { router } from 'expo-router';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { Card, Chip } from '@/components/ui';
import * as f from '@/lib/format';
import { useTheme } from '@/lib/theme';
import type { BistLongTerm, Market, ReversalList } from '@/lib/types';

/** Dönüş radarı: düşen yapı bozulup dipten dönen hisseler (CHoCH). Asıl öneri listesinden ayrı, deneysel. */
export function ReversalCard({ data, market }: { data: ReversalList | null | undefined; market: Market }) {
  const t = useTheme();
  if (!data) return null;
  return (
    <Card title="Dönüş radarı (deneysel)" right={<Chip label="Ayrı liste" fg={t.warn} bg={t.warnBg} />}>
      <Text style={[styles.small, { color: t.text }]}>
        Alçalan tepe ve diplerle düşen bir hissede kapanış son alçalan tepenin üstüne ilk kez çıkarsa (karakter değişimi, CHoCH) ve fiyat
        120 günlük dibe yakınsa listelenir: zirveyi beklemeden dipten dönüşü yakalama denemesi. Plan: stop dibin altında, hedef 3R.
      </Text>
      <Text style={[styles.small, { color: t.muted, marginTop: 4 }]}>
        2018’den beri testte tek başına ortalama {data.test.avg_r > 0 ? '+' : ''}{f.num(data.test.avg_r, 2)}R ({data.test.trades} işlem) çıktı
        ama sık olmadığı ve yıllık getirisi düşük kaldığı için asıl stratejiye eklenecek kadar güçlü bulunmadı; bu yüzden yalnızca radar.
        Küçük pozisyonla ve stopsuz girmeyin. Daha uzun liste için Filtreler ekranında “Dipten dönüş” filtresini kullanın.
      </Text>
      {data.items.length === 0 ? (
        <Text style={[styles.small, { color: t.text, marginTop: 8 }]}>
          Son 5 işlem gününde dipten dönüş sinyali veren {market === 'BIST' ? 'BIST' : 'ABD'} hissesi yok.
        </Text>
      ) : (
        data.items.map((x) => (
          <Pressable key={x.yf} onPress={() => router.push({ pathname: '/stock/[symbol]', params: { symbol: x.symbol, market } })}
            style={[styles.row, { borderTopColor: t.border }]}>
            <View style={{ flex: 1 }}>
              <Text style={[styles.sym, { color: t.text }]}>{x.symbol} <Text style={{ color: t.muted, fontWeight: '400' }}>· {f.date(x.signal_date)}</Text></Text>
              <Text style={[styles.small, { color: t.muted }]}>
                Giriş {f.price(x.entry_low, market)} – {f.price(x.entry_high, market)} · Stop {f.price(x.stop, market)} (−%{f.num(x.risk_pct, 1)}) · Hedef {f.price(x.target, market)}
              </Text>
            </View>
            <Chip label={x.status} fg={x.status === 'bölgede' ? t.up : t.muted} bg={x.status === 'bölgede' ? t.upBg : t.neutralBg} />
          </Pressable>
        ))
      )}
    </Card>
  );
}

/** BIST uzun vade: 52 hafta zirvesine en yakın hisseler (deneysel, ileriye dönük test ediliyor). */
export function LongTermCard({ data }: { data: BistLongTerm | null | undefined }) {
  const t = useTheme();
  if (!data) return null;
  const fwd = data.forward;
  return (
    <Card title="Uzun vade, BIST (deneysel)" right={<Chip label="Kanıt yetersiz" fg={t.warn} bg={t.warnBg} />}>
      <Text style={[styles.small, { color: t.text }]}>
        Kanıtlanmış uzun vade yaklaşım hâlâ <Text style={{ fontWeight: '700' }}>endeks fonu (XU100 / BIST 30)</Text>. Aylık momentum 2018’den beri
        endeksin gerisinde kaldı. Bir istisna denendi: her ay 52 hafta zirvesine en yakın 20 hisse (endeks 200 günlük ortalamanın üstündeyken).
      </Text>
      <Text style={[styles.small, { color: t.muted, marginTop: 4 }]}>
        Testte yıllık %36,7 (XU100 %28,4) ama en büyük düşüş %−38 (endeks %−25,5) ve işlem maliyeti 2 katına çıkınca üstünlük kayboldu; sıkı şartı
        geçmedi. Bu yüzden {f.date(fwd?.start ?? data.date)}’den beri canlı test ediliyor
        {fwd ? `: ${f.pct(fwd.return_pct, 1)} (XU100 ${f.pct(fwd.index_return_pct, 1)})` : ''}. Güven verene kadar sadece izleyin.
      </Text>
      {!data.in_market ? (
        <Text style={[styles.small, { color: t.text, marginTop: 8 }]}>
          XU100 ({f.num(data.index_close, 0)}) 200 günlük ortalamanın ({f.num(data.index_ma200, 0)}) altında: strateji şu an nakitte, liste yok.
        </Text>
      ) : (
        <View style={styles.chips}>
          {data.holdings.map((h) => (
            <Pressable key={h.symbol} onPress={() => router.push({ pathname: '/stock/[symbol]', params: { symbol: h.symbol, market: 'BIST' } })}
              style={[styles.chip, { borderColor: t.border }]}>
              <Text style={{ color: t.text, fontSize: 12, fontWeight: '600' }}>{h.symbol}</Text>
              <Text style={{ color: t.muted, fontSize: 10 }}>{f.pct(h.to_high_pct, 1)}</Text>
            </Pressable>
          ))}
        </View>
      )}
    </Card>
  );
}

const styles = StyleSheet.create({
  small: { fontSize: 12, lineHeight: 17 },
  sym: { fontSize: 14, fontWeight: '700' },
  row: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingVertical: 8, borderTopWidth: StyleSheet.hairlineWidth, marginTop: 4 },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginTop: 8 },
  chip: { borderWidth: 1, borderRadius: 999, paddingHorizontal: 10, paddingVertical: 4, alignItems: 'center' },
});
