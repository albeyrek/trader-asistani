"""ABD yönetici alımları: SEC Form 4 verisinden yönetim kurulu üyesi ve yöneticilerin borsadan kendi parasıyla yaptığı alımlar.

python -m scanner.insiders 2017 2026        (data/sec/*.zip indirir, data/sec_insiders.parquet yazar)

Kaynak: SEC "Insider Transactions Data Sets" (üç aylık, ücretsiz, kamu malı). SEC otomatik istekte bir iletişim adresi ister: SEC_CONTACT ortam
değişkeninden okunur, koda ya da depoya yazılmaz, yalnızca sec.gov'a gönderilir; yoksa hiçbir istek atılmaz.
Alım sayılan: Form 4 (düzeltme değil), işlem kodu P (piyasadan alım), fiyatı ve adedi sıfırdan büyük, takas (swap) değil, bildiren kişi yönetici ya da
yönetim kurulu üyesi. Yalnızca büyük ortak (%10) olanlar, hisse ödülleri ve opsiyon kullanımı sayılmaz.
"filed" bildirimin SEC'e verildiği gündür: bilgi piyasada ancak o zaman vardır (işlem tarihi değil).
"""
import io
import os
import sys
import time
import zipfile
from datetime import date, timedelta

import pandas as pd
import requests

from .config import DATA_DIR

# SEC 2026'nın 2. çeyreğinden itibaren dosyaları başka klasöre koyuyor; ikisine de bakılır
URLS = [f"https://www.sec.gov/files/{d}/data/insider-transactions-data-sets/{{y}}q{{q}}_form345.zip" for d in ("structureddata", "datastandardsinnovation")]
ZIP_DIR, OUT_FILE = DATA_DIR / "sec", DATA_DIR / "sec_insiders.parquet"
PAUSE_SEC = 1.0  # SEC saniyede en çok 10 istek ister; burada saniyede en çok 1
TABLES = {
    "SUBMISSION.tsv": ["ACCESSION_NUMBER", "FILING_DATE", "DOCUMENT_TYPE", "ISSUERTRADINGSYMBOL"],
    "REPORTINGOWNER.tsv": ["ACCESSION_NUMBER", "RPTOWNERCIK", "RPTOWNER_RELATIONSHIP"],
    "NONDERIV_TRANS.tsv": ["ACCESSION_NUMBER", "TRANS_DATE", "TRANS_CODE", "EQUITY_SWAP_INVOLVED", "TRANS_SHARES", "TRANS_PRICEPERSHARE",
                           "TRANS_ACQUIRED_DISP_CD"],
}


def contact() -> str:
    """İletişim adresi: ortam değişkeni; Windows'ta yeni eklenmişse kullanıcı ayarlarından (açık programlar yenisini görmez)."""
    v = os.environ.get("SEC_CONTACT", "")
    if not v and sys.platform == "win32":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
                v = winreg.QueryValueEx(k, "SEC_CONTACT")[0]
        except OSError:
            pass
    if "@" not in v:
        raise SystemExit("SEC_CONTACT tanımlı değil: SEC iletişim adresi olmadan istek atılmaz")
    return v.strip()


def download(y: int, q: int, headers: dict) -> bytes | None:
    f = ZIP_DIR / f"{y}q{q}.zip"
    if f.exists():
        return f.read_bytes()
    for url in URLS:
        r = requests.get(url.format(y=y, q=q), headers=headers, timeout=120)
        time.sleep(PAUSE_SEC)
        if r.status_code == 404:
            continue
        r.raise_for_status()
        ZIP_DIR.mkdir(parents=True, exist_ok=True)
        f.write_bytes(r.content)
        return r.content
    return None  # henüz yayınlanmamış dönem


def yf_symbol(s: str) -> str:
    """'NYSE: BRK.B' -> 'BRK-B'"""
    return s.upper().split(":")[-1].strip().replace(".", "-").replace("/", "-").replace(" ", "-")


def parse(raw: bytes) -> pd.DataFrame:
    """Bir dönemin alımları: filed, yf, owner, value. Beklenen sütun yoksa hata verir (yanlış veriyle sessizce devam etmez)."""
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        t = {n: pd.read_csv(z.open(n), sep="\t", dtype=str, usecols=c, quoting=3, on_bad_lines="skip") for n, c in TABLES.items()}
    sub, own, tr = t.values()
    tr = tr[(tr["TRANS_CODE"] == "P") & (tr["TRANS_ACQUIRED_DISP_CD"] == "A") & ~tr["EQUITY_SWAP_INVOLVED"].fillna("0").str.lower().isin(["1", "true"])]
    value = pd.to_numeric(tr["TRANS_SHARES"], errors="coerce") * pd.to_numeric(tr["TRANS_PRICEPERSHARE"], errors="coerce")
    tr = tr.assign(value=value)[value > 0].groupby("ACCESSION_NUMBER", as_index=False)["value"].sum()
    rel = own["RPTOWNER_RELATIONSHIP"].fillna("").str.lower()
    # Ortak bildirimde tutar bir kez sayılır: ilk yönetici / üye
    own = own[rel.str.contains("officer|director")].drop_duplicates("ACCESSION_NUMBER")
    sub = sub[(sub["DOCUMENT_TYPE"] == "4") & sub["ISSUERTRADINGSYMBOL"].notna()]
    m = tr.merge(own, on="ACCESSION_NUMBER").merge(sub, on="ACCESSION_NUMBER")
    out = pd.DataFrame({"filed": pd.to_datetime(m["FILING_DATE"], format="%d-%b-%Y"), "yf": m["ISSUERTRADINGSYMBOL"].map(yf_symbol),
                        "owner": m["RPTOWNERCIK"].astype(str), "value": m["value"].astype(float)})
    return out[~out["yf"].isin(["", "NONE", "N-A", "NA"])].reset_index(drop=True)


def bought(buys: pd.DataFrame, asked: pd.DataFrame, days: int) -> pd.DataFrame:
    """asked: yf_symbol, date. O günden ÖNCEKİ `days` takvim gününde bildirilen alımların tutarı ve farklı alıcı sayısı
    (aynı gün bildirilen sayılmaz: çoğu kapanıştan sonra gelir)."""
    by = {s: g.sort_values("filed") for s, g in buys.groupby("yf")}
    rows = []
    for s, d in zip(asked["yf_symbol"], asked["date"]):
        g = by.get(s)
        g = g[(g["filed"] < d) & (g["filed"] >= d - pd.Timedelta(days=days))] if g is not None else None
        rows.append((float(g["value"].sum()), int(g["owner"].nunique())) if g is not None and len(g) else (0.0, 0))
    return pd.DataFrame(rows, columns=["value", "owners"], index=asked.index)


def main() -> None:
    y0, y1 = (int(a) for a in sys.argv[1:3]) if len(sys.argv) > 2 else (2017, date.today().year)
    headers = {"User-Agent": f"Trader Asistani arastirma {contact()}"}
    parts = []
    for y in range(y0, y1 + 1):
        for q in range(1, 5):
            raw = download(y, q, headers)
            if raw is None:
                if date(y, 3 * q, 28) < date.today() - timedelta(days=60):  # çoktan yayınlanmış olmalıydı: eksik veriyle devam etme
                    raise SystemExit(f"{y}q{q} bulunamadı: SEC klasörü yine değişmiş olabilir")
                print(f"{y}q{q}: yayınlanmamış")
                continue
            parts.append(parse(raw))
            print(f"{y}q{q}: {len(parts[-1]):,} alım bildirimi", flush=True)
    df = pd.concat(parts, ignore_index=True).sort_values("filed")
    df.to_parquet(OUT_FILE, index=False)
    print(f"{len(df):,} bildirim, {df['yf'].nunique():,} hisse, {df['filed'].min().date()} – {df['filed'].max().date()}")


if __name__ == "__main__":
    main()
