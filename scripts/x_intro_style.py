#!/usr/bin/env python3
"""X投稿の一言（x_intro）の言い回しをランダムに提案する。

使い方: python3 scripts/x_intro_style.py [deal|new|deadline|caution|info]
  deal=値下げ・キャンペーン、new=新発売・発表、deadline=期限が近い、
  caution=障害・注意・値上げ、info=解説・まとめ（省略すると全部から選ぶ）

言い回しは editorial/x_intro_styles.json。直近8本の記事の x_intro と同じ語尾は避ける。
表示された語尾と呼びかけを使って、記事の内容に合わせて x_intro を書く。
"""
import json
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STYLES = json.loads((ROOT / "editorial" / "x_intro_styles.json").read_text(encoding="utf-8"))


def tail(text, n=4):
    """語尾の比較用：句読点・記号を除いた末尾n文字。"""
    return re.sub(r"[。！？!?、〜\s]", "", text)[-n:]


def recent_intros(count=8):
    intros = []
    for path in sorted((ROOT / "content").glob("*.md"))[-count:]:
        m = re.search(r"^x_intro:\s*(.+)$", path.read_text(encoding="utf-8"), re.M)
        if m:
            intros.append(m.group(1).strip())
    return intros


def main():
    kind = sys.argv[1] if len(sys.argv) > 1 else None
    groups = STYLES["endings"]
    if kind and kind not in groups:
        sys.exit(f"種類は {' / '.join(groups)} のどれかです")
    endings = groups[kind] if kind else [e for v in groups.values() for e in v]
    used = set()
    for intro in recent_intros():
        for sentence in re.split(r"(?<=[。！？!?])", intro):
            if sentence.strip():
                used.add(tail(sentence, 2))
    fresh = [e for e in endings if tail(e, 2) not in used] or endings
    ending = random.choice(fresh)
    call = random.choice([c for c in STYLES["calls"] if tail(c, 2) != tail(ending, 2)])
    print(f"語尾: {ending}")
    print(f"呼びかけ（2文目に使うなら）: {call}")
    print("直近の x_intro:")
    for intro in recent_intros(3):
        print(f"  {intro}")


if __name__ == "__main__":
    main()
