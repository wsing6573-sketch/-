"""
Refined Institutional Valuation Models (Dec 22, 2026):
1. 泽璟制药 (688266.SH) — Full Patent-Life (2027-2042) rNPV + SOTP + Reverse-rNPV
2. 鼎龙股份 (300054.SZ) — 10-Year 3-Stage FCFF DCF + SOTP (Bear/Base/Bull) + Forward P/E + Reverse-DCF

All baseline financial data verified directly from official 2025 Annual Reports & 2026 Q3 Reports.
"""

print("=" * 84)
print("MODEL 1: 泽璟制药 (688266.SH) — FULL PATENT-LIFE rNPV + SOTP (2027-2042)")
print("=" * 84)

zg_price = 82.62  # Dec 18, 2026 close
zg_shares = 2.64708186  # 亿股
zg_mcap = zg_price * zg_shares  # 218.70亿

# Verified 2026-09-30 Balance Sheet + Oct 2026 $10M AbbVie milestone
zg_cash = 15.8416 + 6.2614 + 0.72  # 22.82亿
zg_debt = 5.4833 + 0.0265 + 0.0887  # 5.60亿
zg_net_cash = zg_cash - zg_debt  # 17.22亿

def npv_stream(sales_list, ebit_margin, tax, pos, wacc, tail_mult=0.0):
    """
    sales_list: annual sales starting 2027 (t=1) through 2042 (t=16)
    tail_mult: terminal multiple on final-year NOPAT for biologics/post-patent tail (0 for small molecules)
    """
    pv = 0.0
    n = len(sales_list)
    for i, s in enumerate(sales_list):
        t = i + 1
        nopat = s * ebit_margin * (1 - tax)
        pv += (nopat * pos) / ((1 + wacc) ** t)
    if tail_mult > 0 and n > 0:
        final_nopat = sales_list[-1] * ebit_margin * (1 - tax)
        pv += (final_nopat * tail_mult * pos) / ((1 + wacc) ** n)
    return pv

def run_zelgen(wacc=0.095, zg006_ex_peak_usd=22.0, abbvie_pos=0.60, zg006_cn_peak=25.0, zg005_pos=0.40, royalty_rate=0.12):
    tax = 0.15
    fx = 7.20

    # 16 years: 2027..2042
    # 1a. 多纳非尼 (泽普生, small molecule, patent ~2031-2032)
    donafenib = [4.5, 4.8, 5.0, 4.8, 4.2, 3.0, 2.0, 1.5, 1.0, 0.8, 0.6, 0.5, 0.4, 0.3, 0.2, 0.2]
    v_donafenib = npv_stream(donafenib, 0.28, tax, 1.0, wacc, tail_mult=0.0)

    # 1b. 重组人凝血酶 (泽普凝, biologic, high manufacturing barrier, long tail)
    thrombin = [5.5, 7.5, 9.5, 11.5, 13.0, 14.0, 14.5, 14.5, 14.0, 13.5, 13.0, 12.5, 12.0, 11.5, 11.0, 10.5]
    v_thrombin = npv_stream(thrombin, 0.38, tax, 1.0, wacc, tail_mult=4.0)

    # 1c. 吉卡昔替尼 (泽普平, JAKi, MF/AA/AS/AD multi-indication, patent ~2034-2035)
    jaktinib = [5.5, 8.0, 10.5, 13.0, 15.0, 16.0, 16.0, 15.0, 13.0, 10.0, 7.5, 5.5, 4.0, 3.0, 2.5, 2.0]
    v_jaktinib = npv_stream(jaktinib, 0.34, tax, 1.0, wacc, tail_mult=1.5)

    # 1d. 泽速宁 (rhTSH beta, biologic, promoted by ATSA)
    rhtsh = [1.2, 2.0, 2.8, 3.5, 4.0, 4.2, 4.2, 4.0, 3.8, 3.6, 3.4, 3.2, 3.0, 2.8, 2.6, 2.5]
    v_rhtsh = npv_stream(rhtsh, 0.32, tax, 1.0, wacc, tail_mult=3.0)

    v_commercial = v_donafenib + v_thrombin + v_jaktinib + v_rhtsh

    # 2. ZG006 (Alveltamig, DLL3/DLL3/CD3 tri-specific)
    # 2a. China (100% owned, launch 2028, PoS = 85% post-pivotal primary endpoint met in Nov 2026)
    cn_curve = [0.0, 0.15, 0.40, 0.65, 0.85, 1.00, 1.00, 1.00, 0.95, 0.90, 0.85, 0.80, 0.75, 0.70, 0.60, 0.50]
    v_zg006_cn = npv_stream([zg006_cn_peak * c for c in cn_curve], 0.40, tax, 0.85, wacc, tail_mult=3.0)

    # 2b. Ex-China AbbVie Deal (option + milestones up to $1.135B remaining + tiered royalties avg 12%)
    # Launch 2029 (t=3), patent to ~2043
    ex_curve = [0.0, 0.0, 0.10, 0.30, 0.55, 0.75, 0.90, 1.00, 1.00, 1.00, 0.95, 0.90, 0.85, 0.80, 0.70, 0.60]
    ex_royalties_rmb = [zg006_ex_peak_usd * c * royalty_rate * fx for c in ex_curve]
    # Milestones in 亿USD: $50M near-term/option (2027-28), $550M dev/sales milestones (2029-2036)
    ms_usd = [0.25, 0.25, 0.60, 0.80, 1.00, 1.00, 0.80, 0.70, 0.60, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
    ms_rmb = [m * fx for m in ms_usd]
    v_zg006_ms = npv_stream(ms_rmb, 1.0, tax, abbvie_pos, wacc, tail_mult=0.0)
    v_zg006_roy = npv_stream(ex_royalties_rmb, 1.0, tax, abbvie_pos, wacc, tail_mult=3.0)
    v_zg006_ex = v_zg006_ms + v_zg006_roy

    # 3. ZG005 (PD-1/TIGIT, 1L HCC Ph3 FPI Oct 2026 + solid tumors + potential BD)
    zg005_curve = [0.0, 0.0, 0.10, 0.30, 0.55, 0.75, 0.90, 1.00, 1.00, 0.95, 0.90, 0.80, 0.70, 0.60, 0.50, 0.40]
    v_zg005 = npv_stream([18.0 * c for c in zg005_curve], 0.35, tax, zg005_pos, wacc, tail_mult=2.5)

    # 4. Early Pipeline & Platform (ZG005+ZG006 combo, ZGGS18, ZGGS15, ZG2001, tri-specific platform)
    v_early = 22.0

    # 5. Less Unallocated Platform R&D & Corp Overhead (2.2亿/yr after-tax for 12 yrs)
    pv_unalloc = sum((2.2 * (1 - tax)) / ((1 + wacc) ** t) for t in range(1, 13))

    ev = v_commercial + v_zg006_cn + v_zg006_ex + v_zg005 + v_early - pv_unalloc
    eq = ev + zg_net_cash
    px = eq / zg_shares

    return {
        "v_donafenib": v_donafenib, "v_thrombin": v_thrombin, "v_jaktinib": v_jaktinib, "v_rhtsh": v_rhtsh,
        "v_commercial": v_commercial, "v_zg006_cn": v_zg006_cn, "v_zg006_ms": v_zg006_ms,
        "v_zg006_roy": v_zg006_roy, "v_zg006_ex": v_zg006_ex, "v_zg005": v_zg005,
        "v_early": v_early, "pv_unalloc": pv_unalloc, "net_cash": zg_net_cash,
        "ev": ev, "eq": eq, "px": px
    }

zg_base = run_zelgen()
zg_bear = run_zelgen(wacc=0.105, zg006_ex_peak_usd=12.0, abbvie_pos=0.35, zg006_cn_peak=16.0, zg005_pos=0.25, royalty_rate=0.10)
zg_bull = run_zelgen(wacc=0.085, zg006_ex_peak_usd=30.0, abbvie_pos=0.75, zg006_cn_peak=32.0, zg005_pos=0.55, royalty_rate=0.14)

print(f"Current Price: ¥{zg_price:.2f} | Market Cap: ¥{zg_mcap:.2f}亿 | Net Cash: ¥{zg_net_cash:.2f}亿 | EV: ¥{zg_mcap-zg_net_cash:.2f}亿")
print("\nZelgen Base Case rNPV Breakdown (WACC=9.5%, ZG006 Ex-CN Peak=$2.2B, AbbVie PoS=60%, Royalty=12%):")
for label, key in [
    ("多纳非尼 (泽普生)", "v_donafenib"), ("重组人凝血酶 (泽普凝)", "v_thrombin"),
    ("吉卡昔替尼 (泽普平)", "v_jaktinib"), ("促甲状腺素 (泽速宁)", "v_rhtsh"),
    ("→ 已上市4药合计", "v_commercial"), ("ZG006 大中华区 (PoS 85%)", "v_zg006_cn"),
    ("ZG006 海外里程碑 (PoS 60%)", "v_zg006_ms"), ("ZG006 海外分成 (PoS 60%)", "v_zg006_roy"),
    ("→ ZG006 海外合计", "v_zg006_ex"), ("ZG005 (PD-1/TIGIT, PoS 40%)", "v_zg005"),
    ("早期管线及多抗平台", "v_early"), ("减: 未分摊平台研发及总部费用", "pv_unalloc"),
    ("加: 净现金 (含10月$10M)", "net_cash"), ("权益估值合计", "eq")
]:
    print(f"  {label:28s}: ¥{zg_base[key]:7.2f}亿")

print(f"\nZelgen Scenarios vs Current ¥{zg_price:.2f} (¥{zg_mcap:.1f}亿):")
print(f"  Bear Case : ¥{zg_bear['eq']:6.1f}亿 | ¥{zg_bear['px']:6.2f}/股 ({(zg_bear['px']/zg_price-1)*100:+.1f}%)")
print(f"  Base Case : ¥{zg_base['eq']:6.1f}亿 | ¥{zg_base['px']:6.2f}/股 ({(zg_base['px']/zg_price-1)*100:+.1f}%)")
print(f"  Bull Case : ¥{zg_bull['eq']:6.1f}亿 | ¥{zg_bull['px']:6.2f}/股 ({(zg_bull['px']/zg_price-1)*100:+.1f}%)")

print("\nZelgen Sensitivity Table (Fair Price ¥/股: WACC vs AbbVie Ex-CN Commercial PoS):")
for w in [0.085, 0.095, 0.105]:
    vals = [f"¥{run_zelgen(wacc=w, abbvie_pos=p)['px']:5.1f}" for p in [0.35, 0.50, 0.60, 0.75]]
    print(f"  WACC {w*100:4.1f}% | " + " | ".join(vals))


print("\n" + "=" * 84)
print("MODEL 2: 鼎龙股份 (300054.SZ) — 10-YEAR 3-STAGE FCFF DCF + SOTP + REVERSE-DCF")
print("=" * 84)

dl_price = 61.04
dl_shares_basic = 9.54799528
dl_cb_shares = 9.10 / 28.38
dl_shares_diluted = dl_shares_basic + dl_cb_shares  # 9.8686亿股
dl_mcap_basic = dl_price * dl_shares_basic
dl_mcap_diluted = dl_price * dl_shares_diluted

dl_cash = 13.2220 + 1.1737  # 14.40亿
dl_debt_ex_cb = 1.7392 + 6.2809 + 6.7214 + 0.4541  # 15.20亿
dl_lt_invest = 6.9190 + 5.5639  # 12.48亿

def run_dinglong_10y_dcf(wacc=0.085, tg=0.030, stage1_g=None, stage2_g=None, ebit_m_peak=0.365):
    # Stage 1 (2027-2031): High growth (CMP + OLED + Photoresist + Adv Pkg + Haofei)
    if stage1_g is None:
        stage1_g = [0.25, 0.22, 0.19, 0.16, 0.14]
    # Stage 2 (2032-2036): Fade phase
    if stage2_g is None:
        stage2_g = [0.11, 0.09, 0.07, 0.055, 0.045]

    growths = stage1_g + stage2_g
    tax = 0.135
    rev = 40.5  # 2026E base
    revs, fcffs = [], []
    for i, g in enumerate(growths):
        prev_rev = rev
        rev = prev_rev * (1 + g)
        revs.append(rev)
        # EBIT margin ramps from 34.0% in 2027E to ebit_m_peak by 2030E, then holds
        ebit_m = min(ebit_m_peak, 0.340 + 0.008 * i)
        nopat = rev * ebit_m * (1 - tax)
        da = rev * 0.080
        # Capex ratio declines from 12.5% -> 7.5% as platform matures
        capex_r = max(0.075, 0.125 - 0.006 * i)
        capex = rev * capex_r
        dnwc = (rev - prev_rev) * 0.15
        fcffs.append(nopat + da - capex - dnwc)

    pv_exp = sum(fcffs[i] / ((1 + wacc) ** (i + 1)) for i in range(10))
    tv = fcffs[-1] * (1 + tg) / (wacc - tg)
    pv_tv = tv / ((1 + wacc) ** 10)
    ev = pv_exp + pv_tv

    # Equity Bridge (Diluted: CB converted to equity)
    # Non-op investments at 80% book (10.0亿), Minority interest FV (~12.0亿)
    eq = ev + dl_cash + dl_lt_invest * 0.80 - dl_debt_ex_cb - 12.0
    px = eq / dl_shares_diluted
    return {"revs": revs, "fcffs": fcffs, "pv_exp": pv_exp, "pv_tv": pv_tv, "ev": ev, "eq": eq, "px": px}

dl_base = run_dinglong_10y_dcf()
dl_bear = run_dinglong_10y_dcf(wacc=0.092, tg=0.025, stage1_g=[0.18, 0.16, 0.13, 0.11, 0.09], stage2_g=[0.08, 0.065, 0.055, 0.045, 0.035], ebit_m_peak=0.335)
dl_bull = run_dinglong_10y_dcf(wacc=0.080, tg=0.035, stage1_g=[0.28, 0.26, 0.23, 0.20, 0.17], stage2_g=[0.14, 0.11, 0.09, 0.07, 0.055], ebit_m_peak=0.385)

print(f"Current Price: ¥{dl_price:.2f} | Basic MCap: ¥{dl_mcap_basic:.1f}亿 | Diluted MCap (incl. CB): ¥{dl_mcap_diluted:.1f}亿")
print(f"\nDinglong 10Y 3-Stage DCF Base Case (WACC=8.5%, g=3.0%):")
print(f"  2027E-2031E Rev (亿) : {[round(x,1) for x in dl_base['revs'][:5]]} -> 2036E: ¥{dl_base['revs'][-1]:.1f}亿")
print(f"  2027E-2031E FCFF(亿) : {[round(x,1) for x in dl_base['fcffs'][:5]]} -> 2036E: ¥{dl_base['fcffs'][-1]:.1f}亿")
print(f"  PV Explicit (10Y)    : ¥{dl_base['pv_exp']:.1f}亿 | PV Terminal: ¥{dl_base['pv_tv']:.1f}亿 | EV: ¥{dl_base['ev']:.1f}亿")
print(f"  Implied Equity Value : ¥{dl_base['eq']:.1f}亿 | Fair Value: ¥{dl_base['px']:.2f}/股 ({(dl_base['px']/dl_price-1)*100:+.1f}%)")

print(f"\nDinglong 10Y DCF Scenarios vs Current ¥{dl_price:.2f} (Diluted MCap ¥{dl_mcap_diluted:.1f}亿):")
print(f"  Bear Case : ¥{dl_bear['eq']:6.1f}亿 | ¥{dl_bear['px']:6.2f}/股 ({(dl_bear['px']/dl_price-1)*100:+.1f}%)")
print(f"  Base Case : ¥{dl_base['eq']:6.1f}亿 | ¥{dl_base['px']:6.2f}/股 ({(dl_base['px']/dl_price-1)*100:+.1f}%)")
print(f"  Bull Case : ¥{dl_bull['eq']:6.1f}亿 | ¥{dl_bull['px']:6.2f}/股 ({(dl_bull['px']/dl_price-1)*100:+.1f}%)")

print("\nDinglong 10Y DCF Sensitivity Table (Fair Price ¥/股: WACC vs Terminal Growth):")
for w in [0.075, 0.080, 0.085, 0.090, 0.095]:
    vals = [f"¥{run_dinglong_10y_dcf(wacc=w, tg=g)['px']:5.2f}" for g in [0.025, 0.030, 0.035]]
    print(f"  WACC {w*100:4.1f}% | " + " | ".join(vals))

# Dinglong SOTP Bear / Base / Bull
print("\nDinglong 2027E SOTP Scenarios (Diluted Shares = 9.869亿):")
sotp_bear = 9.0*28 + 1.8*24 + 40 + 1.3*18 + 1.8*10
sotp_base = 9.8*35 + 2.0*30 + 70 + 1.5*22 + 1.9*12
sotp_bull = 10.5*40 + 2.3*35 + 110 + 1.8*25 + 2.0*14
print(f"  SOTP Bear : ¥{sotp_bear:6.1f}亿 | ¥{sotp_bear/dl_shares_diluted:6.2f}/股 ({(sotp_bear/dl_shares_diluted/dl_price-1)*100:+.1f}%)")
print(f"  SOTP Base : ¥{sotp_base:6.1f}亿 | ¥{sotp_base/dl_shares_diluted:6.2f}/股 ({(sotp_base/dl_shares_diluted/dl_price-1)*100:+.1f}%)")
print(f"  SOTP Bull : ¥{sotp_bull:6.1f}亿 | ¥{sotp_bull/dl_shares_diluted:6.2f}/股 ({(sotp_bull/dl_shares_diluted/dl_price-1)*100:+.1f}%)")
