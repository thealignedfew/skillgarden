"""Build a week-long synthetic Claude Code environment, for a sample page that looks like real use.

Nothing here is real data: every number comes from a seeded random generator, so the same seed gives the same week. The week
has two account homes, a handful of sessions per day, a quiet night, a busy midweek day, a lighter weekend, typed turns, a
timed self-prompt loop in one account, a few messages from other sessions, a compaction in about one session in eight, three models, and an hourly
history of both plan meters (the five-hour window resetting every five hours, the seven-day window climbing toward its reset).
Timestamps are relative to `now`, so the windows always contain them.

    python make_week_fixture.py OUTDIR [--seed N] [--now YYYY-MM-DDTHH:MM:SSZ] [--page]

The same seed and the same --now give the same week (without --now the clock is used, so the timestamps differ from run to run).
The page it builds carries a sample note: its title, description and a notice under the heading say the numbers are made up.

writes OUTDIR/homes/acct-a, OUTDIR/homes/acct-b, OUTDIR/config.json, OUTDIR/history/meters_history.jsonl; with --page it also
runs the collector and builds OUTDIR/out/headroom.html from the page template, so the result can be looked at.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
SKILL = HERE.parent
from make_fixture import asst, line, user, z  # noqa: E402  (the helpers of the small fixture)

SAMPLE_NOTE = "Made-up sample. Every account, session and number on this page was generated for the demo; none of it is real use."
MODELS = [("claude-sonnet-5", 0.70), ("claude-opus-5", 0.20), ("claude-haiku-4-5", 0.10)]   # all three are in rates.example.json
PROJECTS = ["/work/proj-alpha", "/work/proj-beta", "/work/proj-gamma", "/work/proj-delta"]
TITLES = ["Refactor the parser", "Write release notes", "Chase a flaky test", "Plan the migration", "Review the diff",
          "Tidy the docs", "Build the report page", "Check the nightly job"]


def pick_model(rng: random.Random) -> str:
    x, acc = rng.random(), 0.0
    for name, w in MODELS:
        acc += w
        if x <= acc:
            return name
    return MODELS[0][0]


def usage(rng: random.Random, kind: str) -> dict:
    """Token counts for one response. kind: typed (a person is working), tick (a timed self-prompt), cold (a cache rebuild)."""
    if kind == "cold":
        w = rng.randint(60_000, 160_000)
        return {"input_tokens": rng.randint(5, 40), "cache_creation_input_tokens": w,
                "cache_creation": {"ephemeral_1h_input_tokens": w, "ephemeral_5m_input_tokens": 0},
                "cache_read_input_tokens": 0, "output_tokens": rng.randint(200, 1500)}
    if kind == "tick":
        return {"input_tokens": rng.randint(3, 20), "cache_creation_input_tokens": 0,
                "cache_read_input_tokens": rng.randint(40_000, 120_000), "output_tokens": rng.randint(80, 400)}
    w = rng.randint(2_000, 30_000)
    return {"input_tokens": rng.randint(5, 200), "cache_creation_input_tokens": w,
            "cache_creation": {"ephemeral_1h_input_tokens": w, "ephemeral_5m_input_tokens": 0},
            "cache_read_input_tokens": rng.randint(60_000, 600_000), "output_tokens": rng.randint(400, 7_000)}


def weight(day_of_week: int, hour: int) -> float:
    """How busy a person is at this hour: weekdays heavy from 9 to 18, a dip at lunch, evenings light, nights near zero."""
    if hour < 6 or hour >= 23:
        return 0.02
    base = 1.0 if 9 <= hour < 18 else 0.35 if 6 <= hour < 9 or 18 <= hour < 23 else 0.1
    if hour == 12:
        base *= 0.5
    if day_of_week >= 5:
        base *= 0.3
    if day_of_week == 2:   # one busy midweek day
        base *= 1.6
    return base


def parse_now(text: str) -> dt.datetime:
    """Read a clock time given as ISO text (a trailing Z or no zone means UTC)."""
    t = dt.datetime.fromisoformat(text.strip().replace("Z", "+00:00"))
    if t.tzinfo is None:
        t = t.replace(tzinfo=dt.timezone.utc)
    return t.astimezone(dt.timezone.utc)


def make(out: Path, now: dt.datetime, seed: int = 7) -> dict:
    rng = random.Random(seed)
    out = Path(out)
    homes = {"acct-a": out / "homes" / "acct-a", "acct-b": out / "homes" / "acct-b"}
    lines: dict[str, dict[str, list[str]]] = {k: {} for k in homes}
    n_msg = 0
    start = (now - dt.timedelta(days=7)).replace(minute=0, second=0, microsecond=0)

    for acct, share in (("acct-a", 1.0), ("acct-b", 0.55)):
        sessions: dict[str, tuple[str, str]] = {}   # session id -> (project, title)
        for h in range(7 * 24):
            t0 = start + dt.timedelta(hours=h)
            if t0 > now:
                break
            wgt = weight(t0.weekday(), t0.hour) * share
            turns = sum(1 for _ in range(6) if rng.random() < wgt * 0.55)
            for _ in range(turns):
                sid = "%s-%s-%02d" % (acct, t0.strftime("%m%d"), rng.randint(1, 4))
                if sid not in sessions:
                    proj = rng.choice(PROJECTS)
                    title = "%s (%s)" % (rng.choice(TITLES), t0.strftime("%a"))
                    sessions[sid] = (proj, title)
                    lines[acct].setdefault(sid, []).append(line({"type": "custom-title", "customTitle": title, "sessionId": sid}))
                proj, _title = sessions[sid]
                t = t0 + dt.timedelta(minutes=rng.randint(0, 55), seconds=rng.randint(0, 59))
                if t > now:
                    continue
                n_msg += 1
                lines[acct][sid].append(user("u%d" % n_msg, sid, t, "please continue"))
                kind = "cold" if rng.random() < 0.06 else "typed"
                for k in range(rng.randint(1, 3)):
                    n_msg += 1
                    lines[acct][sid].append(asst("m%d" % n_msg, sid, t + dt.timedelta(seconds=20 + 40 * k),
                                                 usage(rng, kind if k == 0 else "typed"), model=pick_model(rng), cwd=proj))
                if rng.random() < 0.05:   # a message from another session
                    n_msg += 1
                    lines[acct][sid].append(user("p%d" % n_msg, sid, t + dt.timedelta(minutes=5), "from another session",
                                                 origin={"kind": "peer"}))
        # a compaction in about one session in eight, at a random time in the last six days
        for sid in list(lines[acct]):
            if rng.random() < 0.12:
                n_msg += 1
                lines[acct][sid].append(line({"type": "system", "subtype": "compact_boundary", "uuid": "c%d" % n_msg, "sessionId": sid,
                                              "timestamp": z(now - dt.timedelta(hours=rng.randint(1, 150))),
                                              "compactMetadata": {"preTokens": rng.randint(120_000, 180_000), "trigger": "auto"}}))
    # a timed self-prompt loop in acct-a: every 50 minutes, day and night, one session per day
    sid_loop = "acct-a-loop"
    lines["acct-a"][sid_loop] = [line({"type": "custom-title", "customTitle": "Nightly watcher", "sessionId": sid_loop})]
    t = start
    while t <= now:
        n_msg += 1
        lines["acct-a"][sid_loop].append(user("l%d" % n_msg, sid_loop, t, "tick", turnOrigin="scheduled"))
        n_msg += 1
        lines["acct-a"][sid_loop].append(asst("lm%d" % n_msg, sid_loop, t + dt.timedelta(seconds=30), usage(rng, "tick"),
                                              model="claude-sonnet-5", cwd="/work/proj-alpha"))
        t += dt.timedelta(minutes=50)

    for acct, home in homes.items():
        for sid, ls in lines[acct].items():
            proj_dir = home / "projects" / ("-work-" + ("loop" if sid.endswith("loop") else "proj"))
            proj_dir.mkdir(parents=True, exist_ok=True)
            ls = sorted(ls, key=lambda s: json.loads(s).get("timestamp", ""))   # transcripts are written in time order
            (proj_dir / (sid + ".jsonl")).write_text("".join(ls), encoding="utf-8")

    # plan-meter history: one reading an hour per account, the five-hour window resetting every five hours, the seven-day
    # window climbing with the week's use
    hist = out / "history"
    hist.mkdir(parents=True, exist_ok=True)
    rows = []
    # the seven-day window began two days into the week (so it reset once, then climbed) and resets again two days from now
    window_start = start + dt.timedelta(days=2)
    seven_reset = (window_start + dt.timedelta(days=7)).astimezone(dt.timezone.utc)
    for acct, rate in (("acct-a", 1.0), ("acct-b", 0.6)):
        used7 = 0.0
        for h in range(0, 7 * 24 + 1):
            t = start + dt.timedelta(hours=h)
            if t > now:
                break
            w = weight(t.weekday(), t.hour) * rate
            five_idx = h // 5
            five_start = start + dt.timedelta(hours=five_idx * 5)
            used5 = sum(weight((five_start + dt.timedelta(hours=j)).weekday(), (five_start + dt.timedelta(hours=j)).hour) * rate
                        for j in range(0, h - five_idx * 5 + 1)) * 9.0
            if t == window_start:
                used7 = 0.0   # the window reset
            used7 += w * 0.9
            rows.append({"account": acct, "at": t.astimezone(dt.timezone.utc).isoformat(timespec="seconds"),
                         "five_hour": round(min(99.0, used5), 1), "seven_day": round(min(95.0, used7), 1),
                         "five_hour_resets": (five_start + dt.timedelta(hours=5)).astimezone(dt.timezone.utc).isoformat(timespec="seconds"),
                         "seven_day_resets": (window_start if t < window_start else seven_reset).astimezone(dt.timezone.utc).isoformat(timespec="seconds"), "extra_pct": None, "source": "fixture"})
    (hist / "meters_history.jsonl").write_text("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in rows), encoding="utf-8")

    cfg = {"accounts": [{"label": "acct-a", "color": "#2a78d6", "path": str(homes["acct-a"])},
                        {"label": "acct-b", "color": "#eb6834", "path": str(homes["acct-b"])}],
           "output_dir": str(out / "out"), "history_dir": str(hist), "rates_file": str(SKILL / "rates.example.json"),
           "timezone": "UTC", "days": 8, "scan_days": 10, "live_meters": False, "live_reuse_seconds": 0,
           "user_agent": "headroom-test"}
    (out / "config.json").write_text(json.dumps(cfg, indent=1), encoding="utf-8")
    return {"messages": n_msg, "readings": len(rows), "config": cfg}


def build_page(out: Path, cfg: dict, now: dt.datetime) -> Path:
    sys.path.insert(0, str(SKILL / "scripts"))
    import build_page as bp   # noqa: E402
    import collect            # noqa: E402
    import outliers           # noqa: E402
    # the current meter reading: the newest stored reading of each account, in the shape the usage endpoint returns
    import meters   # noqa: E402
    last = {}
    for r in meters.load_history(cfg["history_dir"]):
        last[r["account"]] = r
    fx = {}
    for label, r in last.items():
        fx[label] = {"five_hour": {"utilization": r["five_hour"], "resets_at": r["five_hour_resets"]},
                     "seven_day": {"utilization": r["seven_day"], "resets_at": r["seven_day_resets"]},
                     "seven_day_opus": {"utilization": round(r["seven_day"] * 0.4, 1), "resets_at": r["seven_day_resets"]}}
    m = meters.read_all(cfg, live=False, fixture=fx, now=now)
    meters.append_history(cfg["history_dir"], m)
    collect.scan(cfg)
    data = collect.build(cfg, now_utc=now)
    data["sample_note"] = SAMPLE_NOTE
    od = Path(cfg["output_dir"])
    od.mkdir(parents=True, exist_ok=True)
    (od / "usage_data.json").write_text(json.dumps(data), encoding="utf-8")
    outliers.append_run(cfg["history_dir"], outliers.compute(cfg, 12, now=now))
    page = od / "headroom.html"
    bp.build(SKILL / "scripts" / "page_template.html", od / "usage_data.json", Path(cfg["history_dir"]) / "insights.json", page)
    return page


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("outdir")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--now", help="fix the clock, ISO text such as YYYY-MM-DDTHH:MM:SSZ (default: the real clock)")
    ap.add_argument("--page", action="store_true")
    a = ap.parse_args()
    now = parse_now(a.now) if a.now else dt.datetime.now(dt.timezone.utc)
    info = make(Path(a.outdir), now, a.seed)
    print("week fixture written to %s: %d messages, %d meter readings" % (a.outdir, info["messages"], info["readings"]))
    if a.page:
        print("page:", build_page(Path(a.outdir), info["config"], now))
