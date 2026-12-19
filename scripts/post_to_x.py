#!/usr/bin/env python3
"""新しく追加された記事を X（旧Twitter）や Bluesky に投稿する（外部ライブラリ不要）。

使い方: python3 scripts/post_to_x.py content/2026-10-23-xxx.md [...]

何も設定しなければ投稿文を表示するだけ。設定に応じて次のことをする。
  X_INTENT_OUT        ファイルのパスを入れると、「Xで投稿する」リンク（X公式の共有リンク、無料）を
                      Markdown で書き出す。GitHub Actions はこれを Issue にしてスマホに通知する。
  X_POST_ENABLED      "true" のとき X API で自動投稿する（有料。キー4つが必要）。
  X_API_KEY / X_API_SECRET / X_ACCESS_TOKEN / X_ACCESS_TOKEN_SECRET
                      X Developer Console で発行した OAuth 1.0a のキー4つ。
  BLUESKY_POST_ENABLED "true" のとき Bluesky に自動投稿する（無料）。
  BLUESKY_HANDLE / BLUESKY_APP_PASSWORD
                      Bluesky のハンドル（例：simtoku.bsky.social）とアプリパスワード。
  X_INCLUDE_URL       "false" にすると記事URLを入れずに投稿する（X API はURL入り投稿が割高なため）。
  X_WAIT_FOR_PAGE     "false" にすると記事ページの公開待ちをしない。
"""
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from build import SITE_URL, affiliate_for, page_url, ogp_image, parse_front_matter  # noqa: E402

API_URL = "https://api.x.com/2/tweets"
MAX_WEIGHT = 280  # X の文字数上限（全角は2、半角は1として数える）
URL_WEIGHT = 23  # URL は長さに関係なく23として数えられる
BLUESKY_MAX = 300  # Bluesky の文字数上限
HASHTAGS = ["格安SIM", "キャンペーン"]


def env_flag(name, default):
    return os.environ.get(name, default).strip().lower() == "true"


def char_weight(ch):
    """X の文字数カウント（twitter-text）の規則：半角英数や一部の記号は1、それ以外は2。"""
    cp = ord(ch)
    if cp <= 0x10FF or 0x2000 <= cp <= 0x200D or 0x2010 <= cp <= 0x201F or 0x2032 <= cp <= 0x2037:
        return 1
    return 2


def weight(text):
    total, pos = 0, 0
    for m in re.finditer(r"https?://\S+", text):
        total += sum(char_weight(c) for c in text[pos:m.start()]) + URL_WEIGHT
        pos = m.end()
    return total + sum(char_weight(c) for c in text[pos:])


def hashtag(name):
    """ハッシュタグに使えない空白や記号を取り除く（例：U-NEXT MOBILE → UNEXTMOBILE）。"""
    return "#" + re.sub(r"[^\w]", "", name)


# x_intro がない記事の一言。語尾が毎回「〜だよ」にならないよう、記事名で決まった1つを使う。
DEFAULT_INTROS = [
    "{c}のおトクな情報だよ。",
    "{c}の新しい情報が出ました！",
    "{c}を使っている人は要チェック！",
    "{c}の気になるニュースです。",
    "{c}でうれしいお知らせがあるみたい。",
    "{c}の最新情報、見逃さないでね！",
]


def default_intro(carrier, slug):
    text = DEFAULT_INTROS[int(hashlib.md5(slug.encode()).hexdigest(), 16) % len(DEFAULT_INTROS)]
    return text.format(c=carrier) if carrier else text.replace("{c}の", "").replace("{c}を", "SIMを").replace("{c}で", "")


def compose(meta, slug, include_url=True, measure=weight, limit=MAX_WEIGHT):
    url = page_url(f"articles/{slug}")
    tags = " ".join(hashtag(t) for t in [meta.get("carrier", "")] + HASHTAGS if t)
    title = meta["title"]
    carrier = meta.get("carrier", "")
    head = f"【{carrier}】" if carrier and not title.startswith(carrier) else ""
    # 文頭に親しみのある一言（例：「楽天モバイルでiPadが2万円引きだよ。」）を付ける。
    # 記事の x_intro: に書く。なければキャリア名から作る。
    intro = meta.get("x_intro", "").strip() or default_intro(carrier, slug)
    head = f"{intro}\n{head}"
    # 広告リンクのある記事を紹介する投稿は、ステマ規制に合わせて先頭に【PR】を付ける
    if affiliate_for(carrier, meta):
        head = "【PR】" + head
    point = f"\n\n▶ {meta['thumb']}" if meta.get("thumb") else ""
    tail = (f"\n\n{url}" if include_url else "") + f"\n{tags}"

    def build(t):
        return f"{head}{t}{point}{tail}"

    # 長すぎるときは見どころ → タイトル末尾の順に削る
    if measure(build(title)) > limit:
        point = ""
    while measure(build(title)) > limit and len(title) > 1:
        title = title[:-2] + "…"
    return build(title), url


def oauth_header(method, url, key, key_secret, token, token_secret):
    """OAuth 1.0a（HMAC-SHA1）の Authorization ヘッダーを作る。JSON本文は署名に含めない。"""
    params = {
        "oauth_consumer_key": key,
        "oauth_nonce": secrets.token_hex(16),
        "oauth_signature_method": "HMAC-SHA1",
        "oauth_timestamp": str(int(time.time())),
        "oauth_token": token,
        "oauth_version": "1.0",
    }
    q = lambda s: urllib.parse.quote(s, safe="~")  # noqa: E731
    param_str = "&".join(f"{q(k)}={q(v)}" for k, v in sorted(params.items()))
    base = "&".join([method, q(url), q(param_str)])
    signing_key = f"{q(key_secret)}&{q(token_secret)}"
    sig = hmac.new(signing_key.encode(), base.encode(), hashlib.sha1).digest()
    params["oauth_signature"] = base64.b64encode(sig).decode()
    return "OAuth " + ", ".join(f'{q(k)}="{q(v)}"' for k, v in sorted(params.items()))


def post(text):
    creds = [os.environ.get(n, "") for n in ("X_API_KEY", "X_API_SECRET", "X_ACCESS_TOKEN", "X_ACCESS_TOKEN_SECRET")]
    if not all(creds):
        sys.exit("X_API_KEY / X_API_SECRET / X_ACCESS_TOKEN / X_ACCESS_TOKEN_SECRET が設定されていません")
    req = urllib.request.Request(
        API_URL,
        data=json.dumps({"text": text}).encode(),
        method="POST",
        headers={"Content-Type": "application/json", "Authorization": oauth_header("POST", API_URL, *creds)},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as res:
            return json.load(res)["data"]["id"]
    except urllib.error.HTTPError as e:
        sys.exit(f"X への投稿に失敗しました（HTTP {e.code}）: {e.read().decode(errors='replace')}")


def wait_until_live(url, timeout=600):
    """Cloudflare の再公開が終わって記事ページが開けるようになるまで待つ。"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=15) as res:
                if res.status == 200:
                    return True
        except (urllib.error.URLError, TimeoutError):
            pass
        time.sleep(20)
    return False


def intent_link(text):
    """X 公式の共有リンク。開くと投稿文が入った状態で X が開き、自分で投稿ボタンを押す（無料）。"""
    return "https://x.com/intent/post?text=" + urllib.parse.quote(text, safe="")


def bluesky_facets(text):
    """Bluesky で URL とハッシュタグをリンクにするための位置情報（UTF-8 のバイト位置で指定する）。"""
    facets = []
    for m in re.finditer(r"https?://\S+|#\w+", text):
        start = len(text[:m.start()].encode())
        end = start + len(m.group().encode())
        if m.group().startswith("#"):
            feature = {"$type": "app.bsky.richtext.facet#tag", "tag": m.group()[1:]}
        else:
            feature = {"$type": "app.bsky.richtext.facet#link", "uri": m.group()}
        facets.append({"index": {"byteStart": start, "byteEnd": end}, "features": [feature]})
    return facets


def post_bluesky(text, meta, url):
    handle, password = os.environ.get("BLUESKY_HANDLE", ""), os.environ.get("BLUESKY_APP_PASSWORD", "")
    if not (handle and password):
        sys.exit("BLUESKY_HANDLE / BLUESKY_APP_PASSWORD が設定されていません")

    def call(method, body, token=None, content_type="application/json"):
        headers = {"Content-Type": content_type}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        req = urllib.request.Request(f"https://bsky.social/xrpc/{method}", data=data,
                                     method="POST", headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=30) as res:
                return json.load(res)
        except urllib.error.HTTPError as e:
            sys.exit(f"Bluesky への投稿に失敗しました（HTTP {e.code}）: {e.read().decode(errors='replace')}")

    session = call("com.atproto.server.createSession", {"identifier": handle, "password": password})
    external = {"uri": url, "title": meta["title"], "description": meta.get("lead", "")}
    # 記事のカード画像をリンクカードのサムネイルにする（取れなければ画像なしで投稿）
    try:
        with urllib.request.urlopen(meta["_ogp"], timeout=30) as res:
            png = res.read()
        external["thumb"] = call("com.atproto.repo.uploadBlob", png, session["accessJwt"], "image/png")["blob"]
    except (urllib.error.URLError, TimeoutError, KeyError):
        pass
    record = {
        "$type": "app.bsky.feed.post",
        "text": text,
        "facets": bluesky_facets(text),
        "langs": ["ja"],
        "createdAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        # 記事のリンクカード（カード画像つき）
        "embed": {"$type": "app.bsky.embed.external", "external": external},
    }
    res = call("com.atproto.repo.createRecord",
               {"repo": session["did"], "collection": "app.bsky.feed.post", "record": record}, session["accessJwt"])
    return "https://bsky.app/profile/{}/post/{}".format(handle, res["uri"].rsplit("/", 1)[-1])


def main(paths):
    x_api = env_flag("X_POST_ENABLED", "false")
    bluesky = env_flag("BLUESKY_POST_ENABLED", "false")
    include_url = env_flag("X_INCLUDE_URL", "true")
    wait = env_flag("X_WAIT_FOR_PAGE", "true")
    intent_out = os.environ.get("X_INTENT_OUT", "")
    links = []
    for i, p in enumerate(paths):
        path = Path(p)
        if path.suffix != ".md" or not path.exists():
            continue
        meta, _ = parse_front_matter(path.read_text(encoding="utf-8"))
        text, url = compose(meta, path.stem, include_url)
        meta["_ogp"] = image = ogp_image(path.stem)
        print(f"--- {path.name}（{weight(text)}/{MAX_WEIGHT}）\n{text}\n画像: {image}\n")
        # 「Xで投稿する」リンクは無料なので、X_INCLUDE_URL に関係なく記事URLを入れる（URLがないとカード画像が付かない）
        intent_text = compose(meta, path.stem, True)[0]
        links.append(f"### {meta['title']}\n\n**[▶ Xで投稿する]({intent_link(intent_text)})**\n\n```\n{intent_text}\n```\n\n"
                     f"投稿すると記事URLからこの画像がカードで表示されます。"
                     f"画像を直接添付したいときは[画像を開いて]({image})保存してください。\n\n![カード画像]({image})\n")
        if not (x_api or bluesky or intent_out):
            continue
        if include_url and wait and not wait_until_live(url):
            sys.exit(f"記事ページが公開されないため投稿を中止しました: {url}")
        # カード画像も公開されてから投稿する（先に投稿すると X が画像なしのカードを覚えてしまう）
        if wait and not wait_until_live(image):
            print(f"カード画像が公開されていません（画像なしのカードになるかもしれません）: {image}")
        if i:
            time.sleep(30)  # 連投にならないよう少し間をあける
        if x_api:
            print(f"X に投稿しました: https://x.com/i/web/status/{post(text)}\n")
        if bluesky:
            print(f"Bluesky に投稿しました: {post_bluesky(compose(meta, path.stem, True, len, BLUESKY_MAX)[0], meta, url)}\n")
    if intent_out and links:
        Path(intent_out).write_text(
            "新しい記事が公開されました。リンクを開くと投稿文が入った状態で X が開くので、内容を確かめて投稿してください。"
            "記事URLから下の画像が大きなカードで自動的に付きます。"
            "投稿が済んだらこの Issue を閉じてください。\n\n" + "\n".join(links), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1:])
