"""Draw the three panels from the saved estimates, without reading any raw logs."""
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
from matplotlib import font_manager, pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator
import pandas as pd

OUT = Path(__file__).resolve().parents[1] / "results/or4ai_information"
FONTS = ("Microsoft YaHei", "Noto Sans CJK SC", "PingFang SC", "SimHei")


def main():
    font = next((f for f in FONTS if f in {x.name for x in font_manager.fontManager.ttflist}), None)
    if not font:
        raise RuntimeError("Install a Simplified Chinese font, e.g. Noto Sans CJK SC")
    ink, muted = "#142f48", "#485e72"
    colors = ("#2461a6", "#bd501c")
    plt.rcParams.update({"font.family": font, "axes.unicode_minus": False, "font.size": 11,
                         "text.color": ink, "ytick.color": ink, "xtick.color": muted})
    params = pd.read_csv(OUT/"current_estimates.csv", index_col="parameter")
    changes = pd.read_csv(OUT/"behavior_contrasts.csv").set_index(["metric","info","rule","goal"])
    fig, axes = plt.subplots(1, 3, figsize=(14.7, 5.5))
    fig.subplots_adjust(left=.069, right=.98, bottom=.257, top=.727, wspace=.27)
    fig.text(.019,.904,"信息可见性与团队协调",size=21,weight="bold")
    fig.text(.98,.917,"正式实验 v1    /    gpt-6-luna    /    30 条共同路径",ha="right",color=muted)
    for j,ax in enumerate(axes):
        title,unit = [("A   队友收益相对权重","α，合并一票与全票"),
                      ("B   公开后每轮团队产出变化","公开减私有，产出单位"),
                      ("C   公开后投票分歧率变化","公开减私有，百分点")][j]
        ax.set_title(title,loc="left",fontweight="bold",pad=27,fontsize=14)
        ax.set_xlabel(unit,labelpad=8,color=muted)
        ax.set_yticks([2,1,0],["自利 S","中性 N","团队 T"] if j==0 else ["S","N","T"])
        ax.set_ylim(-.5,2.5)
        ax.tick_params(length=0,pad=6)
        ax.xaxis.set_major_locator(MaxNLocator(nbins=5))
        ax.grid(axis="x",color="#e1e9ef",linewidth=.75)
        ax.spines[:].set_visible(False)
        for y in (.5,1.5):
            ax.axhline(y,color="#d3dce2",lw=.65)
        if j:
            ax.axvline(0,color="#6a7f91",lw=1.1)
        labels = ("私有","公开") if not j else ("一票 PC","全票 PP")
        markers = ("o","D")
        handles=[]
        for r in range(2):
            handles.append(Line2D([0],[0],marker=markers[r],ms=7,lw=1.7,color=colors[r],label=labels[r]))
            for rank,g in enumerate("SNT"):
                if j==0:
                    row = params.loc["alpha|" + ("private","public")[r] + "|" + g]
                else:
                    row = changes.loc[("output" if j==1 else "disagree","public-private",("1","4")[r],g)]
                x,lo,hi = row[["estimate","low","high"]].to_numpy(dtype=float)*(100 if j==2 else 1)
                y=2-rank+.18-r*.36
                ax.plot([lo,hi],[y,y],lw=2,color=colors[r],solid_capstyle="round")
                ax.plot(x,y,marker=markers[r],ms=8,color=colors[r],mec="white",mew=.8)
        ax.legend(handles=handles,loc="lower left",bbox_to_anchor=(0,1.0),ncol=2,
                  frameon=False,fontsize=10,borderaxespad=0)
        ax.margins(x=.075)
    fig.text(.02,.053,"线段为 95% 配对路径区间。A 按信息和门槛共享延续策略，重抽 400 次。B、C 重抽 10,000 次。分歧率为可投票轮中出现 1 至 3 张赞成票的比例。",color=muted,fontsize=10)
    fig.savefig(OUT/"overview.png",dpi=165,facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    main()
