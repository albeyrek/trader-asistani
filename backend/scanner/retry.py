"""Kısa süreli bağlantı kopmalarında yeniden deneme."""
import time


def retry(fn, tries: int = 3, wait: float = 3.0):
    """fn() hata verirse artan beklemeyle yeniden dener; son denemenin hatasını yükseltir."""
    for i in range(tries):
        try:
            return fn()
        except Exception as exc:
            if i == tries - 1:
                raise
            print(f"  yeniden deneniyor ({i + 1}/{tries - 1}): {str(exc)[:120]}", flush=True)
            time.sleep(wait * (i + 1))
