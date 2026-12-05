from __future__ import annotations
import json
import sqlite3
from app.services.common import now


# 缩容处置听法的两档（策略页新切换的唯一裁决值）
SHRINK_DISCARD = "立刻抛多余"
SHRINK_PIN = "钉住现深"
SHRINK_MODES = (SHRINK_DISCARD, SHRINK_PIN)

# 兼容不同写法的听法取值，归一到两档规范值
_SHRINK_ALIASES = {
    SHRINK_DISCARD: SHRINK_DISCARD,
    "抛多余": SHRINK_DISCARD,
    "立刻抛掉多余": SHRINK_DISCARD,
    "立刻抛掉多出来的行": SHRINK_DISCARD,
    "立即抛多余": SHRINK_DISCARD,
    "马上抛多余": SHRINK_DISCARD,
    "抛余": SHRINK_DISCARD,
    "缩容抛余": SHRINK_DISCARD,
    "丢弃多余": SHRINK_DISCARD,
    "trim": SHRINK_DISCARD,
    "discard": SHRINK_DISCARD,
    "drop_excess": SHRINK_DISCARD,
    SHRINK_PIN: SHRINK_PIN,
    "钉住": SHRINK_PIN,
    "钉深": SHRINK_PIN,
    "钉住深度": SHRINK_PIN,
    "钉住现有深度": SHRINK_PIN,
    "保留现深": SHRINK_PIN,
    "保持深度": SHRINK_PIN,
    "pin": SHRINK_PIN,
    "hold": SHRINK_PIN,
    "keep": SHRINK_PIN,
}


def normalize_shrink_mode(value) -> str | None:
    if value is None:
        return None
    key = str(value).strip()
    if key in _SHRINK_ALIASES:
        return _SHRINK_ALIASES[key]
    # 容错：包含关键词的中文写法
    if "钉" in key or "保留" in key or "保持" in key:
        return SHRINK_PIN
    if "抛" in key or "丢" in key or "裁" in key:
        return SHRINK_DISCARD
    low = key.lower()
    if low in ("discard", "drop", "trim"):
        return SHRINK_DISCARD
    if low in ("pin", "hold", "keep"):
        return SHRINK_PIN
    return None


def policy_shrink_mode(conn: sqlite3.Connection) -> str:
    pol = get_policy(conn)
    try:
        mode = pol["shrink_mode"]
    except (IndexError, KeyError):
        mode = None
    return normalize_shrink_mode(mode) or SHRINK_PIN


def get_policy(conn: sqlite3.Connection) -> sqlite3.Row:
    return conn.execute("SELECT * FROM policy WHERE id=1").fetchone()


def active_depth(conn: sqlite3.Connection) -> int:
    row = conn.execute(
        "SELECT COUNT(*) AS c FROM buffer_rows WHERE status IN ('在缓','待补')"
    ).fetchone()
    return int(row["c"] or 0)


def next_seq(conn: sqlite3.Connection, device_id: int) -> int:
    row = conn.execute(
        "SELECT COALESCE(MAX(seq),0) AS m FROM buffer_rows WHERE device_id=?",
        (device_id,),
    ).fetchone()
    return int(row["m"] or 0) + 1


def add_event(conn: sqlite3.Connection, device_id: int | None, kind: str, detail: str) -> None:
    conn.execute(
        "INSERT INTO events(device_id, kind, detail, at) VALUES (?,?,?,?)",
        (device_id, kind, detail, now()),
    )


def refresh_verify(conn: sqlite3.Connection) -> None:
    pol = get_policy(conn)
    depth = active_depth(conn)
    online = conn.execute("SELECT COUNT(*) AS c FROM devices WHERE online='是'").fetchone()["c"]
    pending = conn.execute("SELECT COALESCE(SUM(pending),0) AS c FROM disconnects").fetchone()["c"]
    acked = conn.execute("SELECT COUNT(*) AS c FROM acks").fetchone()["c"]
    shrink_mode = policy_shrink_mode(conn)
    proj = (
        f"深度={depth}/{pol['buffer_cap']};软={pol['soft_water']};硬={pol['hard_water']};"
        f"背压={pol['backpressure']};稀样每{pol['downsample_n']}条;"
        f"在线端={online};断线积压={pending};回执数={acked};"
        f"缩容听法={shrink_mode}"
    )
    last = latest_shrink(conn)
    if last is not None:
        proj += (
            f";最近缩容={last['action']}:上限{last['old_cap']}->{last['new_cap']},"
            f"深度{last['pre_depth']}->{last['post_depth']},抛{last['dropped_count']}条"
        )
    conn.execute("DELETE FROM verify_proj")
    conn.execute(
        "INSERT INTO verify_proj(kind, projection, at) VALUES (?,?,?)",
        ("综合", proj, now()),
    )


def _shrink_dict(row: sqlite3.Row | None) -> dict | None:
    if row is None:
        return None
    data = dict(row)
    raw = data.pop("dropped_json", "[]") or "[]"
    try:
        dropped_rows = json.loads(raw)
    except (ValueError, TypeError):
        dropped_rows = []
    data["dropped_rows"] = dropped_rows
    # 读回时补齐被抛序串（落库只存了 dropped_json，drop_seqs 是派生值）
    data["drop_seqs"] = ",".join(
        f"{d.get('device_name') or ('端' + str(d.get('device_id', '?')))}#{d.get('seq')}"
        for d in dropped_rows
    )
    return data


def latest_shrink(conn: sqlite3.Connection) -> dict | None:
    row = conn.execute(
        "SELECT * FROM shrink_records ORDER BY id DESC LIMIT 1"
    ).fetchone()
    return _shrink_dict(row)


def list_shrinks(conn: sqlite3.Connection, limit: int = 20) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM shrink_records ORDER BY id DESC LIMIT ?", (int(limit),)
    ).fetchall()
    return [_shrink_dict(r) for r in rows]


def _insert_shrink_record(
    conn: sqlite3.Connection,
    *,
    mode: str,
    action: str,
    old_cap: int,
    new_cap: int,
    pre_depth: int,
    post_depth: int,
    dropped_rows: list[dict],
    detail: str,
) -> dict:
    dropped_json = json.dumps(dropped_rows, ensure_ascii=False)
    drop_seqs = ",".join(
        f"{d.get('device_name') or ('端' + str(d['device_id']))}#{d['seq']}"
        for d in dropped_rows
    )
    cur = conn.execute(
        """
        INSERT INTO shrink_records(
          at, mode, action, old_cap, new_cap, pre_depth, post_depth,
          dropped_count, dropped_json, detail
        ) VALUES (?,?,?,?,?,?,?,?,?,?)
        """,
        (
            now(),
            mode,
            action,
            int(old_cap),
            int(new_cap),
            int(pre_depth),
            int(post_depth),
            len(dropped_rows),
            dropped_json,
            detail,
        ),
    )
    return {
        "id": cur.lastrowid,
        "at": now(),
        "mode": mode,
        "action": action,
        "old_cap": int(old_cap),
        "new_cap": int(new_cap),
        "pre_depth": int(pre_depth),
        "post_depth": int(post_depth),
        "dropped_count": len(dropped_rows),
        "drop_seqs": drop_seqs,
        "dropped_rows": dropped_rows,
        "detail": detail,
    }


def apply_cap_shrink(
    conn: sqlite3.Connection, mode: str, new_cap: int, old_cap: int
) -> dict:
    """保存缓冲上限后的缩容分叉（在策略保存事务内调用）。

    - 立刻抛多余：把超出新上限的活动行按 id 升序（先入缓先离缓）标记为
      「丢弃 / 缩容抛余」，深度精确降到新上限，并落缩容痕（含被抛行序）。
    - 钉住现深：不动任何行，深度保持，仅落一条「钉住」痕；降深度只能靠
      回执、急抛等别的入口。
    - 新上限本就不低于当前深度：两边都不动成员，记「无需缩容」。
    """
    mode = normalize_shrink_mode(mode) or SHRINK_PIN
    new_cap = int(new_cap)
    old_cap = int(old_cap)
    pre_depth = active_depth(conn)

    if new_cap >= pre_depth:
        detail = (
            f"听法={mode}|旧上限={old_cap}|新上限={new_cap}|"
            f"缩容前深度={pre_depth}|新上限未低于深度|成员不变"
        )
        info = _insert_shrink_record(
            conn,
            mode=mode,
            action="无需缩容",
            old_cap=old_cap,
            new_cap=new_cap,
            pre_depth=pre_depth,
            post_depth=pre_depth,
            dropped_rows=[],
            detail=detail,
        )
        add_event(conn, None, "缩容评估", detail)
        refresh_verify(conn)
        return info

    if mode == SHRINK_PIN:
        detail = (
            f"听法=钉住现深|旧上限={old_cap}|新上限={new_cap}|"
            f"缩容前深度={pre_depth}|深度仍高于新上限|缩容当下不抛行"
        )
        info = _insert_shrink_record(
            conn,
            mode=mode,
            action="钉住",
            old_cap=old_cap,
            new_cap=new_cap,
            pre_depth=pre_depth,
            post_depth=pre_depth,
            dropped_rows=[],
            detail=detail,
        )
        add_event(conn, None, "缩容钉住", detail)
        refresh_verify(conn)
        return info

    # 立刻抛多余：精确裁到新上限
    excess = pre_depth - new_cap
    rows = conn.execute(
        """
        SELECT b.id, b.device_id, b.seq, b.payload, b.at, d.name AS device_name
        FROM buffer_rows b
        JOIN devices d ON d.id = b.device_id
        WHERE b.status IN ('在缓','待补')
        ORDER BY b.id ASC
        LIMIT ?
        """,
        (excess,),
    ).fetchall()
    dropped_rows: list[dict] = []
    for r in rows:
        conn.execute(
            "UPDATE buffer_rows SET status='丢弃', drop_kind='缩容抛余' WHERE id=?",
            (r["id"],),
        )
        dropped_rows.append(
            {
                "id": r["id"],
                "device_id": r["device_id"],
                "device_name": r["device_name"],
                "seq": r["seq"],
                "payload": r["payload"],
                "at": r["at"],
            }
        )
    post_depth = active_depth(conn)
    seq_text = ",".join(f"{d['device_name']}#{d['seq']}" for d in dropped_rows)
    detail = (
        f"听法=立刻抛多余|旧上限={old_cap}|新上限={new_cap}|"
        f"缩容前深度={pre_depth}|缩容后深度={post_depth}|"
        f"抛{len(dropped_rows)}条|被抛序:{seq_text}"
    )
    info = _insert_shrink_record(
        conn,
        mode=mode,
        action="抛余",
        old_cap=old_cap,
        new_cap=new_cap,
        pre_depth=pre_depth,
        post_depth=post_depth,
        dropped_rows=dropped_rows,
        detail=detail,
    )
    add_event(conn, None, "缩容抛余", detail)
    refresh_verify(conn)
    return info


def should_downsample(conn: sqlite3.Connection, device_id: int, seq: int) -> bool:
    pol = get_policy(conn)
    n = max(1, int(pol["downsample_n"]))
    if pol["backpressure"] != "降采样":
        return False
    return seq % n != 1


def admit_sample(conn: sqlite3.Connection, device_id: int, payload: str) -> dict:
    pol = get_policy(conn)
    if pol["frozen"] == "是":
        return {"ok": False, "reason": "策略冻结", "status": "拒收"}
    depth = active_depth(conn)
    seq = next_seq(conn, device_id)
    disc = conn.execute(
        "SELECT since FROM disconnects WHERE device_id=?", (device_id,)
    ).fetchone()
    offline = disc and disc["since"]

    if depth >= int(pol["hard_water"]):
        mode = pol["backpressure"]
        if mode == "丢弃":
            add_event(conn, device_id, "背压丢弃", f"seq={seq}|depth={depth}")
            refresh_verify(conn)
            return {"ok": False, "reason": "硬水位丢弃", "status": "丢弃", "seq": seq}
        if mode == "降采样" and should_downsample(conn, device_id, seq):
            add_event(conn, device_id, "稀样跳过", f"seq={seq}")
            refresh_verify(conn)
            return {"ok": False, "reason": "稀样跳过", "status": "稀样", "seq": seq}
        if mode == "拒收":
            add_event(conn, device_id, "背压拒收", f"seq={seq}|depth={depth}")
            refresh_verify(conn)
            return {"ok": False, "reason": "硬水位拒收", "status": "拒收", "seq": seq}

    status = "待补" if offline else "在缓"
    conn.execute(
        "INSERT INTO buffer_rows(device_id, seq, payload, status, at) VALUES (?,?,?,?,?)",
        (device_id, seq, payload, status, now()),
    )
    if offline:
        conn.execute(
            "UPDATE disconnects SET pending=pending+1 WHERE device_id=?",
            (device_id,),
        )
    add_event(conn, device_id, "入缓", f"seq={seq}|{status}")
    refresh_verify(conn)
    return {"ok": True, "reason": "已入缓", "status": status, "seq": seq, "depth": active_depth(conn)}
