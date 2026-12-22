# %% [markdown]
# # UK clothing trade, 2016–2025
# Quantitative analysis of HMRC Overseas Trade Statistics (HS61 and HS62).
# The supplied aggregated workbook is the input. All values are nominal GBP.
# RQ1: trade values, category differences, trends and recurring month effects.
# RQ2: changes in annual geographical partner composition.
# H1: non-zero underlying trends; H2: recurring seasonal differences.
# Use the four series individually (120 months each), not millions of source records.
# %%
from pathlib import Path
import calendar
import hashlib
import sys
import platform
import numpy as np
import pandas as pd
import scipy
from scipy import stats
import matplotlib
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick

ROOT = Path.cwd()
SOURCE = ROOT / "HMRC UK Clothing Imports Exports 2016_2025.xlsx"
TABLES, FIGURES = ROOT / "tables", ROOT / "figures"
TABLES.mkdir(exist_ok=True)
FIGURES.mkdir(exist_ok=True)
GBP = "Trade value GBP"
ALPHA = 0.05
FLOWS = ["Import", "Export"]
CHAPTERS = ["61", "62"]
SERIES = [(h, f) for f in FLOWS for h in CHAPTERS]
MONTHS = list(calendar.month_abbr)[1:]
COLORS = {"61": "#286B91", "62": "#BB633B", "Import": "#286B91", "Export": "#BB633B"}
pd.set_option("display.max_columns", 20)
pd.set_option("display.width", 180)
plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
                     "figure.dpi": 120, "savefig.dpi": 300})
print("Python", platform.python_version())
print("NumPy", np.__version__, "| pandas", pd.__version__, "| SciPy", scipy.__version__,
      "| matplotlib", matplotlib.__version__)
print("Input SHA256:", hashlib.sha256(SOURCE.read_bytes()).hexdigest())

def out(name, df, preview=None):
    """Write full numeric CSV; print a compact preview for the notebook."""
    df.to_csv(TABLES / (name + ".csv"), index=False, float_format="%.10g")
    print(name, "| rows:", len(df))
    print((df if preview is None else df.head(preview)).to_string(index=False, float_format=lambda x: f"{x:.6g}"))

def save_fig(name, fig):
    path = FIGURES / (name + ".png")
    fig.savefig(path, bbox_inches="tight", facecolor="white")
    # Show saved plots in an interactive Jupyter session and in sequential execution.
    if "_capture_figure" in globals():
        _capture_figure(path)
    else:
        try:
            from IPython.display import display, Image
            if "ipykernel" in sys.modules:
                display(Image(filename=str(path)))
        except ImportError:
            pass
    plt.close(fig)

def read_sheet(sheet, dtype=None, keep_default_na=True):
    return pd.read_excel(SOURCE, sheet_name=sheet, dtype=dtype,
                         keep_default_na=keep_default_na)

# %% [markdown]
# ## 1. Input checks and reconciliation
# Monthly, annual, matched and category totals must agree with the annual partner detail.
# The trade-value variable is complete. Net mass is not used because underlying mass
# reporting is incomplete. The duplicate source archive exclusion is documented in
# the workbook; original archives were not supplied for independent reprocessing.
# %%
m = read_sheet("Monthly Trade", {"HS": str, "Period YYYYMM": str})
annual_source = read_sheet("Annual Trade", {"HS": str})
matched_source = read_sheet("Matched Imports Exports", {"HS": str, "Period": str})
categories = read_sheet("Monthly Record Categories", {"HS": str, "Period": str})
# Preserve NA (Namibia) as a literal partner code rather than parsing it as missing.
p = read_sheet("Partner Annual Detail", {"HS": str, "Partner code": str,
                                        "Suppression flag": str}, keep_default_na=False)
p[GBP] = pd.to_numeric(p[GBP], errors="raise")
m["Date"] = pd.to_datetime(m["Period YYYYMM"], format="%Y%m")
m = m.sort_values(["HS", "Trade flow", "Date"]).reset_index(drop=True)
keys = ["Year", "Month", "HS", "Trade flow"]
expected = pd.MultiIndex.from_product([range(2016, 2026), range(1, 13),
                                     CHAPTERS, FLOWS], names=keys)
actual = pd.MultiIndex.from_frame(m[keys])
g = m.groupby(["Year","HS","Trade flow"])[GBP].sum().sort_index()
a = annual_source.groupby(["Year","HS","Trade flow"])[GBP].sum().sort_index()
p_tot = p.rename(columns={"Flow":"Trade flow"}).groupby(
    ["Year","HS","Trade flow"])[GBP].sum().sort_index()
mon = m.groupby(["Period YYYYMM","HS","Trade flow"])[GBP].sum().sort_index()
cat = categories.rename(columns={"Flow":"Trade flow","Period":"Period YYYYMM"}).groupby(
    ["Period YYYYMM","HS","Trade flow"])[GBP].sum().sort_index()
mat = m.pivot(index=["Period YYYYMM","HS"], columns="Trade flow", values=GBP).sort_index()
ms = matched_source.set_index(["Period","HS"]).sort_index()
checks = [
    ("Expected monthly observations",len(expected),len(actual)),
    ("Missing keys",0,len(expected.difference(actual))),
    ("Unexpected keys",0,len(actual.difference(expected))),
    ("Duplicate monthly keys",0,int(actual.duplicated().sum())),
    ("Blank trade values",0,int(m[GBP].isna().sum())),
    ("Non-positive trade values",0,int((m[GBP] <= 0).sum())),
    ("Date inconsistent with year/month",0,int(((m.Date.dt.year!=m.Year)|(m.Date.dt.month!=m.Month)).sum())),
    ("Monthly to annual value discrepancy GBP",0,int((g-a).abs().sum())),
    ("Annual to partner value discrepancy GBP",0,int((g-p_tot).abs().sum())),
    ("Monthly to record-category discrepancy GBP",0,int((mon-cat).abs().sum())),
    ("Matched import discrepancy GBP",0,int((mat.Import.to_numpy()-ms["Imports GBP"].to_numpy()).__abs__().sum())),
    ("Matched export discrepancy GBP",0,int((mat.Export.to_numpy()-ms["Exports GBP"].to_numpy()).__abs__().sum())),
    ("Matched balance discrepancy GBP",0,int((ms["Exports GBP"]-ms["Imports GBP"]-ms["Trade balance GBP"]).abs().sum())),
    ("Import source-record count",3070932,int(m.loc[m["Trade flow"]=="Import","Source records"].sum())),
    ("Export source-record count",1819157,int(m.loc[m["Trade flow"]=="Export","Source records"].sum()))
]
audit = pd.DataFrame(checks, columns=["Check","Expected","Observed"])
audit["Result"] = np.where(audit.Expected==audit.Observed,"Pass","Fail")
out("01_validation",audit)
assert (audit.Result=="Pass").all()
assert len(ms)==240 and len(a)==40 and len(p)==7753
print("Incomplete mass coverage in monthly rows:", int((m["Records with mass"]<m["Source records"]).sum()))
print("Part of this analysis relies on aggregated data; raw source extraction is not independently audited.")

# %% [markdown]
# ## 2. Descriptive statistics, annual trends and trade balance (RQ1)
# Variation is measured across monthly values in GBP million. Annual values sum twelve
# months. Trade balance is exports less imports; annual growth uses the preceding
# year as denominator. A negative balance indicates imports exceed exports.
# %%
m["Value GBP m"] = m[GBP]/1e6
des = m.groupby(["HS","Trade flow"])["Value GBP m"].agg(
    N="size",Mean="mean",SD="std",Median="median",Min="min",Max="max").reset_index()
des["CV pct"] = des.SD/des.Mean*100
out("02_monthly_descriptives_gbp_m", des)
annual = m.groupby(["Year","HS","Trade flow"],as_index=False).agg(**{GBP:(GBP,"sum")})
annual["GBP bn"] = annual[GBP]/1e9
annual = annual.sort_values(["HS","Trade flow","Year"])
annual["YoY pct"] = annual.groupby(["HS","Trade flow"])[GBP].pct_change(fill_method=None)*100
out("03_annual_by_category",annual,8)
tot = annual.groupby(["Year","Trade flow"])[GBP].sum().unstack().reset_index()
tot["Balance GBP"] = tot.Export-tot.Import
tot["Import YoY pct"] = tot.Import.pct_change(fill_method=None)*100
tot["Export YoY pct"] = tot.Export.pct_change(fill_method=None)*100
out("04_annual_totals_balance",tot)
ab = annual.pivot(index=["Year","HS"],columns="Trade flow",values=GBP).reset_index()
ab["Balance GBP"] = ab.Export-ab.Import
out("05_annual_category_balance",ab,8)
shares = annual.copy()
shares["Category share pct"] = shares[GBP]/shares.groupby(["Year","Trade flow"])[GBP].transform("sum")*100
out("06_category_shares",shares,8)

fig, axs = plt.subplots(2, 1, figsize=(10,6.7), sharex=True, layout="constrained")
for ax,flow in zip(axs,FLOWS):
    for hs in CHAPTERS:
        q=m[(m.HS==hs)&(m["Trade flow"]==flow)]
        ax.plot(q.Date,q["Value GBP m"],lw=1.35,color=COLORS[hs],label="HS"+hs)
    ax.set(title=flow+"s",ylabel="£ million")
    ax.grid(axis="y",alpha=.2)
    ax.axvline(pd.Timestamp("2021-01-01"),ls="--",c=".50",lw=.9,label="Jan 2021")
    ax.axvline(pd.Timestamp("2022-01-01"),ls=":",c=".50",lw=.9,label="Jan 2022")
    ax.set_xlim(pd.Timestamp("2016-01-01"),pd.Timestamp("2025-12-31"))
    ax.legend(frameon=False,ncol=4,loc="upper left",fontsize=9)
axs[0].set_title("Monthly imports by clothing category (nominal values)")
axs[1].set_title("Monthly exports by clothing category (nominal values)")
save_fig("01_monthly_trade",fig)

fig, ax = plt.subplots(figsize=(9,4.8), layout="constrained")
ax.plot(tot.Year,tot.Import/1e9,"o-",label="Imports",color=COLORS["Import"])
ax.plot(tot.Year,tot.Export/1e9,"o-",label="Exports",color=COLORS["Export"])
ax.bar(tot.Year,tot["Balance GBP"]/1e9,color="#88929E",alpha=.75,label="Trade balance")
ax.axhline(0,color=".3",lw=.8); ax.set(xticks=tot.Year,ylabel="£ billion",
    title="UK clothing trade and balance, HS61 + HS62")
ax.legend(frameon=False,ncol=3); ax.grid(axis="y",alpha=.2)
save_fig("02_annual_trade_balance",fig)

fig, axs=plt.subplots(1,2,figsize=(10,4.2),sharey=True,layout="constrained")
for ax,flow in zip(axs,FLOWS):
    q=shares[shares["Trade flow"]==flow].pivot(index="Year",columns="HS",values="Category share pct")
    ax.bar(q.index,q["61"],color=COLORS["61"],label="HS61")
    ax.bar(q.index,q["62"],bottom=q["61"],color=COLORS["62"],label="HS62")
    ax.set(title=flow+"s",xticks=q.index[::2],ylim=(0,100))
    ax.yaxis.set_major_formatter(mtick.PercentFormatter())
axs[0].set_ylabel("Share of trade value"); axs[1].legend(frameon=True,facecolor="white",framealpha=.95,loc="lower right")
fig.suptitle("Category shares of annual clothing trade")
save_fig("03_category_shares",fig)

# %% [markdown]
# ## 3. Descriptive seasonality (RQ1)
# Divide monthly value by its own calendar-year monthly mean before averaging across
# years. This reduces the effect of different average levels across the ten years.
# Index 100 denotes the annual monthly mean. This index is descriptive, not a
# hypothesis test, and preserves all ten years, including disruption periods.
# %%
s = m.copy()
s["Seasonal index"] = 100*s[GBP]/s.groupby(["Year","HS","Trade flow"])[GBP].transform("mean")
season = s.groupby(["HS","Trade flow","Month"],as_index=False).agg(
    **{"Mean index":("Seasonal index","mean"),"SD index":("Seasonal index","std"),"Years":("Year","nunique")})
out("07_seasonal_indices",season,12)
fig, axs = plt.subplots(1,2,figsize=(10,4.2),sharey=True,layout="constrained")
for ax,flow in zip(axs,FLOWS):
    for hs in CHAPTERS:
        q=season[(season.HS==hs)&(season["Trade flow"]==flow)]
        ax.plot(q.Month,q["Mean index"],"o-",color=COLORS[hs],label="HS"+hs)
    ax.set(title=flow+"s",xticks=range(1,13),xticklabels=MONTHS)
    ax.axhline(100,ls="--",lw=.9,color=".4")
    ax.grid(axis="y",alpha=.2); ax.tick_params(axis="x",rotation=40); ax.legend(frameon=False)
axs[0].set_ylabel("Index (annual monthly mean = 100)")
fig.suptitle("Average within-year monthly seasonal profile")
save_fig("04_seasonality",fig)

# %% [markdown]
# ## 4. Unit-root screening
# Augmented Dickey–Fuller regression: change in log values on lagged log value and
# 12 lagged changes, with a constant and a time trend for log levels. The first
# difference is screened with a constant. Twelve lags are fixed to reflect monthly
# frequency. Conventional ADF p-values are not ordinary t p-values. Here the
# left-tail null distribution is simulated from 5,000 Gaussian random walks of
# matching sample length and specification (fixed seed). These are Monte Carlo
# reference p-values, not the MacKinnon p-values from statsmodels. Structural breaks,
# seasonality and small sample size can affect power; non-rejection is not proof.
# %%
def adf_stat(y, lags=12, trend=True):
    y=np.asarray(y,dtype=float); dy=np.diff(y)
    t=np.arange(lags+1,len(y))
    X=np.column_stack([np.ones(len(t)),y[t-1]] + ([t] if trend else []) +
                      [dy[t-j-1] for j in range(1,lags+1)])
    target=dy[t-1]
    b=np.linalg.lstsq(X,target,rcond=None)[0]; e=target-X@b
    v=(e@e)/(len(target)-X.shape[1])*np.linalg.inv(X.T@X)
    return float(b[1]/np.sqrt(v[1,1]))

rng=np.random.default_rng(1783)
SIM=5000
nulls={}
for n,trend in [(120,True),(119,False)]:
    nulls[(n,trend)]=np.array([adf_stat(np.cumsum(rng.normal(size=n)),12,trend) for _ in range(SIM)])
adf_rows=[]
for hs,flow in SERIES:
    y=np.log(m[(m.HS==hs)&(m["Trade flow"]==flow)][GBP].to_numpy())
    for label,values,trend in [("Log level",y,True),("First log difference",np.diff(y),False)]:
        stat=adf_stat(values,12,trend)
        null=nulls[(len(values),trend)]
        pv=(1+np.sum(null<=stat))/(SIM+1)
        adf_rows.append([hs,flow,label,len(values),12,stat,np.quantile(null,.05),pv,
                         "Reject unit root" if pv<ALPHA else "Do not reject unit root"])
adf=pd.DataFrame(adf_rows,columns=["HS","Flow","Transformation","Input N","ADF lags",
                                   "ADF t","Simulated 5% critical value","Monte Carlo p","Decision"])
out("08_adf_screening",adf)

# %% [markdown]
# ## 5. Hypothesis tests: trend and recurring month effects
# Primary specification is the first difference of a log-level model:
# Delta log(value[t]) = beta + sum(gamma_m * Delta D_m[t]) +
# reporting-step differences + error[t].
# D_m are February–December month dummies; January is the reference. Difference
# both outcome and dummies to retain the interpretation of recurring month
# effects in log levels. H1 tests beta=0 (constant underlying monthly log drift);
# H2 jointly tests the 11 seasonal coefficients =0. Use OLS with Newey–West HAC
# covariance (Bartlett weights, 12 lags, n/(n-k) correction), t and approximate F
# inference, and Holm-adjusted p values across the four series within each family.
# This protects against potential stochastic trends, not every form of misspecification.
# Baseline adjusted for January 2021 and January 2022 step changes in both flows,
# because comparability and trade disruption can spill across both directions.
# Single-period pulse coefficients are nuisance adjustments, not reliable tests of break size.
# These terms do not identify Brexit effects. The log-level model is sensitivity
# only, because unit-root concerns may make level inference unreliable.
# %%
def hac_fit(y,X,lag=12):
    y=np.asarray(y,float); X=np.asarray(X,float)
    n,k=X.shape
    assert np.linalg.matrix_rank(X)==k and n>k
    inv=np.linalg.inv(X.T@X)
    b=inv@X.T@y; e=y-X@b
    Z=X*e[:,None]
    meat=Z.T@Z
    for l in range(1,lag+1):
        z=Z[l:].T@Z[:-l]
        meat+=(1-l/(lag+1))*(z+z.T)
    V=(n/(n-k))*inv@meat@inv
    V=(V+V.T)/2
    se=np.sqrt(np.diag(V)); t=b/se; pv=2*stats.t.sf(np.abs(t),n-k)
    assert np.isfinite(se).all() and (se>0).all()
    return dict(b=b,e=e,V=V,se=se,t=t,p=pv,n=n,k=k,X=X,y=y,
                r2=1-(e@e)/np.sum((y-y.mean())**2))

def joint_test(fit,indices):
    b=fit["b"][indices]; V=fit["V"][np.ix_(indices,indices)]
    assert np.linalg.matrix_rank(V)==len(indices)
    f=float(b@np.linalg.solve(V,b)/len(indices))
    return f, float(stats.f.sf(f,len(indices),fit["n"]-fit["k"]))

def holm(pvals):
    pvals=np.asarray(pvals); order=np.argsort(pvals)
    adj=np.maximum.accumulate((len(pvals)-np.arange(len(pvals)))*pvals[order])
    result=np.empty(len(pvals)); result[order]=np.minimum(adj,1)
    return result

def model(q,kind="diff",steps=True,covid=False,lag=12,value=GBP):
    q=q.sort_values("Date"); dates=q.Date
    y=np.log(q[value].to_numpy())
    months=dates.dt.month.to_numpy()
    D=np.column_stack([(months==i).astype(float) for i in range(2,13)])
    names=["Trend per month"]+list(MONTHS[1:])
    z=[D]
    if steps:
        S=np.column_stack([(dates>=pd.Timestamp(d)).astype(float) for d in ["2021-01-01","2022-01-01"]])
        z.append(S); names+=["Jan 2021 step","Jan 2022 step"]
    if covid:
        # A temporary level indicator; only a robustness specification.
        C=((dates>=pd.Timestamp("2020-04-01"))&(dates<=pd.Timestamp("2020-06-01"))).astype(float).to_numpy()
        z.append(C[:,None]); names+=["Apr–Jun 2020 level"]
    Z=np.column_stack(z)
    if kind=="diff":
        X=np.column_stack([np.ones(len(y)-1),np.diff(Z,axis=0)])
        y=np.diff(y)
    else:
        X=np.column_stack([np.ones(len(y)),np.arange(len(y)),Z])
        names=["Intercept"]+names
    fit=hac_fit(y,X,lag)
    fit["names"]=names; fit["trend_ix"]=names.index("Trend per month")
    fit["season_ix"]=[names.index(x) for x in MONTHS[1:]]
    return fit

def record_fit(fit,hs,flow,label):
    i=fit["trend_ix"]; b=fit["b"][i]; se=fit["se"][i]
    critical=stats.t.ppf(.975,fit["n"]-fit["k"])
    f,p=joint_test(fit,fit["season_ix"])
    return {"HS":hs,"Flow":flow,"Model":label,"N":fit["n"],"Parameters":fit["k"],
            "Trend beta log/month":b,"HAC SE":se,"Trend t":fit["t"][i],
            "Annualised drift pct":100*np.expm1(12*b),
            "Annualised CI low pct":100*np.expm1(12*(b-critical*se)),
            "Annualised CI high pct":100*np.expm1(12*(b+critical*se)),
            "H1 p":fit["p"][i],"H2 Wald F":f,"H2 df1":11,
            "H2 df2":fit["n"]-fit["k"],"H2 p":p,"Model R2":fit["r2"]}

primary_rows=[]; coef_rows=[]; season_est=[]; fits={}
for hs,flow in SERIES:
    q=m[(m.HS==hs)&(m["Trade flow"]==flow)]
    f=model(q); fits[(hs,flow)]=f
    primary_rows.append(record_fit(f,hs,flow,"First-difference, 2 reporting steps, HAC12"))
    crit=stats.t.ppf(.975,f["n"]-f["k"])
    for name,b,se,t,pv in zip(f["names"],f["b"],f["se"],f["t"],f["p"]):
        # Reporting steps enter the differenced regression as single-period pulses.
        # Treat estimates as nuisance adjustments; do not infer their significance.
        if "step" in name:
            coef_rows.append([hs,flow,name,b,np.nan,np.nan,np.nan,np.nan,np.nan])
        else:
            coef_rows.append([hs,flow,name,b,se,t,pv,b-crit*se,b+crit*se])
    season_est.append([hs,flow,1,0.])
    for i,j in enumerate(f["season_ix"],2):
        season_est.append([hs,flow,i,100*np.expm1(f["b"][j])])
primary=pd.DataFrame(primary_rows)
for H in ["H1","H2"]:
    primary[H+" Holm p"]=holm(primary[H+" p"])
    primary[H+" result"]=np.where(primary[H+" Holm p"]<ALPHA,"Reject null","Do not reject null")
out("09_primary_hypothesis_tests",primary)
coef=pd.DataFrame(coef_rows,columns=["HS","Flow","Term","Coefficient","HAC SE","t","p unadjusted","CI low","CI high"])
out("10_primary_coefficients",coef,16)
seas_model=pd.DataFrame(season_est,columns=["HS","Flow","Month","Model seasonal difference vs Jan pct"])
out("11_model_month_effects",seas_model,12)

# %% [markdown]
# ## 6. Model diagnostics and sensitivity
# Ljung–Box Q(12) screens residual serial correlation (approximate p; regression
# residuals do not have an exact chi-square null). Breusch–Pagan LM screens
# variance dependence on regressors; Jarque–Bera screens normality. HAC addresses
# dependence/variance in standard errors asymptotically but does not remove them.
# For sensitivity: unadjusted model, a temporary April–June 2020 level indicator,
# alternative HAC bandwidths (6/18) and declared-trade-only data. The log-level
# specification is a conditional comparison, not primary evidence.
# %%
def diagnose(f):
    e=f["e"]; n=f["n"]; X=f["X"]
    ec=e-e.mean(); denom=ec@ec
    ac=np.array([ec[l:]@ec[:-l]/denom for l in range(1,13)])
    Q=n*(n+2)*np.sum(ac**2/(n-np.arange(1,13)))
    aux=np.column_stack([np.ones(n),X[:,1:]])
    z=e**2; b=np.linalg.lstsq(aux,z,rcond=None)[0]
    r2=1-np.sum((z-aux@b)**2)/np.sum((z-z.mean())**2)
    LM=n*r2; jb=stats.jarque_bera(e)
    dw=np.sum(np.diff(e)**2)/np.sum(e**2)
    return {"Durbin Watson":dw,"ACF lag 1":ac[0],"ACF lag 12":ac[-1],
            "Ljung Box Q12":Q,"LB p approx":stats.chi2.sf(Q,12),
            "BP LM":LM,"BP p approx":stats.chi2.sf(LM,aux.shape[1]-1),
            "JB stat":float(jb.statistic),"JB p":float(jb.pvalue)}

diag=pd.DataFrame([{"HS":h,"Flow":f,**diagnose(fits[(h,f)])} for h,f in SERIES])
out("12_residual_diagnostics",diag)
declared=categories[categories["Record category"]=="Declared trade"].groupby(
    ["Period","HS","Flow"],as_index=False)[GBP].sum()
declared=declared.rename(columns={"Flow":"Trade flow","Period":"Period YYYYMM",GBP:"Declared GBP"})
m_decl=m.merge(declared,on=["Period YYYYMM","HS","Trade flow"],how="left",validate="one_to_one")
assert m_decl["Declared GBP"].notna().all() and (m_decl["Declared GBP"]>0).all()
robust=[]
for hs,flow in SERIES:
    q=m_decl[(m_decl.HS==hs)&(m_decl["Trade flow"]==flow)]
    specs=[
        ("No reporting steps",dict(steps=False)),
        ("2 steps + temporary Apr–Jun 2020 level",dict(covid=True)),
        ("HAC6",dict(lag=6)),
        ("HAC18",dict(lag=18)),
        ("Declared trade only",dict(value="Declared GBP")),
        ("Log-level regression (conditional)",dict(kind="level"))
    ]
    for label,kwargs in specs:
        robust.append(record_fit(model(q,**kwargs),hs,flow,label))
robust=pd.DataFrame(robust)
for H in ["H1","H2"]:
    robust[H+" Holm p"]=robust.groupby("Model")[H+" p"].transform(holm)
out("13_sensitivity_models",robust,24)

fig,axs=plt.subplots(4,2,figsize=(11,10),layout="constrained")
for (hs,flow),(ax1,ax2) in zip(SERIES,axs):
    fit=fits[(hs,flow)]; e=fit["e"]; ec=e-e.mean()
    ax1.plot(m[(m.HS==hs)&(m["Trade flow"]==flow)].Date.iloc[1:],e,color="#365C78",lw=.9)
    ax1.axhline(0,c=".4",lw=.7); ax1.set_title("HS"+hs+" "+flow.lower()+": residuals",loc="left",fontsize=10)
    ax1.set_ylabel("Log change residual")
    lags=np.arange(1,25); ac=[ec[l:]@ec[:-l]/(ec@ec) for l in lags]
    ax2.bar(lags,ac,color="#718C9C",width=.65)
    band=1.96/np.sqrt(len(e))
    ax2.axhline(band,c=".5",ls="--",lw=.8); ax2.axhline(-band,c=".5",ls="--",lw=.8)
    ax2.axhline(0,c=".4",lw=.7); ax2.set(ylim=(-1,1),xlabel="Lag (months)",ylabel="Residual ACF")
save_fig("05_residual_diagnostics",fig)

# %% [markdown]
# ## 7. Trading-partner composition (RQ2)
# Annual partner-code detail only. Include declared trade and below-threshold
# allocations in named geographical values; do not assign HS2 non-response
# estimates to countries. Exclude QR/QS (stores/provisions) and QV (unspecified)
# from geographical analysis. QA is Qatar, NA is Namibia, not a missing value.
# Fixed EU27 codes are used in all years (constant definition, not historical EU
# membership). Other named codes include countries and territories; keep original
# HMRC codes to avoid unverified geographical recoding.
# Partner share denominator is the named geographical total, not the full trade
# total. Coverage describes its share of total recorded trade. HHI is the sum
# of squared named-partner proportions (0–1 scale), computed separately by flow
# and year for both categories together and within each HS chapter.
# %%
EU27=set("AT BE BG HR CY CZ DK EE FI FR DE GR HU IE IT LV LT LU MT NL PL PT RO SK SI ES SE".split())
NON_GEO={"QR","QS","QV"}
p["Eligible geo"]=(p["Record category"]!="HS2 non-response estimate") &                   ~p["Partner code"].isin(NON_GEO) & p["Partner code"].ne("")
assert (p[GBP]>=0).all()
print("Non-geographical codes:", sorted(p.loc[~p["Eligible geo"],"Partner code"].unique()))
print("Namibia records preserved:", int((p["Partner code"]=="NA").sum()))

def partner_outputs(p,declared_only=False):
    rows=[]; details=[]; ranks=[]
    for scope in ["All clothing","HS61","HS62"]:
        data=p if scope=="All clothing" else p[p.HS==scope[-2:]]
        if declared_only:
            data=data[data["Record category"]=="Declared trade"]
        for (year,flow),g in data.groupby(["Year","Flow"]):
            total=g[GBP].sum()
            vals=g[g["Eligible geo"]].groupby("Partner code")[GBP].sum().sort_values(ascending=False)
            vals=vals[vals>0]
            named=vals.sum(); shares=vals/named
            eu=shares[shares.index.isin(EU27)].sum()
            row={"Scope":scope,"Year":year,"Flow":flow,"Recorded GBP":total,
                 "Named partner GBP":named,"Excluded GBP":total-named,
                 "Geographic coverage pct":100*named/total,"Partner codes":len(vals),
                 "EU27 share pct":100*eu,"Other geography share pct":100*(1-eu),
                 "HHI (0-1)":float(np.sum(shares**2)),"Top 5 share pct":100*shares.head(5).sum()}
            rows.append(row)
            for rank,(code,val) in enumerate(vals.items(),1):
                d={"Scope":scope,"Year":year,"Flow":flow,"Rank":rank,"Partner code":code,
                   "Trade value GBP":val,"Named share pct":100*val/named}
                details.append(d)
                if rank<=10:ranks.append(d)
    return pd.DataFrame(rows),pd.DataFrame(details),pd.DataFrame(ranks)

partner,detail,top=partner_outputs(p)
out("14_partner_concentration",partner,20)
out("15_partner_shares_all_named",detail,10)
out("16_top10_partner_codes",top,20)
endpoint=top[(top.Scope=="All clothing")&top.Year.isin([2016,2025])&top.Rank.le(5)]
out("17_top5_endpoint_comparison",endpoint)
pd2,_,_=partner_outputs(p,True)
out("18_partner_declared_only_sensitivity",pd2,10)

fig,axs=plt.subplots(1,2,figsize=(10,4.2),layout="constrained")
for flow in FLOWS:
    q=partner[(partner.Scope=="All clothing")&(partner.Flow==flow)].sort_values("Year")
    axs[0].plot(q.Year,q["EU27 share pct"],"o-",color=COLORS[flow],label=flow+"s")
    axs[1].plot(q.Year,q["HHI (0-1)"],"o-",color=COLORS[flow],label=flow+"s")
axs[0].set(title="EU27 share of named partner trade",ylabel="Share (%)",ylim=(0,100))
axs[1].set(title="Geographical concentration (HHI)",ylabel="HHI (0–1)",ylim=(0,None))
for ax in axs:
    ax.legend(frameon=False); ax.set_xticks(range(2016,2026,2)); ax.grid(axis="y",alpha=.2)
save_fig("06_partner_geography_concentration",fig)

names={"CN":"China","BD":"Bangladesh","TR":"Türkiye","IN":"India","PK":"Pakistan","LK":"Sri Lanka",
       "DE":"Germany","FR":"France","IT":"Italy","NL":"Netherlands","IE":"Ireland",
       "ES":"Spain","US":"United States","BE":"Belgium","PL":"Poland","VN":"Vietnam",
       "HK":"Hong Kong","AE":"United Arab Emirates","CH":"Switzerland","PT":"Portugal"}
fig,axs=plt.subplots(2,2,figsize=(11,7),layout="constrained",sharex=True)
for flow,row in zip(FLOWS,axs):
    for year,ax in zip([2016,2025],row):
        q=endpoint[(endpoint.Flow==flow)&(endpoint.Year==year)].sort_values("Rank",ascending=False)
        labels=[names.get(c,c) for c in q["Partner code"]]
        bars=ax.barh(labels,q["Named share pct"],color=COLORS[flow],height=.64)
        ax.bar_label(bars,fmt="%.1f%%",padding=3,fontsize=9)
        ax.set(title=f"{flow}s, {year}",xlabel="Share of named partner trade (%)")
        ax.grid(axis="x",alpha=.18)
        ax.set_xlim(0, max(40, endpoint["Named share pct"].max()*1.2))
save_fig("07_top_partner_comparison",fig)

# %% [markdown]
# ## 8. Checks on analytical outputs
# Inference is series-specific. A Holm-adjusted p below 0.05 gives evidence for
# a corresponding series, not proof that every series has that property.
# The model drift is a nominal annualised rate under the stated specification,
# not an estimated causal effect or a prediction. The annualised rate excludes
# estimated one-off step changes. Wide intervals and sensitivity results matter.
# %%
assert len(primary)==4 and (primary.N==119).all()
assert len(adf)==8 and len(robust)==24 and len(season)==48
assert (partner["HHI (0-1)"].between(0,1)).all()
assert np.allclose(partner["EU27 share pct"]+partner["Other geography share pct"],100)
assert np.allclose(detail.groupby(["Scope","Year","Flow"])["Named share pct"].sum(),100)
assert (partner["Geographic coverage pct"].between(0,100)).all()
assert (primary[["H1 p","H2 p","H1 Holm p","H2 Holm p"]].apply(lambda x:x.between(0,1)).all()).all()
print("Annual totals (GBP bn):")
print(tot[["Year","Import","Export","Balance GBP"]].assign(
    Import=lambda d:d.Import/1e9,Export=lambda d:d.Export/1e9,
    **{"Balance GBP":lambda d:d["Balance GBP"]/1e9}).round(3).to_string(index=False))
print("\nPrimary inference:")
print(primary[["HS","Flow","Annualised drift pct","Annualised CI low pct",
    "Annualised CI high pct","H1 Holm p","H2 Holm p","H1 result","H2 result"]].to_string(index=False, float_format=lambda x: f"{x:.6g}"))
print("\nPartner composition (endpoints, both HS chapters):")
print(partner[(partner.Scope=="All clothing")&partner.Year.isin([2016,2025])][
    ["Year","Flow","Geographic coverage pct","EU27 share pct","Other geography share pct",
     "HHI (0-1)","Top 5 share pct"]].round(4).to_string(index=False))
print("\nChanges in total annual value, 2016 to 2025:")
for flow in FLOWS:
    print(flow, f"{100*(tot[flow].iloc[-1]/tot[flow].iloc[0]-1):.2f}%")
print("\nAll output checks passed.")


# %% [markdown]
# ## 9. Standard ADF and regression verification (statsmodels)
# Report the standard ADF p-values. The simulated p-values are supplementary.
# The statsmodels regression uses the same design matrix and HAC settings.
# %%
from statsmodels.tsa.stattools import adfuller
import statsmodels.api as sm

adf_verified = []
regression_verified = []

for hs, flow in SERIES:
    q = m[(m.HS == hs) & (m["Trade flow"] == flow)]
    y = np.log(q.sort_values("Date")[GBP].to_numpy())

    for label, values, specification in [
        ("Log level", y, "ct"),
        ("First log difference", np.diff(y), "c")
    ]:
        result = adfuller(
            values, maxlag=12,
            regression=specification, autolag=None
        )

        adf_verified.append([
            hs, flow, label, result[0], result[1]
        ])

    original = fits[(hs, flow)]

    verified = sm.OLS(
        original["y"], original["X"]
    ).fit(
        cov_type="HAC",
        cov_kwds={"maxlags": 12, "use_correction": True},
        use_t=True
    )

    i = original["trend_ix"]
    R = np.eye(original["k"])[original["season_ix"]]

    regression_verified.append([
        hs, flow, verified.params[i],
        verified.pvalues[i],
        float(verified.f_test(R).pvalue)
    ])

adf_df = pd.DataFrame(adf_verified, columns=[
    "HS", "Flow", "Transformation", "ADF statistic", "p-value"
])

reg_df = pd.DataFrame(regression_verified, columns=[
    "HS", "Flow", "Trend coefficient", "H1 p-value", "H2 p-value"
])

print("STANDARD ADF RESULTS")
print(adf_df.to_string(index=False))

print("\nVERIFIED REGRESSION RESULTS")
print(reg_df.to_string(index=False))

adf_df.to_csv("tables/19_standard_adf.csv", index=False)
reg_df.to_csv("tables/20_verified_regression.csv", index=False)
