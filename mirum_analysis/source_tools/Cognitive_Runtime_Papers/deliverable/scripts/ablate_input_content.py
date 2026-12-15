#!/usr/bin/env python3
"""Read-only archival ablation: separate input presence/volume from lexical content.

This analysis trains offline prediction instruments only; it never trains or
updates the Mirum organism.
"""
from __future__ import annotations

import argparse
import json
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import HashingVectorizer
from sklearn.linear_model import Ridge
from sklearn.metrics import r2_score
from sklearn.preprocessing import StandardScaler


def read_input_docs(archive_path: Path, included_endo_ticks: np.ndarray):
    needed = set(int(x) for x in included_endo_ticks)
    docs = {}
    current_tick = None
    count_seen = 0
    with zipfile.ZipFile(archive_path) as archive:
        with archive.open("utd_events.jsonl") as f:
            for raw in f:
                record = json.loads(raw)
                if record.get("type") != "text":
                    continue
                payload = record.get("payload", {})
                category = payload.get("type")
                if category == "status":
                    try:
                        current_tick = int(payload.get("t"))
                    except (TypeError, ValueError):
                        current_tick = None
                elif category == "text" and current_tick in needed:
                    piece = str(payload.get("msg", ""))
                    old = docs.get(current_tick, "")
                    if len(old) < 400:
                        docs[current_tick] = (old + " " + piece).strip()[:400]
                    count_seen += 1
    return [docs.get(int(tick), "") for tick in included_endo_ticks], count_seen


def evaluate(target, pc, inp_counts, embeddings, pairs, fraction_train, rng, shuffle_n):
    rows = np.flatnonzero(pairs)
    train_n = int(fraction_train * len(rows))
    inputs = {"PC_only": pc,
              "PC_plus_input_counts": np.c_[pc, inp_counts],
              "PC_plus_content_embedding": np.c_[pc, embeddings],
              "PC_plus_counts_plus_content": np.c_[pc, inp_counts, embeddings]}
    outcomes = target
    scores = []
    def score_one(name, features):
        x = features[rows]
        y = outcomes[rows]
        scaler = StandardScaler().fit(x[:train_n])
        xx_tr = scaler.transform(x[:train_n]); xx_te = scaler.transform(x[train_n:])
        model = Ridge(alpha=1.0).fit(xx_tr, y[:train_n])
        predictions = model.predict(xx_te)
        per = np.array([r2_score(y[train_n:, j], predictions[:, j]) for j in range(y.shape[1])])
        return {"model": name, "mean_r2_PC1_to_PC6": float(per.mean()),
                **{f"r2_PC{j+1}": float(v) for j, v in enumerate(per)}}
    for name, features in inputs.items():
        scores.append(score_one(name, features))
    nonempty = np.any(embeddings != 0.0, axis=1)
    train_indices = rows[:train_n]
    test_indices = rows[train_n:]
    for trial in range(shuffle_n):
        randomized = embeddings.copy()
        for segment in (train_indices, test_indices):
            occupied = segment[nonempty[segment]]
            if len(occupied) > 1:
                randomized[occupied] = embeddings[rng.permutation(occupied)]
        scores.append(score_one("PC_plus_counts_plus_shuffled_content", np.c_[pc, inp_counts, randomized]) | {"shuffle_trial": trial})
    return scores, {"n_contiguous_pairs": len(rows),
                    "n_train": train_n, "n_test": len(rows) - train_n,
                    "mean_r2_shuffled_content": float(np.mean([x['mean_r2_PC1_to_PC6'] for x in scores if x['model']=="PC_plus_counts_plus_shuffled_content"]))}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--tick-csv',type=Path,required=True)
    ap.add_argument('--events-zip',type=Path,required=True)
    ap.add_argument('--outdir',type=Path,required=True)
    ap.add_argument('--seed',type=int,default=20261008)
    ap.add_argument('--shuffles',type=int,default=25)
    ap.add_argument('--train-fraction',type=float,default=0.7)
    ap.add_argument('--embedding-components',type=int,default=8)
    args=ap.parse_args()
    args.outdir.mkdir(parents=True, exist_ok=True)
    frame=pd.read_csv(args.tick_csv).rename(columns={'t':'endo_tick'})
    expected=[f'PC{k}' for k in range(1,7)]
    required=set(expected + ['endo_tick','input_msgs','ute_text_count','ute_in_count'])
    if missing:=required.difference(frame):
        raise ValueError(f'Missing required columns: {sorted(missing)}')
    frame=frame.sort_values('endo_tick').reset_index(drop=True)
    ticks=frame.endo_tick.to_numpy(int)
    docs,n_messages=read_input_docs(args.events_zip,ticks)
    text_present=np.asarray([len(doc)>0 for doc in docs])
    pc=frame[expected].to_numpy(float)
    counts=frame[['input_msgs','ute_text_count','ute_in_count']].to_numpy(float)
    # Only forward adjacent endogenous ticks count as next-update transitions.
    contiguous=ticks[1:]-ticks[:-1]==1
    pairs=np.zeros(len(frame)-1,dtype=bool); pairs[:]=contiguous
    train_rows=int(args.train_fraction*np.count_nonzero(pairs))
    train_last_endo_tick=ticks[np.flatnonzero(pairs)[train_rows-1]]
    train_doc_indices=np.flatnonzero((ticks<=train_last_endo_tick)&text_present)
    if len(train_doc_indices)<2*args.embedding_components:
        raise ValueError('Too few nonempty training input messages for an embedding')
    vectorizer=HashingVectorizer(n_features=2**13,alternate_sign=False,norm='l2',lowercase=True)
    hashed=vectorizer.transform(docs)
    svd=TruncatedSVD(n_components=args.embedding_components, random_state=args.seed,n_iter=4)
    rng=np.random.default_rng(args.seed)
    train_for_svd=rng.choice(train_doc_indices,size=min(4000,len(train_doc_indices)),replace=False)
    svd.fit(hashed[train_for_svd])
    embedding=svd.transform(hashed)
    result,info=evaluate(pc[1:],pc[:-1],counts[:-1],embedding[:-1],pairs,args.train_fraction,rng,args.shuffles)
    info.update({'n_nonempty_input_doc_ticks':int(text_present.sum()),
                 'n_corresponding_text_messages':int(n_messages),
                 'n_train_nonempty_input_doc_ticks':int(len(train_doc_indices)),
                 'svd_fit_on_training_input_ticks_only':True,
                 'latent_feature_extraction_is_offline_analytical_only':True,
                 'embedding_component_count':args.embedding_components})
    pd.DataFrame(result).to_csv(args.outdir/'input_content_ablation.csv',index=False)
    (args.outdir/'input_content_ablation_metadata.json').write_text(json.dumps(info,indent=2)+'\n')
    print(json.dumps({'metadata':info,'models':result[:4]},indent=2))

if __name__=='__main__':
    main()
