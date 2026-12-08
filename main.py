"""Exact 0/1 knapsack solver.

Reads the single batch file in /input and writes one answer per case to
/output/<id>.out.  Per case it picks the cheapest exact method for the
bound the case meets:

* every usable item fits  -> sum of values
* small capacity          -> DP over capacities
* small total value       -> DP over values (min weight per value)
* few items, huge numbers -> Pareto-frontier (sparse) DP, with a
  meet-in-the-middle fallback if the frontier grows too large

Both DPs pack the whole table into one big integer, one fixed-width
field per cell, so each item is a handful of C-implemented big-int
operations (shift, add, SWAR field-wise max/min) instead of a Python
loop over every cell.  Field widths keep every field below the guard
bit, so additions never carry between fields.
"""

import os
import sys


def solve_capacity(pairs, cap, total_value):
    """DP over capacities, packed into a big int.

    Field c holds the best value achievable with weight at most c.
    """
    width = total_value.bit_length() + 2
    fields = cap + 1
    full = (1 << (fields * width)) - 1
    rep = full // ((1 << width) - 1)          # 1 at the base of each field
    high = rep << (width - 1)                 # guard bit of each field
    masks = {}
    dp = 0
    for w, v in pairs:
        mask = masks.get(w)
        if mask is None:
            # All bits of fields >= w; zeroes the fields the item
            # cannot fit into and everything past the capacity.
            mask = full ^ ((1 << (w * width)) - 1)
            masks[w] = mask
        cand = ((dp << (w * width)) + v * rep) & mask
        # SWAR field-wise max(dp, cand): high bit set where dp >= cand.
        m = ((dp | high) - cand) & high
        sel = (m << 1) - (m >> (width - 1))   # expand to whole fields
        dp = cand ^ ((dp ^ cand) & sel)
    return (dp >> (cap * width)) & ((1 << width) - 1)


def solve_value(pairs, cap, total_value):
    """DP over values, packed into a big int of 64-bit fields.

    Field x holds the minimum weight achieving value exactly x,
    or cap + 1 (sentinel) when x is unreachable / overweight.
    """
    width = 64
    fields = total_value + 1
    full = (1 << (fields * width)) - 1
    rep = full // ((1 << width) - 1)
    high = rep << (width - 1)
    inf = cap + 1
    dp = inf * (rep - 1)                      # field 0 = 0, rest = inf
    parts = {}
    for w, v in pairs:
        part = parts.get(v)
        if part is None:
            low_rep = ((1 << (v * width)) - 1) // ((1 << width) - 1)
            part = (full ^ ((1 << (v * width)) - 1), inf * low_rep)
            parts[v] = part
        mask, low_inf = part
        cand = (((dp << (v * width)) + w * rep) & mask) | low_inf
        # SWAR field-wise min(dp, cand): high bit set where cand >= dp.
        m = ((cand | high) - dp) & high
        sel = (m << 1) - (m >> (width - 1))
        dp = cand ^ ((dp ^ cand) & sel)
    view = memoryview(dp.to_bytes(fields * 8, "little")).cast("Q")
    for x in range(total_value, -1, -1):
        if view[x] <= cap:
            return x
    return 0


def solve_frontier(pairs, cap):
    """Sparse DP over nondominated (weight, value) pairs.

    Returns None if the frontier grows past the point where
    meet-in-the-middle is cheaper.
    """
    frontier = [(0, 0)]
    for wi, vi in pairs:
        shifted = [(w + wi, v + vi) for w, v in frontier if w + wi <= cap]
        merged = []
        append = merged.append
        i = j = 0
        nf, ns = len(frontier), len(shifted)
        best = -1
        while i < nf or j < ns:
            if j >= ns or (i < nf and frontier[i][0] < shifted[j][0]):
                w, v = frontier[i]
                i += 1
            elif i >= nf or shifted[j][0] < frontier[i][0]:
                w, v = shifted[j]
                j += 1
            else:                              # same weight: keep better
                w = frontier[i][0]
                v = frontier[i][1]
                if shifted[j][1] > v:
                    v = shifted[j][1]
                i += 1
                j += 1
            if v > best:
                append((w, v))
                best = v
        frontier = merged
        if len(frontier) > 6000:
            return None
    return frontier[-1][1]


def solve_mitm(pairs, cap):
    """Meet in the middle: enumerate both halves, prune one to its
    Pareto frontier, then combine with a two-pointer sweep."""
    half = len(pairs) // 2

    def subsets(items):
        out = [(0, 0)]
        for wi, vi in items:
            out += [(w + wi, v + vi) for w, v in out if w + wi <= cap]
        return out

    left = subsets(pairs[:half])
    right = subsets(pairs[half:])
    right.sort()
    frontier = []
    best = -1
    for w, v in right:
        if v > best:
            frontier.append((w, v))
            best = v
    left.sort(reverse=True)
    answer = 0
    j = 0
    nf = len(frontier)
    # Left weights descend, so the room left ascends and the frontier
    # pointer only moves forward.
    for w, v in left:
        room = cap - w
        while j + 1 < nf and frontier[j + 1][0] <= room:
            j += 1
        total = v + frontier[j][1]
        if total > answer:
            answer = total
    return answer


def group_by_weight(pairs, cap):
    """For a small capacity, at most cap // w items of weight w can be
    taken, so keep only that many of the most valuable ones."""
    buckets = {}
    for w, v in pairs:
        bucket = buckets.get(w)
        if bucket is None:
            buckets[w] = [v]
        else:
            bucket.append(v)
    out = []
    for w, values in buckets.items():
        keep = cap // w
        if len(values) > keep:
            values.sort(reverse=True)
            del values[keep:]
        out += [(w, v) for v in values]
    return out


def solve_case(weights, values, cap):
    if sum(weights) <= cap:
        return sum(values)
    pairs = [(w, v) for w, v in zip(weights, values) if w <= cap and v]
    if not pairs:
        return 0
    ws, vs = zip(*pairs)
    if sum(ws) <= cap:
        return sum(vs)
    total_value = sum(vs)
    n = len(pairs)
    # Estimated packed-DP work: items x table words.
    cap_work = n * (cap * (total_value.bit_length() + 2)) if cap < 100000 else None
    val_work = n * total_value * 64 if total_value < 100000 else None
    if n <= 30 and (cap_work is None or cap_work > 4000000) \
            and (val_work is None or val_work > 4000000):
        answer = solve_frontier(pairs, cap)
        if answer is None:
            answer = solve_mitm(pairs, cap)
        return answer
    if val_work is not None and (cap_work is None or val_work < cap_work):
        return solve_value(pairs, cap, total_value)
    if n > 4 * cap + 64:
        pairs = group_by_weight(pairs, cap)
    return solve_capacity(pairs, cap, total_value)


def main():
    if len(sys.argv) > 2:                      # local testing only
        in_path, out_path = sys.argv[1], sys.argv[2]
    else:
        name = os.listdir("/input")[0]
        in_path = "/input/" + name
        out_path = "/output/" + name.rsplit(".", 1)[0] + ".out"
    with open(in_path, "rb") as fh:
        data = fh.read()
    nums = list(map(int, data.split()))
    if not nums:
        answers = []
    else:
        answers = []
        pos = 1
        for _ in range(nums[0]):
            n, cap = nums[pos], nums[pos + 1]
            pos += 2
            if n == 0 or cap == 0:
                pos += 2 * n
                answers.append(0)
                continue
            weights = nums[pos:pos + 2 * n:2]
            values = nums[pos + 1:pos + 2 * n:2]
            pos += 2 * n
            answers.append(solve_case(weights, values, cap))
    with open(out_path, "w") as fh:
        fh.write("\n".join(map(str, answers)))
        if answers:
            fh.write("\n")


if __name__ == "__main__":
    main()
