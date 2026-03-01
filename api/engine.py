import pandas as pd
from datetime import datetime, timedelta
from typing import List, Dict, Any
from decimal import Decimal
import json
import numpy as np

class FeatureEngine:
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.features_config = config.get("features", [])
        self.params = config.get("params", {})
        self.weights = config.get("weights", {})

    def analyze_account(self, account_no: str, df: pd.DataFrame) -> Dict[str, Any]:
        """
        Analyze a single account's transactions dataframe.
        """
        if df.empty:
            return {
                "feature_tags": [],
                "feature_hits": [],
                "total_score": 0,
                "hit_summary": "No transactions found."
            }

        df['trans_time'] = pd.to_datetime(df['trans_time'])
        df = df.sort_values('trans_time')
        df['amount'] = df['amount'].astype(float)
        
        feature_hits = []
        feature_tags = []
        total_score = 0
        
        # --- 1. Quick In Quick Out (快进快出) ---
        if "risk_fast_in_out" in self.features_config:
            window_mins = self.params.get("fast_in_out_mins", 120)
            ratio_threshold = self.params.get("fast_in_out_ratio", 0.8)
            min_amt = self.params.get("fast_in_out_min_amount", 100)
            
            in_txs = df[(df['loan_flag'] == 'IN') & (df['amount'] >= min_amt)]
            out_txs = df[(df['loan_flag'] == 'OUT')]
            
            hits_found = []
            all_involved_txs = set()
            total_hit_amount = 0
            
            for _, in_row in in_txs.iterrows():
                window_end = in_row['trans_time'] + timedelta(minutes=window_mins)
                matched_outs = out_txs[
                    (out_txs['trans_time'] > in_row['trans_time']) & 
                    (out_txs['trans_time'] <= window_end)
                ]
                
                out_sum = matched_outs['amount'].sum()
                if out_sum >= in_row['amount'] * ratio_threshold:
                    all_involved_txs.add(str(in_row['id']))
                    for tid in matched_outs['id'].tolist(): all_involved_txs.add(str(tid))
                    total_hit_amount += in_row['amount'] + out_sum
                    
                    hits_found.append({
                        "in_time": in_row['trans_time'],
                        "in_amount": float(in_row['amount']),
                        "out_amount": float(out_sum),
                        "ratio": float(out_sum / in_row['amount'])
                    })

            if hits_found:
                score = self.weights.get("risk_fast_in_out", 50)
                first_hit = hits_found[0]
                evidence = {
                    "time_window": f"{first_hit['in_time'].strftime('%Y-%m-%d %H:%M:%S')} (样本)",
                    "in_count": 1,
                    "in_amount": first_hit['in_amount'],
                    "out_amount": first_hit['out_amount'],
                    "ratio": first_hit['ratio'],
                    "total_hits": len(hits_found)
                }
                feature_hits.append({
                    "feature_code": "risk_fast_in_out",
                    "feature_name": "快进快出",
                    "severity": "HIGH",
                    "hit_reason": f"资金快进快出：共发现 {len(hits_found)} 次入账后短时间内大额转出",
                    "evidence_tx_ids": list(all_involved_txs)[:50],
                    "evidence_detail": evidence,
                    "hit_count": len(hits_found),
                    "tx_count": len(all_involved_txs),
                    "total_amount": float(total_hit_amount),
                    "score": score
                })
                feature_tags.append("快进快出")
                total_score += score

        # --- 2. Whole In Scattered Out (整进散出) ---
        if "risk_whole_in_scatter_out" in self.features_config:
            large_in_threshold = self.params.get("whole_in_min_amount", 500)
            small_out_threshold = self.params.get("scatter_out_max_amount", 200)
            min_out_count = self.params.get("scatter_out_min_count", 2)
            window_days = self.params.get("scatter_window_days", 5)
            
            large_ins = df[(df['loan_flag'] == 'IN') & (df['amount'] >= large_in_threshold)]
            out_txs = df[(df['loan_flag'] == 'OUT') & (df['amount'] <= small_out_threshold)]
            
            hits_found = []
            all_involved_txs = set()
            total_hit_amount = 0
            
            for _, in_row in large_ins.iterrows():
                window_end = in_row['trans_time'] + timedelta(days=window_days)
                matched_outs = out_txs[
                    (out_txs['trans_time'] > in_row['trans_time']) &
                    (out_txs['trans_time'] <= window_end)
                ]
                
                if len(matched_outs) >= min_out_count:
                    all_involved_txs.add(str(in_row['id']))
                    for tid in matched_outs['id'].tolist(): all_involved_txs.add(str(tid))
                    total_hit_amount += in_row['amount'] + matched_outs['amount'].sum()
                    
                    hits_found.append({
                        "in_time": in_row['trans_time'],
                        "in_amount": float(in_row['amount']),
                        "out_count": len(matched_outs)
                    })
            
            if hits_found:
                score = self.weights.get("risk_whole_in_scatter_out", 40)
                first_hit = hits_found[0]
                evidence = {
                     "time_window": f"{first_hit['in_time'].strftime('%Y-%m-%d')} (首次)",
                     "max_in_amount": first_hit['in_amount'],
                     "out_count": first_hit['out_count']
                }
                feature_hits.append({
                    "feature_code": "risk_whole_in_scatter_out",
                    "feature_name": "整进散出",
                    "severity": "MEDIUM",
                    "hit_reason": f"整进散出：共发现 {len(hits_found)} 次大额入账后分散转出",
                    "evidence_tx_ids": list(all_involved_txs)[:50],
                    "evidence_detail": evidence,
                    "hit_count": len(hits_found),
                    "tx_count": len(all_involved_txs),
                    "total_amount": float(total_hit_amount),
                    "score": score
                })
                feature_tags.append("整进散出")
                total_score += score

        # --- 3. Scattered In Whole Out (散进整出) ---
        if "risk_scatter_in_whole_out" in self.features_config:
            small_in_threshold = self.params.get("scatter_in_max_amount", 200)
            large_out_threshold = self.params.get("whole_out_min_amount", 500)
            min_in_count = self.params.get("scatter_in_min_count", 2)
            window_days = self.params.get("scatter_window_days", 5)
            
            large_outs = df[(df['loan_flag'] == 'OUT') & (df['amount'] >= large_out_threshold)]
            small_ins = df[(df['loan_flag'] == 'IN') & (df['amount'] <= small_in_threshold)]
            
            hits_found = []
            all_involved_txs = set()
            total_hit_amount = 0
            
            for _, out_row in large_outs.iterrows():
                window_start = out_row['trans_time'] - timedelta(days=window_days)
                matched_ins = small_ins[
                    (small_ins['trans_time'] >= window_start) &
                    (small_ins['trans_time'] < out_row['trans_time'])
                ]
                
                if len(matched_ins) >= min_in_count:
                    in_sum = matched_ins['amount'].sum()
                    if in_sum >= out_row['amount'] * 0.8:
                        all_involved_txs.add(str(out_row['id']))
                        for tid in matched_ins['id'].tolist(): all_involved_txs.add(str(tid))
                        total_hit_amount += out_row['amount'] + in_sum
                        
                        hits_found.append({
                            "out_time": out_row['trans_time'],
                            "out_amount": float(out_row['amount']),
                            "in_count": len(matched_ins)
                        })

            if hits_found:
                score = self.weights.get("risk_scatter_in_whole_out", 40)
                first_hit = hits_found[0]
                evidence = {
                    "in_amount_sum": first_hit['out_amount'], # Approx
                    "out_amount": first_hit['out_amount']
                }
                feature_hits.append({
                    "feature_code": "risk_scatter_in_whole_out",
                    "feature_name": "散进整出",
                    "severity": "MEDIUM",
                    "hit_reason": f"散进整出：共发现 {len(hits_found)} 次小额入账后集中转出",
                    "evidence_tx_ids": list(all_involved_txs)[:50],
                    "evidence_detail": evidence,
                    "hit_count": len(hits_found),
                    "tx_count": len(all_involved_txs),
                    "total_amount": float(total_hit_amount),
                    "score": score
                })
                feature_tags.append("散进整出")
                total_score += score

        # --- 4. All Day / Night Trading (全天候交易) ---
        if "risk_allday_trading" in self.features_config:
            night_hours = [23, 0, 1, 2, 3, 4, 5]
            night_txs = df[df['trans_time'].dt.hour.isin(night_hours)]
            min_night_count = self.params.get("night_trading_count", 1)
            
            if len(night_txs) >= min_night_count:
                ratio = len(night_txs) / len(df)
                score = self.weights.get("risk_allday_trading", 30)
                
                evidence = {
                    "night_count": len(night_txs),
                    "total_count": len(df),
                    "ratio": float(ratio)
                }
                feature_hits.append({
                    "feature_code": "risk_allday_trading",
                    "feature_name": "夜间高频交易",
                    "severity": "LOW",
                    "hit_reason": f"夜间交易活跃：累计发生 {len(night_txs)} 笔夜间交易",
                    "evidence_tx_ids": [str(tid) for tid in night_txs['id'].tolist()[:50]],
                    "evidence_detail": evidence,
                    "hit_count": 1, # Aggregate
                    "tx_count": len(night_txs),
                    "total_amount": float(night_txs['amount'].sum()),
                    "score": score
                })
                feature_tags.append("夜间交易")
                total_score += score

        # --- 5. Big Before Small Test (大额前小额测试) ---
        if "risk_test_tx" in self.features_config:
            small_threshold = self.params.get("test_small_amount", 100)
            big_threshold = self.params.get("test_big_amount", 500)
            window_mins = self.params.get("test_window_mins", 60)
            
            big_txs = df[df['amount'] >= big_threshold]
            small_txs = df[df['amount'] <= small_threshold]
            
            hits_found = []
            all_involved_txs = set()
            total_hit_amount = 0
            
            for _, big_row in big_txs.iterrows():
                window_start = big_row['trans_time'] - timedelta(minutes=window_mins)
                matched_small = small_txs[
                    (small_txs['trans_time'] >= window_start) &
                    (small_txs['trans_time'] < big_row['trans_time']) &
                    (small_txs['loan_flag'] == big_row['loan_flag'])
                ]
                
                if not matched_small.empty:
                    all_involved_txs.add(str(big_row['id']))
                    for tid in matched_small['id'].tolist(): all_involved_txs.add(str(tid))
                    total_hit_amount += big_row['amount'] + matched_small['amount'].sum()
                    
                    hits_found.append({
                        "big_time": big_row['trans_time'],
                        "big_amount": float(big_row['amount']),
                        "test_count": len(matched_small)
                    })

            if hits_found:
                score = self.weights.get("risk_test_tx", 60)
                first_hit = hits_found[0]
                evidence = {
                    "test_count": first_hit['test_count'],
                    "big_amount": first_hit['big_amount']
                }
                feature_hits.append({
                    "feature_code": "risk_test_tx",
                    "feature_name": "小额试探",
                    "severity": "HIGH",
                    "hit_reason": f"小额试探：在大额交易前共发现 {len(hits_found)} 组测试行为",
                    "evidence_tx_ids": list(all_involved_txs)[:50],
                    "evidence_detail": evidence,
                    "hit_count": len(hits_found),
                    "tx_count": len(all_involved_txs),
                    "total_amount": float(total_hit_amount),
                    "score": score
                })
                feature_tags.append("小额试探")
                total_score += score

        # --- 6. Sleep Account Activation (睡眠账户突然活跃) ---
        if "risk_sleep_active" in self.features_config:
            df['ym'] = df['trans_time'].dt.to_period('M')
            monthly_vol = df.groupby('ym')['amount'].sum()
            baseline_months = self.params.get("sleep_active_baseline_months", 1)
            
            if len(monthly_vol) >= baseline_months + 1:
                threshold_ratio = self.params.get("sleep_active_ratio", 2.0)
                
                for i in range(len(monthly_vol)):
                    if i < baseline_months: continue
                    current_vol = monthly_vol.iloc[i]
                    baseline = monthly_vol.iloc[i-baseline_months:i].mean()
                    
                    if baseline > 0 and current_vol > baseline * threshold_ratio:
                         score = self.weights.get("risk_sleep_active", 45)
                         month_txs = df[df['ym'] == monthly_vol.index[i]]
                         
                         evidence = {
                             "history_avg": float(baseline),
                             "current_vol": float(current_vol),
                             "growth_ratio": float(current_vol/baseline)
                         }
                         feature_hits.append({
                            "feature_code": "risk_sleep_active",
                            "feature_name": "睡眠账户突发活跃",
                            "severity": "MEDIUM",
                            "hit_reason": f"账户突发活跃：本月交易量激增至历史均值的 {evidence['growth_ratio']:.1f} 倍",
                            "evidence_tx_ids": [str(tid) for tid in month_txs['id'].tolist()[:50]],
                            "evidence_detail": evidence,
                            "hit_count": 1,
                            "tx_count": len(month_txs),
                            "total_amount": float(current_vol),
                            "score": score
                        })
                         feature_tags.append("突发活跃")
                         total_score += score
                         break

        # --- 7. Special Amount (特殊金额) ---
        if "risk_special_amount" in self.features_config:
            amounts = df['amount'].astype(float)
            counts = amounts.value_counts()
            min_repeat = self.params.get("special_amount_min_count", 5)
            repeats = counts[counts >= min_repeat]
            
            if not repeats.empty:
                 total_involved_txs = set()
                 total_amt = 0
                 
                 for amt, count in repeats.items():
                     if amt > 0:
                         amt_txs = df[df['amount'] == amt]
                         for tid in amt_txs['id'].tolist(): total_involved_txs.add(str(tid))
                         total_amt += amt * count
                 
                 if total_involved_txs:
                    score = self.weights.get("risk_special_amount", 20)
                    evidence = {
                        "amount": float(repeats.index[0]),
                        "count": int(repeats.iloc[0])
                    }
                    feature_hits.append({
                        "feature_code": "risk_special_amount_repeat",
                        "feature_name": "金额频繁重复",
                        "severity": "LOW",
                        "hit_reason": f"特殊金额：发现 {len(repeats)} 种异常重复金额交易",
                        "evidence_tx_ids": list(total_involved_txs)[:50],
                        "evidence_detail": evidence,
                        "hit_count": len(repeats),
                        "tx_count": len(total_involved_txs),
                        "total_amount": float(total_amt),
                        "score": score
                    })
                    feature_tags.append("特殊金额")
                    total_score += score

        summary = "; ".join([h['hit_reason'] for h in feature_hits])
        
        return {
            "feature_tags": list(set(feature_tags)),
            "feature_hits": feature_hits,
            "total_score": total_score,
            "hit_summary": summary
        }

def get_default_config():
    return {
        "features": [
            "risk_fast_in_out", 
            "risk_whole_in_scatter_out", 
            "risk_scatter_in_whole_out", 
            "risk_allday_trading", 
            "risk_test_tx",
            "risk_sleep_active",
            "risk_special_amount"
        ],
        "params": {
            # Low thresholds for testing/demo
            "fast_in_out_mins": 120,
            "fast_in_out_ratio": 0.8, # Lower ratio
            "fast_in_out_min_amount": 100, # Low threshold
            
            "whole_in_min_amount": 500,
            "scatter_out_max_amount": 200,
            "scatter_out_min_count": 2,
            "scatter_window_days": 5,
            
            "scatter_in_max_amount": 200,
            "whole_out_min_amount": 500,
            "scatter_in_min_count": 2,
            
            "night_trading_count": 1, # Detect even 1 night trade
            
            "test_small_amount": 100,
            "test_big_amount": 500,
            "test_window_mins": 60,
            
            "sleep_active_ratio": 2.0 # Lower ratio
        },
        "weights": {
            "risk_fast_in_out": 50,
            "risk_whole_in_scatter_out": 40,
            "risk_scatter_in_whole_out": 40,
            "risk_allday_trading": 30,
            "risk_test_tx": 60,
            "risk_sleep_active": 45,
            "risk_special_amount": 20
        }
    }
