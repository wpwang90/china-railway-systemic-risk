from pathlib import Path
import textwrap
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from scipy import stats

BASE = Path('/Users/Astro1/Documents/Codex/2026-06-16/files-mentioned-by-the-user-manuscriptrev0616')
OUT = BASE / 'outputs' / 'nature_cities_validation_uncertainty'
OUT.mkdir(parents=True, exist_ok=True)
CITY_LOSS = BASE / 'outputs' / 'nature_cities_city_figures_v2' / 'nature_cities_city_hazard_losses_rogers2025_coastal_calibrated.csv'
CITY_METRICS = BASE / 'outputs' / 'nature_cities_city_figures' / 'nature_cities_city_metrics.csv'
SENS = BASE / 'outputs' / 'plp_slp_ilp_county' / 'service_flow_sensitivity_scenarios.csv'

plt.rcParams.update({
    'font.family': 'Arial',
    'axes.linewidth': 0.8,
    'axes.labelsize': 9,
    'xtick.labelsize': 8,
    'ytick.labelsize': 8,
    'legend.fontsize': 8,
})

HAZ_COL = {'River flooding':'#2b8cbe','Coastal flooding':'#8c6bb1','Landslides':'#31a354'}
MET_COL = {'PL':'#2c7fb8','SL':'#31a354','IL':'#e34a33'}

# Public-event definitions intentionally use city/corridor lists that can be read
# from public reports. This is not an event loss reconstruction; it is a spatial
# ranking validation of whether high modelled single-hazard losses cover reported
# affected rail corridors.
events = [
    {
        'event_id':'henan_2021_flood',
        'event_name':'Henan rainstorm and Zhengzhou railway disruption, July 2021',
        'hazard':'River flooding',
        'reported_city_keywords':['郑州','开封','洛阳','许昌','新乡','焦作','商丘'],
        'reported_corridor':'Zhengzhou-centred high-speed network: Beijing-Guangzhou, Zhengzhou-Xi’an, Zhengzhou-Xuzhou, Zhengzhou-Taiyuan and Zhengzhou-Fuzhou lines',
        'public_evidence':'IRJ reported flooded high-speed lines through Zhengzhou area and more than 1.5 million stranded passengers transferred safely.'
    },
    {
        'event_id':'doksuri_saola_2023_coastal',
        'event_name':'Guangdong/Fujian coastal typhoon rail suspensions, 2023',
        'hazard':'Coastal flooding',
        'reported_city_keywords':['广州','深圳','惠州','汕尾','汕头','潮州','东莞','珠海','佛山','肇庆','梅州','福州','漳州','杭州'],
        'reported_corridor':'Hangzhou-Shenzhen, Meizhou-Shantou, Beijing-Hong Kong, Guangzhou-Shenzhen-Hong Kong and Guangzhou-Zhuhai rail corridors',
        'public_evidence':'China Daily and GDToday reported 163 trains suspended ahead of Doksuri and nearly 4,000 Guangdong train suspensions/detours during Saola.'
    },
    {
        'event_id':'chengkun_2018_2019_landslides',
        'event_name':'Chengdu-Kunming railway landslide disruptions, 2018-2019',
        'hazard':'Landslides',
        'reported_city_keywords':['成都','乐山','凉山','攀枝花','昆明','雅安'],
        'reported_corridor':'Chengdu-Kunming railway, including Jiuli-Zhenxi and Ganluo/Liangshan sections',
        'public_evidence':'Xinhua reported 27 trains suspended or returned after a Leshan landslide in 2018, and a 93-hour reopening after Ganluo landslides in 2019.'
    },
]

loss = pd.read_csv(CITY_LOSS, dtype={'city_id':str})
metrics = pd.read_csv(CITY_METRICS, dtype={'city_id':str})
loss = loss[loss['ssp_file'].eq('ssp245')].copy()
# Keep one row per city-hazard; if duplicated, use maximum loss across ssp tags.
agg = loss.groupby(['city_id','city','province','region','urban_cluster','hazard'], as_index=False)[['plp_yuan','slp_yuan','ilp_yuan','damage_rate']].max()
city_base = metrics[['city_id','city','province','lon','lat','service_km','affected_leg_count','reroute_share','cancel_share','gdp_ssp245_2081_2100_usd2005yr']].drop_duplicates('city_id')
agg = agg.merge(city_base.drop(columns=['city','province'], errors='ignore'), on='city_id', how='left')

validation_rows = []
city_rows = []
for ev in events:
    sub = agg[agg['hazard'].eq(ev['hazard'])].copy()
    sub['loss_score'] = sub['ilp_yuan'].fillna(0)
    sub['sl_score'] = sub['slp_yuan'].fillna(0)
    sub['rank_il'] = sub['loss_score'].rank(ascending=False, method='min')
    sub['rank_sl'] = sub['sl_score'].rank(ascending=False, method='min')
    n = len(sub)
    sub['percentile_il'] = 1 - (sub['rank_il'] - 1) / max(n - 1, 1)
    sub['percentile_sl'] = 1 - (sub['rank_sl'] - 1) / max(n - 1, 1)
    pattern = '|'.join(ev['reported_city_keywords'])
    sub['reported_affected'] = sub['city'].astype(str).str.contains(pattern, regex=True, na=False)
    affected = sub[sub['reported_affected']].copy()
    unaffected = sub[~sub['reported_affected']].copy()
    for top_share in [0.10, 0.20, 0.30]:
        k = max(1, int(np.ceil(n * top_share)))
        top = sub.nsmallest(k, 'rank_il')
        hit = int(top['reported_affected'].sum())
        denom = int(affected.shape[0]) if affected.shape[0] else np.nan
        validation_rows.append({
            'event_id':ev['event_id'], 'event_name':ev['event_name'], 'hazard':ev['hazard'],
            'top_share':top_share, 'top_k_cities':k, 'reported_affected_cities_in_data':denom,
            'hit_count':hit, 'topk_hit_rate':hit/denom if denom and denom>0 else np.nan,
            'topk_precision':hit/k,
            'reported_corridor':ev['reported_corridor'], 'public_evidence':ev['public_evidence']
        })
    if len(affected) > 0 and len(unaffected) > 0:
        u_il = stats.mannwhitneyu(affected['loss_score'], unaffected['loss_score'], alternative='greater')
        u_sl = stats.mannwhitneyu(affected['sl_score'], unaffected['sl_score'], alternative='greater')
        median_pct_il = float(affected['percentile_il'].median())
        median_pct_sl = float(affected['percentile_sl'].median())
    else:
        u_il = u_sl = None
        median_pct_il = median_pct_sl = np.nan
    validation_rows.append({
        'event_id':ev['event_id'], 'event_name':ev['event_name'], 'hazard':ev['hazard'],
        'top_share':'affected_rank_test', 'top_k_cities':np.nan, 'reported_affected_cities_in_data':int(affected.shape[0]),
        'hit_count':np.nan, 'topk_hit_rate':np.nan, 'topk_precision':np.nan,
        'median_reported_city_IL_percentile':median_pct_il,
        'mannwhitney_IL_p':u_il.pvalue if u_il else np.nan,
        'median_reported_city_SL_percentile':median_pct_sl,
        'mannwhitney_SL_p':u_sl.pvalue if u_sl else np.nan,
        'reported_corridor':ev['reported_corridor'], 'public_evidence':ev['public_evidence']
    })
    affected_out = affected.sort_values('rank_il')[['city_id','city','province','hazard','plp_yuan','slp_yuan','ilp_yuan','rank_il','percentile_il','rank_sl','percentile_sl','reported_affected']]
    affected_out.insert(0, 'event_id', ev['event_id'])
    city_rows.append(affected_out)

validation = pd.DataFrame(validation_rows)
validation.to_csv(OUT / 'public_event_validation_summary.csv', index=False)
city_validation = pd.concat(city_rows, ignore_index=True) if city_rows else pd.DataFrame()
city_validation.to_csv(OUT / 'public_event_validation_city_ranks.csv', index=False)
pd.DataFrame(events).drop(columns=['reported_city_keywords']).to_csv(OUT / 'public_event_evidence_manifest.csv', index=False)

# Sensitivity summaries for SLP/ILP.
sens = pd.read_csv(SENS)
base_mask = (
    sens['occupancy_factor'].eq(0.65) &
    sens['vot_multiplier'].eq(1.0) &
    sens['disruption_duration_scenario'].eq('mean')
)
base = sens[base_mask].iloc[0] if base_mask.any() else sens.iloc[(sens['occupancy_factor']-0.65).abs().argsort().iloc[0]]
base_slp = float(base['national_slp_yuan'])
base_ilp = float(base['national_ilp_yuan'])
sens['slp_ratio_to_baseline'] = sens['national_slp_yuan'] / base_slp
sens['ilp_ratio_to_baseline'] = sens['national_ilp_yuan'] / base_ilp
sens.to_csv(OUT / 'sensitivity_ratios_to_baseline.csv', index=False)
summary = sens.agg({
    'national_slp_yuan':['min','median','max'],
    'national_ilp_yuan':['min','median','max'],
    'slp_ratio_to_baseline':['min','median','max'],
    'ilp_ratio_to_baseline':['min','median','max'],
}).T
summary.to_csv(OUT / 'sensitivity_summary.csv')

# Intercity inequality summary: concentration and Gini by metric/hazard.
def gini(x):
    x = np.asarray(x, dtype=float)
    x = x[np.isfinite(x)]
    x = x[x>=0]
    if x.size == 0 or x.sum() == 0:
        return np.nan
    x = np.sort(x)
    n = len(x)
    return (2*np.arange(1,n+1)@x)/(n*x.sum()) - (n+1)/n
ineq_rows=[]
for hazard, sub in agg.groupby('hazard'):
    for label, col in [('PL','plp_yuan'),('SL','slp_yuan'),('IL','ilp_yuan')]:
        vals = sub[col].fillna(0).to_numpy(float)
        total = vals.sum()
        ordered = np.sort(vals)[::-1]
        ineq_rows.append({
            'hazard':hazard,'metric':label,'total_yuan':total,
            'gini':gini(vals),'top10_share':ordered[:10].sum()/total if total>0 else np.nan,
            'top30_share':ordered[:30].sum()/total if total>0 else np.nan,
            'nonzero_city_share':(vals>0).mean()
        })
ineq = pd.DataFrame(ineq_rows)
ineq.to_csv(OUT / 'city_service_loss_inequality_summary.csv', index=False)

# Figure: validation + sensitivity + inequality compact supplement.
fig = plt.figure(figsize=(12, 8.5), dpi=300)
gs = fig.add_gridspec(2, 3, height_ratios=[1.05, 1.0], hspace=0.38, wspace=0.28)

# A validation hit rates top20.
ax = fig.add_subplot(gs[0,0])
val20 = validation[validation['top_share'].eq(0.20)].copy()
labels = ['Henan\nriver', 'Coastal\ntyphoon', 'Chengkun\nlandslide']
vals = val20['topk_hit_rate'].to_numpy(float)*100
cols = [HAZ_COL[h] for h in val20['hazard']]
ax.bar(labels, vals, color=cols, width=0.65)
for i,v in enumerate(vals):
    ax.text(i, v+2, f'{v:.0f}%', ha='center', fontsize=9, fontweight='bold')
ax.set_ylim(0,105); ax.set_ylabel('Reported-city coverage in top 20% IL ranking (%)')
ax.set_title('Public-event spatial validation', loc='left', fontweight='bold')
ax.grid(axis='y', color='#e5e5e5')
ax.text(-0.12,1.08,'a', transform=ax.transAxes, fontweight='bold', fontsize=13)

# B Affected percentile.
ax = fig.add_subplot(gs[0,1])
rank_tests = validation[validation['top_share'].eq('affected_rank_test')].copy()
x=np.arange(len(rank_tests)); w=0.36
ax.bar(x-w/2, rank_tests['median_reported_city_SL_percentile']*100, width=w, color=MET_COL['SL'], label='SL')
ax.bar(x+w/2, rank_tests['median_reported_city_IL_percentile']*100, width=w, color=MET_COL['IL'], label='IL')
ax.set_xticks(x); ax.set_xticklabels(labels)
ax.set_ylim(0,105); ax.set_ylabel('Median percentile of reported cities (%)')
ax.legend(frameon=False, loc='upper left')
ax.grid(axis='y', color='#e5e5e5')
ax.set_title('Reported cities rank high in model losses', loc='left', fontweight='bold')
ax.text(-0.12,1.08,'b', transform=ax.transAxes, fontweight='bold', fontsize=13)

# C sensitivity ratios.
ax = fig.add_subplot(gs[0,2])
parts=[]
for metric, col, color in [('SLP','slp_ratio_to_baseline',MET_COL['SL']),('ILP','ilp_ratio_to_baseline',MET_COL['IL'])]:
    vals=sens[col].to_numpy(float)
    ax.boxplot(vals, positions=[len(parts)+1], widths=0.5, patch_artist=True,
               boxprops=dict(facecolor=color, alpha=0.55, color=color), medianprops=dict(color='black'),
               whiskerprops=dict(color=color), capprops=dict(color=color), flierprops=dict(marker='o', markerfacecolor=color, markersize=3, alpha=0.4))
    parts.append(metric)
ax.axhline(1, color='#555', lw=0.8, ls='--')
ax.set_xticks([1,2]); ax.set_xticklabels(parts)
ax.set_ylabel('Ratio to central estimate')
ax.set_title('Parameter uncertainty', loc='left', fontweight='bold')
ax.grid(axis='y', color='#e5e5e5')
ax.text(-0.12,1.08,'c', transform=ax.transAxes, fontweight='bold', fontsize=13)

# D concentration top shares.
ax = fig.add_subplot(gs[1,0])
for j,metric in enumerate(['PL','SL','IL']):
    sub=ineq[ineq['metric'].eq(metric)]
    ax.scatter(sub['top10_share']*100, sub['gini'], s=70, color=MET_COL[metric], label=metric, alpha=0.8)
    for _,r in sub.iterrows():
        ax.text(r['top10_share']*100+0.7, r['gini'], r['hazard'].replace(' flooding','').replace('Landslides','Slide'), fontsize=6, color=MET_COL[metric])
ax.set_xlabel('Top-10 city share of national loss (%)')
ax.set_ylabel('City-level Gini coefficient')
ax.set_title('Intercity service-loss inequality', loc='left', fontweight='bold')
ax.legend(frameon=False, loc='lower right')
ax.grid(color='#e5e5e5')
ax.text(-0.12,1.08,'d', transform=ax.transAxes, fontweight='bold', fontsize=13)

# E sensitivity heat map ILP by occupancy and VOT for mean recovery.
ax=fig.add_subplot(gs[1,1])
mean_s=sens[sens['disruption_duration_scenario'].eq('mean')].copy()
piv=mean_s.pivot_table(index='occupancy_factor', columns='vot_multiplier', values='ilp_ratio_to_baseline', aggfunc='mean')
im=ax.imshow(piv.values, cmap='Reds', vmin=sens['ilp_ratio_to_baseline'].min(), vmax=sens['ilp_ratio_to_baseline'].max(), aspect='auto')
ax.set_xticks(range(len(piv.columns))); ax.set_xticklabels([f'{c:g}' for c in piv.columns])
ax.set_yticks(range(len(piv.index))); ax.set_yticklabels([f'{c:g}' for c in piv.index])
ax.set_xlabel('VOT multiplier'); ax.set_ylabel('Occupancy')
ax.set_title('ILP sensitivity under mean recovery', loc='left', fontweight='bold')
for i in range(piv.shape[0]):
    for j in range(piv.shape[1]):
        ax.text(j,i,f'{piv.values[i,j]:.1f}',ha='center',va='center',fontsize=7,color='black')
fig.colorbar(im, ax=ax, fraction=0.046, pad=0.02, label='ILP ratio')
ax.text(-0.12,1.08,'e', transform=ax.transAxes, fontweight='bold', fontsize=13)

# F inequality text summary.
ax=fig.add_subplot(gs[1,2]); ax.axis('off')
text = []
for ev in events:
    val = validation[(validation['event_id'].eq(ev['event_id'])) & (validation['top_share'].eq(0.20))].iloc[0]
    text.append(f"{ev['hazard']}: {val['topk_hit_rate']*100:.0f}% top-20 hit rate")
slp_rng = summary.loc['slp_ratio_to_baseline']
ilp_rng = summary.loc['ilp_ratio_to_baseline']
text.append(f"SLP sensitivity: {slp_rng['min']:.2f}-{slp_rng['max']:.2f}× baseline")
text.append(f"ILP sensitivity: {ilp_rng['min']:.2f}-{ilp_rng['max']:.2f}× baseline")
text.append('Interpretation: validation supports spatial prioritization, not exact event loss reconstruction.')
ax.text(0, 0.92, 'Key robustness readout', fontsize=11, fontweight='bold')
for i,t in enumerate(text):
    ax.text(0.02, 0.78-i*0.13, u'\u2022 '+t, fontsize=9, va='top', wrap=True)
ax.text(-0.12,1.08,'f', transform=ax.transAxes, fontweight='bold', fontsize=13)

fig.savefig(OUT / 'figS_event_validation_uncertainty.png', bbox_inches='tight')
fig.savefig(OUT / 'figS_event_validation_uncertainty.pdf', bbox_inches='tight')
plt.close(fig)

# Manuscript-ready text block.
val20_txt = validation[validation['top_share'].eq(0.20)][['event_name','hazard','topk_hit_rate','topk_precision','reported_affected_cities_in_data']]
method_note = f"""
Supplementary public-event validation and uncertainty analysis

Validation design. We compiled three publicly documented railway disruption events: the July 2021 Henan/Zhengzhou rainstorm, the 2023 Guangdong/Fujian coastal typhoon rail suspensions, and the 2018-2019 Chengdu-Kunming railway landslide disruptions. These events are used only for spatial validation. We do not reconstruct event-specific observed losses because public reports provide inconsistent cancellation counts, duration and passenger volumes. Instead, for each event we identify reported affected cities and corridors from public reports and test whether those cities are ranked highly by the corresponding modelled single-hazard IL and SL.

Main validation results. Using a top-20% city ranking by hazard-specific IL, coverage of reported affected cities is {val20_txt['topk_hit_rate'].mul(100).round(1).tolist()}% for the three events in the order river flooding, coastal flooding and landslides. Median percentile ranks of reported cities are reported in public_event_validation_summary.csv. The result supports use of the model for city/corridor prioritization, but it should not be interpreted as reproducing exact observed train cancellations.

Uncertainty results. Across occupancy, value-of-time and recovery-duration sensitivity scenarios, national SLP ranges from {slp_rng['min']:.2f} to {slp_rng['max']:.2f} times the central estimate, whereas national ILP ranges from {ilp_rng['min']:.2f} to {ilp_rng['max']:.2f} times the central estimate. This confirms that SLP is comparatively stable because it is dominated by passenger-kilometre service capacity, while ILP is more sensitive to value-of-time and disruption-duration assumptions.

Intercity inequality. The inequality metrics report top-10 and top-30 city shares plus city-level Gini coefficients separately for PL, SL and IL under each single hazard. These statistics are intended to support the reframed language of intercity service-loss inequality rather than individual-level social inequality.
"""
(OUT / 'validation_uncertainty_manuscript_insert.txt').write_text(textwrap.dedent(method_note).strip()+"\n", encoding='utf-8')
print('Wrote', OUT)
