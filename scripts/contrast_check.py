"""
WCAG 2.1 Contrast Ratio Checker for RailSync UI Redesign Tokens.
Computes contrast ratios for all Section 3 text/background pairs.
Target:
- Normal text: AA requires >= 4.5:1
- Large text / non-text UI components: >= 3.0:1
If text fails 4.5:1, darkens the text colour minimally until it passes.
"""

import sys

def hex_to_rgb(hex_str: str) -> tuple[int, int, int]:
    hex_str = hex_str.strip().lstrip('#')
    if len(hex_str) == 3:
        hex_str = ''.join([c*2 for c in hex_str])
    return int(hex_str[0:2], 16), int(hex_str[2:4], 16), int(hex_str[4:6], 16)

def rgb_to_hex(r: int, g: int, b: int) -> str:
    return f"#{r:02X}{g:02X}{b:02X}"

def relative_luminance(rgb: tuple[int, int, int]) -> float:
    # Formula from WCAG 2.1: https://www.w3.org/WAI/GL/wiki/Relative_luminance
    rs, gs, bs = [val / 255.0 for val in rgb]
    r = rs / 12.92 if rs <= 0.04045 else ((rs + 0.055) / 1.055) ** 2.4
    g = gs / 12.92 if gs <= 0.04045 else ((gs + 0.055) / 1.055) ** 2.4
    b = bs / 12.92 if bs <= 0.04045 else ((bs + 0.055) / 1.055) ** 2.4
    return 0.2126 * r + 0.7152 * g + 0.0722 * b

def contrast_ratio(hex1: str, hex2: str) -> float:
    l1 = relative_luminance(hex_to_rgb(hex1))
    l2 = relative_luminance(hex_to_rgb(hex2))
    lighter = max(l1, l2)
    darker = min(l1, l2)
    return (lighter + 0.05) / (darker + 0.05)

def darken_minimally_for_contrast(text_hex: str, bg_hex: str, target: float = 4.5) -> tuple[str, float]:
    current_ratio = contrast_ratio(text_hex, bg_hex)
    if current_ratio >= target:
        return text_hex, current_ratio
    
    r, g, b = hex_to_rgb(text_hex)
    # Darken iteratively by 1% towards black
    for step in range(1, 101):
        factor = (100 - step) / 100.0
        new_r = max(0, int(r * factor))
        new_g = max(0, int(g * factor))
        new_b = max(0, int(b * factor))
        new_hex = rgb_to_hex(new_r, new_g, new_b)
        ratio = contrast_ratio(new_hex, bg_hex)
        if ratio >= target:
            return new_hex, ratio
            
    return "#000000", contrast_ratio("#000000", bg_hex)

# Section 3 token pairs to check
# Pairs include:
# - Text on surfaces:
#   --color-text (#0F172A) on --color-bg (#F4F7FC)
#   --color-text (#0F172A) on --color-surface (#FFFFFF)
#   --color-text (#0F172A) on --color-surface-alt (#EEF2F9)
#   --color-text-muted (#475569) on --color-bg (#F4F7FC)
#   --color-text-muted (#475569) on --color-surface (#FFFFFF)
#   --color-text-muted (#475569) on --color-surface-alt (#EEF2F9)
#   --color-on-primary (#FFFFFF) on --color-primary (#1E4FD8)
#   --color-primary (#1E4FD8) on --color-surface (#FFFFFF)
#   --color-primary (#1E4FD8) on --color-primary-soft (#E6EDFC)
# - Status pairs:
#   --color-success (#15803D) on --color-success-soft (#DCFCE7)
#   --color-success (#15803D) on --color-surface (#FFFFFF)
#   --color-warning (#B45309) on --color-warning-soft (#FEF3C7)
#   --color-warning (#B45309) on --color-surface (#FFFFFF)
#   --color-danger (#B91C1C) on --color-danger-soft (#FEE2E2)
#   --color-danger (#B91C1C) on --color-surface (#FFFFFF)
#   --color-info (#0369A1) on --color-info-soft (#E0F2FE)
#   --color-info (#0369A1) on --color-surface (#FFFFFF)
#   --color-ai (#6D28D9) on --color-ai-soft (#EDE9FE)
#   --color-ai (#6D28D9) on --color-surface (#FFFFFF)
# - Department pairs:
#   --color-dept-eng (#1D4ED8) on --color-dept-eng-soft (#DBEAFE)
#   --color-dept-trd (#047857) on --color-dept-trd-soft (#D1FAE5)
#   --color-dept-snt (#7E22CE) on --color-dept-snt-soft (#F3E8FF)
# - Banner:
#   --color-banner-text (#92400E) on --color-banner-bg (#FEF3C7)
# - Non-text graphics (Target 3.0:1):
#   --map-normal (#16A34A) on --color-surface (#FFFFFF)
#   --map-occupied (#2563EB) on --color-surface (#FFFFFF)
#   --map-planned (#D97706) on --color-surface (#FFFFFF)
#   --map-active (#EA580C) on --color-surface (#FFFFFF)
#   --map-blocked (#DC2626) on --color-surface (#FFFFFF)
#   --map-now (#0F172A) on --color-surface (#FFFFFF)

PAIRS = [
    ("Primary Text on Page BG", "#0F172A", "#F4F7FC", "text", 4.5),
    ("Primary Text on Card Surface", "#0F172A", "#FFFFFF", "text", 4.5),
    ("Primary Text on Alt Surface", "#0F172A", "#EEF2F9", "text", 4.5),
    ("Muted Text on Page BG", "#475569", "#F4F7FC", "text", 4.5),
    ("Muted Text on Card Surface", "#475569", "#FFFFFF", "text", 4.5),
    ("Muted Text on Alt Surface", "#475569", "#EEF2F9", "text", 4.5),
    ("White Text on Primary Button", "#FFFFFF", "#1E4FD8", "text", 4.5),
    ("Primary Link on Card Surface", "#1E4FD8", "#FFFFFF", "text", 4.5),
    ("Primary Text on Primary Soft", "#1E4FD8", "#E6EDFC", "text", 4.5),
    ("Success Text on Soft BG", "#15803D", "#DCFCE7", "text", 4.5),
    ("Success Text on Card Surface", "#15803D", "#FFFFFF", "text", 4.5),
    ("Warning Text on Soft BG", "#B45309", "#FEF3C7", "text", 4.5),
    ("Warning Text on Card Surface", "#B45309", "#FFFFFF", "text", 4.5),
    ("Danger Text on Soft BG", "#B91C1C", "#FEE2E2", "text", 4.5),
    ("Danger Text on Card Surface", "#B91C1C", "#FFFFFF", "text", 4.5),
    ("Info Text on Soft BG", "#0369A1", "#E0F2FE", "text", 4.5),
    ("Info Text on Card Surface", "#0369A1", "#FFFFFF", "text", 4.5),
    ("AI Text on Soft BG", "#6D28D9", "#EDE9FE", "text", 4.5),
    ("AI Text on Card Surface", "#6D28D9", "#FFFFFF", "text", 4.5),
    ("Dept ENG Text on Soft BG", "#1D4ED8", "#DBEAFE", "text", 4.5),
    ("Dept TRD Text on Soft BG", "#047857", "#D1FAE5", "text", 4.5),
    ("Dept SNT Text on Soft BG", "#7E22CE", "#F3E8FF", "text", 4.5),
    ("Banner Text on Banner BG", "#92400E", "#FEF3C7", "text", 4.5),
    # Non-text graphics (3.0:1)
    ("Map Normal Line on Map Surface", "#16A34A", "#FFFFFF", "graphic", 3.0),
    ("Map Occupied Line on Map Surface", "#2563EB", "#FFFFFF", "graphic", 3.0),
    ("Map Planned Line on Map Surface", "#D97706", "#FFFFFF", "graphic", 3.0),
    ("Map Active Line on Map Surface", "#EA580C", "#FFFFFF", "graphic", 3.0),
    ("Map Blocked Line on Map Surface", "#DC2626", "#FFFFFF", "graphic", 3.0),
    ("Map Now Line on Map Surface", "#0F172A", "#FFFFFF", "graphic", 3.0),
]

def main():
    print("| Context / Pair | Foreground | Background | Required Ratio | Initial Ratio | Status | Adjusted Foreground | Final Ratio |")
    print("|---|---|---|---|---|---|---|---|")
    
    adjustments = []
    
    for name, fg, bg, p_type, target in PAIRS:
        ratio = contrast_ratio(fg, bg)
        passes = ratio >= target
        status = "PASS" if passes else "FAIL"
        
        adj_fg = fg
        final_ratio = ratio
        if not passes:
            adj_fg, final_ratio = darken_minimally_for_contrast(fg, bg, target)
            adjustments.append((name, fg, adj_fg, bg, ratio, final_ratio))
            
        print(f"| {name} | `{fg}` | `{bg}` | {target}:1 | {ratio:.2f}:1 | {status} | `{adj_fg}` | {final_ratio:.2f}:1 |")

    if adjustments:
        print("\n\n### Contrast Adjustments Required:")
        for name, orig, adj, bg, r1, r2 in adjustments:
            print(f"- **{name}**: `{orig}` failed ({r1:.2f}:1). Darkened to `{adj}` on `{bg}` ({r2:.2f}:1).")

if __name__ == "__main__":
    main()
