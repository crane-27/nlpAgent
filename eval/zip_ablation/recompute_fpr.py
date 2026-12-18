"""Recompute the reported rates from the saved AI review labels. No network access."""
import csv
from pathlib import Path
import sys

BASE = Path(__file__).resolve().parent / "continued2_P02"

def calculate(records):
    for mode in ("strict", "include_collective"):
        for group in ("full", "generic"):
            tp = tn = fp = fn = total = errors = 0
            for row in records:
                ref = row["strict_reference"] == "1" or (
                    mode == "include_collective" and row["collective"] == "1")
                pred = row[group + "_prediction"] == "1"
                total += pred
                errors += pred and not ref
                if row["both_verified"] != "1":
                    continue
                tp += pred and ref
                tn += not pred and not ref
                fp += pred and not ref
                fn += not pred and ref
            yield [mode, group, tp+tn+fp+fn, tp, fp, tn, fn,
                   *(f"{x:.2%}" for x in (fp/(fp+tn),tp/(tp+fp),tp/(tp+fn),2*tp/(2*tp+fp+fn))),
                   total, errors, f"{errors/total:.2%}"]

HEADER = ["mode","group","matched_n","TP","FP","TN","FN","FPR","precision","recall","F1",
          "all_predicted_positive","all_unsupported_positive","all_false_discovery_proportion"]

if __name__ == "__main__":
    with (BASE/"positive_audit.csv").open(encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(sys.stdout, lineterminator="\n")
        writer.writerow(HEADER)
        writer.writerows(calculate(list(csv.DictReader(handle))))
