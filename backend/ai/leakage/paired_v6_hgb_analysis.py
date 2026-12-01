"""Paired cluster-bootstrap uncertainty for frozen v6 HGB feature ablation.

Models/hyperparameters and validation thresholds are fixed in advance; this
script does not select features or candidates using test performance.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier

from ai.leakage.synthetic_benchmark_v6 import (
    _fit, _metrics, _threshold_window, causal_12h_baselines, v6_features,
)
from ai.leakage.synthetic_scada_v5 import v5_temporal_features


def main() -> int:
    p=argparse.ArgumentParser();p.add_argument('--v5-dir',type=Path,required=True);p.add_argument('--v6-dir',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    arr=np.load(a.v5_dir/'synthetic_windows.npz'); manifest=pd.read_csv(a.v5_dir/'scenario_split_manifest.csv').set_index('scenario_id')
    x,b6,y,groups,starts=(arr[k] for k in ('X_sequence','X_prior_baseline','y','groups','window_start_steps'))
    b12all=causal_12h_baselines(groups,starts,b6); splitmap=manifest['split'].astype(str).to_dict(); split=np.array([splitmap[str(g)] for g in groups])
    ix=np.flatnonzero(starts>=144); x,b6,b12,y,groups,starts,split=(z[ix] for z in (x,b6,b12all,y,groups,starts,split))
    old,oldnames=v5_temporal_features(x,b6); new,ranges,newnames=v6_features(x,b6,b12)
    si={s:np.flatnonzero(split==s) for s in ('train','validation','test')}; ytr,yv,yt=(y[si[s]] for s in ('train','validation','test'))
    base_model=_fit(HistGradientBoostingClassifier(max_iter=160,learning_rate=.06,max_leaf_nodes=15,l2_regularization=1.0,class_weight='balanced',random_state=20261205),old[si['train']],ytr)
    v6_model=_fit(HistGradientBoostingClassifier(max_iter=160,learning_rate=.06,max_leaf_nodes=15,l2_regularization=1.0,class_weight='balanced',random_state=20261205),new[si['train']],ytr)
    base_val=base_model.predict_proba(old[si['validation']])[:,1];new_val=v6_model.predict_proba(new[si['validation']])[:,1]
    base_thr=_threshold_window(base_val,yv);new_thr=_threshold_window(new_val,yv)
    base_test=base_model.predict_proba(old[si['test']])[:,1];new_test=v6_model.predict_proba(new[si['test']])[:,1]
    test_groups=groups[si['test']]; test_starts=starts[si['test']]; test_manifest=manifest
    base_m=_metrics(yt,base_test,base_thr);new_m=_metrics(yt,new_test,new_thr)
    scenarios=[]
    for sid in np.unique(test_groups):
        wi=np.flatnonzero(test_groups==sid); row=test_manifest.loc[sid]
        if row.scenario_class=='normal':
            scenarios.append({'id':str(sid),'kind':'normal','severity':'none',
                'base_alarm':bool(np.any(base_test[wi]>=base_thr)), 'v6_alarm':bool(np.any(new_test[wi]>=new_thr))})
        else:
            pos=wi[yt[wi]==1]
            scenarios.append({'id':str(sid),'kind':'leak','severity':row.severity,
                'base_alarm':bool(np.any(base_test[pos]>=base_thr)), 'v6_alarm':bool(np.any(new_test[pos]>=new_thr))})
    rng=np.random.default_rng(20261206+91); samples={k:[] for k in ('roc_auc','pr_auc_average_precision','precision','recall','f1','false_positive_rate')}
    paired={k:[] for k in ('event_recall','small_event_recall','normal_scenario_false_alarm_rate')}
    unique=np.unique(test_groups); ix_by={g:np.flatnonzero(test_groups==g) for g in unique}
    scenario_by={s['id']:s for s in scenarios}
    for _ in range(500):
        chosen=rng.choice(unique,len(unique),replace=True)
        wix=np.concatenate([ix_by[g] for g in chosen])
        if np.unique(yt[wix]).size==2:
            bm=_metrics(yt[wix],base_test[wix],base_thr);nm=_metrics(yt[wix],new_test[wix],new_thr)
            for k in samples:samples[k].append(nm[k]-bm[k])
        selected=[scenario_by[str(g)] for g in chosen]
        leaks=[z for z in selected if z['kind']=='leak']; small=[z for z in leaks if z['severity']=='small']; normal=[z for z in selected if z['kind']=='normal']
        if leaks: paired['event_recall'].append(np.mean([z['v6_alarm'] for z in leaks])-np.mean([z['base_alarm'] for z in leaks]))
        if small: paired['small_event_recall'].append(np.mean([z['v6_alarm'] for z in small])-np.mean([z['base_alarm'] for z in small]))
        if normal: paired['normal_scenario_false_alarm_rate'].append(np.mean([z['v6_alarm'] for z in normal])-np.mean([z['base_alarm'] for z in normal]))
    def ci(vals):return {'lower_95':float(np.quantile(vals,.025)),'upper_95':float(np.quantile(vals,.975)),'replicates':len(vals)}
    result={'dataset_kind':'synthetic_simulation_only','paired_same_test_scenarios_and_windows':True,
      'test_previously_used_in_v5_report':True,'models':'HistGradientBoosting, same hyperparameters, seed, train windows, and validation 5%-window-FPR threshold procedure; v5 features versus v6 features',
      'v5_feature_model':{'threshold':base_thr,'test_metrics':base_m},'v6_feature_model':{'threshold':new_thr,'test_metrics':new_m},
      'paired_difference_v6_minus_v5':{k:ci(v) for k,v in samples.items()},
      'paired_scenario_difference_v6_minus_v5':{k:ci(v) for k,v in paired.items()},
      'selection_or_tuning_using_test':False}
    a.out.write_text(json.dumps(result,indent=2,allow_nan=False),encoding='utf-8')
    print(json.dumps({'v5':base_m,'v6':new_m,'paired_delta':result['paired_difference_v6_minus_v5'],'scenario_delta':result['paired_scenario_difference_v6_minus_v5']},indent=2))
    return 0

if __name__=='__main__':raise SystemExit(main())
