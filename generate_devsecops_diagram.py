import matplotlib.pyplot as plt
import matplotlib.patches as patches
from matplotlib.patches import FancyBboxPatch, ArrowStyle
import os

def create_devsecops_diagram():
    # Set high DPI figure
    fig, ax = plt.subplots(figsize=(16, 7.5), dpi=300)
    fig.patch.set_facecolor('#F8FAFC')
    ax.set_facecolor('#F8FAFC')
    ax.set_xlim(0, 16)
    ax.set_ylim(0, 7.5)
    ax.axis('off')

    # Color Palette matching the ENSA report
    PRIMARY = '#0F2043'     # Navy Blue
    SECONDARY = '#009688'   # Teal / Cyan
    ACCENT_BLUE = '#1E40AF' # Royal Blue
    BORDER_COLOR = '#CBD5E1'
    TEXT_DARK = '#1E293B'
    TEXT_MUTED = '#475569'
    CARD_BG = '#FFFFFF'
    BADGE_BG = '#F1F5F9'
    GREEN_ACCENT = '#059669'

    # Top Header Banner
    title_box = FancyBboxPatch((0.5, 6.2), 15.0, 1.05,
                               boxstyle="round,pad=0.1,rounding_size=0.15",
                               facecolor=PRIMARY, edgecolor='none')
    ax.add_patch(title_box)

    ax.text(8.0, 6.85, "AUTOMATED DEVSECOPS & MLSECOPS CI PIPELINE ARCHITECTURE",
            ha='center', va='center', fontsize=15, fontweight='bold', color='#FFFFFF',
            fontfamily='sans-serif')
    ax.text(8.0, 6.45, "Shift-Left Continuous Security Inspection Lifecycle with Strict Blocking Enforcement (GitHub Actions)",
            ha='center', va='center', fontsize=10.5, color='#94A3B8', fontfamily='sans-serif')

    # 4 Gate Cards Data
    gates = [
        {
            "num": "GATE 1",
            "title": "Secret Detection",
            "tool": "Gitleaks Engine v8.24.0",
            "color": "#0284C7", # Light Navy / Blue
            "items": [
                ("Scope", "Pre-commit credential auditing"),
                ("Algorithm", "Regex + Shannon Entropy (H >= 3)"),
                ("Delta Audit", "Incremental log: HEAD~1..HEAD"),
                ("Exemption", "Baseline via .gitleaksignore"),
                ("Action", "Blocks push on API / token leak")
            ]
        },
        {
            "num": "GATE 2",
            "title": "SAST & SCA Scans",
            "tool": "Bandit + pip-audit / npm",
            "color": "#7C3AED", # Purple / Indigo
            "items": [
                ("SAST Analysis", "Python AST inspection (Bandit)"),
                ("Standard", "SARIF format to GitHub Security"),
                ("Python SCA", "pip-audit against OSV / PyPA"),
                ("Frontend SCA", "npm audit (--audit-level=crit)"),
                ("Action", "Blocks build on known CVEs")
            ]
        },
        {
            "num": "GATE 3",
            "title": "Testing & MLSecOps",
            "tool": "Pytest + AI Guardrails",
            "color": "#D97706", # Amber / Orange
            "items": [
                ("Unit Testing", "22 automated test suites"),
                ("OWASP LLM01", "Prompt Injection heuristic filter"),
                ("OWASP LLM06", "Excessive Agency RBAC tooling"),
                ("Data Isolation", "admin collection restricted"),
                ("Action", "Blocks build on test / AI failure")
            ]
        },
        {
            "num": "GATE 4",
            "title": "Container Security",
            "tool": "Docker Buildx + Trivy",
            "color": "#059669", # Emerald Green
            "items": [
                ("CIS Hardening", "Non-root appuser (UID 10001)"),
                ("Multi-Stage", "Angular on nginx:alpine-slim"),
                ("Cache Cleared", "Purged apt lists & pyc cache"),
                ("Trivy Scanner", "Deep OS & library vulnerability scan"),
                ("Action", "exit-code 1 on CRITICAL/HIGH")
            ]
        }
    ]

    card_width = 3.35
    card_height = 4.3
    spacing = 0.45
    start_x = 0.55
    card_y = 1.45

    for i, g in enumerate(gates):
        x = start_x + i * (card_width + spacing)

        # Drop shadow effect
        shadow = FancyBboxPatch((x + 0.05, card_y - 0.05), card_width, card_height,
                                boxstyle="round,pad=0.08,rounding_size=0.18",
                                facecolor='#E2E8F0', edgecolor='none', zorder=1)
        ax.add_patch(shadow)

        # Main Card Body
        card = FancyBboxPatch((x, card_y), card_width, card_height,
                              boxstyle="round,pad=0.08,rounding_size=0.18",
                              facecolor=CARD_BG, edgecolor=BORDER_COLOR, linewidth=1.2, zorder=2)
        ax.add_patch(card)

        # Card Header Banner
        header = FancyBboxPatch((x, card_y + card_height - 1.1), card_width, 1.1,
                                boxstyle="round,pad=0.08,rounding_size=0.18",
                                facecolor=g["color"], edgecolor='none', zorder=3)
        ax.add_patch(header)
        # Square off bottom of header
        header_fill = patches.Rectangle((x - 0.08, card_y + card_height - 1.1), card_width + 0.16, 0.45,
                                        facecolor=g["color"], edgecolor='none', zorder=3)
        ax.add_patch(header_fill)

        # Gate Number Badge
        ax.text(x + 0.2, card_y + card_height - 0.35, g["num"],
                fontsize=9.5, fontweight='bold', color='#FFFFFF', fontfamily='sans-serif', zorder=4)

        # Gate Title
        ax.text(x + 0.2, card_y + card_height - 0.7, g["title"],
                fontsize=13, fontweight='bold', color='#FFFFFF', fontfamily='sans-serif', zorder=4)

        # Tool Pill
        ax.text(x + 0.2, card_y + card_height - 0.95, g["tool"],
                fontsize=8.5, color='#E2E8F0', fontfamily='sans-serif', zorder=4)

        # Card Content Items
        item_y = card_y + card_height - 1.55
        for label, desc in g["items"]:
            # bullet icon
            bullet = patches.Circle((x + 0.25, item_y + 0.05), 0.06, facecolor=g["color"], edgecolor='none', zorder=4)
            ax.add_patch(bullet)

            ax.text(x + 0.45, item_y + 0.1, label + ":",
                    fontsize=8.8, fontweight='bold', color=TEXT_DARK, fontfamily='sans-serif', zorder=4)
            ax.text(x + 0.45, item_y - 0.12, desc,
                    fontsize=8.0, color=TEXT_MUTED, fontfamily='sans-serif', zorder=4)
            item_y -= 0.58

        # Connecting Arrow between cards
        if i < len(gates) - 1:
            arrow_x = x + card_width + 0.05
            arrow_y = card_y + card_height - 0.55
            ax.annotate("", xy=(arrow_x + spacing - 0.1, arrow_y), xytext=(arrow_x, arrow_y),
                        arrowprops=dict(arrowstyle="-|>", color='#64748B', lw=2.2, mutation_scale=14),
                        zorder=5)
            # "pass" pill badge above arrow
            badge = FancyBboxPatch((arrow_x + (spacing - 0.38)/2, arrow_y + 0.12), 0.38, 0.22,
                                   boxstyle="round,pad=0.02,rounding_size=0.08",
                                   facecolor='#ECFDF5', edgecolor='#10B981', linewidth=0.8, zorder=6)
            ax.add_patch(badge)
            ax.text(arrow_x + spacing/2, arrow_y + 0.23, "PASS",
                    ha='center', va='center', fontsize=6.5, fontweight='bold',
                    color='#059669', fontfamily='sans-serif', zorder=7)

    # Bottom Architecture Summary Bar
    bottom_bar = FancyBboxPatch((0.5, 0.35), 15.0, 0.75,
                                boxstyle="round,pad=0.08,rounding_size=0.12",
                                facecolor='#F1F5F9', edgecolor=BORDER_COLOR, linewidth=1.0)
    ax.add_patch(bottom_bar)

    ax.text(0.7, 0.72, "SECURITY GOVERNANCE:", fontsize=9, fontweight='bold', color=PRIMARY, fontfamily='sans-serif')
    ax.text(3.5, 0.72, "Zero Credentials in VCS", fontsize=8.5, color=TEXT_DARK, fontfamily='sans-serif')
    ax.text(5.9, 0.72, "|", fontsize=9, color='#94A3B8')
    ax.text(6.2, 0.72, "Zero Known High/Crit CVEs", fontsize=8.5, color=TEXT_DARK, fontfamily='sans-serif')
    ax.text(8.9, 0.72, "|", fontsize=9, color='#94A3B8')
    ax.text(9.2, 0.72, "OWASP LLM Guardrails Enforced", fontsize=8.5, color=TEXT_DARK, fontfamily='sans-serif')
    ax.text(12.3, 0.72, "|", fontsize=9, color='#94A3B8')
    ax.text(12.6, 0.72, "Non-Root UID 10001 Images", fontsize=8.5, color=TEXT_DARK, fontfamily='sans-serif')

    # Save to both target locations
    out_paths = [
        "images report/devsecops_pipeline_architecture.png",
        "devsecops_pipeline_architecture.png"
    ]
    for p in out_paths:
        os.makedirs(os.path.dirname(p) if os.path.dirname(p) else '.', exist_ok=True)
        plt.savefig(p, dpi=300, bbox_inches='tight', facecolor=fig.get_facecolor(), edgecolor='none')
        print(f"Generated: {p}")
    plt.close()

if __name__ == '__main__':
    create_devsecops_diagram()
