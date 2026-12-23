"""Draw the scoring chart from the points the code really uses: pip install matplotlib, python docs/scoring_chart.py"""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent))
from leads.score import POINTS, SIGNALS

order = sorted(SIGNALS, key=lambda s: max(p[s] for p in POINTS.values()))
y = np.arange(len(order))
plt.rcParams.update({"font.size": 11, "axes.spines.top": False, "axes.spines.right": False, "figure.dpi": 150})
fig, ax = plt.subplots(figsize=(8.5, 4.4))
for service, shift, colour in (("website", .2, "#B45309"), ("booking app", -.2, "#94A3B8")):
    ax.bar_label(ax.barh(y + shift, [POINTS[service][s] for s in order], .38, color=colour, label=f"Selling a {service}"), padding=3, fontsize=9)
ax.set_yticks(y, [s.capitalize() for s in order])
ax.set(title="Points each signal adds to a lead's score", xlabel="Points (a lead's total is capped at 100)")
ax.legend(frameon=False, loc="lower right")
fig.tight_layout()
fig.savefig(HERE / "scoring.png")
