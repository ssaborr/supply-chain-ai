import matplotlib.pyplot as plt
import matplotlib.patches as patches
from matplotlib.patches import Rectangle
import os

def build_pro_devsecops_diagram():
    # Canvas: 17.5 x 9.2 inches at 300 DPI
    fig = plt.figure(figsize=(17.5, 9.2), dpi=300)
    ax = fig.add_subplot(111)
    
    # Pure white background, zero drop shadows, clean enterprise architectural lines
    fig.patch.set_facecolor('#FFFFFF')
    ax.set_facecolor('#FFFFFF')
    ax.set_xlim(0, 17.5)
    ax.set_ylim(0, 9.2)
    ax.axis('off')

    # Color Palette: Academic / Enterprise Standards (Navy, Slate, Emerald, Crimson)
    C_NAVY_PRIMARY = '#0F2043'  # Institutional Navy Blue
    C_SLATE_HEADER = '#1E293B'  # Deep Slate for Box Headers
    C_CARD_BG      = '#F8FAFC'  # Very Light Slate Tint
    C_WHITE        = '#FFFFFF'
    C_BORDER_DARK  = '#334155'  # Crisp Structural Border
    C_DIVIDER      = '#E2E8F0'  # Clean Table Rule
    C_TEXT_DARK    = '#0F172A'  # Primary Body Text
    C_TEXT_MUTED   = '#475569'  # Secondary Label Text
    C_PASS_GREEN   = '#047857'  # Emerald / Forest Green
    C_FAIL_RED     = '#B91C1C'  # Crimson Red
    C_FAIL_BG      = '#FEF2F2'  # Light Red Tint

    # -------------------------------------------------------------
    # 1. TRIGGER BLOCK (LEFT)
    # -------------------------------------------------------------
    trig_x, trig_y, trig_w, trig_h = 0.5, 3.6, 2.1, 5.2
    
    # Outer box
    ax.add_patch(Rectangle((trig_x, trig_y), trig_w, trig_h, facecolor=C_CARD_BG, edgecolor=C_BORDER_DARK, linewidth=1.3))
    # Header bar
    ax.add_patch(Rectangle((trig_x, trig_y + trig_h - 0.60), trig_w, 0.60, facecolor=C_SLATE_HEADER, edgecolor='none'))
    ax.text(trig_x + trig_w/2, trig_y + trig_h - 0.30, "SOURCE / TRIGGER",
            fontsize=8.8, fontweight='bold', color=C_WHITE, ha='center', va='center', family='sans-serif')

    # Content rows
    lines_trig = [
        ("VCS REPOSITORY", "GitHub (Git VCS)"),
        ("TARGET BRANCH", "main / staging"),
        ("DEVELOPER EVENT", "git push\npull_request"),
        ("CI TRIGGER HOOK", "on: [push, pull_req]"),
        ("HOST RUNNER", "ubuntu-latest\n(Ephemeral VM)")
    ]
    cur_y = trig_y + trig_h - 0.90
    for title, val in lines_trig:
        ax.text(trig_x + 0.12, cur_y, title, fontsize=7.2, fontweight='bold', color=C_NAVY_PRIMARY, family='sans-serif')
        cur_y -= 0.20
        for subline in val.split('\n'):
            is_code = 'git' in subline or 'on:' in subline or 'main' in subline or 'ubuntu' in subline
            ax.text(trig_x + 0.12, cur_y, subline, fontsize=7.4, color=C_TEXT_DARK, family='monospace' if is_code else 'sans-serif')
            cur_y -= 0.21
        ax.plot([trig_x + 0.12, trig_x + trig_w - 0.12], [cur_y + 0.05, cur_y + 0.05], color=C_DIVIDER, linewidth=0.7)
        cur_y -= 0.16

    # Arrow from Trigger to Runner
    # Gap: 2.60 to 3.45 (0.85 inches wide!)
    arr_trig_x1 = trig_x + trig_w
    arr_trig_x2 = 3.45
    arr_y_main = 6.20
    ax.annotate("", xy=(arr_trig_x2, arr_y_main), xytext=(arr_trig_x1, arr_y_main),
                arrowprops=dict(arrowstyle="-|>", color=C_NAVY_PRIMARY, lw=1.8, mutation_scale=13))
    # Uncrowded label placed comfortably 0.22 in above arrow, zero text below
    mid_trig = (arr_trig_x1 + arr_trig_x2) / 2
    ax.text(mid_trig, arr_y_main + 0.22, "Trigger", fontsize=7.2, fontweight='bold',
            color=C_NAVY_PRIMARY, ha='center', va='center', family='sans-serif')

    # -------------------------------------------------------------
    # 2. MAIN RUNNER SWIMLANE (CENTRAL CONTAINER)
    # -------------------------------------------------------------
    runner_x, runner_y, runner_w, runner_h = 3.45, 3.6, 11.2, 5.2
    
    # Outer Runner Box
    ax.add_patch(Rectangle((runner_x, runner_y), runner_w, runner_h, facecolor=C_WHITE, edgecolor=C_NAVY_PRIMARY, linewidth=1.6))
    
    # Runner Top Label Bar
    ax.add_patch(Rectangle((runner_x, runner_y + runner_h - 0.46), runner_w, 0.46, facecolor=C_NAVY_PRIMARY, edgecolor='none'))
    ax.text(runner_x + 0.30, runner_y + runner_h - 0.23, "GITHUB ACTIONS CI PIPELINE  —  SERIAL SECURITY GATES (needs: [prior_gate])",
            fontsize=8.3, fontweight='bold', color=C_WHITE, va='center', family='sans-serif')
    ax.text(runner_x + runner_w - 0.30, runner_y + runner_h - 0.23, "RUNNER: ubuntu-latest",
            fontsize=8.0, color='#CBD5E1', ha='right', va='center', family='sans-serif')

    # -------------------------------------------------------------
    # 3. FOUR GATES INSIDE RUNNER (SPACIOUS & UNCONGESTED)
    # -------------------------------------------------------------
    gates_data = [
        {
            "id": "GATE 1",
            "title": "SECRET AUDITING",
            "tool": "Gitleaks v8.24.0",
            "scope": "Pre-Commit Git Commits",
            "method": "Regex Pattern Matching +\nShannon Entropy (H >= 3.0)",
            "allowlist": ".gitleaksignore hashes\nDelta: HEAD~1..HEAD",
            "blocking": "exit 1 on active secret\nSkip downstream stages"
        },
        {
            "id": "GATE 2",
            "title": "SAST & SCA AUDIT",
            "tool": "Bandit + pip-audit / npm",
            "scope": "Python AST + Dependencies",
            "method": "Bandit static AST visitor\npip-audit against OSV / PyPA\nnpm audit (--audit-level=crit)",
            "allowlist": "SARIF to GitHub Security\nZero High/Critical CVEs",
            "blocking": "exit 1 on known CVE\nSkip downstream stages"
        },
        {
            "id": "GATE 3",
            "title": "TESTS & MLSECOPS",
            "tool": "Pytest + Guardrails",
            "scope": "FastAPI + ReAct AI Agent",
            "method": "22 Automated Pytest suites\nOWASP LLM01: Prompt Injection\nOWASP LLM06: Excessive Agency",
            "allowlist": "100% Pass Rate (22/22)\nInsightFace 2FA Cosine Sim",
            "blocking": "exit 1 on test assertion\nSkip container build"
        },
        {
            "id": "GATE 4",
            "title": "CONTAINER SECURITY",
            "tool": "Docker Buildx + Trivy",
            "scope": "OCI Image & OS Packages",
            "method": "Aqua Security Trivy scan\nCIS Benchmark: Non-root\nDedicated UID 10001 (appuser)",
            "allowlist": "0 Critical / High CVEs\nRead-only root filesystem",
            "blocking": "exit 1 on image CVE\nDiscard unverified image"
        }
    ]

    gate_w = 2.20
    gate_gap = 0.65
    gate_start_x = runner_x + 0.225
    gate_y = runner_y + 0.20
    gate_h = runner_h - 0.86

    gate_centers = []

    for i, g in enumerate(gates_data):
        gx = gate_start_x + i * (gate_w + gate_gap)
        gate_centers.append(gx + gate_w / 2)
        
        # Gate Card Outer Box
        ax.add_patch(Rectangle((gx, gate_y), gate_w, gate_h, facecolor=C_CARD_BG, edgecolor=C_BORDER_DARK, linewidth=1.2))

        # Gate Header Strip (Dark Slate)
        ax.add_patch(Rectangle((gx, gate_y + gate_h - 0.68), gate_w, 0.68, facecolor=C_SLATE_HEADER, edgecolor='none'))
        
        # Gate ID and Title
        ax.text(gx + gate_w/2, gate_y + gate_h - 0.24, g["id"],
                fontsize=8.2, fontweight='bold', color='#38BDF8', ha='center', va='center', family='sans-serif')
        ax.text(gx + gate_w/2, gate_y + gate_h - 0.50, g["title"],
                fontsize=8.5, fontweight='bold', color=C_WHITE, ha='center', va='center', family='sans-serif')

        # Sections inside Gate
        sections = [
            ("TOOLING ENGINE", g["tool"]),
            ("AUDIT SCOPE", g["scope"]),
            ("DETECTION METHOD", g["method"]),
            ("VERIFICATION CRITERIA", g["allowlist"]),
            ("POLICY ENFORCEMENT", g["blocking"])
        ]
        
        cy = gate_y + gate_h - 0.90
        for s_title, s_val in sections:
            ax.text(gx + 0.12, cy, s_title, fontsize=6.8, fontweight='bold', color=C_NAVY_PRIMARY, family='sans-serif')
            cy -= 0.17
            for sv_line in s_val.split('\n'):
                fcolor = C_FAIL_RED if s_title == "POLICY ENFORCEMENT" else (C_PASS_GREEN if s_title == "VERIFICATION CRITERIA" else C_TEXT_DARK)
                fweight = 'bold' if s_title in ["POLICY ENFORCEMENT", "VERIFICATION CRITERIA"] else 'normal'
                ax.text(gx + 0.12, cy, sv_line, fontsize=7.0, color=fcolor, fontweight=fweight, family='sans-serif')
                cy -= 0.19
            
            # Divider line
            ax.plot([gx + 0.1, gx + gate_w - 0.1], [cy + 0.05, cy + 0.05], color=C_DIVIDER, linewidth=0.6)
            cy -= 0.09

        # Directional Arrow between consecutive gates
        # Gap is a generous 0.65 inches!
        if i < len(gates_data) - 1:
            arr_start_x = gx + gate_w
            arr_end_x = arr_start_x + gate_gap
            mid_arrow = (arr_start_x + arr_end_x) / 2
            
            # Arrow line
            ax.annotate("", xy=(arr_end_x, arr_y_main), xytext=(arr_start_x, arr_y_main),
                        arrowprops=dict(arrowstyle="-|>", color=C_PASS_GREEN, lw=1.8, mutation_scale=13))
            
            # Single clean PASS label 0.22 in above arrow, zero text below
            ax.text(mid_arrow, arr_y_main + 0.22, "PASS", fontsize=7.2, fontweight='bold',
                    color=C_PASS_GREEN, ha='center', va='center', family='sans-serif')

    # -------------------------------------------------------------
    # 4. OUTPUT / DEPLOYMENT BLOCK (RIGHT)
    # -------------------------------------------------------------
    out_x, out_y, out_w, out_h = 15.45, 3.6, 1.60, 5.2
    
    # Outer box
    ax.add_patch(Rectangle((out_x, out_y), out_w, out_h, facecolor=C_CARD_BG, edgecolor=C_PASS_GREEN, linewidth=1.5))
    # Header bar
    ax.add_patch(Rectangle((out_x, out_y + out_h - 0.60), out_w, 0.60, facecolor=C_PASS_GREEN, edgecolor='none'))
    ax.text(out_x + out_w/2, out_y + out_h - 0.30, "VERIFIED ARTIFACT",
            fontsize=7.8, fontweight='bold', color=C_WHITE, ha='center', va='center', family='sans-serif')

    lines_out = [
        ("RELEASE STATUS", "APPROVED\n(4/4 GATES)"),
        ("CONTAINER IMAGE", "supply-chain-backend\nTag: :latest / :sha"),
        ("SECURITY CONTEXT", "Non-root: appuser\nUID: 10001 | No sudo"),
        ("COMPLIANCE", "SARIF uploaded to\nGitHub Security Tab"),
        ("TARGET PLATFORM", "Docker Engine\nStaging / Production")
    ]
    cur_y = out_y + out_h - 0.90
    for title, val in lines_out:
        ax.text(out_x + 0.10, cur_y, title, fontsize=6.8, fontweight='bold', color=C_PASS_GREEN if "STATUS" in title else C_NAVY_PRIMARY, family='sans-serif')
        cur_y -= 0.20
        for subline in val.split('\n'):
            fcolor = C_PASS_GREEN if "APPROVED" in subline else C_TEXT_DARK
            fweight = 'bold' if "APPROVED" in subline else 'normal'
            ax.text(out_x + 0.10, cur_y, subline, fontsize=7.0, color=fcolor, fontweight=fweight, family='monospace' if ':' in subline and 'Non-root' not in subline else 'sans-serif')
            cur_y -= 0.21
        ax.plot([out_x + 0.10, out_x + out_w - 0.10], [cur_y + 0.05, cur_y + 0.05], color=C_DIVIDER, linewidth=0.7)
        cur_y -= 0.16

    # Arrow from Gate 4 to Output Artifact
    # Gap: 14.65 to 15.45 (0.80 inches wide!)
    g4_right = runner_x + runner_w
    arr_out_mid = (g4_right + out_x) / 2
    ax.annotate("", xy=(out_x, arr_y_main), xytext=(g4_right, arr_y_main),
                arrowprops=dict(arrowstyle="-|>", color=C_PASS_GREEN, lw=1.8, mutation_scale=13))
    # Single clean PASS label 0.22 in above arrow, zero text below
    ax.text(arr_out_mid, arr_y_main + 0.22, "PASS", fontsize=7.2, fontweight='bold',
            color=C_PASS_GREEN, ha='center', va='center', family='sans-serif')

    # -------------------------------------------------------------
    # 5. FAILURE REMEDIATION BUS (BOTTOM SWIMLANE)
    # -------------------------------------------------------------
    bus_x, bus_y, bus_w, bus_h = 0.5, 0.50, 16.55, 2.35
    
    # Outer Failure Bus
    ax.add_patch(Rectangle((bus_x, bus_y), bus_w, bus_h, facecolor=C_FAIL_BG, edgecolor=C_FAIL_RED, linewidth=1.3, linestyle='--'))
    
    # Left vertical tag
    ax.add_patch(Rectangle((bus_x, bus_y), 0.35, bus_h, facecolor=C_FAIL_RED, edgecolor='none'))
    ax.text(bus_x + 0.18, bus_y + bus_h/2, "BLOCKING POLICY", fontsize=8.0, fontweight='bold', color=C_WHITE,
            rotation=90, ha='center', va='center', family='sans-serif')

    # Left Overview Block (strictly contained within x = 0.95 to 3.3)
    left_info_x = bus_x + 0.48
    ax.text(left_info_x, bus_y + bus_h - 0.30, "ENFORCEMENT BUS",
            fontsize=8.4, fontweight='bold', color=C_FAIL_RED, family='sans-serif')
    ax.text(left_info_x, bus_y + bus_h - 0.54, "Exit Code != 0",
            fontsize=7.4, fontweight='bold', color=C_TEXT_DARK, family='sans-serif')
    ax.text(left_info_x, bus_y + bus_h - 0.82, "Fail-Closed Rule:",
            fontsize=7.0, fontweight='bold', color=C_NAVY_PRIMARY, family='sans-serif')
    policy_bullets = [
        "- Halts CI immediately",
        "- Downstream skipped",
        "- GitHub PR fails",
        "- Merge blocked"
    ]
    p_y = bus_y + bus_h - 1.06
    for b in policy_bullets:
        ax.text(left_info_x, p_y, b, fontsize=6.8, color=C_TEXT_MUTED, family='sans-serif')
        p_y -= 0.22

    # Four Remediation action cards Aligned EXACTLY Under Each Gate Center
    action_w = 2.20
    action_h = 1.65
    action_y = bus_y + 0.30
    
    actions = [
        ("GATE 1 BREACH", "Secret Leak Detected",
         "VCS commit rejected & PR blocked\nDifferential delta contains token\nAction: Revoke & rotate credential\nAdd fingerprint to .gitleaksignore"),
        ("GATE 2 BREACH", "Known CVE / SAST Flaw",
         "SARIF report sent to Security Tab\nHigh/Critical vulnerability flagged\nAction: Upgrade dependencies in PR\nRe-run pip-audit and npm audit"),
        ("GATE 3 BREACH", "ML Guardrail Failure",
         "Pytest suite terminates with exit 1\nPrompt injection / RBAC regression\nAction: Fix security guardrail logic\nEnsure 100% test suite pass"),
        ("GATE 4 BREACH", "Container CVE Detected",
         "Trivy scan detects OS/lib CVE\nDocker artifact rejected & discarded\nAction: Re-base on patched image\nVerify non-root UID 10001 context")
    ]
    
    for idx, (a_tag, a_sub, a_desc) in enumerate(actions):
        gx_center = gate_centers[idx]
        ax_x = gx_center - action_w / 2
        
        # Clean white card inside failure bus
        ax.add_patch(Rectangle((ax_x, action_y), action_w, action_h, facecolor=C_WHITE, edgecolor='#FCA5A5', linewidth=1.0))
        # Two clean, uncrowded header lines with plenty of padding
        ax.text(ax_x + 0.12, action_y + action_h - 0.22, a_tag, fontsize=7.0, fontweight='bold', color=C_FAIL_RED, family='sans-serif')
        ax.text(ax_x + 0.12, action_y + action_h - 0.42, a_sub, fontsize=6.8, fontweight='bold', color=C_TEXT_DARK, family='sans-serif')
        
        ay = action_y + action_h - 0.66
        for line in a_desc.split('\n'):
            ax.text(ax_x + 0.12, ay, line, fontsize=6.4, color=C_TEXT_MUTED if 'Action:' in line or 'Baseline:' in line or 'Verify' in line else C_TEXT_DARK, family='sans-serif')
            ay -= 0.21

        # Direct downward dashed red arrow dropping from runner bottom directly into action card top
        drop_top = runner_y
        drop_bottom = action_y + action_h
        ax.annotate("", xy=(gx_center, drop_bottom), xytext=(gx_center, drop_top),
                    arrowprops=dict(arrowstyle="-|>", color=C_FAIL_RED, lw=1.4, linestyle="--", mutation_scale=11))
        
        # Centered label on a white badge in the OPEN AIR between runner and failure bus
        # Space between runner bottom (3.60) and failure bus top (2.85) is 0.75 in!
        # y = 3.22 sits completely clear in the middle of this open air!
        ax.text(gx_center, 3.22, "FAIL (exit 1)",
                fontsize=6.2, fontweight='bold', color=C_FAIL_RED, family='monospace',
                ha='center', va='center',
                bbox=dict(boxstyle='round,pad=0.22', facecolor='#FFFFFF', edgecolor=C_FAIL_RED, linewidth=0.7))

    # Save to high-resolution targets (300 DPI)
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
    build_pro_devsecops_diagram()
