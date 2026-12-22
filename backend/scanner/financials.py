"""BIST bilanço ve gelir tablosu (İş Yatırım "MaliTablo", ücretsiz; hesap ya da anahtar gerektirmez) ve geleceği görmeyen
özellikler.

python -m scanner.financials THYAO GARAN     (deneme: indirir, özellik tablosunu yazar)

Nokta-zamanlı kural: bir dönemin rakamı, o dönemin finansal raporu KAP'ta yayınlandığı günden SONRAKİ günden itibaren
kullanılır. KAP'ta bulunamazsa güvenli gecikme: ara dönem + 75 gün, yıl sonu + 105 gün.
Gelir tablosu yılbaşından birikimlidir; son 12 ay = birikimli(dönem) + önceki yılın tamamı − önceki yılın aynı dönemi.
Sınırlar: kaynak sonradan düzeltilmiş rakamı gösterebilir; 2023'ten itibaren enflasyon muhasebesi nedeniyle büyüme
oranları nominaldir (aynı günün adayları birbiriyle kıyaslandığı için ortak enflasyon büyük ölçüde birbirini götürür).
"""
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import numpy as np
import pandas as pd
import requests

from .config import DATA_DIR, HTTP_HEADERS

URL = "https://www.isyatirim.com.tr/_layouts/15/IsYatirim.Website/Common/Data.aspx/MaliTablo"
FILE = DATA_DIR / "financials.parquet"
START_YEAR = 2015
CODES = {  # XI_29: sanayi/hizmet şirketleri, UFRS: bankalar (satış ve faaliyet kârı tanımsız)
    "XI_29": {"revenue": "3C", "op_profit": "3DF", "net": "3Z", "equity": "2N", "assets": "1BL", "capital": "2OA"},
    "UFRS": {"net": "3Z", "equity": "2O", "assets": "1Z", "capital": "2OA"},
}
FIELDS = ["revenue", "op_profit", "net", "equity", "assets", "capital"]
COLUMNS = ["symbol", "group", "year", "period"] + FIELDS
QUALITY = ["fin_roe", "fin_margin", "fin_sales_g", "fin_profit_g", "fin_debt", "fin_age"]
VALUE = ["fin_ey", "fin_bp"]
LAG_DAYS = {3: 75, 6: 75, 9: 75, 12: 105}
MAX_AGE = 270  # gün: bundan eski rapor bilgi sayılmaz


_local = threading.local()


# ------------------------------------------------------------------ indirme

def periods(start_year: int = START_YEAR, today: date | None = None) -> list[tuple[int, int]]:
    """Bitmiş çeyrekler, yeniden eskiye."""
    today = today or date.today()
    out = [(y, p) for y in range(today.year, start_year - 1, -1) for p in (12, 9, 6, 3)]
    return [(y, p) for y, p in out if pd.Timestamp(y, p, 1) + pd.offsets.MonthEnd(0) < pd.Timestamp(today)]


def parse(values: list[dict], chunk: list[tuple[int, int]], symbol: str, group: str) -> list[dict]:
    """Servisin cevabı (kalem başına value1..value4) -> dönem başına satır. Toplam varlığı olmayan dönem atlanır."""
    by_code = {v.get("itemCode"): v for v in values}
    rows = []
    for i, (year, period) in enumerate(chunk, start=1):
        row = {"symbol": symbol, "group": group, "year": year, "period": period}
        for field in FIELDS:
            raw = (by_code.get(CODES[group].get(field)) or {}).get(f"value{i}")
            try:
                row[field] = float(raw)
            except (TypeError, ValueError):
                row[field] = np.nan
        if row["assets"] > 0:
            rows.append(row)
    return rows


def _get(session: requests.Session, symbol: str, group: str, chunk: list[tuple[int, int]]) -> list[dict]:
    q = {"companyCode": symbol, "exchange": "TRY", "financialGroup": group}
    for i, (year, period) in enumerate(chunk, start=1):
        q[f"year{i}"], q[f"period{i}"] = year, period
    for wait in (3, 15, None):
        try:
            r = session.get(URL, params=q, headers=HTTP_HEADERS, timeout=30)
            r.raise_for_status()
            return r.json().get("value") or []
        except (requests.RequestException, ValueError):
            if wait is None:
                raise
            time.sleep(wait)
    return []


def _session() -> requests.Session:
    """İş parçacığı başına tek açık bağlantı: her hissede yeniden bağlanmak ~10 sn bekletiyor, açık bağlantıda istek <0,1 sn."""
    if not hasattr(_local, "session"):
        _local.session = requests.Session()
    return _local.session


def fetch_symbol(symbol: str, pause: float = 0.2) -> list[dict]:
    all_periods = periods()
    chunks = [all_periods[i:i + 4] for i in range(0, len(all_periods), 4)]
    chunks = [c + c[-1:] * (4 - len(c)) for c in chunks]  # servis dört dönem ister
    rows, group = [], None
    for n, chunk in enumerate(chunks):
        for g in ([group] if group else list(CODES)):  # tablo türü ilk dolu cevapta belli olur
            got = parse(_get(_session(), symbol, g, chunk), chunk, symbol, g)
            time.sleep(pause)
            if got:
                group, rows = g, rows + got
                break
        if group is None and n >= 1:  # son iki yılda hiçbir türde tablo yok
            return []
    return list({(r["year"], r["period"]): r for r in rows}.values())


def fetch(symbols: list[str], threads: int = 2, save_every: int = 25) -> pd.DataFrame:
    """Eksik hisseleri indirir; dosyada olanlar yeniden sorulmaz. Ara kayıtla kaldığı yerden sürer."""
    have = pd.read_parquet(FILE) if FILE.exists() else pd.DataFrame(columns=COLUMNS)
    todo = [s for s in symbols if s not in set(have["symbol"])]
    rows, failed, t0 = [], 0, time.time()

    def one(symbol: str):
        try:
            return fetch_symbol(symbol)
        except (requests.RequestException, ValueError):
            return None

    def save() -> None:
        nonlocal have, rows
        if rows:
            have = pd.concat([have, pd.DataFrame(rows, columns=COLUMNS)], ignore_index=True) if len(have) else \
                pd.DataFrame(rows, columns=COLUMNS)
            FILE.parent.mkdir(parents=True, exist_ok=True)
            have.to_parquet(FILE, index=False)
            rows = []

    with ThreadPoolExecutor(threads) as pool:
        for n, got in enumerate(pool.map(one, todo), start=1):
            failed += got is None
            rows += got or []
            if n % save_every == 0:
                save()
                print(f"  bilanço: {n}/{len(todo)} hisse ({failed} hata, {time.time() - t0:.0f} sn)", flush=True)
            if failed >= 20 and failed > n * 0.5:
                save()
                raise RuntimeError(f"İş Yatırım yanıt vermiyor: {failed}/{n} hisse alınamadı")
    save()
    print(f"  bilanço: {len(todo)} hisse soruldu, {failed} alınamadı", flush=True)
    return have[have["symbol"].isin(symbols)].reset_index(drop=True)


# ------------------------------------------------------------------ özellikler

def publication_dates(table: pd.DataFrame, kap: pd.DataFrame | None) -> pd.DataFrame:
    """Her (hisse, dönem) için `published` günü ve kaynağı (kap | gecikme)."""
    out = table.copy()
    out["period_end"] = pd.to_datetime(dict(year=out["year"], month=out["period"], day=1)) + pd.offsets.MonthEnd(0)
    reports: dict[str, np.ndarray] = {}
    if kap is not None and len(kap):
        k = kap[kap["subject"].astype(str).str.startswith("Finansal Rapor")]
        days = pd.to_datetime(k["published"]).dt.normalize()
        reports = {s: np.sort(g.to_numpy()) for s, g in days.groupby(k["symbol"])}
    published, source = [], []
    for r in out.itertuples():
        days = reports.get(r.symbol)
        first = None
        if days is not None:
            i = np.searchsorted(days, np.datetime64(r.period_end), side="right")
            if i < len(days) and (pd.Timestamp(days[i]) - r.period_end).days <= 150:
                first = pd.Timestamp(days[i])
        published.append(first if first is not None else r.period_end + pd.Timedelta(days=LAG_DAYS[r.period]))
        source.append("kap" if first is not None else "gecikme")
    out["published"], out["pub_source"] = published, source
    return out


def _ratio(a: pd.Series, b: pd.Series, low: float, high: float) -> pd.Series:
    return (a / b.where(b > 0)).clip(low, high)


def feature_table(raw: pd.DataFrame, kap: pd.DataFrame | None) -> pd.DataFrame:
    """Ham dönem satırları -> son 12 ay değerleri, oranlar ve yayın günü."""
    t = raw.copy()
    for c in FIELDS:
        t[c] = pd.to_numeric(t[c], errors="coerce")
    key = t.set_index(["symbol", "year", "period"])

    def lookup(col: str, years_back: int, period: pd.Series | int) -> np.ndarray:
        p = t["period"] if period is None else period
        idx = pd.MultiIndex.from_arrays([t["symbol"], t["year"] - years_back, p if isinstance(p, pd.Series) else [p] * len(t)])
        return key[col].reindex(idx).to_numpy()

    for c in ("revenue", "op_profit", "net"):  # son 12 ay ve bir yıl önceki son 12 ay
        t[f"ttm_{c}"] = np.where(t["period"] == 12, t[c], t[c] + lookup(c, 1, 12) - lookup(c, 1, t["period"]))
    prev = t.set_index(["symbol", "year", "period"])
    before = pd.MultiIndex.from_arrays([t["symbol"], t["year"] - 1, t["period"]])
    for c in ("revenue", "net"):
        t[f"prev_{c}"] = prev[f"ttm_{c}"].reindex(before).to_numpy()
    t["fin_roe"] = _ratio(t["ttm_net"], t["equity"], -1.0, 1.5)
    t["fin_margin"] = _ratio(t["ttm_op_profit"], t["ttm_revenue"], -1.0, 1.0)
    t["fin_sales_g"] = (_ratio(t["ttm_revenue"], t["prev_revenue"], 0.0, 6.0) - 1)
    t["fin_profit_g"] = _ratio(t["ttm_net"] - t["prev_net"], t["equity"].abs(), -1.0, 1.0)
    t["fin_debt"] = (1 - _ratio(t["equity"], t["assets"], -1.0, 1.0))
    return publication_dates(t, kap)


def attach(d: pd.DataFrame, table: pd.DataFrame) -> pd.DataFrame:
    """Örneklere (yf_symbol, date, close) o gün bilinen son raporun özelliklerini ekler (yayın günü < sinyal günü)."""
    cols = QUALITY + VALUE
    if not len(table):
        return d.assign(**{c: np.nan for c in cols})
    right = table.sort_values(["published", "period_end"]).copy()
    right["yf_symbol"] = right["symbol"] + ".IS"
    # aynı gün birden çok dönem yayınlandıysa en yeni dönem; sonradan yayınlanan eski dönem yeniyi ezmesin
    right = right[right["period_end"] >= right.groupby("yf_symbol")["period_end"].cummax()]
    right = right.drop_duplicates(["yf_symbol", "published"], keep="last")
    keep = ["yf_symbol", "published", "fin_roe", "fin_margin", "fin_sales_g", "fin_profit_g", "fin_debt", "ttm_net", "equity"]
    left = d.assign(_row=np.arange(len(d)), _date=pd.to_datetime(d["date"]).astype("datetime64[ns]")).sort_values("_date")
    right = right[keep].assign(published=right["published"].astype("datetime64[ns]")).sort_values("published")
    m = pd.merge_asof(left, right, left_on="_date", right_on="published", by="yf_symbol", allow_exact_matches=False)
    m["fin_age"] = (m["_date"] - m["published"]).dt.days
    # pay sayısı: bugünkü ödenmiş sermaye (fiyatlar bedelsiz bölünmelere göre düzeltilmiş olduğu için aynı tabanda)
    capital = table.sort_values("period_end").dropna(subset=["capital"]).groupby("symbol")["capital"].last()
    mcap = m["close"] * m["yf_symbol"].str.removesuffix(".IS").map(capital)
    m["fin_ey"] = _ratio(m["ttm_net"], mcap, -1.0, 1.0)
    m["fin_bp"] = _ratio(m["equity"], mcap, -1.0, 5.0)
    m.loc[m["fin_age"] > MAX_AGE, cols] = np.nan
    return m.sort_values("_row").drop(columns=["_row", "_date", "published", "ttm_net", "equity"]).reset_index(drop=True)


if __name__ == "__main__":
    raw = fetch(sys.argv[1:])
    print(feature_table(raw, None).sort_values(["symbol", "period_end"]).tail(12)[
        ["symbol", "year", "period", "fin_roe", "fin_margin", "fin_sales_g", "fin_profit_g", "fin_debt", "published"]].to_string())
