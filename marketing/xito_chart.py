import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
names=["Xito","Axum","Starlette\nGranian","Starlette\nUvicorn"]
data={"Small JSON":[173099,180861,72835,46406],"Parameters":[161858,175724,65151,40108],"Echo (1 KB JSON)":[100220,99083,32850,31344]}
colors=["#16a34a","#64748b","#94a3b8","#cbd5e1"]
fig,axs=plt.subplots(1,3,figsize=(12,6.75),dpi=160,facecolor="#0f172a")
for ax,(t,v) in zip(axs,data.items()):
    ax.set_facecolor("#0f172a")
    b=ax.bar(names,v,color=colors)
    ax.set_title(t,color="white",fontsize=14)
    for r,x in zip(b,v): ax.text(r.get_x()+r.get_width()/2,x,f"{x/1000:.0f}k",ha="center",va="bottom",color="white",fontsize=11)
    ax.tick_params(colors="white",labelsize=8)
    ax.set_yticks([])
    for s in ax.spines.values(): s.set_visible(False)
fig.suptitle("Xito: requests per second on 8 cores (higher is better)",color="white",fontsize=17)
fig.text(0.5,0.02,"fastapi-startkit.github.io/docs/xito",ha="center",color="#94a3b8")
plt.tight_layout(rect=[0,0.04,1,0.94])
plt.savefig("xito_benchmark.png")
