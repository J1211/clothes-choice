import os
import re
import json
from datetime import datetime, timezone, timedelta

from bs4 import BeautifulSoup
from curl_cffi import requests as cffi_requests

UTC8 = timezone(timedelta(hours=8))
NOW_STR = datetime.now(UTC8).strftime("%Y-%m-%d %H:%M:%S (UTC+8)")


def clean_md(text: str) -> str:
    s = re.sub(r"<[^>]*>", " ", str(text))
    s = s.replace("<", "&lt;").replace(">", "&gt;")
    s = s.replace("|", "/").replace("\n", " ").replace("\r", " ")
    return re.sub(r"\s+", " ", s).strip()[:190]


def test_zara_item():
    try:
        r = cffi_requests.get("https://www.zara.cn/cn/zh/man-gifts-knitwear-l16971.html?ajax=true", impersonate="chrome", timeout=20)
        j = r.json()
        pg = j.get("productGroups", [])
        comps = []
        for g in pg:
            for el in g.get("elements", []):
                if el.get("commercialComponents"):
                    comps.extend(el["commercialComponents"])
                elif el.get("name") and el.get("price"):
                    comps.append(el)
        if not comps:
            return f"无commercialComponents | g0_keys={list(pg[0].keys()) if pg else 'empty'}"
        c0 = comps[0]
        return f"总数={len(comps)} | name={c0.get('name')} | price={c0.get('price')} | xmedia={len(c0.get('xmedia', []))} | seo={c0.get('seo')}"
    except Exception as e:
        return f"ERR: {e}"


def test_md_item():
    try:
        u = "https://www.massimodutti.cn/itxrest/3/catalog/store/35009478/30359526/category/2291092/product?languageId=-7&appId=1&showProducts=true"
        r = cffi_requests.get(u, impersonate="chrome", timeout=20)
        j = r.json()
        prods = j.get("products", {})
        plist = list(prods.values()) if isinstance(prods, dict) else (prods or [])
        if not plist:
            return f"products为空 | keys={list(j.keys())} | productIds={len(j.get('productIds', []))}"
        p0 = plist[0]
        b = (p0.get("bundleProductSummaries") or [{}])[0]
        detail = b.get("detail") or p0.get("detail") or {}
        colors = detail.get("colors", [])
        c0 = colors[0] if colors else {}
        return f"类型={type(prods).__name__}, 数={len(plist)} | name={p0.get('name')} | detail_keys={list(detail.keys())[:6]} | c0_keys={list(c0.keys())[:8]} | sizes0={c0.get('sizes', [{}])[0] if c0.get('sizes') else None}"
    except Exception as e:
        return f"ERR: {e}"


def test_cos_detail(url: str):
    try:
        r = cffi_requests.get(url, impersonate="chrome", timeout=20)
        soup = BeautifulSoup(r.text, "html.parser")
        title = soup.title.get_text(strip=True) if soup.title else "无title"
        scripts = [s.get("id") for s in soup.find_all("script") if s.get("id")]
        has_next_f = "__next_f" in r.text
        has_akamai = any(k in r.text.lower() for k in ("akamai", "access denied", "enable javascript", "challenge", "_bm"))
        # 看正文是否有价格数字
        hk_prices = re.findall(r"(?:HK\$|\$)\s*\d[\d,]*", r.text)[:5]
        return f"HTTP {r.status_code} | len={len(r.text)} | title={title} | scripts={scripts[:6]} | next_f={has_next_f} | anti_bot={has_akamai} | prices={hk_prices} | head={r.text[:120]}"
    except Exception as e:
        return f"ERR: {e}"


def main():
    rows = [
        ("Zara ?ajax=true 样本", test_zara_item()),
        ("MD products.values() 样本", test_md_item()),
        ("COS HK 页面诊断", test_cos_detail("https://www.cos.com/en-hk/men/view-all.html")),
        ("COS US 页面诊断", test_cos_detail("https://www.cos.com/en-us/men/view-all.html")),
    ]
    lines = [
        f"## 🧪 Zara/MD/COS 最终字段确认 ({NOW_STR})",
        "",
        "| 检查项 | 详情 |",
        "| :--- | :--- |",
    ]
    for k, v in rows:
        lines.append(f"| {clean_md(k)} | {clean_md(v)} |")
    md = "\n".join(lines)
    print(md, flush=True)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.getenv("GITHUB_STEP_SUMMARY"), "a", encoding="utf-8") as f:
            f.write(md + "\n")


if __name__ == "__main__":
    main()
