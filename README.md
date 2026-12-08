# 0/1 Knapsack Blitz: Fastest Solver Wins

Exact Python 3.13 (standard library only) solver for a batch of 0/1
knapsack cases. It reads the single batch file in `/input` and writes
one maximum-value answer per case to `/output/<id>.out`.

Per case it picks the cheapest exact method for the bound the case
meets: sum when every usable item fits, a DP over capacities for small
capacities, a DP over values for small total values, and a
Pareto-frontier sparse DP (with a meet-in-the-middle fallback) for few
items with huge weights and values. Both DPs pack the whole table into
one big integer — one fixed-width field per cell — so each item is a
handful of C-implemented big-int operations (shift, add, SWAR
field-wise max/min) instead of a Python loop over every cell. For a
small capacity, items are first grouped by weight and only the most
valuable `capacity // weight` of each weight are kept.

Run `python3 main.py` in the grading sandbox; it reads `/input/<id>.in`
and writes `/output/<id>.out`.

Built for the make.fun competition
`u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313`.

[![make.fun · u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313](https://make.fun/badge/u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313.svg)](https://make.fun/bounty/u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313?utm_source=github&utm_medium=readme&utm_campaign=u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313)
[![rank](https://make.fun/badge/u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313/X3070968507/makefun-knapsack-1643/rank.svg)](https://make.fun/bounty/u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313)
[![reward](https://make.fun/badge/u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313/X3070968507/makefun-knapsack-1643/reward.svg)](https://make.fun/bounty/u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313?utm_source=github&utm_medium=readme&utm_campaign=u-hamsyh-0-1-knapsack-blitz-fastest-solver-wins-ccf0b313)
