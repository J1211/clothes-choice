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
    return re.sub(r"\s+", " ", s).strip()[:180]


def probe_zara():
    rows = []
    try:
        # 1. 检测 Zara CN 首页实际 storeId
        hr = cffi_requests.get("https://www.zara.cn/cn/zh/", impersonate="chrome", timeout=20)
        m_store = re.search(r'"storeId"\s*:\s*(\d+)', hr.text) or re.search(r"storeId['\":\s]+(\d+)", hr.text)
        real_store = m_store.group(1) if m_store else "未匹配(沿用11716)"
        rows.append(("Zara 首页 storeId", f"HTTP {hr.status_code} | storeId={real_store}"))

        # 2. 抓取男士子类目
        cr = cffi_requests.get("https://www.zara.cn/cn/zh/categories?ajax=true", impersonate="chrome", timeout=20)
        cats = cr.json().get("categories", [])
        men = [c for c in cats if "男士" in str(c.get("name", ""))]
        if not men:
            rows.append(("Zara 男士类目", f"未找到男士，顶层={[c.get('name') for c in cats]}"))
            return rows

        # 找一个实际叶子子类目（外套/夹克/衬衫等）
        target = None
        def walk(nodes):
            nonlocal target
            for n in nodes:
                subs = n.get("subcategories", [])
                if subs:
                    walk(subs)
                elif not target and any(k in str(n.get("name", "")) for k in ("外套", "夹克", "衬衫", "针织", "毛衣", "裤")):
                    target = n
        walk(men[0].get("subcategories", []))

        if not target:
            rows.append(("Zara 叶子分类", f"未匹配到，男士一级={[c.get('name') for c in men[0].get('subcategories', [])[:10]]}"))
            return rows

        cid = target.get("id")
        rcid = target.get("redirectCategoryId")
        seo = target.get("seo", {})
        rows.append(("Zara 测试目标分类", f"name={target.get('name')} | id={cid} | redirect={rcid} | seo_kw={seo.get('keyword')} | seo_id={seo.get('seoCategoryId')}"))

        # 3. 对比测试两条 Zara 商品接口
        use_store = real_store if real_store.isdigit() else "11716"
        use_cid = rcid or cid
        u1 = f"https://www.zara.cn/itxrest/2/catalog/store/{use_store}/category/{use_cid}/products?locale=zh_CN"
        r1 = cffi_requests.get(u1, impersonate="chrome", timeout=20)
        info1 = f"HTTP {r1.status_code}"
        if r1.status_code == 200:
            j1 = r1.json()
            pg = j1.get("productGroups", [])
            info1 += f" | keys={list(j1.keys())} | productGroups={len(pg)}"
            if pg:
                els = pg[0].get("elements", [])
                info1 += f" | el0_keys={list(els[0].keys()) if els else 'empty'}"
        else:
            info1 += f" | {r1.text[:100]}"
        rows.append(("Zara 接口A (itxrest)", info1))

        if seo.get("keyword") and seo.get("seoCategoryId"):
            u2 = f"https://www.zara.cn/cn/zh/{seo['keyword']}-l{seo['seoCategoryId']}.html?ajax=true"
            r2 = cffi_requests.get(u2, impersonate="chrome", timeout=20)
            info2 = f"HTTP {r2.status_code}"
            if r2.status_code == 200:
                j2 = r2.json()
                pg2 = j2.get("productGroups", [])
                info2 += f" | keys={list(j2.keys())[:6]} | productGroups={len(pg2)}"
            rows.append(("Zara 接口B (?ajax=true)", info2))
    except Exception as e:
        rows.append(("Zara 异常", str(e)))
    return rows


def probe_massimo_dutti():
    rows = []
    try:
        hr = cffi_requests.get("https://www.massimodutti.cn/cn/", impersonate="chrome", timeout=20)
        m_store = re.search(r"storeId['\":\s]+(\d{6,})", hr.text)
        m_cat = re.search(r"catalogId['\":\s]+(\d{6,})", hr.text)
        store_id = m_store.group(1) if m_store else "35009478"
        cat_id = m_cat.group(1) if m_cat else "30359526"

        cr = cffi_requests.get(
            f"https://www.massimodutti.cn/itxrest/2/catalog/store/{store_id}/{cat_id}/category?languageId=-7&typeCatalog=1&appId=1",
            impersonate="chrome", timeout=20,
        )
        cats = cr.json().get("categories", [])
        top_names = [(c.get("id"), c.get("name"), len(c.get("subcategories", []))) for c in cats[:10]]
        rows.append(("MD 顶层类目", f"HTTP {cr.status_code} | top={top_names}"))

        # 找男装叶子分类
        target = None
        def walk(nodes):
            nonlocal target
            for n in nodes:
                subs = n.get("subcategories", [])
                if subs:
                    walk(subs)
                elif not target and any(k in str(n.get("name", "")) for k in ("外套", "大衣", "夹克", "针织", "毛衣", "衬衫", "裤")):
                    target = n
        for c in cats:
            if any(k in str(c.get("name", "")).upper() for k in ("男", "MEN", "MAN")):
                walk(c.get("subcategories", []))
                break

        if not target:
            rows.append(("MD 男装子类目", "未匹配到男装叶子分类"))
            return rows

        cid = target.get("id")
        rows.append(("MD 测试目标分类", f"name={target.get('name')} | id={cid}"))

        # 重点测试带 showProducts=true 的效果
        u = f"https://www.massimodutti.cn/itxrest/3/catalog/store/{store_id}/{cat_id}/category/{cid}/product?languageId=-7&appId=1&showProducts=true"
        pr = cffi_requests.get(u, impersonate="chrome", timeout=20)
        if pr.status_code == 200:
            pj = pr.json()
            prods = pj.get("products", [])
            sample_info = f"keys={list(pj.keys())} | products={len(prods)} | productIds={len(pj.get('productIds', []))}"
            if prods:
                p0 = prods[0]
                sample_info += f" | p0_keys={list(p0.keys())[:10]} | name={p0.get('name')}"
            rows.append(("MD 商品API (+showProducts)", sample_info))
        else:
            rows.append(("MD 商品API (+showProducts)", f"HTTP {pr.status_code} | {pr.text[:100]}"))
    except Exception as e:
        rows.append(("MD 异常", str(e)))
    return rows


def probe_cos_hk():
    rows = []
    try:
        r = cffi_requests.get("https://www.cos.com/en-hk/men/view-all.html", impersonate="chrome", timeout=25)
        soup = BeautifulSoup(r.text, "html.parser")
        script = soup.find("script", id="official-site-state")
        if not script or not script.string:
            rows.append(("COS state脚本", f"HTTP {r.status_code} | 未找到 official-site-state"))
        else:
            state = json.loads(script.string)
            rows.append(("COS state 顶层keys", f"keys={list(state.keys())[:15]}"))

            # 搜索 state 中所有包含商品价格(如 HK$ 或 price)的字典结构样本
            hits = []
            def scan(node, path="root"):
                if len(hits) >= 3:
                    return
                if isinstance(node, dict):
                    ks = set(node.keys())
                    if any("price" in k.lower() for k in ks) and any(k in ks for k in ("name", "title", "productName", "code", "id", "articleCode")):
                        hits.append((path, list(ks)[:14]))
                        return
                    for k, v in node.items():
                        scan(v, f"{path}.{k}")
                elif isinstance(node, list):
                    for idx, el in enumerate(node[:5]):
                        scan(el, f"{path}[{idx}]")
            scan(state)
            rows.append(("COS state 商品节点扫描", f"命中={hits}" if hits else "state内未直接扫描到商品价格节点"))

        # 同时检查 HTML 里是否有商品卡片或 API 线索
        articles = soup.select("article, [data-product-id], [class*='product-card'], a[href*='/product/']")
        rows.append(("COS HTML DOM商品节点", f"匹配DOM节点数={len(articles)}"))
        if articles:
            a0 = articles[0]
            rows.append(("COS DOM 样本", f"tag={a0.name} attrs={dict(list(a0.attrs.items())[:5])} text={a0.get_text(' ', strip=True)[:80]}"))
    except Exception as e:
        rows.append(("COS 异常", str(e)))
    return rows


def main():
    all_rows = []
    all_rows.extend(probe_zara())
    all_rows.extend(probe_massimo_dutti())
    all_rows.extend(probe_cos_hk())

    lines = [
        f"## 🔍 Zara / Massimo Dutti / COS 三品牌专项诊断 ({NOW_STR})",
        "",
        "| 检查项 | 诊断结果 |",
        "| :--- | :--- |",
    ]
    for k, v in all_rows:
        lines.append(f"| {clean_md(k)} | {clean_md(v)} |")

    md = "\n".join(lines)
    print(md, flush=True)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.getenv("GITHUB_STEP_SUMMARY"), "a", encoding="utf-8") as f:
            f.write(md + "\n")


if __name__ == "__main__":
    main()
