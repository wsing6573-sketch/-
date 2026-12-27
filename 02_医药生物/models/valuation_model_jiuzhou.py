"""
Quantitative Valuation Model for 九洲药业 (603456.SH)
Methods:
1. 10-Year 2-Stage FCFF DCF (2027E-2036E)
2. 2027E SOTP (CDMO + Specialty API + Excess Net Cash)
3. EV/EBITDA & Forward P/E Cross-Check

All baseline financials verified from official 2025 Annual Report & 2026 Q3 Report.
Valuation Date: December 22, 2026.
"""

jz_price = 15.84  # Dec 15-18, 2026 reference price (MCap 138.69亿)
jz_shares = 8.75544908  # 亿股 (875,544,908 shares)
jz_mcap = jz_price * jz_shares  # 138.69亿

# Verified 2026-09-30 Balance Sheet (亿元)
jz_cash = 13.3662  # 货币资金
jz_other_liquid = 15.50  # 其他流动资产16.78亿中保守取15.5亿为大额存单/理财 + 债权投资1.14亿
jz_total_cash = jz_cash + jz_other_liquid  # 28.87亿 (conservative vs 31.29亿 total liquid)
jz_debt = 0.0620 + 0.0650  # 仅租赁负债0.13亿，无银行借款/债券!
jz_net_cash = jz_total_cash - jz_debt  # 28.74亿
jz_minority = 0.57  # 少数股东权益
jz_ev_market = jz_mcap - jz_net_cash + jz_minority  # 110.52亿

print("=" * 84)
print("MODEL 3: 九洲药业 (603456.SH) — FCFF DCF + SOTP + EV/EBITDA VALUATION")
print("=" * 84)
print(f"Current Price: ¥{jz_price:.2f} | Shares: {jz_shares:.4f}亿 | Market Cap: ¥{jz_mcap:.2f}亿")
print(f"Cash & Liquid (conservative): ¥{jz_total_cash:.2f}亿 | Debt: ¥{jz_debt:.2f}亿 | Net Cash: ¥{jz_net_cash:.2f}亿 ({jz_net_cash/jz_mcap*100:.1f}% of MCap)")
print(f"Market Enterprise Value (EV): ¥{jz_ev_market:.2f}亿")

# 2026E Full-Year Projection (2026Q1-Q3: Rev 39.37亿, NP 6.17亿; Q3 returned to +5.6% YoY)
# 2026E: Rev ~53.5亿 (-2.9% YoY), Net Profit ~7.8亿 (+6.8% YoY vs 2025A 7.30亿, as 2025Q4 had impairment/low base)
# Wait: 2025Q1-Q3 NP was 7.48亿 while 2025 full year was 7.30亿 (2025Q4 had slight loss/impairment -0.18亿).
# Let's forecast 2026E NP conservatively at 7.4-7.8亿 (use 7.6亿).
# 2027E: Novartis Entresto impact largely digested, new small-molecule + formulation + TIDES projects ramp -> Rev +10% (58.9亿), NP ~8.8亿
# 2028E: Rev +11% (65.3亿), NP ~10.0亿

def run_jiuzhou_dcf(wacc=0.085, tg=0.025, growths=None, ebit_margins=None):
    if growths is None:
        # 2027E-2036E: gradual CDMO recovery (8-11% in years 1-5, fading to 4-7% in years 6-10)
        growths = [0.09, 0.11, 0.11, 0.10, 0.09, 0.075, 0.065, 0.055, 0.045, 0.035]
    if ebit_margins is None:
        # 2026Q1-Q3 Op Profit = 7.60亿 on 39.37亿 = 19.3% (after 0.44亿 asset impairment & 0.24亿 FX loss; core EBIT ~20%)
        ebit_margins = [0.190, 0.195, 0.200, 0.205, 0.205, 0.200, 0.198, 0.195, 0.192, 0.190]

    tax_rate = 0.185  # 2026Q1-Q3 effective tax = 1.51/7.58 = 19.9%, steady-state ~18.5%
    rev = 53.5  # 2026E base
    revs, fcffs = [], []
    for i, g in enumerate(growths):
        prev_rev = rev
        rev = prev_rev * (1 + g)
        revs.append(rev)
        nopat = rev * ebit_margins[i] * (1 - tax_rate)
        # D&A ~ 7.5% of rev (fixed assets 35.2亿, ~4.0-4.5亿/yr)
        da = rev * 0.075
        # Capex normalized at 8.0% -> 6.5% of rev (2026Q1-Q3 Capex 3.37亿 -> ~4.5亿/yr = 8.4%)
        capex_r = max(0.065, 0.082 - 0.002 * i)
        capex = rev * capex_r
        # NWC increase ~ 18% of incremental revenue
        dnwc = (rev - prev_rev) * 0.18
        fcffs.append(nopat + da - capex - dnwc)

    pv_exp = sum(fcffs[i] / ((1 + wacc) ** (i + 1)) for i in range(10))
    tv = fcffs[-1] * (1 + tg) / (wacc - tg)
    pv_tv = tv / ((1 + wacc) ** 10)
    ev = pv_exp + pv_tv

    # Equity Bridge: Add Net Cash (28.74亿) - Minority (0.57亿)
    eq = ev + jz_net_cash - jz_minority
    px = eq / jz_shares
    return {"revs": revs, "fcffs": fcffs, "pv_exp": pv_exp, "pv_tv": pv_tv, "ev": ev, "eq": eq, "px": px}

jz_base = run_jiuzhou_dcf()
jz_bear = run_jiuzhou_dcf(
    wacc=0.095, tg=0.020,
    growths=[0.02, 0.04, 0.05, 0.05, 0.05, 0.04, 0.035, 0.03, 0.025, 0.02],
    ebit_margins=[0.170, 0.172, 0.175, 0.175, 0.175, 0.172, 0.170, 0.168, 0.165, 0.165]
)
jz_bull = run_jiuzhou_dcf(
    wacc=0.080, tg=0.030,
    growths=[0.13, 0.15, 0.15, 0.13, 0.11, 0.09, 0.08, 0.07, 0.06, 0.05],
    ebit_margins=[0.205, 0.215, 0.220, 0.225, 0.225, 0.220, 0.218, 0.215, 0.212, 0.210]
)

print(f"\nJiuzhou 10Y DCF Base Case (WACC=8.5%, g=2.5%):")
print(f"  2027E-2031E Rev (亿) : {[round(x,1) for x in jz_base['revs'][:5]]} -> 2036E: ¥{jz_base['revs'][-1]:.1f}亿")
print(f"  2027E-2031E FCFF(亿) : {[round(x,2) for x in jz_base['fcffs'][:5]]} -> 2036E: ¥{jz_base['fcffs'][-1]:.2f}亿")
print(f"  PV Explicit (10Y)    : ¥{jz_base['pv_exp']:.1f}亿 | PV Terminal: ¥{jz_base['pv_tv']:.1f}亿 | EV: ¥{jz_base['ev']:.1f}亿")
print(f"  Implied Equity Value : ¥{jz_base['eq']:.1f}亿 | Fair Value: ¥{jz_base['px']:.2f}/股 ({(jz_base['px']/jz_price-1)*100:+.1f}%)")

print(f"\nJiuzhou DCF Scenarios vs Current ¥{jz_price:.2f} (¥{jz_mcap:.1f}亿):")
print(f"  Bear Case : ¥{jz_bear['eq']:6.1f}亿 | ¥{jz_bear['px']:5.2f}/股 ({(jz_bear['px']/jz_price-1)*100:+.1f}%)")
print(f"  Base Case : ¥{jz_base['eq']:6.1f}亿 | ¥{jz_base['px']:5.2f}/股 ({(jz_base['px']/jz_price-1)*100:+.1f}%)")
print(f"  Bull Case : ¥{jz_bull['eq']:6.1f}亿 | ¥{jz_bull['px']:5.2f}/股 ({(jz_bull['px']/jz_price-1)*100:+.1f}%)")

print("\nJiuzhou DCF Sensitivity Table (Fair Price ¥/股: WACC vs Terminal Growth):")
for w in [0.075, 0.080, 0.085, 0.090, 0.095]:
    vals = [f"¥{run_jiuzhou_dcf(wacc=w, tg=g)['px']:5.2f}" for g in [0.020, 0.025, 0.030]]
    print(f"  WACC {w*100:4.1f}% | " + " | ".join(vals))

# Model 3B: 2027E SOTP Valuation (Operating Earnings + Excess Cash)
# Excess Cash: Net Cash 28.74亿 - Working Cash buffer (~10亿) = ~18.7亿 true excess cash!
# 2027E Net Profit ~8.8亿:
#   - CDMO (77% rev, higher margin ~85% of profit): ~7.5亿 @ 18x PE (Base; Bear 14x, Bull 22x)
#   - Specialty API & Intermediates (~15% of profit): ~1.3亿 @ 12x PE (Base; Bear 10x, Bull 15x)
#   - Plus Excess Cash (above operating buffer): ~18.7亿
excess_cash = 18.7
sotp_bear = 6.8 * 14 + 1.1 * 10 + excess_cash
sotp_base = 7.5 * 18 + 1.3 * 12 + excess_cash
sotp_bull = 8.2 * 22 + 1.5 * 15 + excess_cash
print(f"\nJiuzhou 2027E SOTP Scenarios (incl. ¥{excess_cash:.1f}亿 Excess Cash):")
print(f"  SOTP Bear : ¥{sotp_bear:6.1f}亿 | ¥{sotp_bear/jz_shares:5.2f}/股 ({(sotp_bear/jz_shares/jz_price-1)*100:+.1f}%)")
print(f"  SOTP Base : ¥{sotp_base:6.1f}亿 | ¥{sotp_base/jz_shares:5.2f}/股 ({(sotp_base/jz_shares/jz_price-1)*100:+.1f}%)")
print(f"  SOTP Bull : ¥{sotp_bull:6.1f}亿 | ¥{sotp_bull/jz_shares:5.2f}/股 ({(sotp_bull/jz_shares/jz_price-1)*100:+.1f}%)")

# EV/EBITDA & Forward PE Check
# 2026E EBITDA = EBIT (~10.2亿) + D&A (~4.0亿) = 14.2亿 -> Market EV / 2026E EBITDA = 110.5 / 14.2 = 7.8x!!
print(f"\nMultiples Cross-Check at ¥{jz_price:.2f} (MCap ¥{jz_mcap:.1f}亿, EV ¥{jz_ev_market:.1f}亿):")
print(f"  2026E PE (NP 7.6亿) : {jz_mcap/7.6:.1f}x | 2027E PE (NP 8.8亿): {jz_mcap/8.8:.1f}x | 2028E PE (NP 10.0亿): {jz_mcap/10.0:.1f}x")
print(f"  2026E EV/EBITDA     : {jz_ev_market/14.2:.1f}x | 2027E EV/EBITDA (15.7亿): {jz_ev_market/15.7:.1f}x")
print(f"  PB (BVPS ¥10.20)    : {jz_price/10.20:.2f}x")
