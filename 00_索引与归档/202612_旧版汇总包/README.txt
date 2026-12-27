================================================================
个股深度研究与定量估值模型完整打包（2026年12月）
标的：泽璟制药(688266.SH) / 鼎龙股份(300054.SZ) / 九洲药业(603456.SH)
================================================================

目录说明：
1. 01_研究报告_Markdown/
   - 适合用 Typora / Obsidian / VS Code 等工具编辑与归档。

2. 02_研究报告_HTML网页版/
   - 无需任何软件，直接双击用浏览器打开即可查看完整排版与表格，也可在浏览器中按 Ctrl+P / Cmd+P 另存为 PDF。

3. 03_定量估值模型_Python/
   - valuation_models_zelgen_dinglong.py ：泽璟制药 rNPV 模型 + 鼎龙股份 10年DCF/SOTP 模型
   - valuation_model_jiuzhou.py          ：九洲药业 10年DCF/SOTP/EV-EBITDA 模型
   - 均仅使用 Python 标准库（无需 pip install 任何第三方包），在终端运行即可：
       python3 valuation_models_zelgen_dinglong.py
       python3 valuation_model_jiuzhou.py
   - 可直接在脚本顶部修改股价、WACC、峰值销售、增长率等参数进行压力测试。


[2026-12-27 归档说明]
本汇总包内的九洲药业、泽璟制药（含早期鼎龙对比）Markdown/HTML 报告及 Python 估值模型已拆出至：
/Users/xing/Projects/行业与个股研究/02_医药生物/
原 .git 历史保留在本目录中。
