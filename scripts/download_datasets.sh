#!/usr/bin/env bash
set -euo pipefail
mkdir -p datasets
if [ ! -d datasets/whowhen ]; then
  git clone --depth 1 https://github.com/ag2ai/Agents_Failure_Attribution.git datasets/whowhen
fi
if [ ! -d datasets/tau-bench ]; then
  git clone --depth 1 https://github.com/sierra-research/tau-bench.git datasets/tau-bench
fi
echo "Who&When ready under datasets/whowhen/Who&When"
echo "tau-bench ready under datasets/tau-bench/historical_trajectories"
echo "TRAIL public GitHub route: https://github.com/patronus-ai/trail-benchmark"
echo "Clone it locally only, do not commit or reshare its data. Expected folder: datasets/trail"
