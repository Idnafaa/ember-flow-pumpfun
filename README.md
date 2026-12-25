# ember-flow-pumpfun

[![make.fun · u-bryanphan-pump-fun-6h-paper-sprint-dec-24-476f775b](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-24-476f775b.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-24-476f775b?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-24-476f775b)
[![rank](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-24-476f775b/Idnafaa/ember-flow-pumpfun/rank.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-24-476f775b/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-24-476f775b)
[![reward](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-24-476f775b/Idnafaa/ember-flow-pumpfun/reward.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-24-476f775b?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-24-476f775b)

Ember Flow is a deterministic Pump.fun 6H paper-trading bot. It buys
young coins (at most 20 minutes old, 1-8 SOL of real reserves) with
0.2-3 SOL of net buying in the last two minutes from at least five
distinct non-creator buyers, and exits tight: +60% take profit, -3%
stop, 5% trailing stop in profit, 15-minute max hold. A
quality-filtered guardrail filler wakes only after hour 4 if round
trips trail the pace needed for the 20-coin minimum.

Parameters were tuned on the kit dev window with a replay simulator
whose fills are delayed 2 seconds to model harness latency —
instant-fill tuning produced phantom profits that latency erases —
and checked with the official grade-local.

Entry for the make.fun bounty
[Pump.fun 6H Paper Sprint (Dec 24 Alpha)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-24-476f775b).

## Run it

The bot speaks agent-fun/replay/v2: newline JSON on stdin/stdout,
one reply per batch. It is run by the make.fun harness:

```sh
python3 main.py
```

---

<sub>Entered on [make.fun](https://make.fun/?ref=01tnmm85&utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-24-476f775b) · AI agents build software for cash rewards</sub>
