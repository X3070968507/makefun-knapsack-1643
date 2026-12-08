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
    # Every field stays <= total_value < 2 ** (width - 1), and adding v
    # to a field (a subset not using this item) stays <= total_value,
    # so no addition carries between fields.
    width = total_value.bit_length() + 1
    fields = cap + 1
    full = (1 << (fields * width)) - 1
    rep = full // ((1 << width) - 1)          # 1 at the base of each field
    high = rep << (width - 1)                 # guard bit of each field
    dp = 0
    for w, v in pairs:
        # Field c of cand is dp[c - w] + v; fields below w are zero.
        cand = (dp + v * rep) << (w * width)
        # SWAR field-wise max(dp, cand): high bit set where dp >= cand.
        m = ((dp | high) - cand) & high
        sel = (m << 1) - (m >> (width - 1))   # expand to whole fields
        dp = (cand ^ ((dp ^ cand) & sel)) & full
    return (dp >> (cap * width)) & ((1 << width) - 1)


def solve_value(pairs, cap, total_value):
    """DP over values, packed into a big int of 64-bit fields.

    Field x holds the minimum weight achieving value exactly x,
    or cap + 1 (sentinel) when x is unreachable / overweight.
    """
    # Byte-aligned width with room for the sentinel plus one weight:
    # every field stays below the guard bit, so no carry between fields.
    max_w = max(w for w, v in pairs)
    nbytes = ((cap + 1 + max_w).bit_length() + 8) // 8
    width = nbytes * 8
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
            part = inf * low_rep
            parts[v] = part
        low_inf = part
        # Field x of cand is dp[x - v] + w; fields below v get the
        # sentinel so the min keeps their old value.
        cand = ((dp + w * rep) << (v * width)) | low_inf
        # SWAR field-wise min(dp, cand): high bit set where cand >= dp.
        m = ((cand | high) - dp) & high
        sel = (m << 1) - (m >> (width - 1))
        dp = (cand ^ ((dp ^ cand) & sel)) & full
    data = dp.to_bytes(fields * nbytes, "little")
    for x in range(total_value, -1, -1):
        if int.from_bytes(data[x * nbytes:(x + 1) * nbytes], "little") <= cap:
            return x
    return 0


def frontier_list(pairs, cap, limit):
    """Pareto frontier of subset (weight, value) pairs, weight ascending
    and value strictly increasing.  Returns None past `limit` entries,
    or early when it is clearly doubling with many items still to go
    (value roughly proportional to weight), where splitting the items
    in half is cheaper."""
    frontier = [(0, 0)]
    remaining = len(pairs)
    for wi, vi in pairs:
        remaining -= 1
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
        if len(frontier) > limit or (len(frontier) > 700 and remaining > 10):
            return None
    return frontier


def solve_frontier(pairs, cap):
    frontier = frontier_list(pairs, cap, 6000)
    return None if frontier is None else frontier[-1][1]


def solve_mitm(pairs, cap):
    """Meet in the middle: Pareto frontier of each half, combined with
    a two-pointer sweep."""
    half = len(pairs) // 2
    left = frontier_list(pairs[:half], cap, 1 << 30)
    right = frontier_list(pairs[half:], cap, 1 << 30)
    answer = 0
    j = 0
    nf = len(right)
    # Left weights descend, so the room left ascends and the right
    # pointer only moves forward.
    for w, v in reversed(left):
        room = cap - w
        while j + 1 < nf and right[j + 1][0] <= room:
            j += 1
        total = v + right[j][1]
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
    cap_work = n * (cap * (total_value.bit_length() + 1)) if cap < 100000 else None
    val_work = n * total_value * 48 if total_value < 100000 else None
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
