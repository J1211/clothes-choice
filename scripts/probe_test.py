import os, re, json
from datetime import datetime, timezone, timedelta
from bs4 import BeautifulSoup
from curl_cffi import requests as cffi_requests

NOW_STR = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M:%S (UTC+8)")

def clean_md(t):
    s = re.sub(r"<[^>]*>", " ", str(t)).replace("|", "/").replace("\n", " ")
    return re.sub(r"\s+", " ", s).strip()[:220]

def check_zara_detail():
    u = "https://www.zara.cn/cn/zh/100-%E5%B1%B1%E7%BE%8A%E7%BB%92%E5%BC%80%E8%A1%AB-aaron-levine-x-zara-p02893385.html?ajax=true"
    r = cffi_requests.get(u, impersonate="chrome", timeout=20)
    j = r.json()
    p = j.get("product", {})
    c0 = (p.get("detail", {}).get("colors") or [{}])[0]
    xm = c0.get("xmedia", [])
    xm0 = {k: xm[0].get(k) for k in ("kind", "url", "path", "name", "timestamp") if k in xm[0]} if xm else {}
    return f"HTTP {r.status_code} | c0_keys={list(c0.keys())[:10]} | xmedia_len={len(xm)} | xm0={xm0} | comp={c0.get('composition', [])[:2]}"

def check_md_detail():
    u = "https://www.massimodutti.cn/itxrest/3/catalog/store/35009478/30359526/category/2291092/product?languageId=-7&appId=1&showProducts=true"
    j = cffi_requests.get(u, impersonate="chrome", timeout=20).json()
    p0 = list(j["products"].values())[0]
    b0 = (p0.get("bundleProductSummaries") or [{}])[0]
    detail = b0.get("detail") or p0.get("detail") or {}
    c0 = (detail.get("colors") or [{}])[0]
    return f"c0_all_keys={list(c0.keys())} | image={c0.get('image')} | sizes0={c0.get('sizes',[{}])[0]} | xmedia_keys={list(detail.get('xmedia',[{}])[0].keys()) if detail.get('xmedia') else None}"

def check_cos_state():
    r = cffi_requests.get("https://www.cos.com/en-hk/men/view-all.html", impersonate="chrome", timeout=25)
    soup = BeautifulSoup(r.text, "html.parser")
    sc = soup.find("script", id="official-site-state")
    if not sc or not sc.string:
        return "未找到 official-site-state"
    state = json.loads(sc.string)
    top = list(state.keys())
    # 搜索任何包含商品数组或商品价格的节点
    samples = []
    def walk(node, path="root"):
        if len(samples) >= 3:
            return
        if isinstance(node, dict):
            ks = list(node.keys())
            if any(k in ks for k in ("swatches", "productName", "articleCode", "galleryImages", "regularPrice", "whitePrice", "variants", "sellingPrice")):
                samples.append((path, ks[:14], {k: str(node[k])[:40] for k in ks[:4]}))
                return
            for k, v in node.items():
                walk(v, f"{path}.{k}")
        elif isinstance(node, list):
            for idx, el in enumerate(node[:3]):
                walk(el, f"{path}[{idx}]")
    walk(state)
    return f"top={top[:12]} | 命中商品结构={samples}"

def main():
    rows = [
        ("Zara 详情页图片与成分", check_zara_detail()),
        ("MD 图片与价格全字段", check_md_detail()),
        ("COS state 内部商品键名", check_cos_state()),
    ]
    md = "\n".join([f"## 📌 最终键名对齐 ({NOW_STR})", "", "| 项目 | 结果 |", "| :--- | :--- |"] + [f"| {k} | {clean_md(v)} |" for k, v in rows])
    print(md, flush=True)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.getenv("GITHUB_STEP_SUMMARY"), "a", encoding="utf-8") as f:
            f.write(md + "\n")

if __name__ == "__main__":
    main()
