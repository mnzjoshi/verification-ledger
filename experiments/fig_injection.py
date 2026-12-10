import pandas as pd, matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt, numpy as np
plt.rcParams.update({"font.family":"DejaVu Sans","font.size":8,"hatch.linewidth":0.6})
import matplotlib.font_manager as fm
if any("Arial" in f.name or "Liberation Sans" in f.name for f in fm.fontManager.ttflist):
    plt.rcParams["font.family"]=["Liberation Sans"]
g=pd.read_csv("results/injection_summary.csv")
order=["F1_delete_one","F2_delete_1to3","F3_stage_abort","F4_printonly_stage","F5_pass_to_note","F6_pass_to_fail",
       "F7_duplicate_stage","F8_gate_write_lost","F9_unspecified_omission","F10_stale_evidence","F11_wrong_value_kept_pass"]
lab=["F1","F2","F3","F4","F5","F6","F7","F8","F9","F10","F11"]
fig,axes=plt.subplots(2,1,figsize=(174/25.4,4.9),sharex=True)
for ax,run,tag in zip(axes,["July","October"],["(a)","(b)"]):
    d=g[g.run==run].set_index("fault").loc[order]
    x=np.arange(len(order)); w=0.26
    for k,(col,name,fc,h) in enumerate([("G0_detect","Failure-count gate","white","////"),("GS_detect","Step-level gate","0.7",""),("GC_detect","Coverage gate","black","")]):
        ax.bar(x+(k-1)*w,d[col]*100,w,facecolor=fc,edgecolor="black",linewidth=0.6,hatch=h,label=name)
    ax.set_ylim(0,105); ax.set_ylabel("Detected (%)"); ax.set_yticks([0,25,50,75,100])
    ax.text(0.0,1.03,f"{tag} {run} 2026 ledger",transform=ax.transAxes,va="bottom",ha="left")
    ax.spines[["top","right"]].set_visible(False)
axes[1].set_xticks(np.arange(len(order))); axes[1].set_xticklabels(lab)
axes[1].set_xlabel("Injected fault class")
axes[0].legend(loc="upper center",bbox_to_anchor=(0.5,1.32),ncol=3,frameon=False)
fig.tight_layout(); fig.savefig("paper/fig2_injection.png",dpi=300); print("ok")
